from datetime import datetime, timedelta
import hashlib
import logging
import re
from secrets import token_urlsafe, choice, randbelow
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import uuid

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from jose import JWTError, jwt
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from config import PRODUCTION_FRONTEND_ORIGINS, settings
from database import get_db
from models.models import Usuario, Auditoria, PerfilEnum, Aluno, Responsavel, Escola, PlanoSistema, EmailVerificationToken, RefreshToken, MFABackupCode, PasswordResetToken, MagicLinkToken, EmailOtpToken
from schemas.schemas import LoginRequest, CadastroRequest, TokenResponse, RefreshRequest, ConsentimentoUpdate, MfaCodeBody, MfaBackupBody, MfaDisableBody, MfaSetupBody, PasswordResetRequestBody, PasswordResetConfirmBody, MagicLinkRequestBody, MagicLinkConfirmBody, CodigoEscolarRequest, CodigoResponsavelRequest, EmailOtpBody
from utils.security import (
    verify_password, hash_password, DUMMY_PASSWORD_HASH, create_access_token, create_refresh_token,
    decode_token, validate_email_domain, get_current_user, require_perfil,
    get_user_access_status, hash_token,
    invalidate_user_sessions,
    MFA_MANDATORY_PROFILES, encrypt_totp_secret, decrypt_totp_secret,
    generate_totp_secret, verify_totp, totp_provisioning_uri,
    validate_nome_seguro, validate_email_formato, validate_senha_caracteres, validate_senha_forte,
    inspect_token_unverified,
    block_support_mode,
)
from utils.planos import check_limite_plano
from utils import rate_limit

router = APIRouter(tags=["Autenticacao"])
logger = logging.getLogger("atlas.auth")

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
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
LOGIN_LOCKS = ((8, 15), (5, 10), (3, 5))
MFA_LOCKS = ((5, 15), (3, 5))
ACCESS_COOKIE = "atlas_access"
REFRESH_COOKIE = "atlas_refresh"
SUPPORT_RETURN_COOKIE = "atlas_support_return"
MFA_PENDING_COOKIE = "atlas_mfa_pending"
EMAIL_VERIFICATION_EXPIRE_HOURS = 24
MFA_PENDING_EXPIRE_MINUTES = 5
MFA_PENDING_SETUP_EXPIRE_MINUTES = 15
# Segundo fator por e-mail desativado no fluxo de login.
EMAIL_OTP_SECOND_FACTOR_PROFILES = frozenset()
EMAIL_OTP_PENDING_COOKIE = "atlas_mfa_email_pending"
EMAIL_OTP_EXPIRE_MINUTES = 5
MFA_BACKUP_CODE_COUNT = 8
PASSWORD_RESET_EXPIRE_MINUTES = 20
RESET_REQUEST_LOCKS = ((3, 15),)
RESET_CONFIRM_LOCKS = ((10, 30), (5, 10))
# Magic Link: login alternativo sem senha, escopo = usuarios ja cadastrados
MAGIC_LINK_EXPIRE_MINUTES = 10
MAGIC_LINK_EMAIL_LOCKS = ((3, 15),)   # 3 por e-mail por 15 min
MAGIC_LINK_IP_LOCKS = ((5, 15),)      # 5 por IP por 15 min
MAGIC_LINK_CONFIRM_LOCKS = ((5, 10),) # 5 falhas por IP por 10 min


def _cookie_secure() -> bool:
    return settings.cookie_secure()


def _cookie_samesite() -> str:
    return settings.cookie_samesite()


def _is_admin_user(user: Optional[Usuario]) -> bool:
    return bool(user and user.perfil == PerfilEnum.admin)


def _mfa_mandatory_for_user(user: Usuario) -> bool:
    return user.perfil.value in MFA_MANDATORY_PROFILES


def _requires_mfa_login_challenge(user: Usuario) -> bool:
    # Login sem TOTP/MFA: a autenticação é concluída após validar e-mail e senha.
    # Os endpoints de configuração de MFA permanecem disponíveis para reativação futura.
    return False


def _access_max_age_seconds(user: Optional[Usuario] = None) -> int:
    # Admin segue a mesma duracao de sessao dos demais perfis (sem logout
    # automatico em 10 min).
    return settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60


def _refresh_max_age_seconds(user: Optional[Usuario] = None) -> int:
    return settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60


def _set_auth_cookies(response: Response, tokens: TokenResponse, user: Optional[Usuario] = None, lembrar: bool = True) -> None:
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
    # lembrar=False → session cookie (sem max-age); fecha o browser, encerra a sessão.
    # lembrar=True  → cookie persistente com max-age completo.
    refresh_max_age = _refresh_max_age_seconds(user) if lembrar else None
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token or "",
        max_age=refresh_max_age,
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


# ── Refresh token rotation helpers ───────────────────────────────────────────

def _refresh_expires_at(user: Optional[Usuario] = None) -> datetime:
    return datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)


