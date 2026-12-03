import logging
from typing import Optional

from sqlalchemy.orm import Session

from models.models import Notificacao
from services import realtime
from services.webpush import enviar_push_navegador

logger = logging.getLogger("atlas.notificacoes")


def criar_notificacao(
    db: Session,
    *,
    usuario_id: int,
    titulo: str,
    mensagem: str,
    tipo: Optional[str] = None,
    link: Optional[str] = None,
    comunicado_id: Optional[int] = None,
    enviar_push: bool = True,
) -> Notificacao:
    """Cria a notificacao (sem commitar - o chamador decide o momento do
    commit, geralmente em lote) e dispara um push em tempo real para quem
    estiver com o app aberto."""
    notificacao = Notificacao(
        usuario_id=usuario_id,
        titulo=titulo,
        mensagem=mensagem,
        tipo=tipo,
        link=link,
        comunicado_id=comunicado_id,
    )
    db.add(notificacao)
    realtime.push_to_user(usuario_id, {
        "type": "notificacao_nova",
        "titulo": titulo,
        "mensagem": mensagem,
        "tipo": tipo,
        "link": link,
    })
    if not enviar_push:
        return notificacao
    try:
        enviar_push_navegador(
            db,
            usuario_id=usuario_id,
            title=titulo,
            body=mensagem,
            url=link,
        )
    except Exception:
        logger.warning("notificacoes.falha_push_navegador usuario_id=%s", usuario_id, exc_info=True)
    return notificacao
