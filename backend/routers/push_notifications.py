from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from database import get_db
from models.models import PushSubscription, Usuario
from utils.security import get_current_user

router = APIRouter(tags=["Push Notifications"])


class SubscriptionBody(BaseModel):
    endpoint: str
    p256dh: str
    auth_key: str


@router.post("/subscribe")
def subscribe(
    body: SubscriptionBody,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    existing = db.query(PushSubscription).filter(
        PushSubscription.usuario_id == current_user.id,
        PushSubscription.endpoint == body.endpoint,
    ).first()
    if existing:
        existing.p256dh = body.p256dh
        existing.auth_key = body.auth_key
        db.commit()
        return {"ok": True, "updated": True}

    sub = PushSubscription(
        usuario_id=current_user.id,
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth_key=body.auth_key,
    )
    db.add(sub)
    db.commit()
    return {"ok": True, "created": True}


@router.delete("/unsubscribe")
def unsubscribe(
    endpoint: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    db.query(PushSubscription).filter(
        PushSubscription.usuario_id == current_user.id,
        PushSubscription.endpoint == endpoint,
    ).delete()
    db.commit()
    return {"ok": True}


@router.get("/vapid-public-key")
def get_vapid_key():
    import os
    key = os.getenv("VAPID_PUBLIC_KEY", "")
    return {"publicKey": key}
