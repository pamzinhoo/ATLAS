"""Envio de notificacoes Web Push (VAPID) para navegadores inscritos.

Isolado do fluxo em tempo real via WebSocket (services/realtime.py) - este
modulo entrega notificacoes mesmo com o app fechado, atraves do Push API do
navegador / service worker (frontend/sw.js).
"""
import json
import logging
from typing import Optional

from sqlalchemy.orm import Session

from config import settings
from models.models import PushSubscription

logger = logging.getLogger("atlas.webpush")


def enviar_push_navegador(
    db: Session,
    *,
    usuario_id: int,
    title: str,
    body: str,
    url: Optional[str] = None,
) -> None:
    """Envia uma notificacao Web Push para todos os dispositivos inscritos
    do usuario. Nunca levanta excecao - falhas de entrega nao podem impedir
    a criacao da notificacao em si (o chamador ja gravou o registro
    in-app / disparou o realtime antes de chegar aqui)."""
    if not settings.VAPID_PRIVATE_KEY:
        logger.debug("webpush.skip_sem_vapid usuario_id=%s", usuario_id)
        return

    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        logger.debug("webpush.skip_pywebpush_ausente usuario_id=%s", usuario_id)
        return

    try:
        subscriptions = db.query(PushSubscription).filter(
            PushSubscription.usuario_id == usuario_id,
        ).all()
    except Exception:
        logger.warning("webpush.falha_consulta_subscriptions usuario_id=%s", usuario_id, exc_info=True)
        return

    if not subscriptions:
        return

    payload = json.dumps({"title": title, "body": body, "url": url})
    vapid_claims = {"sub": settings.VAPID_SUBJECT}

    for sub in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {
                        "p256dh": sub.p256dh,
                        "auth": sub.auth_key,
                    },
                },
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims=dict(vapid_claims),
                timeout=5,
            )
        except WebPushException as exc:
            status_code = getattr(exc.response, "status_code", None)
            if status_code in (404, 410):
                # Nao commita aqui: quem chama criar_notificacao() pode estar
                # em um lote com commit unico no final. O DELETE fica
                # pendente na mesma transacao e e persistido junto.
                try:
                    db.query(PushSubscription).filter(
                        PushSubscription.id == sub.id,
                    ).delete()
                except Exception:
                    logger.warning(
                        "webpush.falha_remover_subscription_expirada usuario_id=%s subscription_id=%s",
                        usuario_id, sub.id, exc_info=True,
                    )
            else:
                logger.warning(
                    "webpush.falha_envio usuario_id=%s subscription_id=%s status=%s",
                    usuario_id, sub.id, status_code, exc_info=True,
                )
        except Exception:
            logger.warning(
                "webpush.falha_envio_inesperada usuario_id=%s subscription_id=%s",
                usuario_id, sub.id, exc_info=True,
            )
