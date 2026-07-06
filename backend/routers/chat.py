from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Dict
from datetime import datetime, timedelta
from database import get_db, SessionLocal
from models.models import ChatMensagem, Disciplina, Turma, Usuario
from utils.security import (
    create_access_token,
    decode_token,
    get_current_user,
    get_user_access_status,
    normalizar_escola_id_usuario,
)

router = APIRouter(tags=["Chat"])

# { turma_id: [WebSocket, ...] }
active_connections: Dict[int, List[WebSocket]] = {}
message_rate: Dict[int, List[datetime]] = {}
MAX_CHAT_MESSAGE_LEN = 1000
MAX_CHAT_MESSAGES_PER_MINUTE = 20


def _user_pode_acessar_turma(user: Usuario, turma: Turma, db: Session | None = None) -> bool:
    """Valida se o usuário pertence à escola da turma."""
    if user.perfil.value == "admin":
        return False
    escola_id = normalizar_escola_id_usuario(user)
    if not escola_id or turma.escola_id != escola_id:
        return False
    if user.perfil.value == "aluno":
        return bool(user.aluno and user.aluno.turma_id == turma.id)
    if user.perfil.value == "responsavel":
        aluno = user.responsavel.aluno if user.responsavel else None
        return bool(aluno and aluno.turma_id == turma.id)
    if user.perfil.value == "professor":
        if not db or not user.professor:
            return False
        return bool(db.query(Disciplina).filter(
            Disciplina.turma_id == turma.id,
            Disciplina.professor_id == user.professor.id,
            Disciplina.ativo == True,
        ).first())
    return user.perfil.value in {"coordenador", "diretor"}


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


def _chat_rate_limited(user_id: int) -> bool:
    now = datetime.utcnow()
    window = now - timedelta(minutes=1)
    hits = [t for t in message_rate.get(user_id, []) if t > window]
    if len(hits) >= MAX_CHAT_MESSAGES_PER_MINUTE:
        message_rate[user_id] = hits
        return True
    hits.append(now)
    message_rate[user_id] = hits
    return False


@router.get("/ws-ticket")
def issue_ws_ticket(current_user: Usuario = Depends(get_current_user)):
    """Ticket de 30s para autenticar o WebSocket do chat quando front e back
    estao em dominios diferentes: o cookie httpOnly da sessao fica escopado
    ao dominio usado pelo proxy do front e nao acompanha o handshake do
    WebSocket feito direto contra o backend."""
    ticket = create_access_token(
        {"sub": str(current_user.id), "session_version": current_user.session_version or 0},
        expires_delta=timedelta(seconds=30),
    )
    return {"token": ticket}


@router.websocket("/ws/{turma_id}")
async def chat_ws(websocket: WebSocket, turma_id: int, token: str = ""):
    """WebSocket do chat sem segurar conexão do banco durante toda a sessão."""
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

            turma = db.query(Turma).filter(Turma.id == turma_id).first()
            if not turma or not _user_pode_acessar_turma(user, turma, db):
                await websocket.close(code=1008)
                return

            user_nome = user.nome
            history = []
            msgs = db.query(ChatMensagem).filter(
                ChatMensagem.turma_id == turma_id
            ).order_by(ChatMensagem.created_at.desc()).limit(50).all()
            for m in reversed(msgs):
                history.append({
                    "id": m.id,
                    "usuario_id": m.usuario_id,
                    "nome": m.usuario.nome if m.usuario else "Desconhecido",
                    "conteudo": m.conteudo,
                    "tipo": m.tipo,
                    "created_at": m.created_at.isoformat() if m.created_at else "",
                })
    except Exception:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    active_connections.setdefault(turma_id, []).append(websocket)

    for item in history:
        await websocket.send_json(item)

    try:
        while True:
            data = await websocket.receive_json()
            conteudo = data.get("conteudo", "").strip()
            if not conteudo:
                continue
            if len(conteudo) > MAX_CHAT_MESSAGE_LEN:
                await websocket.send_json({"erro": "Mensagem muito longa."})
                continue
            if _chat_rate_limited(user_id):
                await websocket.send_json({"erro": "Muitas mensagens em pouco tempo."})
                continue
            tipo = (data.get("tipo") or "texto").strip().lower()
            if tipo not in {"texto"}:
                tipo = "texto"

            with SessionLocal() as db:
                msg = ChatMensagem(
                    turma_id=turma_id,
                    usuario_id=user_id,
                    conteudo=conteudo,
                    tipo=tipo,
                )
                db.add(msg)
                db.commit()
                db.refresh(msg)
                payload = {
                    "id": msg.id,
                    "usuario_id": user_id,
                    "nome": user_nome,
                    "conteudo": msg.conteudo,
                    "tipo": msg.tipo,
                    "created_at": msg.created_at.isoformat() if msg.created_at else "",
                }

            await broadcast(turma_id, payload)
    except WebSocketDisconnect:
        pass
    finally:
        if turma_id in active_connections and websocket in active_connections[turma_id]:
            active_connections[turma_id].remove(websocket)
        if turma_id in active_connections and not active_connections[turma_id]:
            active_connections.pop(turma_id, None)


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
    if not _user_pode_acessar_turma(current_user, turma, db):  # V-02: valida escola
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
