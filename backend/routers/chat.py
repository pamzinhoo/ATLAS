from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Dict
from database import get_db, SessionLocal
from models.models import ChatMensagem, Turma, Usuario
from utils.security import decode_token, get_current_user

router = APIRouter(tags=["Chat"])

# { turma_id: [WebSocket, ...] }
active_connections: Dict[int, List[WebSocket]] = {}


def _user_pode_acessar_turma(user: Usuario, turma: Turma) -> bool:
    """Valida se o usuário pertence à escola da turma."""
    if user.perfil.value == "admin":
        return True
    if user.escola_id and turma.escola_id != user.escola_id:
        return False
    if user.perfil.value == "aluno":
        return user.aluno and user.aluno.turma_id == turma.id
    if user.perfil.value == "responsavel":
        aluno = user.responsavel.aluno if user.responsavel else None
        return aluno and aluno.turma_id == turma.id
    # professor, coordenador, diretor: basta mesma escola
    return True


async def broadcast(turma_id: int, message: dict):
    if turma_id in active_connections:
        dead = []
        for ws in active_connections[turma_id]:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            active_connections[turma_id].remove(ws)


@router.websocket("/ws/{turma_id}")
async def chat_ws(websocket: WebSocket, turma_id: int, token: str = ""):
    db = SessionLocal()
    try:
        token = token or websocket.cookies.get("atlas_access") or ""
        payload = decode_token(token)
        user_id = int(payload.get("sub", 0))
        user = db.query(Usuario).filter(Usuario.id == user_id).first()
        if not user:
            await websocket.close(code=1008)
            return

        # V-02: valida vínculo com turma/escola
        turma = db.query(Turma).filter(Turma.id == turma_id).first()
        if not turma or not _user_pode_acessar_turma(user, turma):
            await websocket.close(code=1008)
            return
    except Exception:
        await websocket.close(code=1008)
        db.close()
        return

    await websocket.accept()
    if turma_id not in active_connections:
        active_connections[turma_id] = []
    active_connections[turma_id].append(websocket)

    # Send history
    msgs = db.query(ChatMensagem).filter(
        ChatMensagem.turma_id == turma_id
    ).order_by(ChatMensagem.created_at.desc()).limit(50).all()
    for m in reversed(msgs):
        await websocket.send_json({
            "id": m.id, "usuario_id": m.usuario_id,
            "nome": m.usuario.nome if m.usuario else "Desconhecido",
            "conteudo": m.conteudo, "tipo": m.tipo,
            "created_at": m.created_at.isoformat() if m.created_at else "",
        })

    try:
        while True:
            data = await websocket.receive_json()
            conteudo = data.get("conteudo", "").strip()
            if not conteudo:
                continue
            msg = ChatMensagem(
                turma_id=turma_id,
                usuario_id=user.id,
                conteudo=conteudo,
                tipo=data.get("tipo", "texto"),
            )
            db.add(msg)
            db.commit()
            db.refresh(msg)
            await broadcast(turma_id, {
                "id": msg.id,
                "usuario_id": user.id,
                "nome": user.nome,
                "conteudo": msg.conteudo,
                "tipo": msg.tipo,
                "created_at": msg.created_at.isoformat() if msg.created_at else "",
            })
    except WebSocketDisconnect:
        active_connections[turma_id].remove(websocket)
    finally:
        db.close()


@router.get("/historico/{turma_id}")
def get_historico(
    turma_id: int,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),  # V-01: exige auth
):
    turma = db.query(Turma).filter(Turma.id == turma_id).first()
    if not turma:
        raise HTTPException(404, "Turma não encontrada")
    if not _user_pode_acessar_turma(current_user, turma):  # V-02: valida escola
        raise HTTPException(403, "Acesso negado")
    msgs = db.query(ChatMensagem).filter(
        ChatMensagem.turma_id == turma_id
    ).order_by(ChatMensagem.created_at.desc()).limit(min(limit, 100)).all()
    return [
        {
            "id": m.id, "usuario_id": m.usuario_id,
            "nome": m.usuario.nome if m.usuario else "",
            "conteudo": m.conteudo, "tipo": m.tipo,
            "created_at": m.created_at.isoformat() if m.created_at else "",
        }
        for m in reversed(msgs)
    ]
