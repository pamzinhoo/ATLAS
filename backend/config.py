from secrets import token_urlsafe
from pydantic_settings import BaseSettings
from typing import List
import sys


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./atlas.db"
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES: int = 20
    ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES: int = 20
    ALLOWED_EMAIL_DOMAINS: List[str] = ["@escola.pr.gov.br"]
    DEV_MODE: bool = True
    ALLOWED_ORIGINS: str = ""
    ENABLE_DANGEROUS_ADMIN_ACTIONS: bool = False
    RATE_LIMIT_ATTEMPTS: int = 5
    RATE_LIMIT_WINDOW_SECONDS: int = 900
    FRONTEND_URL: str = "http://localhost:3000"
    BACKEND_URL: str = "http://localhost:8000"
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/auth/google/callback"
    GOOGLE_ALLOWED_EMAIL_DOMAIN: str = "@escola.pr.gov.br"
    OPENAI_API_KEY: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASS: str = ""

    class Config:
        env_file = ("env", ".env")


settings = Settings()

# Em DEV_MODE, permitir qualquer dominio de e-mail para facilitar testes
if settings.DEV_MODE:
    settings.ALLOWED_EMAIL_DOMAINS = [""]  # sufixo vazio = qualquer email

PYTHON_PATH = sys.executable
if not settings.SECRET_KEY:
    if settings.DEV_MODE:
        settings.SECRET_KEY = token_urlsafe(48)
    else:
        raise RuntimeError("SECRET_KEY deve ser definido fora do codigo em producao.")

if not settings.DEV_MODE:
    if len(settings.SECRET_KEY) < 48:
        raise RuntimeError("SECRET_KEY de producao deve ter pelo menos 48 caracteres aleatorios.")
    if settings.DATABASE_URL.startswith("sqlite"):
        raise RuntimeError("DATABASE_URL de producao deve apontar para PostgreSQL/Supabase, nao SQLite.")
    if "localhost" in settings.FRONTEND_URL or "127.0.0.1" in settings.FRONTEND_URL:
        raise RuntimeError("FRONTEND_URL de producao deve usar o dominio publico do frontend.")
    if "localhost" in settings.BACKEND_URL or "127.0.0.1" in settings.BACKEND_URL:
        raise RuntimeError("BACKEND_URL de producao deve usar o dominio publico do backend.")
