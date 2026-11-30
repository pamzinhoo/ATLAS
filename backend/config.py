from secrets import token_urlsafe
from pydantic_settings import BaseSettings
from typing import List, Union
import os
import sys
from urllib.parse import urlparse


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def _is_deployed_runtime_env() -> bool:
    return bool(os.getenv("RENDER") or os.getenv("RENDER_SERVICE_ID") or os.getenv("RENDER_EXTERNAL_HOSTNAME"))


PRODUCTION_FRONTEND_ORIGINS = (
    "https://atlaschoolhub.netlify.app",
    "https://atlasschoolhub.netlify.app",
)
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./atlas.db"
    # Pool do SQLAlchemy. Padrão seguro para Supabase session pooler atual: 10 + 5 = 15 conexões.
    # Para mais tráfego, aumente no Render apenas depois de usar Transaction Pooler no Supabase.
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 5
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    DB_POOL_PRE_PING: bool = True
    SECRET_KEY: str = ""
    # Preenchido apenas durante uma rotacao de SECRET_KEY: mantem a chave antiga valida
    # por um periodo de transicao para decodificar tokens/JWTs emitidos antes da troca,
    # sem derrubar sessoes em andamento. Ver docs/security/secret-key-rotation.md.
    SECRET_KEY_PREVIOUS: str = ""
    # Chave dedicada para cifrar o segredo TOTP no banco (Fernet). Se vazia, deriva de
    # SECRET_KEY (comportamento historico) - mas isso acopla a rotacao do JWT a
    # descriptografia do TOTP. Definir esta variavel separa as duas responsabilidades.
    TOTP_ENCRYPTION_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    # Legado: o admin agora usa ACCESS_TOKEN_EXPIRE_MINUTES/REFRESH_TOKEN_EXPIRE_DAYS
    # como os demais perfis (sem logout automatico em 10 min). Mantidos so para
    # nao quebrar ambientes que ainda definem essas variaveis.
    ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES: int = 10
    ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES: int = 10
    ALLOWED_EMAIL_DOMAINS: List[str] = ["@escola.pr.gov.br"]
    DEV_MODE: bool = True
    ENABLE_DANGEROUS_ADMIN_ACTIONS: bool = False
    RATE_LIMIT_ATTEMPTS: int = 5
    RATE_LIMIT_WINDOW_SECONDS: int = 900
    FRONTEND_URL: str = "http://localhost:3000"
    BACKEND_URL: str = "http://localhost:8000"
    # Separado por virgula. Ex.: https://atlas.vercel.app,https://landing.vercel.app
    ALLOWED_ORIGINS: str = ""
    # Para frontend e backend em dominios diferentes, use none + secure em producao.
    COOKIE_SAMESITE: str = "lax"
    # Aceita vazio no .env sem quebrar o carregamento local.
    COOKIE_SECURE: str | bool | None = None
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/auth/google/callback"
    GOOGLE_ALLOWED_EMAIL_DOMAIN: str = "@escola.pr.gov.br"
    # Magic Link: login alternativo sem senha para usuarios ja cadastrados
    MAGIC_LINK_ENABLED: bool = True
    OPENAI_API_KEY: str = ""
    # Envio de e-mail via API HTTP do Brevo (porta 443). SMTP puro (porta 587/465)
    # e bloqueado pela rede de saida do Render, entao nao usamos smtplib em producao.
    BREVO_API_KEY: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_FROM_NAME: str = "ATLAS"

    # Storage de uploads: se S3_BUCKET estiver vazio, usa disco local ("uploads/"),
    # igual ao comportamento historico. Quando preenchido, uploads sao gravados/lidos
    # via API S3 (compativel com Supabase Storage, Cloudflare R2, AWS S3 etc.) em vez
    # do disco local do processo, que e efemero em hospedagens como Render free tier.
    S3_BUCKET: str = ""
    S3_ENDPOINT_URL: str = ""
    S3_REGION: str = "us-east-1"
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""

    # Backup automatico do banco de dados no Google Drive, autenticado via OAuth da propria
    # conta Google do usuario (contas de servico nao tem cota de armazenamento em contas
    # pessoais, entao nao servem aqui). GOOGLE_DRIVE_OAUTH_CLIENT_ID/SECRET vem do OAuth
    # client "App para computador" criado no Google Cloud Console. GOOGLE_DRIVE_OAUTH_REFRESH_TOKEN
    # e gerado uma unica vez rodando backend/scripts/gerar_refresh_token_drive.py localmente.
    # GOOGLE_DRIVE_BACKUP_FOLDER_ID e o ID da pasta no Drive dessa mesma conta. BACKUP_CRON_SECRET
    # protege o endpoint usado por um agendador externo (cron job) para disparar o backup automatico.
    GOOGLE_DRIVE_OAUTH_CLIENT_ID: str = ""
    GOOGLE_DRIVE_OAUTH_CLIENT_SECRET: str = ""
    GOOGLE_DRIVE_OAUTH_REFRESH_TOKEN: str = ""
    GOOGLE_DRIVE_BACKUP_FOLDER_ID: str = ""
    BACKUP_CRON_SECRET: str = ""
    # Se definida, o backup enviado ao Google Drive e cifrado (Fernet) antes do upload.
    # Sem isso, um dump completo do banco fica em texto puro numa conta pessoal do Drive.
    # A copia local (usada para download imediato pelo admin autenticado) permanece
    # em texto puro; so a copia que sai do processo/servidor e cifrada.
    BACKUP_ENCRYPTION_KEY: str = ""

    # Verificacao antivirus (ClamAV) de uploads via daemon clamd. Requer um clamd
    # acessivel pela rede (nao roda embutido no processo Python). Ver
    # docs/security/clamav-uploads.md para como provisionar.
    CLAMAV_ENABLED: bool = False
    CLAMAV_HOST: str = "localhost"
    CLAMAV_PORT: int = 3310

    # Web Push (VAPID) para notificacoes de navegador. Gere o par de chaves uma
    # unica vez com `vapid --gen` (pacote py-vapid) ou `pywebpush` e configure
    # aqui. VAPID_SUBJECT deve ser um mailto: ou URL de contato.
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_SUBJECT: str = "mailto:suporte@atlas.local"

    def cors_origins(self) -> list[str]:
        origins = []
        origins.extend(_split_csv(self.ALLOWED_ORIGINS))
        if self.FRONTEND_URL:
            origins.append(self.FRONTEND_URL.strip())
        origins.extend(PRODUCTION_FRONTEND_ORIGINS)
        if self.local_dev_runtime():
            origins.extend([
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:8766",
                "http://127.0.0.1:8766",
                "http://localhost:5500",
                "http://127.0.0.1:5500",
                "null",
            ])
        return list(dict.fromkeys([origin for origin in origins if origin]))

    def local_dev_runtime(self) -> bool:
        if not self.DEV_MODE or _is_deployed_runtime_env():
            return False
        backend_host = urlparse(self.BACKEND_URL or "").hostname or ""
        frontend_host = urlparse(self.FRONTEND_URL or "").hostname or ""
        return (not backend_host or backend_host in LOCAL_HOSTS) and (not frontend_host or frontend_host in LOCAL_HOSTS)

    def deployed_runtime(self) -> bool:
        return _is_deployed_runtime_env() or not self.local_dev_runtime()

    def debug_endpoints_enabled(self) -> bool:
        return self.local_dev_runtime()

    def dangerous_admin_actions_allowed(self) -> bool:
        return self.local_dev_runtime() and bool(self.ENABLE_DANGEROUS_ADMIN_ACTIONS)

    def cookie_secure(self) -> bool:
        value = self.COOKIE_SECURE
        if self.deployed_runtime() and self._backend_is_https():
            return True
        if isinstance(value, bool):
            return value
        if value is None or str(value).strip() == "":
            return not self.DEV_MODE
        return str(value).strip().lower() in {"1", "true", "yes", "on"}

    def cookie_samesite(self) -> str:
        value = (self.COOKIE_SAMESITE or "lax").lower().strip()
        if value not in {"lax", "strict", "none"}:
            value = "lax"
        if self.cookie_secure() and self._auth_is_cross_site():
            return "none"
        if value == "none" and not self.cookie_secure():
            return "lax"
        return value

    def _backend_is_https(self) -> bool:
        return (urlparse(self.BACKEND_URL or "").scheme or "").lower() == "https"

    def _auth_is_cross_site(self) -> bool:
        backend_host = urlparse(self.BACKEND_URL or "").hostname or ""
        if not backend_host:
            return False
        if backend_host in LOCAL_HOSTS:
            return False
        frontend_origins = []
        if self.FRONTEND_URL:
            frontend_origins.append(self.FRONTEND_URL)
        frontend_origins.extend(_split_csv(self.ALLOWED_ORIGINS))
        frontend_origins.extend(PRODUCTION_FRONTEND_ORIGINS)
        for origin in frontend_origins:
            frontend_host = urlparse(origin or "").hostname or ""
            if frontend_host and frontend_host not in LOCAL_HOSTS and frontend_host != backend_host:
                return True
        return False

    class Config:
        env_file = ("env", ".env")


