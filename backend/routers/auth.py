from datetime import datetime, timedelta
import json
import random
import re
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
from models.models import Usuario, Auditoria, PerfilEnum, Aluno, Responsavel, Escola, PlanoSistema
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
RESPONSAVEL_CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
login_failures: dict[str, dict] = {}
LOGIN_LOCKS = ((8, 15), (5, 10), (3, 5))
ACCESS_COOKIE = "atlas_access"
REFRESH_COOKIE = "atlas_refresh"
SUPPORT_RETURN_COOKIE = "atlas_support_return"


def _cookie_secure() -> bool:
    return not settings.DEV_MODE


def _set_auth_cookies(response: Response, tokens: TokenResponse) -> None:
    cookie_base = {
        "httponly": True,
        "secure": _cookie_secure(),
        "samesite": "lax",
        "path": "/",
    }
    response.set_cookie(
        ACCESS_COOKIE,
        tokens.access_token or "",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        **cookie_base,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token or "",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        **cookie_base,
    )


def _set_access_cookie(response: Response, access_token: str, max_age_seconds: int) -> None:
    response.set_cookie(
        ACCESS_COOKIE,
        access_token or "",
        max_age=max_age_seconds,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        path="/",
    )


def _set_support_return_cookie(response: Response, token: str, max_age_seconds: int) -> None:
    response.set_cookie(
        SUPPORT_RETURN_COOKIE,
        token or "",
        max_age=max_age_seconds,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    cookie_base = {
        "httponly": True,
        "secure": _cookie_secure(),
        "samesite": "lax",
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
    return TokenResponse(
        access_token=create_access_token(token_data),
        refresh_token=create_refresh_token(token_data),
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


def _create_google_state(perfil: str = "login", token: Optional[str] = None) -> str:
    payload = {
        "type": "google_oauth_state",
        "nonce": token_urlsafe(24),
        "exp": datetime.utcnow() + timedelta(minutes=10),
        "perfil": perfil,
    }
    if token:
        payload["token"] = token
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def _validate_google_state(state: str) -> dict:
    try:
        payload = jwt.decode(state, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=400, detail="Login Google expirado. Tente novamente.")
    if payload.get("type") != "google_oauth_state":
        raise HTTPException(status_code=400, detail="Estado OAuth invalido.")
    return payload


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
                raise HTTPException(status_code=400, detail="Emissor Google inválido.")
            if not claims.get("email_verified"):
                raise HTTPException(status_code=403, detail="E-mail Google não verificado.")
            return claims

    async with httpx.AsyncClient(timeout=10) as client:
        info_res = await client.get(GOOGLE_TOKENINFO_URL, params={"id_token": id_token})
    if info_res.status_code >= 400:
        raise HTTPException(status_code=400, detail="Token Google invalido ou expirado.")

    claims = info_res.json()
    if claims.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=400, detail="Token Google emitido para outro cliente OAuth.")

    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise HTTPException(status_code=400, detail="Emissor Google inválido.")
    if str(claims.get("email_verified", "")).lower() not in {"true", "1"}:
        raise HTTPException(status_code=403, detail="E-mail Google não verificado.")
    return claims


def _google_finish_html(user: Optional[Usuario] = None, error: Optional[str] = None, db: Optional[Session] = None) -> HTMLResponse:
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
            "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil) if db and user.escola else None,
            "codigo_responsavel": user.aluno.codigo_responsavel if user.aluno else None,
            "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
            "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
            "escola_vinculada_em": user.escola_vinculada_em,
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
        _set_auth_cookies(html_response, tokens)
    return html_response


@router.post("/login", response_model=dict)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = (body.email or "").strip().lower()
    key = _login_key(email, request)
    _raise_if_login_locked(key)
    if not validate_email_domain(email):
        raise HTTPException(status_code=403, detail="Use um e-mail institucional @escola.pr.gov.br")

    user = db.query(Usuario).filter(Usuario.email == email).first()
    if not user or not verify_password(body.senha, user.senha_hash):
        _register_failed_login(key)
        raise HTTPException(status_code=400, detail="E-mail ou senha incorretos")
    if not user.ativo:
        raise HTTPException(status_code=403, detail="Conta desativada. Entre em contato com a administração.")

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
    _set_auth_cookies(response, tokens)
    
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
        "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil) if db and user.escola else None,
        "codigo_responsavel": user.aluno.codigo_responsavel if user.aluno else None,
        "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
        "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
        "escola_vinculada_em": user.escola_vinculada_em,
        "access_status": access["status"],
        "access_token_responsavel": access.get("token"),
    }


@router.post("/cadastro", response_model=TokenResponse)
def cadastro(body: CadastroRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    nome = (body.nome or "").strip()
    email = (body.email or "").strip().lower()
    senha = body.senha or ""

    if len(nome) < 3:
        raise HTTPException(status_code=400, detail="Informe seu nome completo.")
    if not validate_email_domain(email):
        raise HTTPException(status_code=403, detail="Use um e-mail institucional @escola.pr.gov.br")
    if len(senha) < 6:
        raise HTTPException(status_code=400, detail="A senha do ATLAS deve ter pelo menos 6 caracteres.")
    if db.query(Usuario).filter(Usuario.email == email).first():
        raise HTTPException(status_code=409, detail="Este e-mail ja possui cadastro. Faca o login para acessar.")

    perfil = (body.perfil or "aluno").strip().lower()
    if perfil not in ("aluno", "responsavel"):
        raise HTTPException(status_code=400, detail="Perfil de cadastro invalido.")

    user = _create_default_user(
        db,
        nome=nome,
        email=email,
        senha=senha,
        perfil=PerfilEnum.responsavel if perfil == "responsavel" else PerfilEnum.aluno,
    )
    if perfil == "responsavel":
        codigo = (body.codigo_responsavel or "").strip().upper()
        if not codigo:
            raise HTTPException(status_code=400, detail="Informe o codigo do aluno para cadastrar responsavel.")
        aluno = db.query(Aluno).filter(Aluno.codigo_responsavel == codigo).first()
        if not aluno:
            raise HTTPException(status_code=404, detail="Codigo do aluno invalido.")
        if db.query(Responsavel).filter(Responsavel.aluno_id == aluno.id, Responsavel.usuario_id != user.id).first():
            raise HTTPException(status_code=409, detail="Este código já está vinculado a outro responsável.")
        # Query direta evita cache stale do relacionamento user.responsavel
        responsavel = db.query(Responsavel).filter(Responsavel.usuario_id == user.id).first()
        if not responsavel:
            responsavel = Responsavel(usuario_id=user.id)
            db.add(responsavel)
            db.flush()
        responsavel.aluno_id = aluno.id
    log = Auditoria(
        usuario_id=user.id,
        acao="cadastro",
        ip=request.client.host if request.client else None,
    )
    db.add(log)
    db.commit()
    db.refresh(user)
    tokens = _build_token_response(user)
    _set_auth_cookies(response, tokens)
    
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
        "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil) if db and user.escola else None,
        "codigo_responsavel": user.aluno.codigo_responsavel if user.aluno else None,
        "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
        "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
        "escola_vinculada_em": user.escola_vinculada_em,
        "access_status": access["status"],
        "access_token_responsavel": access.get("token"),
    }


@router.get("/google/start")
def google_start(perfil: Optional[str] = None, token: Optional[str] = None, login_hint: Optional[str] = None):
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=503, detail="Login Google não configurado no servidor.")

    perfil_clean = perfil if perfil in ("aluno", "responsavel") else "login"

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": _create_google_state(perfil_clean, token),
        "prompt": "select_account",
    }
    # Login e responsavel podem usar Gmail pessoal; aluno precisa de email institucional
    if perfil_clean == "aluno":
        params["hd"] = settings.GOOGLE_ALLOWED_EMAIL_DOMAIN.lstrip("@")

    if login_hint:
        params["login_hint"] = login_hint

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

        state_payload = _validate_google_state(state)
        perfil_from_state = state_payload.get("perfil", "login")
        token_from_state = state_payload.get("token")

        token_data = await _exchange_google_code(code)
        claims = await _verify_google_id_token(token_data.get("id_token", ""))

        email = (claims.get("email") or "").strip().lower()
        nome = (claims.get("name") or email.split("@")[0]).strip()
        picture = claims.get("picture")

        allowed_domain = settings.GOOGLE_ALLOWED_EMAIL_DOMAIN.lower()
        is_institutional = email.endswith(allowed_domain)

        if perfil_from_state == "aluno":
            # Registro de aluno: obrigatorio email institucional
            if not is_institutional or not validate_email_domain(email):
                raise HTTPException(status_code=403, detail=f"Cadastro de aluno requer e-mail {allowed_domain}")
        elif perfil_from_state == "login":
            # Login: email institucional ou Gmail registrado como responsavel
            if not is_institutional:
                # Nao e email institucional — so aceita se for responsavel cadastrado
                existing = db.query(Usuario).filter(Usuario.email == email, Usuario.ativo == True).first()
                if not existing:
                    raise HTTPException(status_code=403, detail="Conta Gmail não cadastrada. So responsáveis cadastrados podem entrar com Gmail.")
                if existing.perfil != PerfilEnum.responsavel:
                    raise HTTPException(status_code=403, detail="Acesso via Gmail permitido apenas para responsáveis cadastrados.")
        # perfil "responsavel": qualquer email e permitido (incluindo gmail)

        user = db.query(Usuario).filter(Usuario.email == email).first()

        if not user:
            if perfil_from_state == "login":
                raise HTTPException(status_code=403, detail="Conta não cadastrada. Solicite seu cadastro antes de usar o Google.")

            # Auto-cadastro via Google para aluno ou responsavel
            perfil_enum = PerfilEnum.aluno if perfil_from_state == "aluno" else PerfilEnum.responsavel
            user = _create_default_user(db, nome, email, foto_url=picture, perfil=perfil_enum)
            db.refresh(user)  # recarrega relações para evitar duplicate key no _ensure_* abaixo

            # Para responsavel, vincular ao aluno se token fornecido
            if perfil_from_state == "responsavel" and token_from_state:
                aluno = db.query(Aluno).filter(Aluno.codigo_responsavel == token_from_state).first()
                if aluno and user.responsavel:
                    user.responsavel.aluno_id = aluno.id
                    db.flush()

        if not user.ativo:
            raise HTTPException(status_code=403, detail="Conta desativada. Entre em contato com a administração.")

        _ensure_student_account(db, user)
        _ensure_responsavel_account(db, user)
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

        return _google_finish_html(user, db=db)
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
        raise HTTPException(status_code=401, detail="Token inválido")
    payload = decode_token(refresh_value)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Token inválido")
    user = db.query(Usuario).filter(Usuario.id == int(payload["sub"])).first()
    if not user or not user.ativo:
        raise HTTPException(status_code=401, detail="Usuário não encontrado")
    tokens = _build_token_response(user)
    _set_auth_cookies(response, tokens)
    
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
        "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil) if db and user.escola else None,
        "codigo_responsavel": user.aluno.codigo_responsavel if user.aluno else None,
        "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
        "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
        "escola_vinculada_em": user.escola_vinculada_em,
        "access_status": access["status"],
        "access_token_responsavel": access.get("token"),
    }


