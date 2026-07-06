from datetime import datetime, timedelta
from ipaddress import ip_address
from os import getenv
from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from config import settings
from utils import rate_limit


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        if not settings.local_dev_runtime():
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            # CSP conservadora para API; não força política no frontend estático.
            if request.url.path.startswith("/api"):
                response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        return response


class CsrfProtectionMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            has_auth_cookie = bool(request.cookies.get("atlas_access") or request.cookies.get("atlas_refresh"))
            if has_auth_cookie:
                origin = request.headers.get("origin")
                referer = request.headers.get("referer")
                source = origin or referer
                if not source and not settings.local_dev_runtime():
                    return JSONResponse(status_code=403, content={"detail": "Origem ausente"})
                if source:
                    source_origin = _origin(source)
                    allowed = {_origin(o) for o in settings.cors_origins() if o and o != "null"}
                    allowed.add(_origin(settings.BACKEND_URL))
                    if source_origin not in allowed:
                        return JSONResponse(status_code=403, content={"detail": "Origem CSRF invalida"})
        return await call_next(request)


def _origin(value: str) -> str:
    parsed = urlparse(value)
    if not parsed.scheme or not parsed.netloc:
        return value.rstrip("/")
    return f"{parsed.scheme}://{parsed.netloc}"


def _client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    peer_ip = _valid_ip(peer)
    if not peer_ip or str(peer_ip) not in _trusted_proxy_ips():
        return peer

    forwarded = request.headers.get("x-forwarded-for", "")
    for item in forwarded.split(","):
        client_ip = _valid_ip(item.strip())
        if client_ip:
            return str(client_ip)
    return peer


def _trusted_proxy_ips() -> set[str]:
    return {
        str(proxy_ip)
        for item in getenv("TRUSTED_PROXY_IPS", "").split(",")
        if (proxy_ip := _valid_ip(item.strip()))
    }


def _valid_ip(value: str):
    try:
        return ip_address(value)
    except ValueError:
        return None


def _window_locked(key: str, threshold: int, window_seconds: int) -> bool:
    """True se `key` ja bateu `threshold` tentativas dentro da janela atual.

    Limpa o estado sozinho quando a janela expira (equivalente ao pruning que
    a lista de timestamps em memoria fazia antes).
    """
    state = rate_limit.get_state(key)
    if not state or state["attempts"] < threshold:
        return False
    window_end = state["first_failure"] + timedelta(seconds=window_seconds)
    if datetime.utcnow() < window_end:
        return True
    rate_limit.clear_state(key)
    return False


class RateLimitMiddleware(BaseHTTPMiddleware):
    # Endpoints caros/públicos. Login mantém lógica especial por falha.
    STRICT_POST_PREFIXES = (
        "/api/auth/cadastro",
        "/api/auth/refresh",
        "/api/auth/mfa/setup",
        "/api/auth/mfa/confirm",
        "/api/auth/responsavel/vincular",
        "/api/auth/password-reset",
        "/api/auth/magic-link",
        "/api/push/subscribe",
        "/api/contracts/public",
        "/api/contracts/",
        "/api/suporte/tickets",
        "/api/saude/chamados",
    )

    async def dispatch(self, request: Request, call_next):
        path = request.url.path.rstrip("/") or "/"
        method = request.method.upper()
        ip = _client_ip(request)

        if getenv("ATLAS_DISABLE_RATE_LIMIT", "").lower() in {"1", "true", "yes", "on"}:
            return await call_next(request)

        if path == "/api/auth/login" and method == "POST":
            key = f"mw_login|{ip}"
            if _window_locked(key, settings.RATE_LIMIT_ATTEMPTS, settings.RATE_LIMIT_WINDOW_SECONDS):
                return JSONResponse(status_code=429, content={"detail": "Muitas tentativas de login. Aguarde alguns minutos."})
            response = await call_next(request)
            if response.status_code in (400, 401, 403):
                rate_limit.bump_state(key)
            elif response.status_code < 400:
                rate_limit.clear_state(key)
            return response

        if method == "POST" and any(path.startswith(prefix.rstrip("/")) for prefix in self.STRICT_POST_PREFIXES):
            key = f"mw_strict|{ip}:{path}"
            if _window_locked(key, settings.RATE_LIMIT_ATTEMPTS, settings.RATE_LIMIT_WINDOW_SECONDS):
                return JSONResponse(status_code=429, content={"detail": "Muitas requisicoes. Aguarde alguns minutos."})
            rate_limit.bump_state(key)

        return await call_next(request)
