import base64
import logging
import re
from datetime import datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from typing import Optional
import bcrypt
import pyotp
from cryptography.fernet import Fernet
from jose import JWTError, ExpiredSignatureError, jwt
from fastapi import HTTPException, status, Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from config import settings
from database import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)
logger = logging.getLogger("atlas.auth")

MFA_MANDATORY_PROFILES = frozenset({"admin", "diretor"})

# Nome: apenas letras (com acentos), espaco, apostrofo e hifen (nomes compostos).
# Bloqueia numeros, simbolos e emojis.
NOME_REGEX = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ' -]{1,199}$")
# E-mail: formato padrao, somente letras/numeros e os simbolos estruturais do
# e-mail (. _ % + -). Bloqueia emojis e qualquer caractere fora desse conjunto.
EMAIL_FORMAT_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
# Senha: letras (com acentos), numeros e caracteres especiais comuns. Bloqueia emojis.
SENHA_REGEX = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ0-9!@#$%^&*()_+\-=\[\]{}|;:'\",.<>/?`~ ]+$")


def validate_nome_seguro(nome: str) -> bool:
    return bool(NOME_REGEX.match((nome or "").strip()))


def validate_email_formato(email: str) -> bool:
    return bool(EMAIL_FORMAT_REGEX.match((email or "").strip()))


def validate_senha_caracteres(senha: str) -> bool:
    return bool(senha) and bool(SENHA_REGEX.match(senha))



SENHAS_FRACAS = {
    "123456", "1234567", "12345678", "123456789", "1234567890",
    "password", "password1", "senha", "senha123", "atlas", "atlas123",
    "qwerty", "qwerty123", "admin", "admin123", "joao123",
}


def validate_senha_forte(senha: str) -> bool:
    """Validação mínima para senha de conta escolar em produção.

    Não exige regra absurda, mas bloqueia senhas curtas e senhas óbvias.
    """
    value = senha or ""
    normalized = value.strip().lower()
    if len(value) < 8:
        return False
    if normalized in SENHAS_FRACAS:
        return False
    if not validate_senha_caracteres(value):
        return False
    return True


def normalizar_escola_id_usuario(user) -> int | None:
    """Busca escola_id mesmo quando o vínculo está em aluno/responsável."""
    if getattr(user, "escola_id", None):
        return user.escola_id
    aluno = getattr(user, "aluno", None)
    if aluno and getattr(aluno, "usuario", None):
        return aluno.usuario.escola_id
    responsavel = getattr(user, "responsavel", None)
    aluno_resp = responsavel.aluno if responsavel and getattr(responsavel, "aluno", None) else None
    if aluno_resp and getattr(aluno_resp, "usuario", None):
        return aluno_resp.usuario.escola_id
    return None


def require_same_school(current_user, escola_id: int | None) -> None:
    """Bloqueia acesso entre escolas em rotas escolares."""
    if not escola_id or normalizar_escola_id_usuario(current_user) != escola_id:
        raise HTTPException(status_code=403, detail="Acesso negado para outra escola")


def clamp_pagination(limit: int = 50, offset: int = 0, max_limit: int = 100) -> tuple[int, int]:
    try:
        limit = int(limit)
    except Exception:
        limit = 50
    try:
        offset = int(offset)
    except Exception:
        offset = 0
    return max(1, min(limit, max_limit)), max(0, offset)


def _fernet() -> Fernet:
    # TOTP_ENCRYPTION_KEY e independente de SECRET_KEY para que rotacionar a chave de
    # assinatura JWT nao invalide os segredos TOTP ja cadastrados dos usuarios.
    source = settings.TOTP_ENCRYPTION_KEY or settings.SECRET_KEY
    key = sha256(source.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_totp_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt_totp_secret(enc: str) -> str:
    return _fernet().decrypt(enc.encode()).decode()


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def verify_totp(secret: str, code: str) -> bool:
    totp = pyotp.TOTP(secret)
    normalized_code = re.sub(r"\s+", "", code or "")
    return totp.verify(normalized_code, valid_window=1)


def totp_provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name="ATLAS")

# Campos que nunca devem aparecer em um JWT — defesa contra vazamento acidental de dados sensíveis.
_JWT_FORBIDDEN_KEYS = frozenset({
    "senha", "senha_hash", "password", "hash",
    "cpf", "rg",
    "telefone", "celular", "phone",
    "endereco", "address",
    "token", "secret",
})

PENDING_ACCESS_ALLOWED_PATHS = {
    "/api/auth/me",
    "/api/auth/logout",
    "/api/auth/refresh",
    "/api/auth/resend-verification",
    "/api/auth/responsavel/vincular",
    "/api/auth/aluno/vincular-escola",
    "/api/auth/mfa/setup",
    "/api/auth/mfa/confirm",
    "/api/auth/mfa/disable",
    "/api/auth/mfa/status",
    "/api/auth/mfa/backup-codes/regenerate",
}

