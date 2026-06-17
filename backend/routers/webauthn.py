"""
WebAuthn / Passkey authentication router.

Endpoints (all under /api/auth prefix via main.py include):
  POST /webauthn/register/begin      — authenticated: generate registration options
  POST /webauthn/register/complete   — authenticated: verify + save credential
  GET  /webauthn/credentials         — authenticated: list user's passkeys
  DELETE /webauthn/credentials/{id}  — authenticated: remove a passkey
  POST /webauthn/login/begin         — public: generate authentication options
  POST /webauthn/login/complete      — public: verify assertion, issue session

Challenge lifecycle:
  Challenges are embedded in a short-lived signed JWT (5 min). The client sends
  the JWT back on the complete step. The server validates signature + expiry, then
  marks the JTI as used to prevent replay attacks (in-memory, same pattern as
  existing rate-limit dicts).
"""

from datetime import datetime, timedelta
from secrets import token_urlsafe
from typing import Optional
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy.orm import Session

from webauthn import (
    generate_registration_options,
    verify_registration_response,
    generate_authentication_options,
    verify_authentication_response,
    options_to_json,
    base64url_to_bytes,
)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    ResidentKeyRequirement,
    UserVerificationRequirement,
    PublicKeyCredentialDescriptor,
    RegistrationCredential,
    AuthenticatorAttestationResponse as WAAttestationResponse,
    AuthenticationCredential,
    AuthenticatorAssertionResponse as WAAssertionResponse,
    AttestationConveyancePreference,
)
from webauthn.helpers.exceptions import (
    InvalidRegistrationResponse,
    InvalidAuthenticationResponse,
)

from config import settings
from database import get_db
from models.models import Usuario, PasskeyCredential, Auditoria
from utils.security import get_current_user
# Session-issuing helpers (no circular import: webauthn → auth, not auth → webauthn)
from routers.auth import (
    _build_full_login_dict,
    _build_token_response,
    _set_auth_cookies,
    _store_refresh_token,
    _create_mfa_pending_token,
    _set_mfa_pending_cookie,
)

router = APIRouter(tags=["WebAuthn / Passkeys"])

# ── Constants ────────────────────────────────────────────────────────────────

CHALLENGE_EXPIRE_MINUTES = 5

# In-memory replay prevention: jti → expiry (datetime)
# Challenges are short-lived so this dict stays small in practice.
_used_jtis: dict[str, datetime] = {}

# In-memory login failure rate limiting (same pattern as MFA / login failures)
_passkey_failures: dict[str, dict] = {}
PASSKEY_LOCKS = ((5, 15), (3, 5))


# ── Origin helpers ────────────────────────────────────────────────────────────

def _webauthn_origins() -> list[str]:
    """All valid WebAuthn origins for this deployment.

    The browser's clientDataJSON.origin must match one of these exactly.
    In DEV_MODE we allow all common local origins so developers don't need
    to configure anything extra.
    """
    origins: list[str] = []
    if settings.FRONTEND_URL:
        origins.append(settings.FRONTEND_URL.rstrip("/"))
    if settings.DEV_MODE:
        for o in [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8766",
            "http://127.0.0.1:8766",
            "http://localhost:5500",
            "http://127.0.0.1:5500",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]:
            if o not in origins:
                origins.append(o)
    return origins or ["http://localhost:8766"]


# ── Challenge JWT helpers ─────────────────────────────────────────────────────

def _create_challenge_jwt(
    challenge_bytes: bytes,
    purpose: str,
    user_id: Optional[int] = None,
) -> str:
    """Embed a WebAuthn challenge in a short-lived signed JWT."""
    jti = token_urlsafe(16)
    exp = datetime.utcnow() + timedelta(minutes=CHALLENGE_EXPIRE_MINUTES)
    payload: dict = {
        "type": "webauthn_challenge",
        "purpose": purpose,
        "challenge": bytes_to_base64url(challenge_bytes),
        "jti": jti,
        "exp": exp,
    }
    if user_id is not None:
        payload["user_id"] = user_id
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def _consume_challenge_jwt(challenge_jwt: str, purpose: str) -> tuple[bytes, Optional[int]]:
    """Validate and one-time-consume a challenge JWT.

    Returns (challenge_bytes, user_id_or_None).
    Raises HTTPException on any failure (expired, wrong purpose, replay).
    """
    # Clean up expired JTIs before checking
    now = datetime.utcnow()
    expired_keys = [k for k, v in _used_jtis.items() if v < now]
    for k in expired_keys:
        del _used_jtis[k]

    try:
        payload = jwt.decode(challenge_jwt, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=400, detail="Challenge expirado ou invalido.")

    if payload.get("type") != "webauthn_challenge" or payload.get("purpose") != purpose:
        raise HTTPException(status_code=400, detail="Challenge invalido.")

    jti = payload.get("jti", "")
    if jti in _used_jtis:
        raise HTTPException(
            status_code=400,
            detail="Challenge ja utilizado. Inicie o processo novamente.",
        )
    # Mark as used until the challenge would have expired anyway
    _used_jtis[jti] = datetime.utcnow() + timedelta(minutes=CHALLENGE_EXPIRE_MINUTES)

    try:
        challenge_bytes = base64url_to_bytes(payload.get("challenge", ""))
    except Exception:
        raise HTTPException(status_code=400, detail="Challenge invalido.")

    return challenge_bytes, payload.get("user_id")


