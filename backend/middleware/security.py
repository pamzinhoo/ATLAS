from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from collections import defaultdict
from datetime import datetime, timedelta
from urllib.parse import urlparse
from config import settings

login_attempts: dict = defaultdict(list)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response


class CsrfProtectionMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            has_auth_cookie = bool(request.cookies.get("atlas_access") or request.cookies.get("atlas_refresh"))
            if has_auth_cookie:
                origin = request.headers.get("origin")
                referer = request.headers.get("referer")
                source = origin or referer
                if source:
                    source_origin = _origin(source)
                    allowed = {_origin(o) for o in settings.cors_origins() if o}
                    allowed.add(_origin(settings.BACKEND_URL))
                    if source_origin not in allowed:
                        return JSONResponse(status_code=403, content={"detail": "Origem CSRF invalida"})
        return await call_next(request)


def _origin(value: str) -> str:
    parsed = urlparse(value)
    if not parsed.scheme or not parsed.netloc:
        return value.rstrip("/")
    return f"{parsed.scheme}://{parsed.netloc}"


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path == "/api/auth/login" and request.method == "POST":
            ip = request.client.host if request.client else "unknown"
            now = datetime.utcnow()
            window = now - timedelta(seconds=settings.RATE_LIMIT_WINDOW_SECONDS)
            login_attempts[ip] = [t for t in login_attempts[ip] if t > window]
            response = await call_next(request)
            if response.status_code in (400, 401, 403):
                login_attempts[ip].append(now)
                if len(login_attempts[ip]) >= settings.RATE_LIMIT_ATTEMPTS:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Muitas tentativas de login. Aguarde 15 minutos."}
                    )
            elif response.status_code < 400:
                login_attempts.pop(ip, None)
            return response
        return await call_next(request)
