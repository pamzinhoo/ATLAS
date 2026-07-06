"""Contador de tentativas/lockout persistido no banco (compartilhado entre processos).

Usado no lugar de dicts em memoria por routers/auth.py e middleware/security.py.
Cada chamador prefixa a propria `key` (ex.: "login:", "mfa:", "magic_email:")
para manter os namespaces isolados dentro da mesma tabela.
"""
from datetime import datetime

from sqlalchemy.exc import IntegrityError

from database import SessionLocal
from models.models import RateLimitBucket


def get_state(key: str) -> dict | None:
    db = SessionLocal()
    try:
        row = db.query(RateLimitBucket).filter(RateLimitBucket.key == key).first()
        if not row:
            return None
        return {"attempts": row.attempts, "first_failure": row.first_at}
    finally:
        db.close()


def bump_state(key: str) -> dict:
    """Incrementa (criando com attempts=1 se ainda nao existir) e retorna o estado novo."""
    db = SessionLocal()
    try:
        row = db.query(RateLimitBucket).filter(RateLimitBucket.key == key).first()
        if row is None:
            row = RateLimitBucket(key=key, attempts=1, first_at=datetime.utcnow())
            db.add(row)
            try:
                db.commit()
            except IntegrityError:
                # Corrida rara: outra requisicao criou a linha entre o SELECT e o INSERT.
                db.rollback()
                row = db.query(RateLimitBucket).filter(RateLimitBucket.key == key).first()
                row.attempts += 1
                db.commit()
        else:
            row.attempts += 1
            db.commit()
        return {"attempts": row.attempts, "first_failure": row.first_at}
    finally:
        db.close()


def clear_state(key: str) -> None:
    db = SessionLocal()
    try:
        db.query(RateLimitBucket).filter(RateLimitBucket.key == key).delete()
        db.commit()
    finally:
        db.close()
