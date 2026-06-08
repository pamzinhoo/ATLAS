from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional

from database import get_db
from models.models import CronogramaAula, Turma, Usuario
from schemas.schemas import CronogramaAulaOut, CronogramaSave
from utils.security import get_current_user, require_perfil

router = APIRouter(tags=["Cronograma"])


@router.get("/", response_model=List[CronogramaAulaOut])
def list_cronograma(
    ano_letivo: int,
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(CronogramaAula).filter(CronogramaAula.ano_letivo == ano_letivo)
    if current_user.escola_id:
        q = q.filter(CronogramaAula.escola_id == current_user.escola_id)
    if turma_id:
        q = q.filter(CronogramaAula.turma_id == turma_id)
    else:
        q = q.filter(CronogramaAula.turma_id == None)
    return q.order_by(CronogramaAula.dia_semana, CronogramaAula.aula).all()


@router.put("/", response_model=List[CronogramaAulaOut])
def save_cronograma(
    body: CronogramaSave,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor", "admin")),
):
    turma = None
    if body.turma_id:
        turma_q = db.query(Turma).filter(Turma.id == body.turma_id, Turma.ativo == True)
        if current_user.escola_id:
            turma_q = turma_q.filter(Turma.escola_id == current_user.escola_id)
        turma = turma_q.first()
    if body.turma_id and not turma:
        raise HTTPException(404, "Turma nao encontrada")
    if body.ano_letivo < 2020 or body.ano_letivo > 2035:
        raise HTTPException(400, "Ano letivo invalido")

    delete_q = db.query(CronogramaAula).filter(
        CronogramaAula.ano_letivo == body.ano_letivo,
        CronogramaAula.turma_id == body.turma_id,
    )
    if current_user.escola_id:
        delete_q = delete_q.filter(CronogramaAula.escola_id == current_user.escola_id)
    delete_q.delete(synchronize_session=False)

    saved = []
    for item in body.aulas:
        if item.dia_semana < 0 or item.dia_semana > 6 or item.aula < 0 or item.aula > 12:
            raise HTTPException(400, "Dia ou aula invalido")
        aula = CronogramaAula(
            escola_id=current_user.escola_id,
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
