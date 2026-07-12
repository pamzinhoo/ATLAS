from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional

from database import get_db
from models.models import CronogramaAula, Professor, Turma, Usuario
from schemas.schemas import CronogramaAulaOut, CronogramaSave
from utils.security import block_support_mode, get_current_user, normalizar_escola_id_usuario, require_perfil

router = APIRouter(tags=["Cronograma"])


def _school_id(current_user: Usuario) -> int:
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    escola_id = normalizar_escola_id_usuario(current_user)
    if not escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return escola_id


def _linked_turma_id(current_user: Usuario) -> Optional[int]:
    if current_user.perfil.value == "aluno":
        return current_user.aluno.turma_id if current_user.aluno and current_user.aluno.turma_id else None
    if current_user.perfil.value == "responsavel":
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        return aluno.turma_id if aluno and aluno.turma_id else None
    return None


@router.get("/", response_model=List[CronogramaAulaOut])
def list_cronograma(
    ano_letivo: int,
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    escola_id = _school_id(current_user)
    if current_user.perfil.value in {"aluno", "responsavel"}:
        linked_turma_id = _linked_turma_id(current_user)
        if not linked_turma_id:
            raise HTTPException(403, "Usuario sem turma vinculada")
        if turma_id and turma_id != linked_turma_id:
            raise HTTPException(403, "Acesso negado para esta turma")
        turma_id = linked_turma_id

    q = db.query(CronogramaAula).filter(
        CronogramaAula.ano_letivo == ano_letivo,
        CronogramaAula.escola_id == escola_id,
    )
    if turma_id:
        turma = db.query(Turma).filter(Turma.id == turma_id, Turma.ativo == True).first()
        if not turma or turma.escola_id != escola_id:
            raise HTTPException(403, "Turma fora da escola vinculada")
        if current_user.perfil.value == "professor":
            if not current_user.professor:
                raise HTTPException(403, "Professor sem vinculo")
            turma_ids = {d.turma_id for d in current_user.professor.disciplinas if d.ativo and d.turma_id}
            if turma_id not in turma_ids:
                raise HTTPException(403, "Acesso negado para esta turma")
        q = q.filter(CronogramaAula.turma_id == turma_id)
    else:
        q = q.filter(CronogramaAula.turma_id == None)
    return q.order_by(CronogramaAula.dia_semana, CronogramaAula.aula).all()


@router.put("/", response_model=List[CronogramaAulaOut])
def save_cronograma(
    body: CronogramaSave,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    escola_id = _school_id(current_user)
    turma = None
    if body.turma_id:
        turma = db.query(Turma).filter(
            Turma.id == body.turma_id,
            Turma.ativo == True,
            Turma.escola_id == escola_id,
        ).first()
    if body.turma_id and not turma:
        raise HTTPException(404, "Turma nao encontrada")
    if body.ano_letivo < 2020 or body.ano_letivo > 2035:
        raise HTTPException(400, "Ano letivo invalido")

    delete_q = db.query(CronogramaAula).filter(
        CronogramaAula.ano_letivo == body.ano_letivo,
        CronogramaAula.turma_id == body.turma_id,
    )
    delete_q = delete_q.filter(CronogramaAula.escola_id == escola_id)
    delete_q.delete(synchronize_session=False)

    saved = []
    for item in body.aulas:
        if item.dia_semana < 0 or item.dia_semana > 6 or item.aula < 0 or item.aula > 12:
            raise HTTPException(400, "Dia ou aula invalido")
        if item.professor_id:
            professor = db.query(Professor).filter(Professor.id == item.professor_id).first()
            if not professor or not professor.usuario or professor.usuario.escola_id != escola_id:
                raise HTTPException(403, "Professor fora da escola vinculada")
        aula = CronogramaAula(
            escola_id=escola_id,
            turma_id=body.turma_id,
            ano_letivo=body.ano_letivo,
            dia_semana=item.dia_semana,
            aula=item.aula,
            horario=item.horario,
            disciplina=(item.disciplina or "").strip() or None,
            professor_id=item.professor_id,
            criado_por=current_user.id,
        )
        db.add(aula)
        saved.append(aula)
    db.commit()
    for aula in saved:
        db.refresh(aula)
    return saved
