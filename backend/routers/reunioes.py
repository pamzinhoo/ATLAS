from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
from database import get_db
from models.models import SlotReuniao, AgendamentoReuniao, Responsavel, Notificacao, Usuario
from utils.security import get_current_user, require_perfil

router = APIRouter(tags=["Reuniões"])


@router.get("/slots")
def list_slots(
    professor_id: Optional[int] = None,
    apenas_disponiveis: bool = False,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(SlotReuniao)
    if current_user.escola_id:
        q = q.filter(SlotReuniao.escola_id == current_user.escola_id)
    if professor_id:
        q = q.filter(SlotReuniao.professor_id == professor_id)
    if current_user.perfil.value == "professor" and current_user.professor:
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
        if s.agendamento:
            a = s.agendamento
            entry["agendamento"] = {
                "id": a.id, "motivo": a.motivo, "status": a.status,
                "responsavel_id": a.responsavel_id,
                "responsavel_nome": a.responsavel.usuario.nome if a.responsavel and a.responsavel.usuario else None,
                "aluno_nome": a.aluno.usuario.nome if a.aluno and a.aluno.usuario else None,
            }
        result.append(entry)
    return result


@router.post("/slots")
def create_slot(
    data: str,
    horario: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    if not current_user.professor:
        raise HTTPException(400, "Apenas professores podem criar slots")
    slot = SlotReuniao(
        professor_id=current_user.professor.id,
        escola_id=current_user.escola_id,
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
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    slot = db.query(SlotReuniao).filter(SlotReuniao.id == slot_id).first()
    if not slot:
        raise HTTPException(404, "Slot não encontrado")
    if slot.agendamento:
        raise HTTPException(400, "Slot já agendado, cancele o agendamento primeiro")
    db.delete(slot)
    db.commit()
    return {"ok": True}


@router.post("/agendar/{slot_id}")
def agendar_reuniao(
    slot_id: int,
    motivo: str = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("responsavel")),
):
    slot = db.query(SlotReuniao).filter(SlotReuniao.id == slot_id).first()
    if not slot:
        raise HTTPException(404, "Slot não encontrado")
    if not slot.disponivel:
        raise HTTPException(400, "Horário não disponível")
    if not current_user.responsavel:
        raise HTTPException(403, "Perfil de responsável não encontrado")

    aluno_id = current_user.responsavel.aluno_id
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
        db.add(Notificacao(
            usuario_id=prof_usuario_id,
            titulo="Reunião Agendada",
            mensagem=f"{resp_nome} agendou reunião para {slot.data} às {slot.horario}. Motivo: {motivo or 'Não informado'}",
            tipo="reuniao",
        ))
    db.commit()
    db.refresh(agendamento)
    return {"id": agendamento.id, "status": agendamento.status}


@router.put("/agendamentos/{agendamento_id}/cancelar")
def cancelar_agendamento(
    agendamento_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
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
    elif perfil not in ("coordenador", "diretor", "admin"):
        raise HTTPException(403, "Sem permissão")
    else:
        # coordenador/diretor/admin: valida escola
        slot = ag.slot
        if current_user.escola_id and slot and slot.escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado: agendamento de outra escola")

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
        ags = [s.agendamento for s in slots if s.agendamento]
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