# ── Rate limiting helpers ─────────────────────────────────────────────────────

def _raise_if_locked(key: str) -> None:
    state = _passkey_failures.get(key)
    if not state:
        return
    now = datetime.utcnow()
    for threshold, minutes in PASSKEY_LOCKS:
        if state["attempts"] >= threshold:
            locked_until = state["first_failure"] + timedelta(minutes=minutes)
            if now < locked_until:
                remaining = max(1, int((locked_until - now).total_seconds() // 60) + 1)
                raise HTTPException(
                    status_code=429,
                    detail=f"Muitas tentativas invalidas. Tente novamente em {remaining} minuto(s).",
                )
            _passkey_failures.pop(key, None)
            return


def _register_failure(key: str) -> None:
    state = _passkey_failures.setdefault(
        key, {"attempts": 0, "first_failure": datetime.utcnow()}
    )
    state["attempts"] += 1
    for threshold, minutes in PASSKEY_LOCKS:
        if state["attempts"] >= threshold:
            raise HTTPException(
                status_code=429,
                detail=f"Muitas tentativas invalidas. Tente novamente em {minutes} minuto(s).",
            )


# ── Credential parsing helpers ────────────────────────────────────────────────

def _parse_reg_credential(raw: dict) -> RegistrationCredential:
    """Build a RegistrationCredential dataclass from the browser's JSON response."""
    try:
        resp = raw.get("response", {})
        return RegistrationCredential(
            id=raw["id"],
            raw_id=base64url_to_bytes(raw["raw_id"]),
            response=WAAttestationResponse(
                client_data_json=base64url_to_bytes(resp["client_data_json"]),
                attestation_object=base64url_to_bytes(resp["attestation_object"]),
            ),
            type=raw.get("type", "public-key"),
        )
    except (KeyError, Exception) as exc:
        raise HTTPException(status_code=400, detail=f"Formato de credential invalido: {exc}")


def _parse_auth_credential(raw: dict) -> AuthenticationCredential:
    """Build an AuthenticationCredential dataclass from the browser's JSON response."""
    try:
        resp = raw.get("response", {})
        user_handle_raw: Optional[str] = resp.get("user_handle")
        return AuthenticationCredential(
            id=raw["id"],
            raw_id=base64url_to_bytes(raw["raw_id"]),
            response=WAAssertionResponse(
                client_data_json=base64url_to_bytes(resp["client_data_json"]),
                authenticator_data=base64url_to_bytes(resp["authenticator_data"]),
                signature=base64url_to_bytes(resp["signature"]),
                user_handle=(
                    base64url_to_bytes(user_handle_raw) if user_handle_raw else None
                ),
            ),
            type=raw.get("type", "public-key"),
        )
    except (KeyError, Exception) as exc:
        raise HTTPException(status_code=400, detail=f"Formato de credential invalido: {exc}")


# ── Audit helper ──────────────────────────────────────────────────────────────

def _audit(
    db: Session,
    user_id: Optional[int],
    acao: str,
    ip: Optional[str] = None,
    dados: Optional[dict] = None,
) -> None:
    db.add(Auditoria(usuario_id=user_id, acao=acao, ip=ip, dados_novos=dados))


# ── Request body schemas ──────────────────────────────────────────────────────

class PasskeyRegisterCompleteBody(BaseModel):
    credential: dict
    challenge_jwt: str
    name: Optional[str] = None


class PasskeyLoginBeginBody(BaseModel):
    email: Optional[str] = None


class PasskeyLoginCompleteBody(BaseModel):
    credential: dict
    challenge_jwt: str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/webauthn/register/begin")
def passkey_register_begin(
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return WebAuthn registration options for the authenticated user.

    Existing credentials are added to excludeCredentials so the user cannot
    accidentally register the same authenticator twice.
    """
    existing = (
        db.query(PasskeyCredential)
        .filter(PasskeyCredential.usuario_id == current_user.id)
        .all()
    )

    options = generate_registration_options(
        rp_id=settings.WEBAUTHN_RP_ID,
        rp_name=settings.WEBAUTHN_RP_NAME,
        user_id=str(current_user.id).encode(),
        user_name=current_user.email,
        user_display_name=current_user.nome,
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id))
            for c in existing
        ],
    )

    challenge_jwt = _create_challenge_jwt(options.challenge, "register", current_user.id)
    return {
        "options": json.loads(options_to_json(options)),
        "challenge_jwt": challenge_jwt,
    }


@router.post("/webauthn/register/complete")
def passkey_register_complete(
    request: Request,
    body: PasskeyRegisterCompleteBody,
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify the authenticator's registration response and persist the credential."""
    ip = request.client.host if request.client else None

    challenge_bytes, token_user_id = _consume_challenge_jwt(body.challenge_jwt, "register")

    # Bind challenge to the authenticated user to prevent CSRF-style substitution
    if token_user_id is not None and int(token_user_id) != current_user.id:
        raise HTTPException(status_code=403, detail="Challenge nao pertence a este usuario.")

    credential = _parse_reg_credential(body.credential)

    try:
        verification = verify_registration_response(
            credential=credential,
            expected_challenge=challenge_bytes,
            expected_rp_id=settings.WEBAUTHN_RP_ID,
            expected_origin=_webauthn_origins(),
            require_user_verification=False,
        )
    except InvalidRegistrationResponse as exc:
        _audit(db, current_user.id, "passkey_registro_falha", ip, {"motivo": str(exc)})
        db.commit()
        raise HTTPException(status_code=400, detail=f"Verificacao da passkey falhou: {exc}")
    except Exception as exc:
        _audit(db, current_user.id, "passkey_registro_falha", ip, {"motivo": str(exc)})
        db.commit()
        raise HTTPException(status_code=400, detail="Falha ao verificar a passkey. Tente novamente.")

    credential_id_b64 = bytes_to_base64url(verification.credential_id)

    if db.query(PasskeyCredential).filter(
        PasskeyCredential.credential_id == credential_id_b64
    ).first():
        raise HTTPException(status_code=409, detail="Esta passkey ja esta cadastrada.")

    name = (body.name or "").strip() or f"Passkey {datetime.utcnow().strftime('%d/%m/%Y %H:%M')}"

    pk_cred = PasskeyCredential(
        usuario_id=current_user.id,
        credential_id=credential_id_b64,
        public_key=bytes_to_base64url(verification.credential_public_key),
        sign_count=verification.sign_count,
        aaguid=str(verification.aaguid) if verification.aaguid else None,
        name=name[:200],
    )
    db.add(pk_cred)
    _audit(db, current_user.id, "passkey_criada", ip, {"nome": name})
    db.commit()
    db.refresh(pk_cred)

    return {
        "ok": True,
        "id": pk_cred.id,
        "name": pk_cred.name,
        "created_at": pk_cred.created_at.isoformat() if pk_cred.created_at else None,
    }


@router.get("/webauthn/credentials")
def passkey_list_credentials(
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all passkeys registered by the current user."""
    creds = (
        db.query(PasskeyCredential)
        .filter(PasskeyCredential.usuario_id == current_user.id)
        .order_by(PasskeyCredential.created_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "name": c.name,
            "aaguid": c.aaguid,
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "last_used_at": c.last_used_at.isoformat() if c.last_used_at else None,
        }
        for c in creds
    ]


@router.delete("/webauthn/credentials/{credential_db_id}")
def passkey_remove_credential(
    request: Request,
    credential_db_id: int,
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a passkey by its database ID. Users can only remove their own."""
    ip = request.client.host if request.client else None
    cred = (
        db.query(PasskeyCredential)
        .filter(
            PasskeyCredential.id == credential_db_id,
            PasskeyCredential.usuario_id == current_user.id,
        )
        .first()
    )
    if not cred:
        raise HTTPException(status_code=404, detail="Passkey nao encontrada.")

    name = cred.name or ""
    db.delete(cred)
    _audit(db, current_user.id, "passkey_removida", ip, {"nome": name})
    db.commit()
    return {"ok": True}


@router.post("/webauthn/login/begin")
def passkey_login_begin(
    body: PasskeyLoginBeginBody,
    db: Session = Depends(get_db),
):
    """Generate WebAuthn authentication options.

    If email is provided, the response includes that user's credential IDs in
    allowCredentials (non-resident key flow). If omitted, the browser uses a
    discoverable/resident key — the user picks from device-stored passkeys.

    We do NOT reveal whether an email exists: unknown emails simply return an
    empty allowCredentials list (identical to the no-email case).
    """
    allow_credentials: list[PublicKeyCredentialDescriptor] = []

    if body.email:
        user = (
            db.query(Usuario)
            .filter(Usuario.email == body.email.strip().lower(), Usuario.ativo == True)
            .first()
        )
        if user:
            creds = (
                db.query(PasskeyCredential)
                .filter(PasskeyCredential.usuario_id == user.id)
                .all()
            )
            allow_credentials = [
                PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id))
                for c in creds
            ]

    options = generate_authentication_options(
        rp_id=settings.WEBAUTHN_RP_ID,
        user_verification=UserVerificationRequirement.PREFERRED,
        allow_credentials=allow_credentials,
    )

    challenge_jwt = _create_challenge_jwt(options.challenge, "authenticate")
    return {
        "options": json.loads(options_to_json(options)),
        "challenge_jwt": challenge_jwt,
    }


@router.post("/webauthn/login/complete")
def passkey_login_complete(
    request: Request,
    response: Response,
    body: PasskeyLoginCompleteBody,
    db: Session = Depends(get_db),
):
    """Verify a WebAuthn assertion and issue a full session (or MFA pending token).

    Security properties:
    - Challenge is consumed (one-time-use, signed, 5-min TTL).
    - Credential ID lookup finds the credential and its owner.
    - user_handle cross-check confirms identity for resident/discoverable keys.
    - sign_count is updated to detect cloned authenticators.
    - Rate limited per IP to prevent brute-force.
    """
    ip = request.client.host if request.client else None
    rate_key = f"passkey:{ip or 'unknown'}"
    _raise_if_locked(rate_key)

    challenge_bytes, _ = _consume_challenge_jwt(body.challenge_jwt, "authenticate")

    credential = _parse_auth_credential(body.credential)

    # Find credential by the base64url credential ID the browser sent
    db_cred = (
        db.query(PasskeyCredential)
        .filter(PasskeyCredential.credential_id == credential.id)
        .first()
    )
    if not db_cred:
        _register_failure(rate_key)
        _audit(db, None, "login_passkey_falha", ip, {"motivo": "credential_desconhecida"})
        db.commit()
        raise HTTPException(status_code=401, detail="Passkey nao reconhecida neste servidor.")

    user = (
        db.query(Usuario)
        .filter(Usuario.id == db_cred.usuario_id, Usuario.ativo == True)
        .first()
    )
    if not user:
        _register_failure(rate_key)
        _audit(db, None, "login_passkey_falha", ip, {"motivo": "usuario_inativo"})
        db.commit()
        raise HTTPException(status_code=401, detail="Conta desativada.")

    # For discoverable/resident keys, the browser sends userHandle.
    # Validate it matches what we stored during registration (user id as bytes).
    user_handle = credential.response.user_handle
    if user_handle is not None:
        expected_handle = str(user.id).encode()
        if user_handle != expected_handle:
            _register_failure(rate_key)
            _audit(db, user.id, "login_passkey_falha", ip, {"motivo": "user_handle_mismatch"})
            db.commit()
            raise HTTPException(status_code=401, detail="Identidade da passkey invalida.")

    try:
        verification = verify_authentication_response(
            credential=credential,
            expected_challenge=challenge_bytes,
            expected_rp_id=settings.WEBAUTHN_RP_ID,
            expected_origin=_webauthn_origins(),
            credential_public_key=base64url_to_bytes(db_cred.public_key),
            credential_current_sign_count=db_cred.sign_count,
            require_user_verification=False,
        )
    except InvalidAuthenticationResponse as exc:
        _register_failure(rate_key)
        _audit(db, user.id, "login_passkey_falha", ip, {"motivo": str(exc)})
        db.commit()
        raise HTTPException(status_code=401, detail="Autenticacao com passkey falhou.")
    except Exception as exc:
        _register_failure(rate_key)
        _audit(db, user.id, "login_passkey_falha", ip, {"motivo": str(exc)})
        db.commit()
        raise HTTPException(status_code=401, detail="Autenticacao com passkey falhou.")

    # Update sign count (clone detection) and last-used timestamp
    db_cred.sign_count = verification.new_sign_count
    db_cred.last_used_at = datetime.utcnow()

    _passkey_failures.pop(rate_key, None)
    _audit(db, user.id, "login_passkey", ip, {"passkey_id": db_cred.id, "nome": db_cred.name})

    # If MFA is also enabled, require it even after a valid passkey
    # (passkey + MFA = highest security tier for mandatory-MFA profiles)
    if getattr(user, "mfa_enabled", False):
        db.commit()
        mfa_token = _create_mfa_pending_token(user.id, lembrar=False)
        _set_mfa_pending_cookie(response, mfa_token)
        return {"mfa_required": True}

    # Issue full session — same flow as email/password login
    tokens = _build_token_response(user)
    family_id = str(uuid.uuid4())
    _store_refresh_token(
        db, user, tokens.refresh_token, family_id,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    db.refresh(user)
    _set_auth_cookies(response, tokens, user, lembrar=False)

    return _build_full_login_dict(db, user)
