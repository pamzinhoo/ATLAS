from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models.models import Evento, Usuario
from schemas.schemas import EventoCreate, EventoOut
from utils.security import get_current_user, require_perfil

_SEED_MARKER = "[SEED-PR]"

router = APIRouter(tags=["Calendario"])


def _current_school_id(current_user: Usuario) -> Optional[int]:
    if current_user.escola_id:
        return current_user.escola_id
    if current_user.aluno and current_user.aluno.usuario:
        return current_user.aluno.usuario.escola_id
    if current_user.responsavel and current_user.responsavel.aluno and current_user.responsavel.aluno.usuario:
        return current_user.responsavel.aluno.usuario.escola_id
    return None


@router.get("/", response_model=List[EventoOut])
def list_eventos(
    mes: Optional[str] = None,
    turma_id: Optional[int] = None,
    tipo: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    escola_id = _current_school_id(current_user)
    q = db.query(Evento)
    if escola_id:
        q = q.filter(Evento.escola_id == escola_id)
    else:
        q = q.filter(Evento.escola_id == None)
    if mes:
        q = q.filter(Evento.data_inicio.like(f"{mes}%"))
    if turma_id:
        q = q.filter((Evento.turma_id == turma_id) | (Evento.turma_id == None))
    if tipo:
        q = q.filter(Evento.tipo == tipo)
    return q.order_by(Evento.data_inicio, Evento.id).all()


@router.post("/", response_model=EventoOut)
def create_evento(
    body: EventoCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    evento = Evento(**body.model_dump(), criado_por=current_user.id, escola_id=_current_school_id(current_user))
    db.add(evento)
    db.commit()
    db.refresh(evento)
    return evento


@router.post("/sync-seed")
async def sync_seed_calendar(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("admin", "diretor", "coordenador", "aluno", "responsavel")),
):
    from services.seed_calendar import get_seed_events

    eventos, fonte = await get_seed_events()

    escola_id = _current_school_id(current_user)
    q = db.query(Evento).filter(Evento.descricao == _SEED_MARKER)
    if escola_id:
        q = q.filter(Evento.escola_id == escola_id)
    else:
        q = q.filter(Evento.escola_id == None)
    q.delete(synchronize_session=False)

    for ev in eventos:
        db.add(Evento(
            titulo=ev["titulo"],
            descricao=_SEED_MARKER,
            tipo=ev["tipo"],
            cor=ev["cor"],
            data_inicio=ev["data_inicio"],
            data_fim=ev.get("data_fim"),
            criado_por=current_user.id,
            escola_id=escola_id,
        ))

    db.commit()
    return {"importados": len(eventos), "fonte": fonte}


@router.put("/{evento_id:int}", response_model=EventoOut)
def update_evento(
    evento_id: int,
    body: EventoCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    escola_id = _current_school_id(current_user)
    q = db.query(Evento).filter(Evento.id == evento_id)
    if escola_id:
        q = q.filter(Evento.escola_id == escola_id)
    else:
        q = q.filter(Evento.escola_id == None)
    ev = q.first()
    if not ev:
        raise HTTPException(404, "Evento nao encontrado")
    for k, v in body.model_dump().items():
        setattr(ev, k, v)
    db.commit()
    db.refresh(ev)
    return ev


@router.delete("/{evento_id:int}")
def delete_evento(
    evento_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor", "admin")),
):
    escola_id = _current_school_id(current_user)
    q = db.query(Evento).filter(Evento.id == evento_id)
    if escola_id:
        q = q.filter(Evento.escola_id == escola_id)
    else:
        q = q.filter(Evento.escola_id == None)
    ev = q.first()
    if not ev:
        raise HTTPException(404, "Evento nao encontrado")
    db.delete(ev)
    db.commit()
    return {"message": "Evento removido"}
