from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models.models import Disciplina, Evento, EventoTurma, Responsavel, Turma, Usuario
from schemas.schemas import EventoCreate, EventoOut
from utils.security import block_support_mode, get_current_user, require_perfil

_SEED_MARKER = "[SEED-PR]"

router = APIRouter(tags=["Calendario"])


def _current_school_id(current_user: Usuario) -> Optional[int]:
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    if current_user.escola_id:
        return current_user.escola_id
    if current_user.aluno and current_user.aluno.usuario:
        return current_user.aluno.usuario.escola_id
    if current_user.responsavel and current_user.responsavel.aluno and current_user.responsavel.aluno.usuario:
        return current_user.responsavel.aluno.usuario.escola_id
    raise HTTPException(403, "Usuario sem escola vinculada")


def _user_turma_ids(db: Session, current_user: Usuario) -> list[int]:
    perfil = current_user.perfil.value
    if perfil == "aluno":
        return [current_user.aluno.turma_id] if current_user.aluno and current_user.aluno.turma_id else []
    if perfil == "responsavel":
        aluno_id = current_user.responsavel.aluno_id if current_user.responsavel else None
        if not aluno_id:
            return []
        aluno = current_user.responsavel.aluno
        return [aluno.turma_id] if aluno and aluno.turma_id else []
    if perfil == "professor":
        professor = current_user.professor
        if not professor:
            return []
        rows = (
            db.query(Disciplina.turma_id)
            .filter(Disciplina.professor_id == professor.id, Disciplina.ativo == True)
            .distinct()
            .all()
        )
        return [row[0] for row in rows if row[0]]
    return []


def _allowed_turmas_for_creator(db: Session, current_user: Usuario) -> list[Turma]:
    escola_id = _current_school_id(current_user)
    q = db.query(Turma).filter(Turma.ativo == True)
    if escola_id:
        q = q.filter(Turma.escola_id == escola_id)
    turmas = q.order_by(Turma.nome).all()
    if current_user.perfil.value != "professor":
        return turmas
    allowed_ids = set(_user_turma_ids(db, current_user))
    return [turma for turma in turmas if turma.id in allowed_ids]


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
    eventos = q.order_by(Evento.data_inicio, Evento.id).all()

    visible_turma_ids = set(_user_turma_ids(db, current_user))
    perfil = current_user.perfil.value
    filtrados = []
    for evento in eventos:
        alvo_ids = {item.turma_id for item in evento.turmas_alvo}
        if perfil in {"diretor", "coordenador"}:
            pass
        elif perfil in {"aluno", "responsavel", "professor"}:
            if evento.target_all or not alvo_ids:
                pass
            elif not visible_turma_ids.intersection(alvo_ids):
                continue
        if turma_id and alvo_ids and turma_id not in alvo_ids:
            continue
        filtrados.append(evento)
    return [
        {
            "id": evento.id,
            "titulo": evento.titulo,
            "descricao": evento.descricao,
            "tipo": evento.tipo,
            "cor": evento.cor,
            "data_inicio": evento.data_inicio,
            "data_fim": evento.data_fim,
            "turma_id": evento.turma_id,
            "disciplina_id": evento.disciplina_id,
            "turma_ids": [item.turma_id for item in evento.turmas_alvo],
            "target_all": bool(evento.target_all),
            "criado_por": evento.criado_por,
            "created_at": evento.created_at,
        }
        for evento in filtrados
    ]