settings = Settings()
_IS_RENDER = _is_deployed_runtime_env()

# Em desenvolvimento local, permitir qualquer dominio de e-mail para facilitar testes
if settings.local_dev_runtime():
    settings.ALLOWED_EMAIL_DOMAINS = [""]  # sufixo vazio = qualquer email

PYTHON_PATH = sys.executable
if not settings.SECRET_KEY:
    if settings.local_dev_runtime() and not _IS_RENDER:
        settings.SECRET_KEY = token_urlsafe(48)
    else:
        raise RuntimeError("SECRET_KEY deve ser definido fora do codigo em producao.")

if not settings.local_dev_runtime() or _IS_RENDER:
    if len(settings.SECRET_KEY) < 48:
        raise RuntimeError("SECRET_KEY de producao deve ter pelo menos 48 caracteres aleatorios.")
    if settings.DATABASE_URL.startswith("sqlite"):
        raise RuntimeError("DATABASE_URL de producao deve apontar para PostgreSQL/Supabase, nao SQLite.")
    if "localhost" in settings.FRONTEND_URL or "127.0.0.1" in settings.FRONTEND_URL:
        raise RuntimeError("FRONTEND_URL de producao deve usar o dominio publico do frontend.")
    if "localhost" in settings.BACKEND_URL or "127.0.0.1" in settings.BACKEND_URL:
        raise RuntimeError("BACKEND_URL de producao deve usar o dominio publico do backend.")
