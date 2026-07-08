from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field
from database import get_db
from models.models import Auditoria, PushSubscription, Usuario
from utils.security import block_support_mode, get_current_user

router = APIRouter(tags=["Push Notifications"])
MAX_SUBSCRIPTIONS_PER_USER = 5


class SubscriptionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: str = Field(min_length=20, max_length=500)
    p256dh: str = Field(min_length=40, max_length=200)
    auth_key: str = Field(min_length=16, max_length=200)


def _validate_endpoint(endpoint: str) -> None:
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.netloc:
        raise HTTPException(400, "Endpoint de push invalido.")


def _audit_push(db: Session, current_user: Usuario, acao: str, request: Request, endpoint: str) -> None:
    db.add(Auditoria(
        usuario_id=current_user.id,
        acao=acao,
        tabela_afetada="push_subscriptions",
        ip=request.client.host if request.client else None,
        dados_novos={"endpoint_host": urlparse(endpoint).netloc[:120]},
    ))


@router.post("/subscribe")
def subscribe(
    body: SubscriptionBody,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    _validate_endpoint(body.endpoint)
    existing = db.query(PushSubscription).filter(
        PushSubscription.usuario_id == current_user.id,
        PushSubscription.endpoint == body.endpoint,
    ).first()
    if existing:
        existing.p256dh = body.p256dh
        existing.auth_key = body.auth_key
        _audit_push(db, current_user, "push_subscription_atualizada", request, body.endpoint)
        db.commit()
        return {"ok": True, "updated": True}

    total = db.query(PushSubscription).filter(
        PushSubscription.usuario_id == current_user.id,
    ).count()
    if total >= MAX_SUBSCRIPTIONS_PER_USER:
        raise HTTPException(409, "Limite de dispositivos inscritos para notificacoes atingido.")

    sub = PushSubscription(
        usuario_id=current_user.id,
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth_key=body.auth_key,
    )
    db.add(sub)
    _audit_push(db, current_user, "push_subscription_criada", request, body.endpoint)
    db.commit()
    return {"ok": True, "created": True}


@router.delete("/unsubscribe")
def unsubscribe(
    request: Request,
    endpoint: str = Query(min_length=20, max_length=500),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    _validate_endpoint(endpoint)
    deleted = db.query(PushSubscription).filter(
        PushSubscription.usuario_id == current_user.id,
        PushSubscription.endpoint == endpoint,
    ).delete()
    if deleted:
        _audit_push(db, current_user, "push_subscription_removida", request, endpoint)
    db.commit()
    return {"ok": True, "deleted": bool(deleted)}


@router.get("/vapid-public-key")
def get_vapid_key():
    import os
    key = os.getenv("VAPID_PUBLIC_KEY", "")
    return {"publicKey": key}