@router.get("/me")
def get_me(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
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
        "pacote_redes_sociais_links": _links_do_plano(db, current_user.escola, current_user.perfil) if current_user.escola else None,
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
        "access_status": access["status"],
        "access_token_responsavel": access.get("token"),
        "modo_suporte": bool(getattr(current_user, "modo_suporte", False)),
        "impersonated_by": getattr(current_user, "impersonated_by", None),
        "suporte_sessao_id": getattr(current_user, "suporte_sessao_id", None),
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
    codigo = (body.get("codigo") or "").strip().upper()
    if not codigo:
        raise HTTPException(status_code=400, detail="Informe o codigo de responsavel.")
    aluno = db.query(Aluno).filter(Aluno.codigo_responsavel == codigo).first()
    if not aluno:
        raise HTTPException(status_code=404, detail="Código inválido.")
    if db.query(Responsavel).filter(Responsavel.aluno_id == aluno.id, Responsavel.usuario_id != current_user.id).first():
        raise HTTPException(status_code=409, detail="Este código já está vinculado a outro responsável.")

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
        "message": "Responsável vinculado ao aluno.",
        "aluno_id": aluno.id,
        "aluno_nome": aluno.usuario.nome if aluno.usuario else "",
    }


@router.put("/responsavel/alterar-vinculo")
def alterar_vinculo_responsavel(
    body: dict,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("responsavel")),
):
    """Permite ao responsável trocar o aluno vinculado à sua conta."""
    codigo = (body.get("codigo") or "").strip().upper()
    if not codigo:
        raise HTTPException(status_code=400, detail="Informe o código do aluno.")
    if not re.match(r'^ATL-[A-Z0-9]{4}-[A-Z0-9]{4}$', codigo):
        raise HTTPException(status_code=422, detail="Formato inválido. Use ATL-XXXX-XXXX.")

    aluno = db.query(Aluno).filter(Aluno.codigo_responsavel == codigo).first()
    if not aluno:
        raise HTTPException(status_code=404, detail="Código inválido. Verifique o código com o aluno.")

    outro = (
        db.query(Responsavel)
        .filter(Responsavel.aluno_id == aluno.id, Responsavel.usuario_id != current_user.id)
        .first()
    )
    if outro:
        raise HTTPException(status_code=409, detail="Este código já está vinculado a outro responsável.")

    responsavel = _ensure_responsavel_account(db, current_user)
    aluno_anterior_id = responsavel.aluno_id
    responsavel.aluno_id = aluno.id

    db.add(Auditoria(
        usuario_id=current_user.id,
        acao="alterar_vinculo_responsavel",
        tabela_afetada="responsaveis",
        registro_id=responsavel.id,
        dados_anteriores={"aluno_id": aluno_anterior_id},
        dados_novos={"aluno_id": aluno.id, "codigo": codigo},
    ))
    db.commit()
    db.refresh(current_user)
    return {
        "message": "Vínculo atualizado com sucesso.",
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
    if access_status["block_reason"] == "responsavel":
        raise HTTPException(403, "Conclua primeiro a vinculação com o responsável.")
    if current_user.escola_id:
        raise HTTPException(409, "Aluno já vinculado a uma escola.")

    codigo = (body.get("codigo_escolar") or "").strip().upper()
    if not codigo:
        raise HTTPException(400, detail="Informe o código escolar.")

    escola = db.query(Escola).filter(Escola.codigo == codigo, Escola.ativo == True).first()
    if not escola:
        raise HTTPException(404, detail="Código escolar inválido.")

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
        "message": "Aluno vinculado à escola.",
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
