import asyncio
import logging
from typing import Dict, List

from fastapi import WebSocket

logger = logging.getLogger("atlas.realtime")

# { usuario_id: [WebSocket, ...] } - permite multiplas abas/dispositivos por usuario
active_connections: Dict[int, List[WebSocket]] = {}

_main_loop: asyncio.AbstractEventLoop | None = None


def bind_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Guarda o event loop principal para permitir broadcast a partir de
    endpoints sincronos (que rodam em threadpool, fora do loop do asyncio)."""
    global _main_loop
    _main_loop = loop


async def register(usuario_id: int, websocket: WebSocket) -> None:
    active_connections.setdefault(usuario_id, []).append(websocket)


async def unregister(usuario_id: int, websocket: WebSocket) -> None:
    conns = active_connections.get(usuario_id)
    if not conns:
        return
    if websocket in conns:
        conns.remove(websocket)
    if not conns:
        active_connections.pop(usuario_id, None)


async def _send_to_user(usuario_id: int, payload: dict) -> None:
    conns = active_connections.get(usuario_id)
    if not conns:
        return
    dead = []
    for ws in conns:
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        conns.remove(ws)
    if not conns:
        active_connections.pop(usuario_id, None)


def push_to_user(usuario_id: int, payload: dict) -> None:
    """Envia um evento em tempo real para um usuario. Seguro para chamar de
    dentro de endpoints sincronos ou assincronos."""
    if _main_loop is None:
        return
    try:
        asyncio.run_coroutine_threadsafe(_send_to_user(usuario_id, payload), _main_loop)
    except Exception:
        logger.warning("realtime.push_falhou usuario_id=%s", usuario_id, exc_info=True)
