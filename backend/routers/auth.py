from datetime import datetime, timedelta
from email.message import EmailMessage
import hashlib
import json
import random
import smtplib
from secrets import token_urlsafe
from typing import Optional
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models.models import Usuario, Auditoria, PerfilEnum, Aluno, Responsavel, Escola, PlanoSistema, EmailVerificationToken
from schemas.schemas import LoginRequest, CadastroRequest, TokenResponse, RefreshRequest, ConsentimentoUpdate
from utils.security import (
    verify_password, hash_password, create_access_token, create_refresh_token,
    decode_token, validate_email_domain, get_current_user, require_perfil,
    get_user_access_status,
)

router = APIRouter(tags=["Autenticacao"])

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
GOOGLE_PLACEHOLDER_VALUES = {
    "",
    "seu_google_client_id",
    "seu_google_client_secret",
    "sua-url-real-do-backend/api/auth/google/callback",
}
RESPONSAVEL_CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
login_failures: dict[str, dict] = {}
LOGIN_LOCKS = ((8, 15), (5, 10), (3, 5))
ACCESS_COOKIE = "atlas_access"
REFRESH_COOKIE = "atlas_refresh"
SUPPORT_RETURN_COOKIE = "atlas_support_return"
EMAIL_VERIFICATION_EXPIRE_HOURS = 24


def _cookie_secure() -> bool:
    return settings.cookie_secure()


def _cookie_samesite() -> str:
    return settings.cookie_samesite()


def _is_admin_user(user: Optional[Usuario]) -> bool:
    return bool(user and user.perfil == PerfilEnum.admin)


def _access_max_age_seconds(user: Optional[Usuario] = None) -> int:
    minutes = settings.ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES if _is_admin_user(user) else settings.ACCESS_TOKEN_EXPIRE_MINUTES
    return minutes * 60


def _refresh_max_age_seconds(user: Optional[Usuario] = None) -> int:
    if _is_admin_user(user):
        return settings.ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES * 60
    return settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60


def _set_auth_cookies(response: Response, tokens: TokenResponse, user: Optional[Usuario] = None) -> None:
    cookie_base = {
        "httponly": True,
        "secure": _cookie_secure(),
        "samesite": _cookie_samesite(),
        "path": "/",
    }
    response.set_cookie(
        ACCESS_COOKIE,
        tokens.access_token or "",
        max_age=_access_max_age_seconds(user),
        **cookie_base,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token or "",
        max_age=_refresh_max_age_seconds(user),
        **cookie_base,
    )


def _set_access_cookie(response: Response, access_token: str, max_age_seconds: int) -> None:
    response.set_cookie(
        ACCESS_COOKIE,
        access_token or "",
        max_age=max_age_seconds,
        httponly=True,
        secure=_cookie_secure(),
        samesite=_cookie_samesite(),
        path="/",
    )


