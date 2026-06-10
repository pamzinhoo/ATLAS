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
    ALLOWED_EMAIL_DOMAINS: List[str] = ["@escola.pr.gov.br"]
    DEV_MODE: bool = True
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
