from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from typing import Optional
from database import get_db
from models.models import SlotReuniao, AgendamentoReuniao, Responsavel, Notificacao, Usuario
from services.notificacoes import criar_notificacao
from utils.security import block_support_mode, get_current_user, require_perfil

router = APIRouter(tags=["Reuniões"])


def _responsavel_school_id(current_user: Usuario) -> int:
    aluno = current_user.responsavel.aluno if current_user.responsavel else None
    escola_id = aluno.usuario.escola_id if aluno and aluno.usuario else None
    if not escola_id:
        raise HTTPException(403, "Responsavel sem aluno/escola vinculada")
    return escola_id


def _agendamento_ativo(slot: SlotReuniao):
    """Agendamento nao cancelado do slot (o mais recente), ou None.

    slot.agendamento (uselist=False) pega uma linha qualquer quando o slot ja
    teve um agendamento cancelado e outro confirmado depois.
    """
    ativos = [a for a in (slot.agendamentos or []) if a.status != "cancelado"]
    return ativos[-1] if ativos else None


def _staff_school_id(current_user: Usuario) -> int:
    if not current_user.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return current_user.escola_id


@router.get("/slots")
def list_slots(
    professor_id: Optional[int] = None,
    apenas_disponiveis: bool = False,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    perfil = current_user.perfil.value
    if perfil not in {"responsavel", "professor", "coordenador", "diretor"}:
        raise HTTPException(403, "Acesso negado para este perfil")
    q = db.query(SlotReuniao)
    escola_id = _responsavel_school_id(current_user) if perfil == "responsavel" else _staff_school_id(current_user)
    q = q.filter(SlotReuniao.escola_id == escola_id)
    if professor_id:
        q = q.filter(SlotReuniao.professor_id == professor_id)
    if perfil == "professor":
        if not current_user.professor:
            raise HTTPException(403, "Perfil de professor nao encontrado")
        q = q.filter(SlotReuniao.professor_id == current_user.professor.id)
    if apenas_disponiveis:
        q = q.filter(SlotReuniao.disponivel == True)

    slots = q.order_by(SlotReuniao.data, SlotReuniao.horario).all()
    result = []
    for s in slots:
        entry = {
            "id": s.id, "data": s.data, "horario": s.horario,
            "disponivel": s.disponivel,
            "professor_id": s.professor_id,
            "professor_nome": s.professor.usuario.nome if s.professor and s.professor.usuario else None,
        }
        ativo = _agendamento_ativo(s)
        if ativo and perfil != "responsavel":
            a = ativo
            entry["agendamento"] = {
                "id": a.id, "motivo": a.motivo, "status": a.status,
                "responsavel_id": a.responsavel_id,
                "responsavel_nome": a.responsavel.usuario.nome if a.responsavel and a.responsavel.usuario else None,
                "aluno_nome": a.aluno.usuario.nome if a.aluno and a.aluno.usuario else None,
            }
        elif ativo and current_user.responsavel and ativo.responsavel_id == current_user.responsavel.id:
            a = ativo
            entry["agendamento"] = {
                "id": a.id, "motivo": a.motivo, "status": a.status,
                "responsavel_id": a.responsavel_id,
                "responsavel_nome": current_user.nome,
                "aluno_nome": a.aluno.usuario.nome if a.aluno and a.aluno.usuario else None,
            }
        result.append(entry)
    return result


@router.post("/slots")
def create_slot(
    data: str,
    horario: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor")),
    _: Usuario = Depends(block_support_mode),
):
    if not current_user.professor:
        raise HTTPException(400, "Apenas professores podem criar slots")
    escola_id = _staff_school_id(current_user)
    slot = SlotReuniao(
        professor_id=current_user.professor.id,
        escola_id=escola_id,
        data=data, horario=horario,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return {"id": slot.id, "data": slot.data, "horario": slot.horario}


@router.delete("/slots/{slot_id}")
def delete_slot(
    slot_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    slot = db.query(SlotReuniao).filter(SlotReuniao.id == slot_id).first()
    if not slot:
        raise HTTPException(404, "Slot não encontrado")
    if current_user.perfil.value == "professor":
        if not current_user.professor or slot.professor_id != current_user.professor.id:
            raise HTTPException(403, "Acesso negado")
    elif slot.escola_id != _staff_school_id(current_user):
        raise HTTPException(403, "Acesso negado")
    if slot.agendamento:
        raise HTTPException(400, "Slot já agendado, cancele o agendamento primeiro")
    db.delete(slot)
    db.commit()
    return {"ok": True}


@router.post("/agendar/{slot_id}")
def agendar_reuniao(
    slot_id: int,
    motivo: Optional[str] = Query(None, max_length=500),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("responsavel")),
    _: Usuario = Depends(block_support_mode),
):
    slot = db.query(SlotReuniao).filter(SlotReuniao.id == slot_id).first()
    if not slot:
        raise HTTPException(404, "Slot não encontrado")
    if not slot.disponivel:
        raise HTTPException(400, "Horário não disponível")
    if not current_user.responsavel:
        raise HTTPException(403, "Perfil de responsável não encontrado")

    aluno_id = current_user.responsavel.aluno_id
    if not aluno_id:
        raise HTTPException(403, "Responsavel sem aluno vinculado")
    if slot.escola_id != _responsavel_school_id(current_user):
        raise HTTPException(403, "Acesso negado para outra escola")
    agendamento = AgendamentoReuniao(
        slot_id=slot_id,
        responsavel_id=current_user.responsavel.id,
        aluno_id=aluno_id,
        motivo=motivo,
    )
    slot.disponivel = False
    db.add(agendamento)

    # Notifica professor
    prof_usuario_id = slot.professor.usuario_id if slot.professor else None
    if prof_usuario_id:
        resp_nome = current_user.nome
        criar_notificacao(
            db,
            usuario_id=prof_usuario_id,
            titulo="Reunião Agendada",
            mensagem=f"{resp_nome} agendou reunião para {slot.data} às {slot.horario}. Motivo: {motivo or 'Não informado'}",
            tipo="reuniao",
            link="#reunioes",
        )
    try:
        db.commit()
    except IntegrityError:
        # Dois responsaveis agendaram o mesmo slot na mesma janela de corrida.
        db.rollback()
        raise HTTPException(409, "Horário não disponível. Outra pessoa acabou de agendar este slot.")
    db.refresh(agendamento)
    return {"id": agendamento.id, "status": agendamento.status}


@router.put("/agendamentos/{agendamento_id}/cancelar")
def cancelar_agendamento(
    agendamento_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    ag = db.query(AgendamentoReuniao).filter(AgendamentoReuniao.id == agendamento_id).first()
    if not ag:
        raise HTTPException(404, "Agendamento não encontrado")

    # V-09: valida dono/professor/escola antes de cancelar
    perfil = current_user.perfil.value
    if perfil == "responsavel":
        if not current_user.responsavel or ag.responsavel_id != current_user.responsavel.id:
            raise HTTPException(403, "Sem permissão para cancelar este agendamento")
    elif perfil == "professor":
        slot = ag.slot
        if not slot or not current_user.professor or slot.professor_id != current_user.professor.id:
            raise HTTPException(403, "Sem permissão para cancelar este agendamento")
    elif perfil not in ("coordenador", "diretor"):
        raise HTTPException(403, "Sem permissão")
    else:
        # coordenador/diretor: valida escola
        slot = ag.slot
        if not slot or slot.escola_id != _staff_school_id(current_user):
            raise HTTPException(403, "Acesso negado: agendamento de outra escola")

    if ag.status == "cancelado":
        # Ja cancelado: nao mexe no slot (ele pode ter sido reagendado por
        # outra pessoa; liberar aqui deixaria um slot ocupado como "livre").
        return {"ok": True}
    ag.status = "cancelado"
    ag.slot.disponivel = True
    db.commit()
    return {"ok": True}


@router.get("/meus-agendamentos")
def meus_agendamentos(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    if current_user.perfil.value == "responsavel" and current_user.responsavel:
        ags = db.query(AgendamentoReuniao).filter(
            AgendamentoReuniao.responsavel_id == current_user.responsavel.id
        ).all()
    elif current_user.perfil.value == "professor" and current_user.professor:
        slots = db.query(SlotReuniao).filter(
            SlotReuniao.professor_id == current_user.professor.id
        ).all()
        ags = [a for a in (_agendamento_ativo(s) for s in slots) if a]
    else:
        ags = []

    return [{
        "id": a.id, "status": a.status, "motivo": a.motivo,
        "data": a.slot.data if a.slot else None,
        "horario": a.slot.horario if a.slot else None,
        "professor_nome": a.slot.professor.usuario.nome if a.slot and a.slot.professor and a.slot.professor.usuario else None,
        "responsavel_nome": a.responsavel.usuario.nome if a.responsavel and a.responsavel.usuario else None,
        "aluno_nome": a.aluno.usuario.nome if a.aluno and a.aluno.usuario else None,
    } for a in ags]