def _set_support_return_cookie(response: Response, token: str, max_age_seconds: int) -> None:
    response.set_cookie(
        SUPPORT_RETURN_COOKIE,
        token or "",
        max_age=max_age_seconds,
        httponly=True,
        secure=_cookie_secure(),
        samesite=_cookie_samesite(),
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    cookie_base = {
        "httponly": True,
        "secure": _cookie_secure(),
        "samesite": _cookie_samesite(),
        "path": "/",
    }
    response.delete_cookie(ACCESS_COOKIE, **cookie_base)
    response.delete_cookie(REFRESH_COOKIE, **cookie_base)
    response.delete_cookie(SUPPORT_RETURN_COOKIE, **cookie_base)



def _links_do_plano(db: Session, escola: Optional[Escola], perfil: Optional[PerfilEnum] = None) -> dict | None:
    if not escola or not escola.plano:
        return escola.pacote_redes_sociais_links if escola else None
    plano = db.query(PlanoSistema).filter(PlanoSistema.nome == escola.plano).first()
    if not plano:
        return escola.pacote_redes_sociais_links
    return {
        "links_sociais": plano.links_sociais or {},
        "link_personalizado": plano.link_personalizado or {},
        "posicoes_links": plano.posicoes_links or [],
        "plano": plano.nome,
    }

def _public_token_response(tokens: TokenResponse) -> TokenResponse:
    return TokenResponse(
        perfil=tokens.perfil,
        nome=tokens.nome,
        usuario_id=tokens.usuario_id,
        escola_id=tokens.escola_id,
        escola_nome=tokens.escola_nome,
        pacotes=tokens.pacotes,
        pacote_redes_sociais_links=tokens.pacote_redes_sociais_links,
    )


def gerar_codigo_responsavel() -> str:
    bloco1 = "".join(random.choice(RESPONSAVEL_CODE_CHARS) for _ in range(4))
    bloco2 = "".join(random.choice(RESPONSAVEL_CODE_CHARS) for _ in range(4))
    return f"ATL-{bloco1}-{bloco2}"


def _generate_unique_responsavel_code(db: Session) -> str:
    for _ in range(20):
        code = gerar_codigo_responsavel()
        if not db.query(Aluno).filter(Aluno.codigo_responsavel == code).first():
            return code
    raise HTTPException(status_code=500, detail="Nao foi possivel gerar codigo de responsavel.")


def _hash_verification_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _send_verification_email(email: str, token: str) -> bool:
    if not settings.SMTP_HOST or not settings.SMTP_USER or not settings.SMTP_PASS:
        return False

    link = f"{settings.BACKEND_URL.rstrip('/')}/api/auth/verify-email?token={token}"
    from_email = (settings.SMTP_FROM_EMAIL or settings.SMTP_USER).strip()
    from_name = (settings.SMTP_FROM_NAME or "ATLAS").strip()
    msg = EmailMessage()
    msg["Subject"] = "Confirme seu e-mail no ATLAS"
    msg["From"] = f"{from_name} <{from_email}>"
    msg["To"] = email
    msg.set_content(
        "Confirme seu e-mail para concluir o cadastro de responsavel no ATLAS.\n\n"
        f"{link}\n\n"
        "Este link expira em 24 horas."
    )

    smtp_cls = smtplib.SMTP_SSL if int(settings.SMTP_PORT) == 465 else smtplib.SMTP
    with smtp_cls(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
        if int(settings.SMTP_PORT) != 465:
            smtp.starttls()
        smtp.login(settings.SMTP_USER, settings.SMTP_PASS)
        smtp.send_message(msg)
    return True


def _create_email_verification(
    db: Session,
    user: Usuario,
    codigo_responsavel: Optional[str] = None,
) -> tuple[str, EmailVerificationToken]:
    token = token_urlsafe(48)
    verification = EmailVerificationToken(
        usuario_id=user.id,
        token_hash=_hash_verification_token(token),
        codigo_responsavel=codigo_responsavel,
        expires_at=datetime.utcnow() + timedelta(hours=EMAIL_VERIFICATION_EXPIRE_HOURS),
    )
    db.add(verification)
    db.flush()
    return token, verification


def _send_or_audit_verification_email(db: Session, user: Usuario, token: str, request: Request) -> bool:
    erro = None
    try:
        sent = _send_verification_email(user.email, token)
    except Exception as exc:
        erro = exc.__class__.__name__
        sent = False
    if not sent:
        db.add(Auditoria(
            usuario_id=user.id,
            acao="email_verificacao_nao_enviado",
            ip=request.client.host if request.client else None,
            dados_novos={"erro": erro or "smtp_nao_configurado"},
        ))
    return sent


def _ensure_student_account(db: Session, user: Usuario) -> None:
    if user.perfil != PerfilEnum.aluno:
        return

    aluno = db.query(Aluno).filter(Aluno.usuario_id == user.id).first()

    if aluno:
        if not aluno.codigo_responsavel:
            aluno.codigo_responsavel = _generate_unique_responsavel_code(db)
            db.flush()
        return

    db.add(Aluno(
        usuario_id=user.id,
        matricula=f"USR{user.id:06d}",
        codigo_responsavel=_generate_unique_responsavel_code(db),
    ))
    db.flush()


def _ensure_responsavel_account(db: Session, user: Usuario) -> Optional[Responsavel]:
    if user.perfil != PerfilEnum.responsavel:
        return None
    if user.responsavel:
        return user.responsavel
    responsavel = Responsavel(usuario_id=user.id)
    db.add(responsavel)
    db.flush()
    return responsavel


def _login_key(email: str, request: Request) -> str:
    ip = request.client.host if request.client else "unknown"
    return f"{email}|{ip}"


def _locked_until(attempts: int, first_failure: datetime) -> Optional[datetime]:
    for threshold, minutes in LOGIN_LOCKS:
        if attempts >= threshold:
            return first_failure + timedelta(minutes=minutes)
    return None


def _raise_if_login_locked(key: str) -> None:
    state = login_failures.get(key)
    if not state:
        return
    now = datetime.utcnow()
    locked_until = _locked_until(state["attempts"], state["first_failure"])
    if locked_until and now < locked_until:
        remaining = max(1, int((locked_until - now).total_seconds() // 60) + 1)
        raise HTTPException(
            status_code=429,
            detail=f"Muitas tentativas incorretas. Tente novamente em {remaining} minuto(s).",
        )
    if locked_until and now >= locked_until:
        login_failures.pop(key, None)


def _register_failed_login(key: str) -> None:
    state = login_failures.setdefault(key, {"attempts": 0, "first_failure": datetime.utcnow()})
    state["attempts"] += 1
    locked_until = _locked_until(state["attempts"], state["first_failure"])
    if locked_until:
        minutes = max(1, int((locked_until - datetime.utcnow()).total_seconds() // 60) + 1)
        raise HTTPException(
            status_code=429,
            detail=f"Muitas tentativas incorretas. Tente novamente em {minutes} minuto(s).",
        )


def _clear_login_failures(key: str) -> None:
    login_failures.pop(key, None)


def _build_token_response(user: Usuario) -> TokenResponse:
    token_data = {
        "sub": str(user.id),
        "perfil": user.perfil.value,
        "escola_id": user.escola_id,
    }
    access_delta = timedelta(minutes=settings.ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES if _is_admin_user(user) else settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    refresh_delta = timedelta(minutes=settings.ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES) if _is_admin_user(user) else None
    return TokenResponse(
        access_token=create_access_token(token_data, access_delta),
        refresh_token=create_refresh_token(token_data, refresh_delta),
        perfil=user.perfil.value,
        nome=user.nome,
        usuario_id=user.id,
        escola_id=user.escola_id,
        escola_nome=user.escola.nome if user.escola else None,
        pacotes=list(user.escola.pacotes or []) if user.escola else [],
        pacote_redes_sociais_links=user.escola.pacote_redes_sociais_links if user.escola else None,
    )


def _create_default_user(
    db: Session,
    nome: str,
    email: str,
    senha: Optional[str] = None,
    foto_url: Optional[str] = None,
    perfil: PerfilEnum = PerfilEnum.aluno,
) -> Usuario:
    user = Usuario(
        nome=nome.strip(),
        email=email.strip().lower(),
        senha_hash=hash_password(senha or token_urlsafe(32)),
        perfil=perfil,
        ativo=True,
        foto_url=foto_url,
    )
    db.add(user)
    db.flush()
    _ensure_student_account(db, user)
    _ensure_responsavel_account(db, user)
    return user


def _create_google_state() -> str:
    payload = {
        "type": "google_oauth_state",
        "nonce": token_urlsafe(24),
        "exp": datetime.utcnow() + timedelta(minutes=10),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def _validate_google_state(state: str) -> None:
    try:
        payload = jwt.decode(state, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=400, detail="Login Google expirado. Tente novamente.")
    if payload.get("type") != "google_oauth_state":
        raise HTTPException(status_code=400, detail="Estado OAuth invalido.")


def _google_oauth_configured() -> bool:
    client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    client_secret = (settings.GOOGLE_CLIENT_SECRET or "").strip()
    redirect_uri = (settings.GOOGLE_REDIRECT_URI or "").strip()
    if {client_id, client_secret, redirect_uri} & GOOGLE_PLACEHOLDER_VALUES:
        return False
    return client_id.endswith(".apps.googleusercontent.com") and redirect_uri.startswith(("http://", "https://"))


async def _exchange_google_code(code: str) -> dict:
    data = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
    }
    async with httpx.AsyncClient(timeout=10) as client:
        res = await client.post(GOOGLE_TOKEN_URL, data=data)
    if res.status_code >= 400:
        raise HTTPException(status_code=400, detail="Nao foi possivel confirmar o login com o Google.")
    return res.json()


async def _verify_google_id_token(id_token: str) -> dict:
    if not id_token:
        raise HTTPException(status_code=400, detail="Token Google ausente.")
    jwt_error = None
    try:
        header = jwt.get_unverified_header(id_token)
    except JWTError:
        header = None

    if header:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                certs_res = await client.get(GOOGLE_CERTS_URL)
            if certs_res.status_code >= 400:
                raise HTTPException(status_code=503, detail="Nao foi possivel validar o login com o Google.")

            key = next((k for k in certs_res.json().get("keys", []) if k.get("kid") == header.get("kid")), None)
            if not key:
                raise JWTError("Assinatura Google nao reconhecida.")

            claims = jwt.decode(
                id_token,
                key,
                algorithms=["RS256"],
                audience=settings.GOOGLE_CLIENT_ID,
            )
        except JWTError as exc:
            jwt_error = exc
        else:
            if claims.get("iss") not in GOOGLE_ISSUERS:
                raise HTTPException(status_code=400, detail="Emissor Google invalido.")
            if not claims.get("email_verified"):
                raise HTTPException(status_code=403, detail="E-mail Google nao verificado.")
            return claims

    async with httpx.AsyncClient(timeout=10) as client:
        info_res = await client.get(GOOGLE_TOKENINFO_URL, params={"id_token": id_token})
    if info_res.status_code >= 400:
        raise HTTPException(status_code=400, detail="Token Google invalido ou expirado.")

    claims = info_res.json()
    if claims.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=400, detail="Token Google emitido para outro cliente OAuth.")

    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise HTTPException(status_code=400, detail="Emissor Google invalido.")
    if str(claims.get("email_verified", "")).lower() not in {"true", "1"}:
        raise HTTPException(status_code=403, detail="E-mail Google nao verificado.")
    return claims


def _google_finish_html(user: Optional[Usuario] = None, error: Optional[str] = None) -> HTMLResponse:
    token_data = None
    if user:
        # Monta dados completos como em /auth/me
        responsavel_aluno = user.responsavel.aluno if user.responsavel and user.responsavel.aluno else None
        aluno_turma = user.aluno.turma if user.aluno else None
        responsavel_turma = responsavel_aluno.turma if responsavel_aluno else None
        access = get_user_access_status(user)
        
        token_data = {
            "perfil": user.perfil.value,
            "nome": user.nome,
            "usuario_id": user.id,
            "escola_id": user.escola_id,
            "escola_nome": user.escola.nome if user.escola else None,
            "pacotes": list(user.escola.pacotes or []) if user.escola else [],
            "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil) if "db" in locals() else (user.escola.pacote_redes_sociais_links if user.escola else None),
            "codigo_responsavel": user.aluno.codigo_responsavel if user.aluno else None,
            "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
            "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
            "escola_vinculada_em": user.escola_vinculada_em,
            "email_verificado": bool(user.email_verificado),
            "access_status": access["status"],
            "access_token_responsavel": access.get("token"),
        }
    
    payload = {
        "ok": user is not None and error is None,
        "error": error,
        "token": token_data,
    }
    safe_payload = json.dumps(payload).replace("</", "<\\/")
    frontend_url = json.dumps(settings.FRONTEND_URL)
    html_response = HTMLResponse(f"""<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><title>Login Google - ATLAS</title></head>
<body>
<script>
const payload = {safe_payload};
const frontendUrl = {frontend_url};
const encoded = encodeURIComponent(JSON.stringify(payload));
window.location.replace(`${{frontendUrl}}#atlas_google=${{encoded}}`);
</script>
</body>
</html>""")
    if user:
        tokens = _build_token_response(user)
        _set_auth_cookies(html_response, tokens, user)
    return html_response


@router.post("/login", response_model=dict)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = (body.email or "").strip().lower()
    key = _login_key(email, request)
    _raise_if_login_locked(key)

    user = db.query(Usuario).filter(Usuario.email == email).first()
    if user and user.perfil != PerfilEnum.responsavel and not validate_email_domain(email):
        raise HTTPException(status_code=403, detail="Use um e-mail institucional @escola.pr.gov.br")
    if not user or not verify_password(body.senha, user.senha_hash):
        _register_failed_login(key)
        raise HTTPException(status_code=400, detail="E-mail ou senha incorretos")
    if not user.ativo:
        raise HTTPException(status_code=403, detail="Conta desativada. Entre em contato com a administracao.")

    _clear_login_failures(key)
    _ensure_student_account(db, user)
    _ensure_responsavel_account(db, user)
    log = Auditoria(
        usuario_id=user.id,
        acao="login",
        ip=request.client.host if request.client else None,
    )
    db.add(log)
    db.commit()

    tokens = _build_token_response(user)
    _set_auth_cookies(response, tokens, user)
    
    # Retorna dados completos como em /auth/me
    responsavel_aluno = user.responsavel.aluno if user.responsavel and user.responsavel.aluno else None
    aluno_turma = user.aluno.turma if user.aluno else None
    responsavel_turma = responsavel_aluno.turma if responsavel_aluno else None
    access = get_user_access_status(user)
    
    return {
        "perfil": user.perfil.value,
        "nome": user.nome,
        "usuario_id": user.id,
        "escola_id": user.escola_id,
        "escola_nome": user.escola.nome if user.escola else None,
        "pacotes": list(user.escola.pacotes or []) if user.escola else [],
        "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil) if "db" in locals() else (user.escola.pacote_redes_sociais_links if user.escola else None),
        "codigo_responsavel": user.aluno.codigo_responsavel if user.aluno else None,
        "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
        "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
        "escola_vinculada_em": user.escola_vinculada_em,
        "email_verificado": bool(user.email_verificado),
        "access_status": access["status"],
        "access_token_responsavel": access.get("token"),
    }


@router.post("/cadastro", response_model=TokenResponse)
def cadastro(body: CadastroRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    nome = (body.nome or "").strip()
    email = (body.email or "").strip().lower()
    senha = body.senha or ""
    perfil = (body.perfil or "aluno").strip().lower()

    if len(nome) < 3:
        raise HTTPException(status_code=400, detail="Informe seu nome completo.")
    if perfil not in ("aluno", "responsavel"):
        raise HTTPException(status_code=400, detail="Perfil de cadastro invalido.")
    if perfil != "responsavel" and not validate_email_domain(email):
        raise HTTPException(status_code=403, detail="Use um e-mail institucional @escola.pr.gov.br")
    if len(senha) < 6:
        raise HTTPException(status_code=400, detail="A senha do ATLAS deve ter pelo menos 6 caracteres.")
    if db.query(Usuario).filter(Usuario.email == email).first():
        raise HTTPException(status_code=400, detail="Nao foi possivel concluir o cadastro com os dados informados.")

    aluno = None
    codigo = None
    if perfil == "responsavel":
        codigo = (body.codigo_responsavel or "").strip().upper()
        if not codigo:
            raise HTTPException(status_code=400, detail="Informe o codigo do aluno para cadastrar responsavel.")
        aluno = db.query(Aluno).filter(Aluno.codigo_responsavel == codigo).first()
        if not aluno:
            raise HTTPException(status_code=404, detail="Codigo do aluno invalido.")
        if db.query(Responsavel).filter(Responsavel.aluno_id == aluno.id).first():
            raise HTTPException(status_code=409, detail="Este codigo ja esta vinculado a outro responsavel.")

    user = _create_default_user(
        db,
        nome=nome,
        email=email,
        senha=senha,
        perfil=PerfilEnum.responsavel if perfil == "responsavel" else PerfilEnum.aluno,
    )
    email_sent = None
    if perfil == "responsavel":
        token, _ = _create_email_verification(db, user, codigo)
        email_sent = _send_or_audit_verification_email(db, user, token, request)
    else:
        user.email_verificado = True
    log = Auditoria(
        usuario_id=user.id,
        acao="cadastro",
        ip=request.client.host if request.client else None,
    )
    db.add(log)
    db.commit()
    db.refresh(user)
    tokens = _build_token_response(user)
    _set_auth_cookies(response, tokens, user)
    
    # Retorna dados completos como em /auth/me
    responsavel_aluno = user.responsavel.aluno if user.responsavel and user.responsavel.aluno else None
    aluno_turma = user.aluno.turma if user.aluno else None
    responsavel_turma = responsavel_aluno.turma if responsavel_aluno else None
    access = get_user_access_status(user)
    
    return {
        "perfil": user.perfil.value,
        "nome": user.nome,
        "usuario_id": user.id,
        "escola_id": user.escola_id,
        "escola_nome": user.escola.nome if user.escola else None,
        "pacotes": list(user.escola.pacotes or []) if user.escola else [],
        "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil) if "db" in locals() else (user.escola.pacote_redes_sociais_links if user.escola else None),
        "codigo_responsavel": user.aluno.codigo_responsavel if user.aluno else None,
        "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
        "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
        "escola_vinculada_em": user.escola_vinculada_em,
        "email_verificado": bool(user.email_verificado),
        "email_verification_sent": email_sent,
        "access_status": access["status"],
        "access_token_responsavel": access.get("token"),
    }


@router.get("/verify-email")
def verify_email(token: str, request: Request, db: Session = Depends(get_db)):
    token_hash = _hash_verification_token((token or "").strip())
    verification = db.query(EmailVerificationToken).filter(
        EmailVerificationToken.token_hash == token_hash,
        EmailVerificationToken.used_at == None,
    ).first()
    if not verification or verification.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Link de verificacao invalido ou expirado.")

    user = db.query(Usuario).filter(Usuario.id == verification.usuario_id).first()
    if not user or user.perfil != PerfilEnum.responsavel:
        raise HTTPException(status_code=400, detail="Verificacao invalida.")

    if verification.codigo_responsavel:
        aluno = db.query(Aluno).filter(Aluno.codigo_responsavel == verification.codigo_responsavel).first()
        if not aluno:
            raise HTTPException(status_code=404, detail="Codigo do aluno invalido.")
        if db.query(Responsavel).filter(Responsavel.aluno_id == aluno.id, Responsavel.usuario_id != user.id).first():
            raise HTTPException(status_code=409, detail="Este codigo ja esta vinculado a outro responsavel.")
        responsavel = _ensure_responsavel_account(db, user)
        if responsavel.aluno_id and responsavel.aluno_id != aluno.id:
            raise HTTPException(status_code=409, detail="Este responsavel ja esta vinculado a um aluno.")
        responsavel.aluno_id = aluno.id

    user.email_verificado = True
    verification.used_at = datetime.utcnow()
    db.add(Auditoria(
        usuario_id=user.id,
        acao="email_verificado",
        tabela_afetada="usuarios",
        registro_id=user.id,
        ip=request.client.host if request.client else None,
    ))
    db.commit()
    return HTMLResponse("<h2>E-mail verificado com sucesso.</h2><p>Voce ja pode voltar ao ATLAS.</p>")


@router.post("/resend-verification")
def resend_verification(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("responsavel")),
):
    if current_user.email_verificado:
        return {"message": "E-mail ja verificado."}

    last = db.query(EmailVerificationToken).filter(
        EmailVerificationToken.usuario_id == current_user.id,
        EmailVerificationToken.used_at == None,
    ).order_by(EmailVerificationToken.id.desc()).first()
    codigo = last.codigo_responsavel if last else None
    now = datetime.utcnow()
    db.query(EmailVerificationToken).filter(
        EmailVerificationToken.usuario_id == current_user.id,
        EmailVerificationToken.used_at == None,
    ).update({"used_at": now}, synchronize_session=False)

    token, _ = _create_email_verification(db, current_user, codigo)
    sent = _send_or_audit_verification_email(db, current_user, token, request)
    db.commit()
    if not sent:
        raise HTTPException(status_code=503, detail="Envio de e-mail nao configurado ou falhou no servidor.")
    return {"message": "Link de verificacao reenviado."}


@router.get("/google/start")
def google_start():
    if not _google_oauth_configured():
        return _google_finish_html(error="Login Google nao configurado no servidor.")

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": _create_google_state(),
        "prompt": "select_account",
        "hd": settings.GOOGLE_ALLOWED_EMAIL_DOMAIN.lstrip("@"),
    }
    return RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}")


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(get_db),
):
    try:
        if error:
            raise HTTPException(status_code=400, detail="Login Google cancelado ou recusado.")
        if not code or not state:
            raise HTTPException(status_code=400, detail="Resposta Google incompleta.")

        _validate_google_state(state)
        token_data = await _exchange_google_code(code)
        claims = await _verify_google_id_token(token_data.get("id_token", ""))

        email = (claims.get("email") or "").strip().lower()
        allowed_domain = settings.GOOGLE_ALLOWED_EMAIL_DOMAIN.lower()
        if not email.endswith(allowed_domain):
            raise HTTPException(status_code=403, detail=f"Acesso permitido apenas para e-mails {allowed_domain}")
        if not validate_email_domain(email):
            raise HTTPException(status_code=403, detail="Use um e-mail institucional @escola.pr.gov.br")

        user = db.query(Usuario).filter(Usuario.email == email).first()
        if not user:
            raise HTTPException(status_code=403, detail="Conta nao cadastrada. Solicite seu cadastro antes de usar o Google.")
        if not user.ativo:
            raise HTTPException(status_code=403, detail="Conta desativada. Entre em contato com a administracao.")

        _ensure_student_account(db, user)
        _ensure_responsavel_account(db, user)
        picture = claims.get("picture")
        if picture and not user.foto_url:
            user.foto_url = picture

        log = Auditoria(
            usuario_id=user.id,
            acao="login_google",
            ip=request.client.host if request.client else None,
        )
        db.add(log)
        db.commit()
        db.refresh(user)

        return _google_finish_html(user)
    except HTTPException as exc:
        return _google_finish_html(error=str(exc.detail))


@router.post("/refresh", response_model=dict)
def refresh_token(
    request: Request,
    response: Response,
    body: Optional[RefreshRequest] = Body(None),
    db: Session = Depends(get_db),
):
    refresh_value = (body.refresh_token if body else None) or request.cookies.get(REFRESH_COOKIE)
    if not refresh_value:
        raise HTTPException(status_code=401, detail="Token invalido")
    payload = decode_token(refresh_value)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Token invalido")
    user = db.query(Usuario).filter(Usuario.id == int(payload["sub"])).first()
    if not user or not user.ativo:
        raise HTTPException(status_code=401, detail="Usuario nao encontrado")
    tokens = _build_token_response(user)
    _set_auth_cookies(response, tokens, user)
    
    # Retorna dados completos como em /auth/me
    responsavel_aluno = user.responsavel.aluno if user.responsavel and user.responsavel.aluno else None
    aluno_turma = user.aluno.turma if user.aluno else None
    responsavel_turma = responsavel_aluno.turma if responsavel_aluno else None
    access = get_user_access_status(user)
    
    return {
        "perfil": user.perfil.value,
        "nome": user.nome,
        "usuario_id": user.id,
        "escola_id": user.escola_id,
        "escola_nome": user.escola.nome if user.escola else None,
        "pacotes": list(user.escola.pacotes or []) if user.escola else [],
        "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil) if "db" in locals() else (user.escola.pacote_redes_sociais_links if user.escola else None),
        "codigo_responsavel": user.aluno.codigo_responsavel if user.aluno else None,
        "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
        "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
        "escola_vinculada_em": user.escola_vinculada_em,
        "email_verificado": bool(user.email_verificado),
        "access_status": access["status"],
        "access_token_responsavel": access.get("token"),
    }


@router.get("/me")
def get_me(current_user: Usuario = Depends(get_current_user)):
    responsavel_aluno = current_user.responsavel.aluno if current_user.responsavel and current_user.responsavel.aluno else None
    aluno_turma = current_user.aluno.turma if current_user.aluno else None
    responsavel_turma = responsavel_aluno.turma if responsavel_aluno else None
    access = get_user_access_status(current_user)
    return {
        "id": current_user.id,
        "nome": current_user.nome,
        "email": current_user.email,
        "perfil": current_user.perfil.value,
        "escola_id": current_user.escola_id,
        "escola_nome": current_user.escola.nome if current_user.escola else None,
        "pacotes": list(current_user.escola.pacotes or []) if current_user.escola else [],
        "pacote_redes_sociais_links": _links_do_plano(next(get_db()), current_user.escola, current_user.perfil) if current_user.escola else None,
        "foto_url": current_user.foto_url,
        "consentimento_lgpd": current_user.consentimento_lgpd,
        "aluno_id": current_user.aluno.id if current_user.aluno else None,
        "aluno_nome": current_user.nome if current_user.aluno else None,
        "aluno_turma_id": aluno_turma.id if aluno_turma else None,
        "aluno_turma_nome": aluno_turma.nome if aluno_turma else None,
        "codigo_responsavel": current_user.aluno.codigo_responsavel if current_user.aluno else None,
        "responsavel_vinculado": bool(current_user.responsavel and current_user.responsavel.aluno_id),
        "responsavel_aluno_id": current_user.responsavel.aluno_id if current_user.responsavel else None,
        "responsavel_aluno_nome": responsavel_aluno.usuario.nome if responsavel_aluno and responsavel_aluno.usuario else None,
        "responsavel_aluno_turma_id": responsavel_turma.id if responsavel_turma else None,
        "responsavel_aluno_turma_nome": responsavel_turma.nome if responsavel_turma else None,
        "escola_codigo": current_user.escola.codigo if current_user.perfil == PerfilEnum.diretor and current_user.escola else None,
        "escola_vinculada_em": current_user.escola_vinculada_em,
        "email_verificado": bool(current_user.email_verificado),
        "access_status": access["status"],
        "access_token_responsavel": access.get("token"),
        "modo_suporte": bool(getattr(current_user, "modo_suporte", False)),
        "impersonated_by": getattr(current_user, "impersonated_by", None),
        "suporte_sessao_id": getattr(current_user, "suporte_sessao_id", None),
    }


@router.post("/aluno/vincular-escola-legado")
def vincular_escola_aluno(
    body: dict,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("aluno")),
):
    from models.models import Escola
    codigo = (body.get("codigo_escolar") or "").strip().upper()
    if not codigo:
        raise HTTPException(400, "Informe o código escolar.")
    escola = db.query(Escola).filter(Escola.codigo == codigo, Escola.ativo == True).first()
    if not escola:
        raise HTTPException(404, "Código escolar inválido. Verifique com o Diretor da sua escola.")
    if current_user.escola_id:
        raise HTTPException(409, "Você já está vinculado a uma escola.")
    current_user.escola_id = escola.id
    current_user.escola_vinculada_em = datetime.utcnow()
    db.add(Auditoria(
        usuario_id=current_user.id,
        escola_id=escola.id,
        acao="vincular_escola",
        tabela_afetada="usuarios",
        registro_id=current_user.id,
        dados_novos={"escola_id": escola.id, "codigo": codigo},
    ))
    db.commit()
    return {
        "message": "Escola vinculada com sucesso.",
        "escola_id": escola.id,
        "escola_nome": escola.nome,
    }


@router.get("/escola/codigo")
def get_escola_codigo(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("diretor")),
):
    from models.models import Escola
    if not current_user.escola_id:
        raise HTTPException(404, "Diretor não está vinculado a uma escola.")
    escola = db.query(Escola).filter(Escola.id == current_user.escola_id).first()
    if not escola:
        raise HTTPException(404, "Escola não encontrada.")
    return {"codigo": escola.codigo, "nome": escola.nome}


@router.post("/responsavel/vincular")
def vincular_responsavel(
    body: dict,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("responsavel")),
):
    if not current_user.email_verificado:
        raise HTTPException(status_code=403, detail="Confirme seu e-mail para continuar.")
    codigo = (body.get("codigo") or "").strip().upper()
    if not codigo:
        raise HTTPException(status_code=400, detail="Informe o codigo de responsavel.")
    aluno = db.query(Aluno).filter(Aluno.codigo_responsavel == codigo).first()
    if not aluno:
        raise HTTPException(status_code=404, detail="Codigo invalido.")
    if db.query(Responsavel).filter(Responsavel.aluno_id == aluno.id, Responsavel.usuario_id != current_user.id).first():
        raise HTTPException(status_code=409, detail="Este codigo ja esta vinculado a outro responsavel.")

    responsavel = _ensure_responsavel_account(db, current_user)
    if responsavel.aluno_id and responsavel.aluno_id != aluno.id:
        raise HTTPException(status_code=409, detail="Este responsavel ja esta vinculado a um aluno.")
    responsavel.aluno_id = aluno.id
    db.add(Auditoria(
        usuario_id=current_user.id,
        acao="vincular_responsavel",
        tabela_afetada="responsaveis",
        registro_id=responsavel.id,
        dados_novos={"aluno_id": aluno.id, "codigo": codigo},
    ))
    db.commit()
    return {
        "message": "Responsavel vinculado ao aluno.",
        "aluno_id": aluno.id,
        "aluno_nome": aluno.usuario.nome if aluno.usuario else "",
    }


