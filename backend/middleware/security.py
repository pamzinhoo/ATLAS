from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from collections import defaultdict
from datetime import datetime, timedelta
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
