from datetime import timedelta

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from database import SessionLocal
from models.models import Usuario
from services import realtime
from utils.security import create_access_token, decode_token, get_current_user, get_user_access_status

router = APIRouter(tags=["Realtime"])


@router.get("/ws-ticket")
def issue_ws_ticket(current_user: Usuario = Depends(get_current_user)):
    """Ticket de 30s para autenticar o WebSocket de realtime quando front e
    back estao em dominios diferentes (mesmo motivo do ticket do chat)."""
    ticket = create_access_token(
        {"sub": str(current_user.id), "session_version": current_user.session_version or 0},
        expires_delta=timedelta(seconds=30),
    )
    return {"token": ticket}


@router.websocket("/ws")
async def realtime_ws(websocket: WebSocket, token: str = ""):
    """Canal de mao unica (servidor -> cliente) para notificacoes e outros
    eventos em tempo real, um por usuario (nao por turma)."""
    try:
        token = token or websocket.cookies.get("atlas_access") or ""
        payload = decode_token(token)
        if payload.get("type") != "access":
            await websocket.close(code=1008)
            return
        user_id = int(payload.get("sub", 0))

        with SessionLocal() as db:
            user = db.query(Usuario).filter(Usuario.id == user_id, Usuario.ativo == True).first()
            if not user:
                await websocket.close(code=1008)
                return
            if get_user_access_status(user).get("status") != "ok":
                await websocket.close(code=1008)
                return
    except Exception:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    await realtime.register(user_id, websocket)

    try:
        while True:
            # Canal e so de leitura para o cliente; apenas mantem a conexao viva
            # e detecta desconexao.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await realtime.unregister(user_id, websocket)