@router.post("/aluno/vincular-escola")
def vincular_aluno_escola(
    body: dict,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("aluno")),
):
    access_status = get_user_access_status(current_user)
    if access_status.get("status") == "pending_responsible":
        raise HTTPException(403, "Conclua primeiro a vinculacao com o responsavel.")
    if current_user.escola_id:
        raise HTTPException(409, "Aluno ja vinculado a uma escola.")

    codigo = (body.get("codigo_escolar") or "").strip().upper()
    if not codigo:
        raise HTTPException(400, detail="Informe o codigo escolar.")

    escola = db.query(Escola).filter(Escola.codigo == codigo, Escola.ativo == True).first()
    if not escola:
        raise HTTPException(404, detail="Codigo escolar invalido.")

    current_user.escola_id = escola.id
    current_user.escola_vinculada_em = datetime.utcnow()
    db.add(Auditoria(
        usuario_id=current_user.id,
        escola_id=escola.id,
        acao="vincular_escola_aluno",
        tabela_afetada="usuarios",
        registro_id=current_user.id,
        dados_novos={"escola_id": escola.id, "codigo_escolar": codigo},
    ))
    db.commit()
    return {
        "message": "Aluno vinculado a escola.",
        "escola_id": escola.id,
        "escola_nome": escola.nome,
        "escola_vinculada_em": current_user.escola_vinculada_em,
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    log = Auditoria(
        usuario_id=current_user.id,
        acao="logout",
        ip=request.client.host if request.client else None,
    )
    db.add(log)
    db.commit()
    _clear_auth_cookies(response)
    return {"message": "Logout realizado com sucesso"}


@router.put("/consentimento")
def update_consentimento(body: ConsentimentoUpdate, db: Session = Depends(get_db), current_user: Usuario = Depends(get_current_user)):
    current_user.consentimento_lgpd = body.consentimento
    db.commit()
    return {"message": "Consentimento atualizado"}