# Path prefixes always accessible regardless of pending status (supports dynamic segments)
PENDING_ACCESS_ALLOWED_PREFIXES: set[str] = set()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


# Hash bcrypt descartavel usado para equalizar o tempo de resposta do login quando
# o e-mail nao existe. Sem isso, o bcrypt so roda para contas reais e a diferenca
# de tempo permite enumeracao de usuarios. Gerado uma vez na importacao do modulo.
DUMMY_PASSWORD_HASH = bcrypt.hashpw(b"atlas-timing-equalizer", bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def hash_token(raw: str) -> str:
    """Retorna SHA-256 hex do token bruto. Use para armazenar refresh tokens no banco."""
    return sha256(raw.encode()).hexdigest()


def invalidate_user_sessions(db: Session, user) -> None:
    from models.models import RefreshToken

    user.session_version = int(getattr(user, "session_version", 0) or 0) + 1
    db.query(RefreshToken).filter(
        RefreshToken.usuario_id == user.id,
        RefreshToken.revoked_at == None,
    ).update({"revoked_at": datetime.utcnow()}, synchronize_session=False)


def _assert_safe_payload(data: dict) -> None:
    leaked = _JWT_FORBIDDEN_KEYS & set(data.keys())
    if leaked:
        raise ValueError(f"Campos sensiveis nao permitidos no payload JWT: {sorted(leaked)}")


def token_short_hash(token: str) -> str | None:
    if not token:
        return None
    return sha256(token.encode()).hexdigest()[:12]


def _token_debug_id(token: str | None) -> str:
    short_hash = token_short_hash(token or "")
    if not token or not short_hash:
        return "ausente"
    return f"len={len(token)} sha256={short_hash}"


def inspect_token_unverified(token: str) -> dict:
    info = {
        "header_alg": None,
        "claim_type": None,
        "claim_sub": None,
        "claim_exp": None,
    }
    if not token:
        return info
    try:
        header = jwt.get_unverified_header(token)
        info["header_alg"] = header.get("alg")
    except JWTError:
        pass
    try:
        claims = jwt.get_unverified_claims(token)
        info["claim_type"] = claims.get("type")
        info["claim_sub"] = claims.get("sub")
        info["claim_exp"] = claims.get("exp")
    except JWTError:
        pass
    return info


def _jwt_unverified_debug(token: str | None) -> dict:
    return inspect_token_unverified(token or "")


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    _assert_safe_payload(data)
    now = datetime.utcnow()
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode = data.copy()
    # jti garante um token unico mesmo quando duas emissoes ocorrem no mesmo segundo
    # (jose trunca iat/exp para timestamp inteiro, entao sem jti o payload/assinatura
    # ficam identicos e a insercao do refresh token colide na UNIQUE de token_hash).
    to_encode.update({"iat": now, "exp": expire, "type": "access", "jti": token_urlsafe(16)})
    token = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    logger.debug(
        "auth.access_token_created sub=%s type=%s alg=%s exp=%s token_hash=%s",
        to_encode.get("sub"),
        to_encode.get("type"),
        settings.ALGORITHM,
        expire.isoformat(),
        token_short_hash(token),
    )
    return token


def create_refresh_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    _assert_safe_payload(data)
    now = datetime.utcnow()
    expire = now + (expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))
    to_encode = data.copy()
    # jti garante um refresh token unico por emissao; token_hash tem UNIQUE em banco
    # e duas emissoes no mesmo segundo para o mesmo usuario geravam o mesmo JWT.
    to_encode.update({"iat": now, "exp": expire, "type": "refresh", "jti": token_urlsafe(16)})
    token = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    logger.debug(
        "JWT refresh criado: alg=%s type=refresh sub=%s token=%s",
        settings.ALGORITHM,
        to_encode.get("sub"),
        _token_debug_id(token),
    )
    return token


