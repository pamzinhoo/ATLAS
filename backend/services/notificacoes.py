from typing import Optional

from sqlalchemy.orm import Session

from models.models import Notificacao
from services import realtime


def criar_notificacao(
    db: Session,
    *,
    usuario_id: int,
    titulo: str,
    mensagem: str,
    tipo: Optional[str] = None,
    link: Optional[str] = None,
    comunicado_id: Optional[int] = None,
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
    return notificacao