def _store_refresh_token(
    db: Session,
    user: Usuario,
    token_value: str,
    family_id: str,
    *,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> RefreshToken:
    rt = RefreshToken(
        usuario_id=user.id,
        token_hash=hash_token(token_value),
        family_id=family_id,
        expires_at=_refresh_expires_at(user),
        ip_address=ip_address,
        user_agent=(user_agent or "")[:500] or None,
    )
    db.add(rt)
    return rt


def _revoke_family(db: Session, family_id: str) -> None:
    db.query(RefreshToken).filter(
        RefreshToken.family_id == family_id,
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": datetime.utcnow()}, synchronize_session=False)


SENSITIVE_AUDIT_KEYS = {
    "access_token",
    "refresh_token",
    "token",
    "senha",
    "password",
    "mfa_secret",
    "secret",
    "totp_code",
    "backup_code",
    "codigo",
    "codigo_responsavel",
    "reset_token",
    "magic_link_token",
    "p256dh",
    "auth_key",
}


def _mask_token(value: object) -> str | None:
    raw = str(value or "")
    if not raw:
        return None
    if len(raw) <= 8:
        return "***"
    return f"{raw[:4]}...{raw[-4:]}"


def _mask_email(value: object) -> str | None:
    raw = str(value or "").strip()
    if "@" not in raw:
        return _mask_token(raw)
    local, domain = raw.split("@", 1)
    prefix = local[:2] if len(local) > 1 else local[:1]
    return f"{prefix}***@{domain}"


def _email_domain(value: object) -> str | None:
    raw = str(value or "").strip().lower()
    if "@" not in raw:
        return None
    return raw.rsplit("@", 1)[1] or None


def _safe_audit_payload(data: Optional[dict]) -> Optional[dict]:
    if not data:
        return data
    safe = {}
    for key, value in data.items():
        key_l = str(key).lower()
        if key_l in SENSITIVE_AUDIT_KEYS or "token" in key_l or "secret" in key_l:
            safe[key] = _mask_token(value)
        elif "email" in key_l:
            safe[key] = _mask_email(value)
        elif isinstance(value, dict):
            safe[key] = _safe_audit_payload(value)
        else:
            safe[key] = value
    return safe


def _audit(db: Session, user_id: int, acao: str, ip: Optional[str] = None, dados: Optional[dict] = None) -> None:
    db.add(Auditoria(usuario_id=user_id, acao=acao, ip=ip, dados_novos=_safe_audit_payload(dados)))


# ── MFA helpers ──────────────────────────────────────────────────────────────

def _create_mfa_pending_token(user_id: int, lembrar: bool) -> str:
    now = datetime.utcnow()
    payload = {
        "sub": str(user_id),
        "type": "mfa_pending",
        "lembrar": lembrar,
        "iat": now,
        "exp": now + timedelta(minutes=MFA_PENDING_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def _set_mfa_pending_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        MFA_PENDING_COOKIE,
        token,
        max_age=MFA_PENDING_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=_cookie_secure(),
        samesite=_cookie_samesite(),
        path="/",
    )


def _clear_mfa_pending_cookie(response: Response) -> None:
    response.delete_cookie(
        MFA_PENDING_COOKIE,
        httponly=True,
        secure=_cookie_secure(),
        samesite=_cookie_samesite(),
        path="/",
    )


def _validate_mfa_pending(request: Request) -> dict:
    token = request.cookies.get(MFA_PENDING_COOKIE) or request.headers.get("x-atlas-mfa-pending")
    if not token:
        raise HTTPException(status_code=401, detail="Sessao MFA expirada. Faca login novamente.")
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Sessao MFA invalida. Faca login novamente.")
    if payload.get("type") != "mfa_pending":
        raise HTTPException(status_code=401, detail="Token MFA invalido.")
    return payload


def _request_access_token(request: Request) -> Optional[str]:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip()
    return request.cookies.get(ACCESS_COOKIE)


def _get_mfa_setup_user(request: Request, db: Session) -> tuple[Usuario, bool, bool]:
    token = _request_access_token(request)
    if token:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Token invalido")
        # Este helper nao passa por get_current_user, entao nao herda o gate
        # de block_support_mode automaticamente: checa a claim direto do token.
        if payload.get("modo_suporte"):
            raise HTTPException(status_code=403, detail="Esta acao esta bloqueada durante o modo suporte")
        user = db.query(Usuario).filter(Usuario.id == int(payload.get("sub") or 0), Usuario.ativo == True).first()
        if not user:
            raise HTTPException(status_code=401, detail="Usuario nao encontrado")
        try:
            token_session_version = int(payload.get("session_version") or 0)
        except (TypeError, ValueError):
            raise HTTPException(status_code=401, detail="Token invalido")
        if token_session_version != int(getattr(user, "session_version", 0) or 0):
            raise HTTPException(status_code=401, detail="Token invalido")
        return user, False, False

    payload = _validate_mfa_pending(request)
    user = db.query(Usuario).filter(Usuario.id == int(payload.get("sub") or 0), Usuario.ativo == True).first()
    if not user:
        raise HTTPException(status_code=401, detail="Usuario nao encontrado")
    if user.perfil.value not in MFA_MANDATORY_PROFILES:
        raise HTTPException(status_code=403, detail="Bootstrap MFA permitido apenas para perfis obrigatorios.")
    return user, True, bool(payload.get("lembrar", False))


def _create_email_otp_pending_token(user_id: int, lembrar: bool) -> str:
    now = datetime.utcnow()
    payload = {
        "sub": str(user_id),
        "type": "mfa_email_pending",
        "lembrar": lembrar,
        "iat": now,
        "exp": now + timedelta(minutes=EMAIL_OTP_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def _set_email_otp_pending_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        EMAIL_OTP_PENDING_COOKIE,
        token,
        max_age=EMAIL_OTP_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=_cookie_secure(),
        samesite=_cookie_samesite(),
        path="/",
    )


def _clear_email_otp_pending_cookie(response: Response) -> None:
    response.delete_cookie(
        EMAIL_OTP_PENDING_COOKIE,
        httponly=True,
        secure=_cookie_secure(),
        samesite=_cookie_samesite(),
        path="/",
    )


def _validate_email_otp_pending(request: Request) -> dict:
    token = request.cookies.get(EMAIL_OTP_PENDING_COOKIE) or request.headers.get("x-atlas-mfa-email-pending")
    if not token:
        raise HTTPException(status_code=401, detail="Sessao de verificacao por e-mail expirada. Faca login novamente.")
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Sessao de verificacao por e-mail invalida. Faca login novamente.")
    if payload.get("type") != "mfa_email_pending":
        raise HTTPException(status_code=401, detail="Token invalido.")
    return payload


def _issue_email_otp(db: Session, user: Usuario, ip: Optional[str]) -> None:
    # CSPRNG (secrets.randbelow), nunca random.random - o codigo e um fator de autenticacao.
    code = f"{randbelow(1_000_000):06d}"
    db.query(EmailOtpToken).filter(
        EmailOtpToken.usuario_id == user.id, EmailOtpToken.used_at.is_(None)
    ).update({"used_at": datetime.utcnow()}, synchronize_session=False)
    db.add(EmailOtpToken(
        usuario_id=user.id,
        code_hash=hash_token(code),
        expires_at=datetime.utcnow() + timedelta(minutes=EMAIL_OTP_EXPIRE_MINUTES),
        ip_address=ip,
    ))
    db.commit()
    _send_email_via_brevo(
        user.email,
        "Codigo de verificacao ATLAS",
        f"Seu codigo de verificacao adicional e: {code}\n"
        f"Ele expira em {EMAIL_OTP_EXPIRE_MINUTES} minutos e so pode ser usado uma vez.\n"
        f"Se voce nao tentou entrar na sua conta, ignore este e-mail e considere trocar sua senha.",
    )


def _requires_email_otp_second_factor(user: Usuario) -> bool:
    return user.perfil.value in EMAIL_OTP_SECOND_FACTOR_PROFILES


def _mfa_pending_is_expired(user: Usuario) -> bool:
    created_at = getattr(user, "mfa_pending_created_at", None)
    if not created_at:
        return bool(getattr(user, "mfa_pending_secret_enc", None))
    return created_at.replace(tzinfo=None) < datetime.utcnow() - timedelta(minutes=MFA_PENDING_SETUP_EXPIRE_MINUTES)


def _clear_mfa_pending_setup(user: Usuario) -> None:
    user.mfa_pending_secret_enc = None
    user.mfa_pending_created_at = None


def _raise_if_mfa_locked(key: str) -> None:
    state = rate_limit.get_state(f"mfa:{key}")
    if not state:
        return
    now = datetime.utcnow()
    for threshold, minutes in MFA_LOCKS:
        if state["attempts"] >= threshold:
            locked_until = state["first_failure"] + timedelta(minutes=minutes)
            if now < locked_until:
                remaining = max(1, int((locked_until - now).total_seconds() // 60) + 1)
                raise HTTPException(
                    status_code=429,
                    detail=f"Muitas tentativas incorretas de MFA. Tente novamente em {remaining} minuto(s).",
                )
            rate_limit.clear_state(f"mfa:{key}")
            return


def _register_mfa_failure(key: str) -> None:
    state = rate_limit.bump_state(f"mfa:{key}")
    for threshold, minutes in MFA_LOCKS:
        if state["attempts"] >= threshold:
            raise HTTPException(
                status_code=429,
                detail=f"Muitas tentativas incorretas de MFA. Tente novamente em {minutes} minuto(s).",
            )


def _clear_mfa_failures(key: str) -> None:
    rate_limit.clear_state(f"mfa:{key}")


def _generate_backup_codes(db: Session, user: Usuario) -> list[str]:
    import string
    from secrets import choice
    db.query(MFABackupCode).filter(MFABackupCode.usuario_id == user.id).delete(synchronize_session=False)
    alphabet = string.ascii_uppercase + string.digits
    codes = []
    for _ in range(MFA_BACKUP_CODE_COUNT):
        raw = "".join(choice(alphabet) for _ in range(5)) + "-" + "".join(choice(alphabet) for _ in range(5))
        db.add(MFABackupCode(usuario_id=user.id, code_hash=hash_token(raw)))
        codes.append(raw)
    return codes


def _build_full_login_dict(db: Session, user: Usuario) -> dict:
    access = get_user_access_status(user)
    code_fields = _responsavel_code_fields(user, access)
    return {
        "perfil": user.perfil.value,
        "nome": user.nome,
        "usuario_id": user.id,
        "escola_id": user.escola_id,
        "escola_nome": user.escola.nome if user.escola else None,
        "pacotes": list(user.escola.pacotes or []) if user.escola else [],
        "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil),
        "codigo_responsavel": code_fields["codigo_responsavel"],
        "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
        "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
        "escola_vinculada_em": user.escola_vinculada_em,
        "email_verificado": bool(user.email_verificado),
        "access_status": access["status"],
        "access_token_responsavel": code_fields["access_token_responsavel"],
    }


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
    bloco1 = "".join(choice(RESPONSAVEL_CODE_CHARS) for _ in range(4))
    bloco2 = "".join(choice(RESPONSAVEL_CODE_CHARS) for _ in range(4))
    return f"ATL-{bloco1}-{bloco2}"


def _generate_unique_responsavel_code(db: Session) -> str:
    for _ in range(20):
        code = gerar_codigo_responsavel()
        if not db.query(Aluno).filter(Aluno.codigo_responsavel == code).first():
            return code
    raise HTTPException(status_code=500, detail="Nao foi possivel gerar codigo de responsavel.")


def _hash_verification_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _send_email_via_brevo(to_email: str, subject: str, text_body: str) -> bool:
    """Send transactional email via Brevo's HTTP API (port 443).

    We use the HTTP API instead of raw SMTP because Render's egress network
    blocks/hangs outbound connections on SMTP ports (587/465), which made
    every send fail with a TimeoutError regardless of credentials.
    """
    if not settings.BREVO_API_KEY or not settings.SMTP_FROM_EMAIL:
        return False
    from_email = settings.SMTP_FROM_EMAIL.strip()
    from_name = (settings.SMTP_FROM_NAME or "ATLAS").strip()
    response = httpx.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={
            "api-key": settings.BREVO_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        json={
            "sender": {"name": from_name, "email": from_email},
            "to": [{"email": to_email}],
            "subject": subject,
            "textContent": text_body,
        },
        timeout=10,
    )
    response.raise_for_status()
    return True


def _send_verification_email(email: str, token: str) -> bool:
    link = f"{settings.BACKEND_URL.rstrip('/')}/api/auth/verify-email?token={token}"
    return _send_email_via_brevo(
        email,
        "Confirme seu e-mail no ATLAS",
        "Confirme seu e-mail para concluir o cadastro de responsavel no ATLAS.\n\n"
        f"{link}\n\n"
        "Este link expira em 24 horas.",
    )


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
            dados_novos={"erro": erro or "brevo_nao_configurado"},
        ))
    return sent


def _ensure_student_account(db: Session, user: Usuario) -> None:
    if user.perfil != PerfilEnum.aluno:
        return

    aluno = db.query(Aluno).filter(Aluno.usuario_id == user.id).first()

    if aluno:
        if not aluno.codigo_responsavel and not aluno.responsaveis:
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


def _get_available_aluno_by_codigo(db: Session, codigo: str) -> Aluno:
    aluno = db.query(Aluno).filter(Aluno.codigo_responsavel == codigo).with_for_update().first()
    if not aluno:
        raise HTTPException(status_code=404, detail="Codigo invalido.")
    if db.query(Responsavel).filter(Responsavel.aluno_id == aluno.id).with_for_update().first():
        raise HTTPException(status_code=409, detail="Este codigo ja esta vinculado a outro responsavel.")
    return aluno


def _link_responsavel_to_aluno(db: Session, responsavel: Responsavel, aluno: Aluno) -> None:
    if responsavel.aluno_id and responsavel.aluno_id != aluno.id:
        raise HTTPException(status_code=409, detail="Este responsavel ja esta vinculado a um aluno.")
    if responsavel.aluno_id == aluno.id:
        return
    responsavel.aluno_id = aluno.id
    aluno.codigo_responsavel = None
    db.flush()


def _login_key(email: str, request: Request) -> str:
    ip = request.client.host if request.client else "unknown"
    return f"{email}|{ip}"


def _locked_until(attempts: int, first_failure: datetime) -> Optional[datetime]:
    for threshold, minutes in LOGIN_LOCKS:
        if attempts >= threshold:
            return first_failure + timedelta(minutes=minutes)
    return None


def _raise_if_login_locked(key: str) -> None:
    state = rate_limit.get_state(f"login:{key}")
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
        rate_limit.clear_state(f"login:{key}")


def _register_failed_login(key: str) -> None:
    state = rate_limit.bump_state(f"login:{key}")
    locked_until = _locked_until(state["attempts"], state["first_failure"])
    if locked_until:
        minutes = max(1, int((locked_until - datetime.utcnow()).total_seconds() // 60) + 1)
        raise HTTPException(
            status_code=429,
            detail=f"Muitas tentativas incorretas. Tente novamente em {minutes} minuto(s).",
        )


def _clear_login_failures(key: str) -> None:
    rate_limit.clear_state(f"login:{key}")


def _build_token_response(user: Usuario, lembrar: bool = True) -> TokenResponse:
    token_data = {
        "sub": str(user.id),
        "perfil": user.perfil.value,
        "escola_id": user.escola_id,
        "session_version": int(getattr(user, "session_version", 0) or 0),
    }
    access_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    refresh_delta = None
    # "lembrar" viaja no refresh token para que a renovacao preserve a escolha
    # do login: sem "Lembrar dispositivo" o cookie continua sendo de sessao.
    refresh_data = {**token_data, "lembrar": bool(lembrar)}
    return TokenResponse(
        access_token=create_access_token(token_data, access_delta),
        refresh_token=create_refresh_token(refresh_data, refresh_delta),
        perfil=user.perfil.value,
        nome=user.nome,
        usuario_id=user.id,
        escola_id=user.escola_id,
        escola_nome=user.escola.nome if user.escola else None,
        pacotes=list(user.escola.pacotes or []) if user.escola else [],
        pacote_redes_sociais_links=user.escola.pacote_redes_sociais_links if user.escola else None,
    )


def _responsavel_code_fields(user: Usuario, access: dict) -> dict:
    if user.perfil == PerfilEnum.aluno and access.get("status") == "pending_responsible" and user.aluno:
        return {
            "codigo_responsavel": user.aluno.codigo_responsavel,
            "access_token_responsavel": access.get("token"),
        }
    return {"codigo_responsavel": None, "access_token_responsavel": None}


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


def _create_oidc_state(provider: str) -> tuple[str, str]:
    """Returns (state_jwt, oidc_nonce). The nonce is embedded in the JWT AND sent to the provider."""
    oidc_nonce = token_urlsafe(24)
    payload = {
        "type": "oidc_state",
        "provider": provider,
        "nonce": oidc_nonce,
        "exp": datetime.utcnow() + timedelta(minutes=10),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM), oidc_nonce


def _validate_oidc_state(state: str, provider: str) -> str:
    """Validates state JWT and returns the OIDC nonce (empty string for legacy Google states)."""
    try:
        payload = jwt.decode(state, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=400, detail="Sessao de login expirada. Tente novamente.")
    state_type = payload.get("type", "")
    if state_type == "oidc_state":
        if payload.get("provider") != provider:
            raise HTTPException(status_code=400, detail="Estado OAuth invalido.")
        return payload.get("nonce", "")
    # Backward compat: old Google state JWT (pre-OIDC upgrade), no nonce in auth URL
    if state_type == "google_oauth_state" and provider == "google":
        return ""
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
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.post(GOOGLE_TOKEN_URL, data=data)
    except httpx.HTTPError as exc:
        logger.warning("google_oauth_callback step=token_exchange result=http_error error_class=%s", exc.__class__.__name__)
        raise HTTPException(status_code=400, detail="oauth_token_exchange_failed")
    if res.status_code >= 400:
        logger.warning("google_oauth_callback step=token_exchange result=google_error status_code=%s", res.status_code)
        raise HTTPException(status_code=400, detail="oauth_token_exchange_failed")
    try:
        return res.json()
    except ValueError:
        logger.warning("google_oauth_callback step=token_exchange result=invalid_json")
        raise HTTPException(status_code=400, detail="oauth_token_exchange_failed")


async def _fetch_google_userinfo(access_token: str) -> dict:
    if not access_token:
        raise HTTPException(status_code=400, detail="oauth_userinfo_failed")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.get(GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
    except httpx.HTTPError as exc:
        logger.warning("google_oauth_callback step=userinfo result=http_error error_class=%s", exc.__class__.__name__)
        raise HTTPException(status_code=400, detail="oauth_userinfo_failed")
    if res.status_code >= 400:
        logger.warning("google_oauth_callback step=userinfo result=google_error status_code=%s", res.status_code)
        raise HTTPException(status_code=400, detail="oauth_userinfo_failed")
    try:
        return res.json()
    except ValueError:
        logger.warning("google_oauth_callback step=userinfo result=invalid_json")
        raise HTTPException(status_code=400, detail="oauth_userinfo_failed")


async def _verify_google_id_token(id_token: str, oidc_nonce: str = "") -> dict:
    """Validates Google OIDC ID Token. Uses JWKS primary, tokeninfo as fallback."""
    if not id_token:
        raise HTTPException(status_code=400, detail="ID Token Google ausente.")

    def _check_google_claims(claims: dict) -> None:
        if claims.get("iss") not in GOOGLE_ISSUERS:
            raise HTTPException(status_code=400, detail="Emissor Google invalido.")
        if not claims.get("email_verified"):
            raise HTTPException(status_code=403, detail="E-mail Google nao verificado pelo provedor.")
        if oidc_nonce and claims.get("nonce") != oidc_nonce:
            raise HTTPException(status_code=400, detail="Nonce do ID Token invalido. Possivel ataque de replay.")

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
                raise JWTError("Chave Google nao encontrada.")
            claims = jwt.decode(id_token, key, algorithms=["RS256"], audience=settings.GOOGLE_CLIENT_ID)
        except (JWTError, HTTPException):
            pass
        else:
            _check_google_claims(claims)
            return claims

    # Fallback: tokeninfo (Google-specific, validates remotely)
    async with httpx.AsyncClient(timeout=10) as client:
        info_res = await client.get(GOOGLE_TOKENINFO_URL, params={"id_token": id_token})
    if info_res.status_code >= 400:
        raise HTTPException(status_code=400, detail="ID Token Google invalido ou expirado.")
    claims = info_res.json()
    if claims.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=400, detail="ID Token Google emitido para outro cliente.")
    if str(claims.get("email_verified", "")).lower() not in {"true", "1"}:
        raise HTTPException(status_code=403, detail="E-mail Google nao verificado pelo provedor.")
    if oidc_nonce and claims.get("nonce") != oidc_nonce:
        raise HTTPException(status_code=400, detail="Nonce do ID Token invalido.")
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise HTTPException(status_code=400, detail="Emissor Google invalido.")
    return claims


def _oidc_get_or_link_user(
    db: Session,
    provider: str,
    provider_sub: str,
    email: str,
) -> tuple[Optional[Usuario], bool]:
    """Lookup user by (provider, sub) first, then email. Returns (user, is_new_link)."""
    user = db.query(Usuario).filter(
        Usuario.provider == provider,
        Usuario.provider_sub == provider_sub,
    ).first()
    if user:
        return user, False

    user = db.query(Usuario).filter(Usuario.email == email).first()
    if user:
        user.provider = provider
        user.provider_sub = provider_sub
        return user, True

    return None, False


def _frontend_url_with_query(params: dict[str, str]) -> str:
    raw_url = (settings.FRONTEND_URL or "").strip()
    if not raw_url and settings.local_dev_runtime():
        raw_url = "http://localhost:3000"
    parsed = urlparse(raw_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        if settings.local_dev_runtime():
            parsed = urlparse("http://localhost:3000")
        elif PRODUCTION_FRONTEND_ORIGINS:
            parsed = urlparse(PRODUCTION_FRONTEND_ORIGINS[0])
            params = {**params, "error": "oauth_callback_failed"}
        else:
            raise HTTPException(status_code=500, detail="FRONTEND_URL invalido.")
    if not settings.local_dev_runtime() and parsed.scheme != "https":
        if PRODUCTION_FRONTEND_ORIGINS:
            parsed = urlparse(PRODUCTION_FRONTEND_ORIGINS[0])
            params = {**params, "error": "oauth_callback_failed"}
        else:
            raise HTTPException(status_code=500, detail="FRONTEND_URL de producao deve usar HTTPS.")
    if not settings.local_dev_runtime() and PRODUCTION_FRONTEND_ORIGINS:
        allowed = {urlparse(origin).netloc for origin in PRODUCTION_FRONTEND_ORIGINS}
        if parsed.netloc not in allowed:
            raise HTTPException(status_code=500, detail="FRONTEND_URL nao permitido.")

    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.update({key: value for key, value in params.items() if value})
    return urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path or "/",
        "",
        urlencode(query),
        "",
    ))


def _google_error_code(detail: Optional[str]) -> str:
    text = str(detail or "").lower()
    safe_codes = {
        "oauth_state_invalido",
        "oauth_token_exchange_failed",
        "oauth_userinfo_failed",
        "usuario_nao_cadastrado",
        "dominio_nao_permitido",
        "email_nao_verificado",
        "usuario_inativo",
        "database_error",
        "oauth_callback_failed",
    }
    if text in safe_codes:
        return text
    if "estado oauth" in text or "sessao de login expirada" in text:
        return "oauth_state_invalido"
    if "token exchange" in text:
        return "oauth_token_exchange_failed"
    if "userinfo" in text:
        return "oauth_userinfo_failed"
    if "nao cadastrada" in text:
        return "usuario_nao_cadastrado"
    if "inativ" in text or "desativad" in text:
        return "usuario_inativo"
    if "nao verificado" in text:
        return "email_nao_verificado"
    if (
        "dominio" in text
        or "permitido apenas" in text
        or "nao autorizado" in text
        or "institucional autorizado" in text
    ):
        return "dominio_nao_permitido"
    return "oauth_callback_failed"


def _google_finish_redirect(
    user: Optional[Usuario] = None,
    error: Optional[str] = None,
    *,
    provider: str = "google",
    db: Optional[Session] = None,
    request: Optional[Request] = None,
) -> RedirectResponse:
    query = {"error": _google_error_code(error)} if error else {"google_success": "1"}
    mfa_token = None
    tokens = None
    if user and not error and _requires_mfa_login_challenge(user):
        logger.info("google_oauth_callback step=session_generation result=mfa_pending user_id=%s", user.id)
        mfa_mandatory = _mfa_mandatory_for_user(user)
        mfa_token = _create_mfa_pending_token(user.id, lembrar=True)
        query.update({
            "google_mfa": "1",
            "mfa_setup_required": "1" if mfa_mandatory and not getattr(user, "mfa_enabled", False) else "0",
        })

    redirect_url = _frontend_url_with_query(query)
    response = RedirectResponse(redirect_url, status_code=302)
    if user:
        if _requires_mfa_login_challenge(user):
            _clear_auth_cookies(response)
            _set_mfa_pending_cookie(response, mfa_token or _create_mfa_pending_token(user.id, lembrar=True))
            logger.info("google_oauth_callback step=set_cookie result=mfa_pending user_id=%s", user.id)
        else:
            logger.info("google_oauth_callback step=session_generation result=jwt_pair user_id=%s", user.id)
            tokens = _build_token_response(user)
            _clear_mfa_pending_cookie(response)
            _set_auth_cookies(response, tokens, user)
            logger.info("google_oauth_callback step=set_cookie result=auth_cookies user_id=%s", user.id)
        if db is not None and not _requires_mfa_login_challenge(user):
            family_id = str(uuid.uuid4())
            _store_refresh_token(
                db, user, tokens.refresh_token, family_id,
                ip_address=request.client.host if request and request.client else None,
                user_agent=request.headers.get("user-agent") if request else None,
            )
            db.commit()
    parsed_redirect = urlparse(redirect_url)
    logger.info(
        "google_oauth_callback step=final_redirect result=302 host=%s error=%s success=%s",
        parsed_redirect.netloc,
        query.get("error"),
        query.get("google_success"),
    )
    return response


@router.post("/login", response_model=dict)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = (body.email or "").strip().lower()
    if not validate_email_formato(email):
        raise HTTPException(status_code=400, detail="E-mail invalido.")
    key = _login_key(email, request)
    _raise_if_login_locked(key)

    user = db.query(Usuario).filter(Usuario.email == email).first()
    # Responsavel e admin global podem entrar com e-mail fora do dominio escolar.
    # Admin nao tem autocadastro (so aluno/responsavel): a conta so existe se
    # foi criada direto no banco, entao liberar o dominio nao abre cadastro.
    if user and user.perfil not in (PerfilEnum.responsavel, PerfilEnum.admin) and not validate_email_domain(email):
        raise HTTPException(status_code=403, detail="Use um e-mail institucional @escola.pr.gov.br")
    # Sempre executa o bcrypt (com hash descartavel quando o usuario nao existe)
    # para evitar oracle de enumeracao por tempo de resposta.
    password_ok = verify_password(body.senha, user.senha_hash if user else DUMMY_PASSWORD_HASH)
    if not user or not password_ok:
        _register_failed_login(key)
        _audit(db, user.id if user else None, "login_falha", request.client.host if request.client else None, {"email": email})
        db.commit()
        raise HTTPException(status_code=400, detail="E-mail ou senha incorretos")
    if not user.ativo:
        _audit(db, user.id, "login_usuario_inativo", request.client.host if request.client else None)
        db.commit()
        raise HTTPException(status_code=403, detail="usuario_inativo")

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

    mfa_mandatory = _mfa_mandatory_for_user(user)
    # MFA: perfis obrigatorios nunca recebem sessao completa antes do segundo fator.
    if _requires_mfa_login_challenge(user):
        mfa_token = _create_mfa_pending_token(user.id, bool(body.lembrar))
        _clear_auth_cookies(response)
        _set_mfa_pending_cookie(response, mfa_token)
        return {
            "mfa_required": True,
            "mfa_mandatory": mfa_mandatory,
            "mfa_setup_required": mfa_mandatory and not getattr(user, "mfa_enabled", False),
            "mfa_pending_token": mfa_token,
        }

    tokens = _build_token_response(user, lembrar=bool(body.lembrar))
    family_id = str(uuid.uuid4())
    _store_refresh_token(
        db, user, tokens.refresh_token, family_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.flush()
    db.commit()
    _clear_mfa_pending_cookie(response)
    _set_auth_cookies(response, tokens, user, lembrar=bool(body.lembrar))

    return _build_full_login_dict(db, user)


@router.post("/cadastro", response_model=TokenResponse)
def cadastro(body: CadastroRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    nome = (body.nome or "").strip()
    email = (body.email or "").strip().lower()
    senha = body.senha or ""
    perfil = (body.perfil or "aluno").strip().lower()

    if len(nome) < 3:
        raise HTTPException(status_code=400, detail="Informe seu nome completo.")
    if not validate_nome_seguro(nome):
        raise HTTPException(status_code=400, detail="Nome deve conter apenas letras.")
    if perfil not in ("aluno", "responsavel"):
        raise HTTPException(status_code=400, detail="Perfil de cadastro invalido.")
    if not validate_email_formato(email):
        raise HTTPException(status_code=400, detail="E-mail invalido.")
    if perfil != "responsavel" and not validate_email_domain(email):
        raise HTTPException(status_code=403, detail="Use um e-mail institucional @escola.pr.gov.br")
    if not validate_senha_forte(senha):
        raise HTTPException(status_code=400, detail="A senha do ATLAS deve ter pelo menos 8 caracteres e nao pode ser obvia.")
    if not validate_senha_caracteres(senha):
        raise HTTPException(status_code=400, detail="Senha contem caracteres invalidos (use letras, numeros ou simbolos comuns).")
    if db.query(Usuario).filter(Usuario.email == email).first():
        raise HTTPException(status_code=400, detail="Nao foi possivel concluir o cadastro com os dados informados.")

    aluno = None
    codigo = None
    if perfil == "responsavel":
        codigo = (body.codigo_responsavel or "").strip().upper()
        if not codigo:
            raise HTTPException(status_code=400, detail="Informe o codigo do aluno para cadastrar responsavel.")
        aluno = _get_available_aluno_by_codigo(db, codigo)
        check_limite_plano(db, aluno.usuario.escola_id if aluno.usuario else None, "responsaveis")

    user = _create_default_user(
        db,
        nome=nome,
        email=email,
        senha=senha,
        perfil=PerfilEnum.responsavel if perfil == "responsavel" else PerfilEnum.aluno,
    )
    email_sent = None
    # Verificador de e-mail desativado temporariamente (sem custom call para SMTP).
    # Para reativar a exigencia de confirmacao por e-mail do responsavel, descomente o bloco abaixo
    # e reative o check em get_user_access_status() (utils/security.py).
    # if perfil == "responsavel":
    #     token, _ = _create_email_verification(db, user, codigo)
    #     email_sent = _send_or_audit_verification_email(db, user, token, request)
    # else:
    #     user.email_verificado = True
    if perfil == "responsavel" and aluno:
        responsavel = db.query(Responsavel).filter(Responsavel.usuario_id == user.id).first()
        if responsavel:
            _link_responsavel_to_aluno(db, responsavel, aluno)
    user.email_verificado = perfil != "responsavel"
    log = Auditoria(
        usuario_id=user.id,
        acao="cadastro",
        ip=request.client.host if request.client else None,
    )
    db.add(log)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Este codigo ja esta vinculado a outro responsavel.")
    db.refresh(user)
    tokens = _build_token_response(user, lembrar=bool(body.lembrar))
    family_id = str(uuid.uuid4())
    _store_refresh_token(
        db, user, tokens.refresh_token, family_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    _set_auth_cookies(response, tokens, user, lembrar=bool(body.lembrar))

    # Retorna dados completos como em /auth/me
    responsavel_aluno = user.responsavel.aluno if user.responsavel and user.responsavel.aluno else None
    aluno_turma = user.aluno.turma if user.aluno else None
    responsavel_turma = responsavel_aluno.turma if responsavel_aluno else None
    access = get_user_access_status(user)
    code_fields = _responsavel_code_fields(user, access)

    return {
        "perfil": user.perfil.value,
        "nome": user.nome,
        "usuario_id": user.id,
        "escola_id": user.escola_id,
        "escola_nome": user.escola.nome if user.escola else None,
        "pacotes": list(user.escola.pacotes or []) if user.escola else [],
        "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil) if "db" in locals() else (user.escola.pacote_redes_sociais_links if user.escola else None),
        "codigo_responsavel": code_fields["codigo_responsavel"],
        "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
        "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
        "escola_vinculada_em": user.escola_vinculada_em,
        "email_verificado": bool(user.email_verificado),
        "email_verification_sent": email_sent,
        "access_status": access["status"],
        "access_token_responsavel": code_fields["access_token_responsavel"],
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
        aluno = _get_available_aluno_by_codigo(db, verification.codigo_responsavel)
        responsavel = _ensure_responsavel_account(db, user)
        _link_responsavel_to_aluno(db, responsavel, aluno)

    user.email_verificado = True
    verification.used_at = datetime.utcnow()
    db.add(Auditoria(
        usuario_id=user.id,
        acao="email_verificado",
        tabela_afetada="usuarios",
        registro_id=user.id,
        ip=request.client.host if request.client else None,
    ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Este codigo ja esta vinculado a outro responsavel.")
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
        return _google_finish_redirect(error="Login Google nao configurado no servidor.")

    state, oidc_nonce = _create_oidc_state("google")
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": oidc_nonce,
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
    ip = request.client.host if request.client else None
    try:
        logger.info(
            "google_oauth_callback step=start ip=%s has_code=%s has_state=%s provider_error=%s",
            ip,
            bool(code),
            bool(state),
            bool(error),
        )
        if error:
            raise HTTPException(status_code=400, detail="Login Google cancelado ou recusado.")
        if not code or not state:
            raise HTTPException(status_code=400, detail="Resposta Google incompleta.")

        logger.info("google_oauth_callback step=state_validation result=start")
        try:
            oidc_nonce = _validate_oidc_state(state, "google")
        except HTTPException:
            logger.warning("google_oauth_callback step=state_validation result=failed")
            raise HTTPException(status_code=400, detail="oauth_state_invalido")
        logger.info("google_oauth_callback step=state_validation result=ok")

        logger.info("google_oauth_callback step=token_exchange result=start")
        token_data = await _exchange_google_code(code)
        logger.info(
            "google_oauth_callback step=token_exchange result=ok has_id_token=%s has_access_token=%s",
            bool(token_data.get("id_token")),
            bool(token_data.get("access_token")),
        )

        logger.info("google_oauth_callback step=userinfo result=start")
        userinfo = await _fetch_google_userinfo(token_data.get("access_token", ""))
        logger.info(
            "google_oauth_callback step=userinfo result=ok email_domain=%s email_verified=%s",
            _email_domain(userinfo.get("email")),
            userinfo.get("email_verified"),
        )

        claims = await _verify_google_id_token(token_data.get("id_token", ""), oidc_nonce)

        userinfo_email = str(userinfo.get("email") or "").strip().lower()
        claims_email = str(claims.get("email") or "").strip().lower()
        if userinfo_email and claims_email and userinfo_email != claims_email:
            logger.warning(
                "google_oauth_callback step=userinfo result=email_mismatch claim_domain=%s userinfo_domain=%s",
                _email_domain(claims.get("email")),
                _email_domain(userinfo.get("email")),
            )
            raise HTTPException(status_code=400, detail="oauth_userinfo_failed")
        if str(userinfo.get("email_verified", "")).lower() in {"false", "0"}:
            logger.warning("google_oauth_callback step=userinfo result=email_not_verified")
            raise HTTPException(status_code=403, detail="email_nao_verificado")

        logger.info("google_oauth_callback step=email_normalization result=start")
        email = (claims.get("email") or userinfo.get("email") or "").strip().lower()
        provider_sub = claims.get("sub", "")
        logger.info(
            "google_oauth_callback step=email_normalization result=ok email_masked=%s email_domain=%s",
            _mask_email(email),
            _email_domain(email),
        )

        allowed_domain = settings.GOOGLE_ALLOWED_EMAIL_DOMAIN.lower()
        logger.info("google_oauth_callback step=user_db_validation result=start email_domain=%s", _email_domain(email))
        if allowed_domain and not email.endswith(allowed_domain):
            logger.warning(
                "google_oauth_callback step=user_db_validation result=domain_blocked email_domain=%s allowed_domain=%s",
                _email_domain(email),
                allowed_domain,
            )
            _audit(db, None, "login_externo_email_nao_autorizado", ip, {"provider": "google", "email": email})
            db.commit()
            raise HTTPException(status_code=403, detail="dominio_nao_permitido")
        if not validate_email_domain(email):
            logger.warning("google_oauth_callback step=user_db_validation result=domain_not_allowed email_domain=%s", _email_domain(email))
            _audit(db, None, "login_externo_email_nao_autorizado", ip, {"provider": "google", "email": email})
            db.commit()
            raise HTTPException(status_code=403, detail="dominio_nao_permitido")

        user, is_new_link = _oidc_get_or_link_user(db, "google", provider_sub, email)
        if not user:
            logger.warning("google_oauth_callback step=user_db_validation result=user_not_found email_domain=%s", _email_domain(email))
            _audit(db, None, "login_externo_conta_nao_cadastrada", ip, {"provider": "google", "email": email})
            db.commit()
            raise HTTPException(status_code=403, detail="usuario_nao_cadastrado")
        if not user.ativo:
            logger.warning("google_oauth_callback step=user_db_validation result=user_inactive user_id=%s", user.id)
            _audit(db, user.id, "login_google_usuario_inativo", ip, {"provider": "google"})
            db.commit()
            raise HTTPException(status_code=403, detail="usuario_inativo")

        _ensure_student_account(db, user)
        _ensure_responsavel_account(db, user)
        picture = claims.get("picture") or userinfo.get("picture")
        if picture and not user.foto_url:
            user.foto_url = picture

        acao = "login_google_vinculo_conta" if is_new_link else "login_google"
        _audit(db, user.id, acao, ip, {"provider_sub": provider_sub} if is_new_link else None)
        db.commit()
        db.refresh(user)
        logger.info(
            "google_oauth_callback step=user_db_validation result=ok user_id=%s perfil=%s linked_now=%s",
            user.id,
            user.perfil.value if user.perfil else None,
            is_new_link,
        )

        return _google_finish_redirect(user, provider="google", db=db, request=request)
    except HTTPException as exc:
        safe_error = _google_error_code(str(exc.detail))
        logger.warning(
            "google_oauth_callback step=handled_error result=redirect error=%s detail_class=%s",
            safe_error,
            exc.__class__.__name__,
        )
        if safe_error not in {"usuario_nao_cadastrado", "dominio_nao_permitido", "email_nao_verificado", "usuario_inativo"}:
            try:
                _audit(db, None, "login_externo_falha_validacao", ip, {"provider": "google", "detalhe": safe_error})
                db.commit()
            except SQLAlchemyError:
                db.rollback()
                logger.exception("google_oauth_callback step=audit result=database_error")
                return _google_finish_redirect(error="database_error")
        return _google_finish_redirect(error=str(exc.detail))
    except SQLAlchemyError:
        db.rollback()
        logger.exception("google_oauth_callback step=user_db_validation result=database_error")
        return _google_finish_redirect(error="database_error")
    except Exception:
        db.rollback()
        logger.exception("google_oauth_callback step=unexpected result=oauth_callback_failed")
        try:
            _audit(db, None, "login_externo_falha_callback", ip, {"provider": "google"})
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            logger.exception("google_oauth_callback step=audit result=database_error")
            return _google_finish_redirect(error="database_error")
        return _google_finish_redirect(error="oauth_callback_failed")


@router.post("/refresh", response_model=dict)
def refresh_token(
    request: Request,
    response: Response,
    body: Optional[RefreshRequest] = Body(None),
    db: Session = Depends(get_db),
):
    cookie_refresh = request.cookies.get(REFRESH_COOKIE)
    body_refresh = body.refresh_token if body else None
    if body_refresh and not settings.local_dev_runtime():
        _audit(db, None, "refresh_body_rejeitado", request.client.host if request.client else None)
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")
    refresh_value = cookie_refresh or body_refresh
    if not refresh_value:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")

    # 1. Valida JWT (assinatura + expiração)
    try:
        payload = decode_token(refresh_value)
    except HTTPException:
        _clear_auth_cookies(response)
        raise
    if payload.get("type") != "refresh":
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")
    # Tokens antigos (sem a claim) mantem o comportamento anterior (lembrar).
    lembrar_sessao = bool(payload.get("lembrar", True))

    try:
        user_id = int(payload.get("sub") or 0)
    except (TypeError, ValueError):
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")
    user = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not user or not user.ativo:
        _audit(db, user.id if user else None, "refresh_usuario_inativo", request.client.host if request.client else None)
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Usuario nao encontrado")
    try:
        token_session_version = int(payload.get("session_version") or 0)
    except (TypeError, ValueError):
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")
    if token_session_version != int(getattr(user, "session_version", 0) or 0):
        _audit(db, user.id, "refresh_session_version_antigo", request.client.host if request.client else None)
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")

    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    if body_refresh and not cookie_refresh:
        _audit(db, user.id, "refresh_body_dev_fallback", ip)

    # 2. Busca registro no banco pelo hash
    token_hash = hash_token(refresh_value)
    db_token = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()

    if db_token is None:
        # Refresh sem registro em banco deve falhar fechado.
        _audit(db, user.id, "refresh_token_nao_registrado", ip)
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")

    elif db_token.revoked_at is not None:
        # REUSO DETECTADO — token já foi usado ou revogado. Invalida família inteira.
        _revoke_family(db, db_token.family_id)
        _audit(db, user.id, "refresh_token_reuso_detectado", ip,
               {"family_id": db_token.family_id, "token_id": db_token.id})
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")

    elif db_token.usuario_id != user.id:
        _audit(db, user.id, "refresh_token_usuario_invalido", ip,
               {"token_id": db_token.id})
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")

    elif db_token.expires_at.replace(tzinfo=None) < datetime.utcnow():
        db_token.revoked_at = datetime.utcnow()
        _audit(db, user.id, "refresh_token_expirado", ip,
               {"family_id": db_token.family_id, "token_id": db_token.id})
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Token invalido")

    else:
        # Rotação normal: revoga o atual, emite novo na mesma família
        db_token.revoked_at = datetime.utcnow()
        # Mesma politica do login: enquanto o desafio de MFA estiver desligado
        # (_requires_mfa_login_challenge -> False), a renovacao tambem nao exige
        # MFA. Sem isso, admin/diretor eram deslogados no 1o refresh.
        if (
            _requires_mfa_login_challenge(user)
            and _mfa_mandatory_for_user(user)
            and not getattr(user, "mfa_enabled", False)
        ):
            _audit(db, user.id, "refresh_mfa_setup_pendente", ip)
            db.commit()
            mfa_token = _create_mfa_pending_token(user.id, lembrar=True)
            _clear_auth_cookies(response)
            _set_mfa_pending_cookie(response, mfa_token)
            return {
                "mfa_required": True,
                "mfa_mandatory": True,
                "mfa_setup_required": True,
                "mfa_pending_token": mfa_token,
            }
        tokens = _build_token_response(user, lembrar=lembrar_sessao)
        new_rt = _store_refresh_token(
            db, user, tokens.refresh_token, db_token.family_id,
            ip_address=ip, user_agent=ua,
        )
        db.flush()
        db_token.replaced_by_id = new_rt.id
        _audit(db, user.id, "refresh", ip)
        db.commit()
        _clear_mfa_pending_cookie(response)
        _set_auth_cookies(response, tokens, user, lembrar=lembrar_sessao)

    # Retorna dados completos como em /auth/me
    responsavel_aluno = user.responsavel.aluno if user.responsavel and user.responsavel.aluno else None
    aluno_turma = user.aluno.turma if user.aluno else None
    responsavel_turma = responsavel_aluno.turma if responsavel_aluno else None
    access = get_user_access_status(user)
    code_fields = _responsavel_code_fields(user, access)

    return {
        "perfil": user.perfil.value,
        "nome": user.nome,
        "usuario_id": user.id,
        "escola_id": user.escola_id,
        "escola_nome": user.escola.nome if user.escola else None,
        "pacotes": list(user.escola.pacotes or []) if user.escola else [],
        "pacote_redes_sociais_links": _links_do_plano(db, user.escola, user.perfil),
        "codigo_responsavel": code_fields["codigo_responsavel"],
        "responsavel_vinculado": bool(user.responsavel and user.responsavel.aluno_id),
        "escola_codigo": user.escola.codigo if user.perfil == PerfilEnum.diretor and user.escola else None,
        "escola_vinculada_em": user.escola_vinculada_em,
        "email_verificado": bool(user.email_verificado),
        "access_status": access["status"],
        "access_token_responsavel": code_fields["access_token_responsavel"],
    }


@router.get("/me")
def get_me(
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    responsavel_aluno = current_user.responsavel.aluno if current_user.responsavel and current_user.responsavel.aluno else None
    aluno_turma = current_user.aluno.turma if current_user.aluno else None
    responsavel_turma = responsavel_aluno.turma if responsavel_aluno else None
    aluno_responsavel = current_user.aluno.responsaveis[0] if current_user.aluno and current_user.aluno.responsaveis else None
    access = get_user_access_status(current_user)
    code_fields = _responsavel_code_fields(current_user, access)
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
        "aluno_responsavel_id": aluno_responsavel.usuario_id if aluno_responsavel else None,
        "aluno_responsavel_nome": aluno_responsavel.usuario.nome if aluno_responsavel and aluno_responsavel.usuario else None,
        "codigo_responsavel": code_fields["codigo_responsavel"],
        "responsavel_vinculado": bool(current_user.responsavel and current_user.responsavel.aluno_id),
        "responsavel_aluno_id": current_user.responsavel.aluno_id if current_user.responsavel else None,
        "responsavel_aluno_nome": responsavel_aluno.usuario.nome if responsavel_aluno and responsavel_aluno.usuario else None,
        "responsavel_aluno_turma_id": responsavel_turma.id if responsavel_turma else None,
        "responsavel_aluno_turma_nome": responsavel_turma.nome if responsavel_turma else None,
        "escola_codigo": current_user.escola.codigo if current_user.perfil == PerfilEnum.diretor and current_user.escola else None,
        "escola_vinculada_em": current_user.escola_vinculada_em,
        "email_verificado": bool(current_user.email_verificado),
        "access_status": access["status"],
        "access_token_responsavel": code_fields["access_token_responsavel"],
        "modo_suporte": bool(getattr(current_user, "modo_suporte", False)),
        "impersonated_by": getattr(current_user, "impersonated_by", None),
        "suporte_sessao_id": getattr(current_user, "suporte_sessao_id", None),
        "mfa_enabled": bool(getattr(current_user, "mfa_enabled", False)),
        "mfa_mandatory": current_user.perfil.value in MFA_MANDATORY_PROFILES,
    }


@router.get("/me/auditoria")
def get_meu_historico(
    limit: int = 50,
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(Auditoria)
        .filter(Auditoria.usuario_id == current_user.id)
        .order_by(Auditoria.created_at.desc())
        .limit(min(limit, 200))
        .all()
    )
    return [
        {
            "id": log.id,
            "acao": log.acao,
            "tabela_afetada": log.tabela_afetada,
            "ip": log.ip,
            "created_at": log.created_at,
        }
        for log in logs
    ]


@router.get("/debug-token")
def debug_token(request: Request, db: Session = Depends(get_db)):
    if not settings.debug_endpoints_enabled():
        raise HTTPException(status_code=404, detail="Nao encontrado")

    auth_header = request.headers.get("authorization") or ""
    auth_token = auth_header.split(" ", 1)[1].strip() if auth_header.lower().startswith("bearer ") else None
    cookie_token = request.cookies.get(ACCESS_COOKIE)
    token = cookie_token or auth_token
    info = inspect_token_unverified(token or "")
    decode_ok = False
    decode_error = None
    user_found = False

    if token:
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
            decode_ok = True
            user_id = int(payload.get("sub") or 0)
            user_found = bool(db.query(Usuario.id).filter(Usuario.id == user_id, Usuario.ativo == True).first())
        except JWTError as exc:
            decode_error = f"{exc.__class__.__name__}: {str(exc)[:160]}"
        except Exception as exc:
            decode_error = exc.__class__.__name__

    return {
        "cookie_presente": bool(cookie_token),
        "authorization_presente": bool(auth_token),
        "header_alg": info.get("header_alg"),
        "claim_type": info.get("claim_type"),
        "claim_sub": info.get("claim_sub"),
        "claim_exp": info.get("claim_exp"),
        "decode_ok": decode_ok,
        "decode_error": decode_error,
        "user_found": user_found,
    }


@router.post("/aluno/vincular-escola-legado")
def vincular_escola_aluno(
    body: CodigoEscolarRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("aluno")),
    _: Usuario = Depends(block_support_mode),
):
    from models.models import Escola
    codigo = (body.codigo_escolar or "").strip().upper()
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
    body: CodigoResponsavelRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("responsavel")),
    _: Usuario = Depends(block_support_mode),
):
    codigo = (body.codigo or "").strip().upper()
    if not codigo:
        raise HTTPException(status_code=400, detail="Informe o codigo de responsavel.")
    try:
        aluno = _get_available_aluno_by_codigo(db, codigo)
    except HTTPException as exc:
        _audit(
            db,
            current_user.id,
            "vincular_responsavel_falha",
            request.client.host if request.client else None,
            {"status_code": exc.status_code, "codigo_responsavel": codigo},
        )
        db.commit()
        raise

    responsavel = _ensure_responsavel_account(db, current_user)
    _link_responsavel_to_aluno(db, responsavel, aluno)
    db.add(Auditoria(
        usuario_id=current_user.id,
        acao="vincular_responsavel",
        tabela_afetada="responsaveis",
        registro_id=responsavel.id,
        dados_novos={"aluno_id": aluno.id},
    ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Este codigo ja esta vinculado a outro responsavel.")
    return {
        "message": "Responsavel vinculado ao aluno.",
        "aluno_id": aluno.id,
        "aluno_nome": aluno.usuario.nome if aluno.usuario else "",
    }


@router.post("/aluno/vincular-escola")
def vincular_aluno_escola(
    body: CodigoEscolarRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("aluno")),
    _: Usuario = Depends(block_support_mode),
):
    access_status = get_user_access_status(current_user)
    if access_status.get("status") == "pending_responsible":
        raise HTTPException(403, "Conclua primeiro a vinculacao com o responsavel.")
    if current_user.escola_id:
        raise HTTPException(409, "Aluno ja vinculado a uma escola.")

    codigo = (body.codigo_escolar or "").strip().upper()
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
):
    # Logout must work even after the access token expires.
    refresh_value = request.cookies.get(REFRESH_COOKIE)
    user_id = None
    if refresh_value:
        try:
            rt = db.query(RefreshToken).filter(
                RefreshToken.token_hash == hash_token(refresh_value),
                RefreshToken.revoked_at.is_(None),
            ).first()
            if rt:
                rt.revoked_at = datetime.utcnow()
                user_id = rt.usuario_id
        except Exception:
            pass

    ip = request.client.host if request.client else None
    if user_id:
        _audit(db, user_id, "logout", ip)
    db.commit()
    _clear_auth_cookies(response)
    return {"message": "Logout realizado com sucesso"}


@router.post("/logout-all")
def logout_all(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    """Revoga todas as sessões ativas do usuário (todos os dispositivos)."""
    # Revoga os refresh E incrementa session_version, para que os access
    # tokens ja emitidos nos outros dispositivos parem de valer na hora.
    invalidate_user_sessions(db, current_user)

    ip = request.client.host if request.client else None
    _audit(db, current_user.id, "logout_all", ip)
    db.commit()
    _clear_auth_cookies(response)
    return {"message": "Todas as sessoes foram encerradas"}


# ── MFA endpoints ────────────────────────────────────────────────────────────

@router.post("/mfa/verify", response_model=dict)
def mfa_verify(body: MfaCodeBody, request: Request, response: Response, db: Session = Depends(get_db)):
    payload = _validate_mfa_pending(request)
    user_id = int(payload["sub"])
    lembrar = bool(payload.get("lembrar", False))
    ip = request.client.host if request.client else None

    mfa_key = f"mfa|{user_id}"
    _raise_if_mfa_locked(mfa_key)

    user = db.query(Usuario).filter(Usuario.id == user_id, Usuario.ativo == True).first()
    if not user or not getattr(user, "mfa_enabled", False) or not user.mfa_secret_enc:
        raise HTTPException(status_code=400, detail="MFA nao configurado para este usuario.")

    secret = decrypt_totp_secret(user.mfa_secret_enc)
    if not verify_totp(secret, body.totp_code):
        _register_mfa_failure(mfa_key)
        _audit(db, user_id, "mfa_codigo_incorreto", ip)
        db.commit()
        raise HTTPException(status_code=400, detail="Codigo MFA incorreto.")

    _clear_mfa_failures(mfa_key)
    _clear_mfa_pending_cookie(response)
    _audit(db, user_id, "mfa_sucesso", ip)
    db.commit()

    if _requires_email_otp_second_factor(user):
        _issue_email_otp(db, user, ip)
        email_token = _create_email_otp_pending_token(user.id, lembrar)
        _set_email_otp_pending_cookie(response, email_token)
        return {"mfa_required": False, "mfa_email_required": True}

    tokens = _build_token_response(user, lembrar=lembrar)
    family_id = str(uuid.uuid4())
    _store_refresh_token(db, user, tokens.refresh_token, family_id, ip_address=ip, user_agent=request.headers.get("user-agent"))
    db.flush()
    db.commit()
    _set_auth_cookies(response, tokens, user, lembrar=lembrar)

    return _build_full_login_dict(db, user)


@router.post("/mfa/backup-verify", response_model=dict)
def mfa_backup_verify(body: MfaBackupBody, request: Request, response: Response, db: Session = Depends(get_db)):
    payload = _validate_mfa_pending(request)
    user_id = int(payload["sub"])
    lembrar = bool(payload.get("lembrar", False))
    ip = request.client.host if request.client else None

    mfa_key = f"mfa|{user_id}"
    _raise_if_mfa_locked(mfa_key)

    user = db.query(Usuario).filter(Usuario.id == user_id, Usuario.ativo == True).first()
    if not user or not getattr(user, "mfa_enabled", False):
        raise HTTPException(status_code=400, detail="MFA nao configurado para este usuario.")

    code = (body.backup_code or "").strip().upper()
    code_hash = hash_token(code)
    backup = db.query(MFABackupCode).filter(
        MFABackupCode.usuario_id == user_id,
        MFABackupCode.code_hash == code_hash,
        MFABackupCode.used_at.is_(None),
    ).first()
    if not backup:
        _register_mfa_failure(mfa_key)
        _audit(db, user_id, "mfa_backup_incorreto", ip)
        db.commit()
        raise HTTPException(status_code=400, detail="Codigo de recuperacao invalido ou ja utilizado.")

    backup.used_at = datetime.utcnow()
    _clear_mfa_failures(mfa_key)
    _clear_mfa_pending_cookie(response)
    _audit(db, user_id, "mfa_backup_usado", ip)
    db.commit()

    if _requires_email_otp_second_factor(user):
        _issue_email_otp(db, user, ip)
        email_token = _create_email_otp_pending_token(user.id, lembrar)
        _set_email_otp_pending_cookie(response, email_token)
        return {"mfa_required": False, "mfa_email_required": True}

    tokens = _build_token_response(user, lembrar=lembrar)
    family_id = str(uuid.uuid4())
    _store_refresh_token(db, user, tokens.refresh_token, family_id, ip_address=ip, user_agent=request.headers.get("user-agent"))
    db.flush()
    db.commit()
    _set_auth_cookies(response, tokens, user, lembrar=lembrar)

    return _build_full_login_dict(db, user)


@router.post("/mfa/email/verify", response_model=dict)
def mfa_email_verify(body: EmailOtpBody, request: Request, response: Response, db: Session = Depends(get_db)):
    payload = _validate_email_otp_pending(request)
    user_id = int(payload["sub"])
    lembrar = bool(payload.get("lembrar", False))
    ip = request.client.host if request.client else None

    otp_key = f"mfa_email|{user_id}"
    _raise_if_mfa_locked(otp_key)

    user = db.query(Usuario).filter(Usuario.id == user_id, Usuario.ativo == True).first()
    if not user or not _requires_email_otp_second_factor(user):
        raise HTTPException(status_code=400, detail="Verificacao por e-mail nao aplicavel para este usuario.")

    code = re.sub(r"\s+", "", body.code or "")
    code_hash = hash_token(code)
    otp = db.query(EmailOtpToken).filter(
        EmailOtpToken.usuario_id == user_id,
        EmailOtpToken.code_hash == code_hash,
        EmailOtpToken.used_at.is_(None),
        EmailOtpToken.expires_at > datetime.utcnow(),
    ).first()
    if not otp:
        _register_mfa_failure(otp_key)
        _audit(db, user_id, "mfa_email_codigo_incorreto", ip)
        db.commit()
        raise HTTPException(status_code=400, detail="Codigo invalido ou expirado.")

    otp.used_at = datetime.utcnow()
    _clear_mfa_failures(otp_key)
    _clear_email_otp_pending_cookie(response)

    tokens = _build_token_response(user, lembrar=lembrar)
    family_id = str(uuid.uuid4())
    _store_refresh_token(db, user, tokens.refresh_token, family_id, ip_address=ip, user_agent=request.headers.get("user-agent"))
    db.flush()
    _audit(db, user_id, "mfa_email_sucesso", ip)
    db.commit()
    _set_auth_cookies(response, tokens, user, lembrar=lembrar)

    return _build_full_login_dict(db, user)


@router.post("/mfa/email/resend", response_model=dict)
def mfa_email_resend(request: Request, db: Session = Depends(get_db)):
    payload = _validate_email_otp_pending(request)
    user_id = int(payload["sub"])
    ip = request.client.host if request.client else None

    resend_key = f"mfa_email_resend|{user_id}"
    _raise_if_mfa_locked(resend_key)

    user = db.query(Usuario).filter(Usuario.id == user_id, Usuario.ativo == True).first()
    if not user or not _requires_email_otp_second_factor(user):
        raise HTTPException(status_code=400, detail="Verificacao por e-mail nao aplicavel para este usuario.")

    _issue_email_otp(db, user, ip)
    _register_mfa_failure(resend_key)
    return {"ok": True}


@router.post("/mfa/setup", response_model=dict)
def mfa_setup(request: Request, body: Optional[MfaSetupBody] = Body(None), db: Session = Depends(get_db)):
    current_user, pending_bootstrap, _ = _get_mfa_setup_user(request, db)
    if getattr(current_user, "mfa_enabled", False):
        raise HTTPException(status_code=400, detail="MFA ja esta ativado. Desative primeiro para reconfigurar.")

    if not pending_bootstrap:
        senha = body.senha if body else None
        if not senha or not verify_password(senha, current_user.senha_hash):
            raise HTTPException(status_code=400, detail="Senha atual obrigatoria para iniciar setup MFA.")

    if current_user.mfa_pending_secret_enc and _mfa_pending_is_expired(current_user):
        _clear_mfa_pending_setup(current_user)
        _audit(db, current_user.id, "mfa_setup_expirado", request.client.host if request.client else None)
        db.commit()

    if current_user.mfa_pending_secret_enc:
        secret = decrypt_totp_secret(current_user.mfa_pending_secret_enc)
    elif current_user.mfa_secret_enc:
        secret = decrypt_totp_secret(current_user.mfa_secret_enc)
        current_user.mfa_pending_secret_enc = current_user.mfa_secret_enc
        current_user.mfa_secret_enc = None
        current_user.mfa_pending_created_at = datetime.utcnow()
        db.commit()
    else:
        secret = generate_totp_secret()
        current_user.mfa_pending_secret_enc = encrypt_totp_secret(secret)
        current_user.mfa_pending_created_at = datetime.utcnow()
        db.commit()

    _audit(db, current_user.id, "mfa_setup_iniciado", request.client.host if request.client else None, {"bootstrap": pending_bootstrap})
    db.commit()

    uri = totp_provisioning_uri(secret, current_user.email)
    return {
        "secret": secret,
        "uri": uri,
        "mfa_mandatory": current_user.perfil.value in MFA_MANDATORY_PROFILES,
        "mfa_bootstrap": pending_bootstrap,
    }


@router.post("/mfa/confirm", response_model=dict)
def mfa_confirm(body: MfaCodeBody, request: Request, response: Response, db: Session = Depends(get_db)):
    current_user, pending_bootstrap, lembrar = _get_mfa_setup_user(request, db)
    if getattr(current_user, "mfa_enabled", False):
        raise HTTPException(status_code=400, detail="MFA ja esta ativado.")
    pending_secret_enc = current_user.mfa_pending_secret_enc or current_user.mfa_secret_enc
    if not pending_secret_enc:
        raise HTTPException(status_code=400, detail="Inicie o setup do MFA antes de confirmar.")
    if current_user.mfa_pending_secret_enc and _mfa_pending_is_expired(current_user):
        _clear_mfa_pending_setup(current_user)
        _audit(db, current_user.id, "mfa_setup_expirado", request.client.host if request.client else None)
        db.commit()
        raise HTTPException(status_code=400, detail="Setup MFA expirado. Inicie a configuracao novamente.")

    ip = request.client.host if request.client else None
    mfa_key = f"mfa_setup|{current_user.id}"
    _raise_if_mfa_locked(mfa_key)

    secret = decrypt_totp_secret(pending_secret_enc)
    if not verify_totp(secret, body.totp_code):
        _register_mfa_failure(mfa_key)
        _audit(db, current_user.id, "mfa_setup_codigo_incorreto", ip)
        db.commit()
        raise HTTPException(status_code=400, detail="Codigo incorreto. Verifique o horario do dispositivo e tente novamente.")

    _clear_mfa_failures(mfa_key)
    current_user.mfa_enabled = True
    current_user.mfa_secret_enc = pending_secret_enc
    _clear_mfa_pending_setup(current_user)
    codes = _generate_backup_codes(db, current_user)
    db.flush()
    _audit(db, current_user.id, "mfa_ativado", ip)

    if pending_bootstrap:
        _clear_mfa_pending_cookie(response)

        if _requires_email_otp_second_factor(current_user):
            # O segundo fator por e-mail tambem vale no primeiro cadastro do TOTP -
            # sem isso, o momento mais sensivel (setup inicial de uma conta admin)
            # ficava protegido por um fator a menos que qualquer login seguinte.
            _issue_email_otp(db, current_user, ip)
            email_token = _create_email_otp_pending_token(current_user.id, lembrar)
            _set_email_otp_pending_cookie(response, email_token)
            _audit(db, current_user.id, "mfa_bootstrap_email_pendente", ip)
            db.commit()
            return {"mfa_required": False, "mfa_email_required": True, "backup_codes": codes}

        tokens = _build_token_response(current_user, lembrar=lembrar)
        family_id = str(uuid.uuid4())
        _store_refresh_token(
            db,
            current_user,
            tokens.refresh_token,
            family_id,
            ip_address=ip,
            user_agent=request.headers.get("user-agent"),
        )
        db.flush()
        _audit(db, current_user.id, "mfa_bootstrap_sucesso", ip)
        db.commit()
        _set_auth_cookies(response, tokens, current_user, lembrar=lembrar)
        result = _build_full_login_dict(db, current_user)
        result["backup_codes"] = codes
        return result

    invalidate_user_sessions(db, current_user)
    tokens = _build_token_response(current_user)
    family_id = str(uuid.uuid4())
    _store_refresh_token(
        db,
        current_user,
        tokens.refresh_token,
        family_id,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    _set_auth_cookies(response, tokens, current_user)

    return {
        "message": "MFA ativado com sucesso.",
        "backup_codes": codes,
    }


@router.post("/mfa/disable", response_model=dict)
def mfa_disable(
    body: MfaDisableBody,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    if not getattr(current_user, "mfa_enabled", False):
        raise HTTPException(status_code=400, detail="MFA nao esta ativado.")
    if current_user.perfil.value in MFA_MANDATORY_PROFILES:
        raise HTTPException(status_code=403, detail="MFA e obrigatorio para este perfil.")
    if not verify_password(body.senha, current_user.senha_hash):
        raise HTTPException(status_code=400, detail="Senha incorreta.")
    if not current_user.mfa_secret_enc:
        raise HTTPException(status_code=400, detail="Configuracao MFA ausente.")

    secret = decrypt_totp_secret(current_user.mfa_secret_enc)
    if not verify_totp(secret, body.totp_code):
        raise HTTPException(status_code=400, detail="Codigo MFA incorreto.")

    current_user.mfa_enabled = False
    current_user.mfa_secret_enc = None
    _clear_mfa_pending_setup(current_user)
    db.query(MFABackupCode).filter(MFABackupCode.usuario_id == current_user.id).delete(synchronize_session=False)
    db.flush()
    ip = request.client.host if request.client else None
    _audit(db, current_user.id, "mfa_desativado", ip)
    invalidate_user_sessions(db, current_user)
    tokens = _build_token_response(current_user)
    family_id = str(uuid.uuid4())
    _store_refresh_token(
        db,
        current_user,
        tokens.refresh_token,
        family_id,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    _set_auth_cookies(response, tokens, current_user)

    return {"message": "MFA desativado com sucesso."}


@router.post("/mfa/setup/cancel", response_model=dict)
def mfa_setup_cancel(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    if getattr(current_user, "mfa_enabled", False):
        raise HTTPException(status_code=400, detail="MFA ja esta ativado.")
    if current_user.mfa_pending_secret_enc:
        _clear_mfa_pending_setup(current_user)
        db.flush()
        _audit(db, current_user.id, "mfa_setup_cancelado")
        db.commit()
    return {"message": "Setup MFA cancelado."}


@router.post("/mfa/backup-codes/regenerate", response_model=dict)
def mfa_regenerate_backup_codes(
    body: MfaCodeBody,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    if not getattr(current_user, "mfa_enabled", False) or not current_user.mfa_secret_enc:
        raise HTTPException(status_code=400, detail="MFA nao esta ativado.")

    secret = decrypt_totp_secret(current_user.mfa_secret_enc)
    if not verify_totp(secret, body.totp_code):
        raise HTTPException(status_code=400, detail="Codigo MFA incorreto.")

    codes = _generate_backup_codes(db, current_user)
    db.flush()
    _audit(db, current_user.id, "mfa_backup_regenerado")
    db.commit()

    return {"backup_codes": codes}


@router.get("/mfa/status", response_model=dict)
def mfa_status(db: Session = Depends(get_db), current_user: Usuario = Depends(get_current_user)):
    unused_count = 0
    if getattr(current_user, "mfa_enabled", False):
        unused_count = db.query(MFABackupCode).filter(
            MFABackupCode.usuario_id == current_user.id,
            MFABackupCode.used_at.is_(None),
        ).count()
    return {
        "mfa_enabled": bool(getattr(current_user, "mfa_enabled", False)),
        "mfa_mandatory": current_user.perfil.value in MFA_MANDATORY_PROFILES,
        "backup_codes_remaining": unused_count,
    }


# ── Password reset helpers ───────────────────────────────────────────────────

def _raise_if_reset_request_locked(ip: Optional[str]) -> None:
    key = f"reset_req|{ip}"
    state = rate_limit.get_state(key)
    if not state:
        return
    now = datetime.utcnow()
    for threshold, minutes in RESET_REQUEST_LOCKS:
        if state["attempts"] >= threshold:
            locked_until = state["first_failure"] + timedelta(minutes=minutes)
            if now < locked_until:
                raise HTTPException(
                    status_code=429,
                    detail="Muitas solicitacoes. Tente novamente mais tarde.",
                )
            rate_limit.clear_state(key)
            return


def _register_reset_request(ip: Optional[str]) -> None:
    rate_limit.bump_state(f"reset_req|{ip}")


def _raise_if_reset_confirm_locked(ip: Optional[str]) -> None:
    key = f"reset_conf|{ip}"
    state = rate_limit.get_state(key)
    if not state:
        return
    now = datetime.utcnow()
    for threshold, minutes in RESET_CONFIRM_LOCKS:
        if state["attempts"] >= threshold:
            locked_until = state["first_failure"] + timedelta(minutes=minutes)
            if now < locked_until:
                raise HTTPException(
                    status_code=429,
                    detail="Muitas tentativas. Tente novamente mais tarde.",
                )
            rate_limit.clear_state(key)
            return


def _register_reset_confirm_failure(ip: Optional[str]) -> None:
    state = rate_limit.bump_state(f"reset_conf|{ip}")
    for threshold, minutes in RESET_CONFIRM_LOCKS:
        if state["attempts"] >= threshold:
            raise HTTPException(
                status_code=429,
                detail="Muitas tentativas. Tente novamente mais tarde.",
            )


def _send_password_reset_email(email: str, token: str, frontend_url: str) -> bool:
    link = f"{frontend_url.rstrip('/')}/#atlas_reset={token}"
    return _send_email_via_brevo(
        email,
        "Redefinicao de senha - ATLAS",
        "Voce solicitou a redefinicao de senha no ATLAS.\n\n"
        f"Clique no link abaixo para criar uma nova senha:\n{link}\n\n"
        f"Este link expira em {PASSWORD_RESET_EXPIRE_MINUTES} minutos e so pode ser usado uma vez.\n"
        "Se voce nao solicitou esta redefinicao, ignore este e-mail com seguranca.",
    )


# ── Password reset endpoints ─────────────────────────────────────────────────

@router.post("/password-reset/request")
def password_reset_request(body: PasswordResetRequestBody, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    _raise_if_reset_request_locked(ip)
    _register_reset_request(ip)

    email = (body.email or "").strip().lower()
    user = db.query(Usuario).filter(Usuario.email == email, Usuario.ativo == True).first()

    if user:
        # Invalidate any pending tokens for this user to prevent multiple valid links
        db.query(PasswordResetToken).filter(
            PasswordResetToken.usuario_id == user.id,
            PasswordResetToken.used_at.is_(None),
        ).update({"used_at": datetime.utcnow()}, synchronize_session=False)

        token_raw = token_urlsafe(48)
        token_hash = hashlib.sha256(token_raw.encode()).hexdigest()
        db.add(PasswordResetToken(
            usuario_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.utcnow() + timedelta(minutes=PASSWORD_RESET_EXPIRE_MINUTES),
            ip_address=ip,
        ))
        _audit(db, user.id, "password_reset_solicitado", ip)
        db.flush()
        db.commit()

        erro = None
        try:
            sent = _send_password_reset_email(user.email, token_raw, settings.FRONTEND_URL)
        except Exception as exc:
            sent = False
            erro = exc.__class__.__name__
        if not sent:
            _audit(db, user.id, "password_reset_email_nao_enviado", ip, {"erro": erro or "brevo_nao_configurado"})
            db.commit()

    # Always return the same generic message regardless of whether the user exists
    return {"message": "Se este e-mail existir, enviaremos instrucoes de recuperacao."}


@router.post("/password-reset/confirm")
def password_reset_confirm(body: PasswordResetConfirmBody, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    _raise_if_reset_confirm_locked(ip)

    token_raw = (body.token or "").strip()
    nova_senha = body.nova_senha or ""

    if not token_raw:
        _register_reset_confirm_failure(ip)
        raise HTTPException(status_code=400, detail="Token invalido ou expirado.")
    if not validate_senha_forte(nova_senha):
        raise HTTPException(status_code=400, detail="A nova senha deve ter no minimo 8 caracteres e nao pode ser obvia.")
    if not validate_senha_caracteres(nova_senha):
        raise HTTPException(status_code=400, detail="Senha contem caracteres invalidos (use letras, numeros ou simbolos comuns).")

    token_hash = hashlib.sha256(token_raw.encode()).hexdigest()
    db_token = db.query(PasswordResetToken).filter(
        PasswordResetToken.token_hash == token_hash,
    ).first()

    now = datetime.utcnow()

    if not db_token:
        _register_reset_confirm_failure(ip)
        raise HTTPException(status_code=400, detail="Token invalido ou expirado.")

    if db_token.used_at is not None:
        _audit(db, db_token.usuario_id, "password_reset_token_reutilizado", ip)
        db.commit()
        _register_reset_confirm_failure(ip)
        raise HTTPException(status_code=400, detail="Token invalido ou expirado.")

    token_expires = db_token.expires_at
    if token_expires.tzinfo is not None:
        token_expires = token_expires.replace(tzinfo=None)
    if token_expires < now:
        _audit(db, db_token.usuario_id, "password_reset_token_expirado", ip)
        db.commit()
        _register_reset_confirm_failure(ip)
        raise HTTPException(status_code=400, detail="Token invalido ou expirado.")

    user = db_token.usuario
    if not user or not user.ativo:
        _register_reset_confirm_failure(ip)
        raise HTTPException(status_code=400, detail="Token invalido ou expirado.")

    user.senha_hash = hash_password(nova_senha)
    db_token.used_at = now

    # Revoke all active refresh tokens — forces re-authentication on all devices
    invalidate_user_sessions(db, user)

    _audit(db, user.id, "password_reset_concluido", ip)
    db.commit()

    # Clear any auth cookies on this response in case user is somehow logged in
    _clear_auth_cookies(response)

    return {"message": "Senha redefinida com sucesso. Faca login com a nova senha."}


@router.put("/consentimento")
def update_consentimento(
    body: ConsentimentoUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    current_user.consentimento_lgpd = body.consentimento
    db.commit()
    return {"message": "Consentimento atualizado"}


# ── Magic Link — login alternativo sem senha ──────────────────────────────────
#
# Escopo: login alternativo para usuarios JA cadastrados e ativos.
# NAO substitui senha+MFA. NAO cria contas. NAO recupera senha.
# Se o usuario tiver MFA ativo, o magic link ainda exige o segundo fator.
#
# Protecao contra preview de e-mail:
#   O link usa fragmento de URL (#atlas_magic=TOKEN). O fragmento nunca
#   e enviado ao servidor pelo navegador — crawlers/previews seguem o link
#   como GET e nao veem o token. Alem disso, o consumo exige um POST
#   explicito via botao "Confirmar acesso", impossivel de simular por bots.

def _ml_raise_if_email_locked(email: str) -> None:
    key = f"magic_email|{email}"
    state = rate_limit.get_state(key)
    if not state:
        return
    now = datetime.utcnow()
    for threshold, minutes in MAGIC_LINK_EMAIL_LOCKS:
        if state["attempts"] >= threshold:
            locked_until = state["first_failure"] + timedelta(minutes=minutes)
            if now < locked_until:
                raise HTTPException(
                    status_code=429,
                    detail="Muitas solicitacoes. Tente novamente em alguns minutos.",
                )
            rate_limit.clear_state(key)
            return


def _ml_register_email_attempt(email: str) -> None:
    rate_limit.bump_state(f"magic_email|{email}")


def _ml_raise_if_ip_locked(ip: Optional[str]) -> None:
    if not ip:
        return
    key = f"magic_ip|{ip}"
    state = rate_limit.get_state(key)
    if not state:
        return
    now = datetime.utcnow()
    for threshold, minutes in MAGIC_LINK_IP_LOCKS:
        if state["attempts"] >= threshold:
            locked_until = state["first_failure"] + timedelta(minutes=minutes)
            if now < locked_until:
                raise HTTPException(
                    status_code=429,
                    detail="Muitas solicitacoes. Tente novamente em alguns minutos.",
                )
            rate_limit.clear_state(key)
            return


def _ml_register_ip_attempt(ip: Optional[str]) -> None:
    if not ip:
        return
    rate_limit.bump_state(f"magic_ip|{ip}")


def _ml_raise_if_confirm_locked(ip: Optional[str]) -> None:
    if not ip:
        return
    key = f"magic_confirm|{ip}"
    state = rate_limit.get_state(key)
    if not state:
        return
    now = datetime.utcnow()
    for threshold, minutes in MAGIC_LINK_CONFIRM_LOCKS:
        if state["attempts"] >= threshold:
            locked_until = state["first_failure"] + timedelta(minutes=minutes)
            if now < locked_until:
                remaining = max(1, int((locked_until - now).total_seconds() // 60) + 1)
                raise HTTPException(
                    status_code=429,
                    detail=f"Muitas tentativas invalidas. Tente novamente em {remaining} minuto(s).",
                )
            rate_limit.clear_state(key)
            return


def _ml_register_confirm_failure(ip: Optional[str]) -> None:
    if not ip:
        return
    state = rate_limit.bump_state(f"magic_confirm|{ip}")
    for threshold, minutes in MAGIC_LINK_CONFIRM_LOCKS:
        if state["attempts"] >= threshold:
            raise HTTPException(
                status_code=429,
                detail=f"Muitas tentativas invalidas. Tente novamente em {minutes} minuto(s).",
            )


def _send_magic_link_email(email: str, token_raw: str, nome: str) -> bool:
    """Send the magic link email. Returns True on success, False if Brevo not configured."""
    # Fragment (#) is never sent to the server by the browser — prevents crawlers
    # from consuming the token via a simple GET request.
    link = f"{settings.FRONTEND_URL.rstrip('/')}/#atlas_magic={token_raw}"
    return _send_email_via_brevo(
        email,
        "Seu link de acesso ao ATLAS",
        f"Ola, {nome}!\n\n"
        "Voce solicitou acesso ao ATLAS sem senha.\n\n"
        f"Clique no link abaixo para entrar:\n{link}\n\n"
        f"Este link expira em {MAGIC_LINK_EXPIRE_MINUTES} minutos e so pode ser usado uma vez.\n"
        "Ao clicar, voce vera um botao de confirmacao antes de ser autenticado.\n\n"
        "Se voce nao solicitou este acesso, ignore este e-mail com seguranca.\n"
        "Sua senha nao foi alterada.",
    )


@router.post("/magic-link/request")
def magic_link_request(
    body: MagicLinkRequestBody,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Solicita um magic link de login para o e-mail informado.

    Escopo: SOMENTE login alternativo para usuarios ja cadastrados.
    Nao cria conta, nao redefine senha, nao sobrescreve MFA.
    Retorno sempre generico para nao revelar se o e-mail existe.
    """
    if not settings.MAGIC_LINK_ENABLED:
        raise HTTPException(status_code=404, detail="Recurso nao disponivel.")

    ip = request.client.host if request.client else None

    # Rate limit by IP first (fast, no DB hit needed)
    _ml_raise_if_ip_locked(ip)
    _ml_register_ip_attempt(ip)

    email = (body.email or "").strip().lower()

    # Rate limit by email after normalizing
    _ml_raise_if_email_locked(email)
    _ml_register_email_attempt(email)

    # Lookup user — but never reveal existence in the response
    user = db.query(Usuario).filter(
        Usuario.email == email,
        Usuario.ativo == True,
    ).first()

    if user:
        # Invalidate all pending magic link tokens for this user
        db.query(MagicLinkToken).filter(
            MagicLinkToken.usuario_id == user.id,
            MagicLinkToken.used_at.is_(None),
        ).update({"used_at": datetime.utcnow()}, synchronize_session=False)

        token_raw = token_urlsafe(48)
        token_hash = hashlib.sha256(token_raw.encode()).hexdigest()
        db.add(MagicLinkToken(
            usuario_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.utcnow() + timedelta(minutes=MAGIC_LINK_EXPIRE_MINUTES),
            ip_address=ip,
        ))
        _audit(db, user.id, "magic_link_solicitado", ip)
        db.flush()
        db.commit()

        # Send email — token_raw is NOT logged anywhere
        erro = None
        try:
            sent = _send_magic_link_email(user.email, token_raw, user.nome)
        except Exception as exc:
            sent = False
            erro = exc.__class__.__name__
        if not sent:
            _audit(db, user.id, "magic_link_email_nao_enviado", ip,
                   {"erro": erro or "brevo_nao_configurado"})
            db.commit()

    # Always the same generic message — protects email enumeration
    return {
        "message": (
            "Se este e-mail estiver cadastrado, voce receberá um link de acesso em instantes. "
            "Verifique também o spam."
        )
    }


@router.post("/magic-link/confirm")
def magic_link_confirm(
    body: MagicLinkConfirmBody,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Consome um magic link e emite uma sessao autenticada.

    Este endpoint e chamado APENAS pelo frontend apos o usuario clicar
    explicitamente no botao "Confirmar acesso" — nunca automaticamente.
    Isso evita que crawlers de preview de e-mail consumam o token via GET.

    Se o usuario tiver MFA ativo, emite token pendente de MFA em vez de sessao completa.
    """
    if not settings.MAGIC_LINK_ENABLED:
        raise HTTPException(status_code=404, detail="Recurso nao disponivel.")

    ip = request.client.host if request.client else None
    _ml_raise_if_confirm_locked(ip)

    token_raw = (body.token or "").strip()
    if not token_raw:
        _ml_register_confirm_failure(ip)
        raise HTTPException(status_code=400, detail="Token invalido ou expirado.")

    token_hash = hashlib.sha256(token_raw.encode()).hexdigest()
    db_token = db.query(MagicLinkToken).filter(
        MagicLinkToken.token_hash == token_hash,
    ).first()

    now = datetime.utcnow()

    # Unified error for all failure cases — prevents oracle attacks
    _INVALID = "Token invalido ou expirado."

    if not db_token:
        _ml_register_confirm_failure(ip)
        _audit(db, None, "magic_link_token_invalido", ip)
        db.commit()
        raise HTTPException(status_code=400, detail=_INVALID)

    if db_token.used_at is not None:
        _ml_register_confirm_failure(ip)
        _audit(db, db_token.usuario_id, "magic_link_token_ja_usado", ip)
        db.commit()
        raise HTTPException(status_code=400, detail=_INVALID)

    if db_token.expires_at.replace(tzinfo=None) < now:
        _ml_register_confirm_failure(ip)
        _audit(db, db_token.usuario_id, "magic_link_token_expirado", ip)
        db.commit()
        raise HTTPException(status_code=400, detail=_INVALID)

    user = db.query(Usuario).filter(
        Usuario.id == db_token.usuario_id,
        Usuario.ativo == True,
    ).first()
    if not user:
        _ml_register_confirm_failure(ip)
        raise HTTPException(status_code=400, detail=_INVALID)

    # Mark as used — one-time-use enforced
    db_token.used_at = now
    if ip:
        rate_limit.clear_state(f"magic_confirm|{ip}")

    # Admin MFA is not bypassed: issue an MFA pending token instead.
    mfa_mandatory = _mfa_mandatory_for_user(user)
    if _requires_mfa_login_challenge(user):
        _audit(db, user.id, "magic_link_confirmado_mfa_pendente", ip)
        db.commit()
        mfa_token = _create_mfa_pending_token(user.id, lembrar=False)
        _clear_auth_cookies(response)
        _set_mfa_pending_cookie(response, mfa_token)
        return {
            "mfa_required": True,
            "mfa_mandatory": mfa_mandatory,
            "mfa_setup_required": mfa_mandatory and not getattr(user, "mfa_enabled", False),
            "mfa_pending_token": mfa_token,
        }

    tokens = _build_token_response(user, lembrar=False)
    family_id = str(uuid.uuid4())
    _store_refresh_token(
        db, user, tokens.refresh_token, family_id,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
    )
    _audit(db, user.id, "magic_link_confirmado", ip)
    db.commit()
    db.refresh(user)
    _clear_mfa_pending_cookie(response)
    _set_auth_cookies(response, tokens, user, lembrar=False)

    return _build_full_login_dict(db, user)