def decode_token(token: str) -> dict:
    logger.debug(
        "JWT decode iniciado: alg_config=%s token=%s debug=%s",
        settings.ALGORITHM,
        _token_debug_id(token),
        _jwt_unverified_debug(token),
    )
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except ExpiredSignatureError as exc:
        logger.info(
            "auth.token_decode_failed error=%s token_hash=%s",
            exc.__class__.__name__,
            token_short_hash(token),
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expirado")
    except JWTError as exc:
        # Durante uma rotacao de SECRET_KEY, tokens emitidos com a chave anterior ainda
        # devem ser aceitos ate expirarem - senao toda sessao ativa e derrubada na hora
        # do deploy. So tenta a chave anterior se ela estiver configurada.
        if settings.SECRET_KEY_PREVIOUS:
            try:
                return jwt.decode(token, settings.SECRET_KEY_PREVIOUS, algorithms=[settings.ALGORITHM])
            except ExpiredSignatureError:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expirado")
            except JWTError:
                pass
        logger.info(
            "auth.token_decode_failed error=%s detail=%s token_hash=%s",
            exc.__class__.__name__,
            str(exc)[:160],
            token_short_hash(token),
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token invalido")


def validate_email_domain(email: str) -> bool:
    normalized = (email or "").strip().lower()
    return any(normalized.endswith(d.lower()) for d in settings.ALLOWED_EMAIL_DOMAINS)


def get_current_user(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    from models.models import Usuario

    cookie_token = request.cookies.get("atlas_access")
    auth_token = token
    selected_token = cookie_token or auth_token
    selected_source = "cookie" if cookie_token else ("authorization" if auth_token else "none")
    info = inspect_token_unverified(selected_token or "")
    logger.debug(
        "auth.token_validate_start cookie_present=%s authorization_present=%s source=%s "
        "header_alg=%s claim_type=%s claim_sub=%s token_hash=%s",
        bool(cookie_token),
        bool(auth_token),
        selected_source,
        info.get("header_alg"),
        info.get("claim_type"),
        info.get("claim_sub"),
        token_short_hash(selected_token or ""),
    )
    if not selected_token:
        raise HTTPException(status_code=401, detail="Token invalido")
    payload = decode_token(selected_token)
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Token invalido")
    user_id: int = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Token invalido")
    user = db.query(Usuario).filter(Usuario.id == int(user_id)).first()
    if not user or not user.ativo:
        raise HTTPException(status_code=401, detail="Usuario nao encontrado ou inativo")
    try:
        token_session_version = int(payload.get("session_version") or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Token invalido")
    if token_session_version != int(getattr(user, "session_version", 0) or 0):
        raise HTTPException(status_code=401, detail="Token invalido")

    setattr(user, "modo_suporte", bool(payload.get("modo_suporte")))
    setattr(user, "impersonated_by", int(payload["impersonated_by"]) if payload.get("impersonated_by") else None)
    setattr(user, "suporte_sessao_id", int(payload["suporte_sessao_id"]) if payload.get("suporte_sessao_id") else None)

    access_status = get_user_access_status(user)
    path = request.url.path
    _pending_ok = path in PENDING_ACCESS_ALLOWED_PATHS or any(
        path.startswith(p) for p in PENDING_ACCESS_ALLOWED_PREFIXES
    )
    if access_status.get("status") != "ok" and not _pending_ok:
        raise HTTPException(status_code=403, detail="Acesso bloqueado. Complemente seu cadastro.")
    return user


def require_perfil(*perfis):
    def dependency(
        request: Request,
        current_user=Depends(get_current_user),
        db: Session = Depends(get_db),
    ):
        if current_user.perfil.value not in perfis:
            _log_acesso_negado(db, current_user, "acesso_negado_perfil", request)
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
    return is_coordenador(user) or is_diretor(user)


def can_access_director_features(user) -> bool:
    return is_diretor(user)


def require_coord_features(
    request: Request,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not can_access_coord_features(current_user):
        _log_acesso_negado(db, current_user, "acesso_negado_coord_features", request)
        raise HTTPException(status_code=403, detail="Acesso negado para este perfil")
    return current_user


def require_director_features(
    request: Request,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not can_access_director_features(current_user):
        _log_acesso_negado(db, current_user, "acesso_negado_director_features", request)
        raise HTTPException(status_code=403, detail="Acesso negado para este perfil")
    return current_user


def block_support_mode(
    request: Request,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if getattr(current_user, "modo_suporte", False):
        # Registra a tentativa bloqueada com o admin real por tras da
        # impersonacao (impersonated_by), nao so o usuario alvo - sem isso a
        # trilha de auditoria de uma tentativa de mutacao em modo suporte
        # ficaria indistinguivel de uma acao normal do usuario alvo.
        _log_acesso_negado(db, current_user, "modo_suporte_mutacao_bloqueada", request)
        raise HTTPException(status_code=403, detail="Esta acao esta bloqueada durante o modo suporte")
    return current_user


def _log_acesso_negado(db: Session, user, acao: str, request: Request) -> None:
    from models.models import Auditoria
    try:
        ip = getattr(getattr(request, "client", None), "host", None)
        path = str(request.url.path) if request else None
        dados = {"path": path, "perfil": getattr(getattr(user, "perfil", None), "value", None)}
        impersonated_by = getattr(user, "impersonated_by", None)
        if impersonated_by:
            dados["impersonated_by"] = impersonated_by
        db.add(Auditoria(
            escola_id=getattr(user, "escola_id", None),
            usuario_id=getattr(user, "id", None),
            acao=acao,
            dados_novos=dados,
            ip=ip,
        ))
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass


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
        # Verificador de e-mail desativado temporariamente. Para reativar a exigencia
        # de confirmacao por e-mail antes de liberar o acesso do responsavel, descomente:
        # if not getattr(user, "email_verificado", False):
        #     return {"status": "pending_email_verification"}
        if not user.responsavel or not user.responsavel.aluno_id:
            return {"status": "pending_responsible"}
    return {"status": "ok"}
