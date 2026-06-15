from datetime import datetime, timedelta
from typing import Optional
import bcrypt
from jose import JWTError, jwt
from fastapi import HTTPException, status, Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from config import settings
from database import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)
PENDING_ACCESS_ALLOWED_PATHS = {
    "/api/auth/me",
    "/api/auth/logout",
    "/api/auth/refresh",
    "/api/auth/resend-verification",
    "/api/auth/responsavel/vincular",
    "/api/auth/aluno/vincular-escola",
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token invalido ou expirado")


def validate_email_domain(email: str) -> bool:
    normalized = (email or "").strip().lower()
    return any(normalized.endswith(d.lower()) for d in settings.ALLOWED_EMAIL_DOMAINS)


def get_current_user(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    from models.models import Usuario

    token = token or request.cookies.get("atlas_access")
    if not token:
        raise HTTPException(status_code=401, detail="Token invalido")
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Token invalido")
    user_id: int = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Token invalido")
    user = db.query(Usuario).filter(Usuario.id == int(user_id)).first()
    if not user or not user.ativo:
        raise HTTPException(status_code=401, detail="Usuario nao encontrado ou inativo")

    setattr(user, "modo_suporte", bool(payload.get("modo_suporte")))
    setattr(user, "impersonated_by", int(payload["impersonated_by"]) if payload.get("impersonated_by") else None)
    setattr(user, "suporte_sessao_id", int(payload["suporte_sessao_id"]) if payload.get("suporte_sessao_id") else None)

    access_status = get_user_access_status(user)
    if access_status.get("status") != "ok" and request.url.path not in PENDING_ACCESS_ALLOWED_PATHS:
        raise HTTPException(status_code=403, detail="Acesso bloqueado. Complemente seu cadastro.")
    return user


def require_perfil(*perfis):
    def dependency(current_user=Depends(get_current_user)):
        if current_user.perfil.value not in perfis:
            raise HTTPException(status_code=403, detail="Acesso negado para este perfil")
        return current_user

    return dependency


def _perfil_value(user) -> str:
    perfil = getattr(user, "perfil", None)
    return perfil.value if hasattr(perfil, "value") else str(perfil or "")


def is_admin(user) -> bool:
    return _perfil_value(user) == "admin"


def is_diretor(user) -> bool:
    return _perfil_value(user) == "diretor"


def is_coordenador(user) -> bool:
    return _perfil_value(user) == "coordenador"


def is_professor(user) -> bool:
    return _perfil_value(user) == "professor"


def is_aluno(user) -> bool:
    return _perfil_value(user) == "aluno"


def is_responsavel(user) -> bool:
    return _perfil_value(user) == "responsavel"


def can_access_coord_features(user) -> bool:
    return is_coordenador(user) or is_diretor(user) or is_admin(user)


def can_access_director_features(user) -> bool:
    return is_diretor(user) or is_admin(user)


def require_coord_features(current_user=Depends(get_current_user)):
    if not can_access_coord_features(current_user):
        raise HTTPException(status_code=403, detail="Acesso negado para este perfil")
    return current_user


def require_director_features(current_user=Depends(get_current_user)):
    if not can_access_director_features(current_user):
        raise HTTPException(status_code=403, detail="Acesso negado para este perfil")
    return current_user


def block_support_mode(current_user=Depends(get_current_user)):
    if getattr(current_user, "modo_suporte", False):
        raise HTTPException(status_code=403, detail="Esta acao esta bloqueada durante o modo suporte")
    return current_user


def get_user_access_status(user) -> dict:
    """Retorna o status de acesso do usuário para controle dos gates obrigatórios."""
    perfil = user.perfil.value
    if perfil == "aluno":
        if not user.aluno:
            return {"status": "pending_responsible"}
        has_responsavel = bool(user.aluno.responsaveis)
        if not has_responsavel:
            return {
                "status": "pending_responsible",
                "token": user.aluno.codigo_responsavel,
            }
        if not user.escola_id:
            return {"status": "pending_school"}
    elif perfil == "responsavel":
        if not getattr(user, "email_verificado", False):
            return {"status": "pending_email_verification"}
        if not user.responsavel or not user.responsavel.aluno_id:
            return {"status": "pending_responsible"}
    return {"status": "ok"}