@router.post("/", response_model=EventoOut)
def create_evento(
    body: EventoCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    allowed_turmas = _allowed_turmas_for_creator(db, current_user)
    allowed_ids = {turma.id for turma in allowed_turmas}
    turma_ids = list(dict.fromkeys([tid for tid in body.turma_ids if tid]))
    if body.turma_id and body.turma_id not in turma_ids:
        turma_ids.insert(0, body.turma_id)

    if current_user.perfil.value == "professor":
        if body.target_all:
            raise HTTPException(403, "Professor nao pode enviar evento para todas as turmas")
        if not turma_ids:
            raise HTTPException(400, "Selecione ao menos uma turma")
        if any(tid not in allowed_ids for tid in turma_ids):
            raise HTTPException(403, "Professor so pode usar turmas vinculadas a ele")
    else:
        if not body.target_all and turma_ids and any(tid not in allowed_ids for tid in turma_ids):
            raise HTTPException(403, "Turma fora da escola vinculada")

    payload = body.model_dump(exclude={"turma_ids", "target_all"})
    evento = Evento(
        **payload,
        target_all=bool(body.target_all),
        criado_por=current_user.id,
        escola_id=_current_school_id(current_user),
    )
    db.add(evento)
    db.flush()
    for target_id in turma_ids:
        db.add(EventoTurma(evento_id=evento.id, turma_id=target_id))
    db.commit()
    db.refresh(evento)
    return {
        "id": evento.id,
        "titulo": evento.titulo,
        "descricao": evento.descricao,
        "tipo": evento.tipo,
        "cor": evento.cor,
        "data_inicio": evento.data_inicio,
        "data_fim": evento.data_fim,
        "turma_id": evento.turma_id,
        "disciplina_id": evento.disciplina_id,
        "turma_ids": turma_ids,
        "target_all": bool(evento.target_all),
        "criado_por": evento.criado_por,
        "created_at": evento.created_at,
    }


@router.get("/turmas-disponiveis")
def listar_turmas_disponiveis(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
):
    return [
        {"id": turma.id, "nome": turma.nome, "serie": turma.serie, "turno": turma.turno}
        for turma in _allowed_turmas_for_creator(db, current_user)
    ]


_SEED_RESUMOS = {
    "feriado": "Feriado no calendário oficial da SEED-PR.",
    "recesso": "Recesso escolar programado pela SEED-PR.",
    "ferias": "Período de férias escolares da rede estadual.",
    "ferias_2027": "Período de férias escolares da rede estadual.",
    "planejamento": "Dias de estudo e planejamento pedagógico, sem aula.",
    "trimestre": "Marco do calendário letivo definido pela SEED-PR.",
    "encerramento": "Marco do calendário letivo definido pela SEED-PR.",
    "conselho": "Conselho de classe e fechamento do ano letivo.",
}


@router.get("/seed-noticias")
async def listar_seed_noticias(current_user: Usuario = Depends(get_current_user)):
    from datetime import date
    from services.seed_calendar import get_seed_events

    eventos, fonte = await get_seed_events()
    hoje = date.today().isoformat()

    noticias = [
        {
            "titulo": ev["titulo"],
            "resumo": _SEED_RESUMOS.get(ev["tipo"], "Atualização do calendário escolar da SEED-PR."),
            "data_inicio": ev["data_inicio"],
            "data_fim": ev.get("data_fim"),
            "tipo": ev["tipo"],
            "encerrado": (ev.get("data_fim") or ev["data_inicio"]) < hoje,
        }
        for ev in eventos
    ]
    noticias.sort(key=lambda n: n["data_inicio"])
    return {"fonte": fonte, "items": noticias}


@router.post("/sync-seed")
async def sync_seed_calendar(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("diretor", "coordenador")),
    _: Usuario = Depends(block_support_mode),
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
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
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
    allowed_turmas = _allowed_turmas_for_creator(db, current_user)
    allowed_ids = {turma.id for turma in allowed_turmas}
    turma_ids = list(dict.fromkeys([tid for tid in body.turma_ids if tid]))
    if body.turma_id and body.turma_id not in turma_ids:
        turma_ids.insert(0, body.turma_id)
    if current_user.perfil.value == "professor":
        if body.target_all:
            raise HTTPException(403, "Professor nao pode enviar evento para todas as turmas")
        if any(tid not in allowed_ids for tid in turma_ids):
            raise HTTPException(403, "Professor so pode usar turmas vinculadas a ele")
    elif not body.target_all and turma_ids and any(tid not in allowed_ids for tid in turma_ids):
        raise HTTPException(403, "Turma fora da escola vinculada")

    for k, v in body.model_dump(exclude={"turma_ids"}).items():
        setattr(ev, k, v)
    ev.turmas_alvo.clear()
    db.flush()
    for target_id in turma_ids:
        db.add(EventoTurma(evento_id=ev.id, turma_id=target_id))
    db.commit()
    db.refresh(ev)
    return {
        "id": ev.id,
        "titulo": ev.titulo,
        "descricao": ev.descricao,
        "tipo": ev.tipo,
        "cor": ev.cor,
        "data_inicio": ev.data_inicio,
        "data_fim": ev.data_fim,
        "turma_id": ev.turma_id,
        "disciplina_id": ev.disciplina_id,
        "turma_ids": [item.turma_id for item in ev.turmas_alvo],
        "target_all": bool(ev.target_all),
        "criado_por": ev.criado_por,
        "created_at": ev.created_at,
    }


@router.delete("/{evento_id:int}")
def delete_evento(
    evento_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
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
