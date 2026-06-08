from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional

from database import get_db
from models.models import Aluno, Professor, Turma, Disciplina, Usuario
from schemas.schemas import DisciplinaCreate, DisciplinaOut, TurmaCreate, TurmaOut
from utils.security import require_perfil

router = APIRouter(tags=["Coordenador"])
coord_or_admin = require_perfil("coordenador", "diretor", "admin")


def _ensure_school_access(current_user: Usuario, escola_id: Optional[int]) -> None:
    if current_user.perfil.value != "admin" and current_user.escola_id:
        if escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado para outra escola")


@router.get("/turmas", response_model=List[TurmaOut])
def list_turmas(db: Session = Depends(get_db), current_user: Usuario = Depends(coord_or_admin)):
    q = db.query(Turma).filter(Turma.ativo == True)
    if current_user.perfil.value != "admin" and current_user.escola_id:
        q = q.filter(Turma.escola_id == current_user.escola_id)
    return q.order_by(Turma.nome).all()


@router.post("/turmas", response_model=TurmaOut)
def create_turma(
    body: TurmaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(coord_or_admin),
):
    turma = Turma(**body.model_dump(), escola_id=current_user.escola_id)
    db.add(turma)
    db.commit()
    db.refresh(turma)
    return turma


@router.delete("/turmas/{turma_id}")
def delete_turma(
    turma_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(coord_or_admin),
):
    turma = db.query(Turma).filter(Turma.id == turma_id, Turma.ativo == True).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    _ensure_school_access(current_user, turma.escola_id)
    turma.ativo = False
    db.commit()
    return {"message": "Turma removida"}


@router.get("/alunos")
def list_alunos(db: Session = Depends(get_db), current_user: Usuario = Depends(coord_or_admin)):
    q = db.query(Aluno).join(Usuario, Aluno.usuario_id == Usuario.id)
    if current_user.perfil.value != "admin" and current_user.escola_id:
        q = q.filter(Usuario.escola_id == current_user.escola_id)
    return [
        {
            "id": a.id,
            "nome": a.usuario.nome if a.usuario else f"Aluno {a.id}",
            "email": a.usuario.email if a.usuario else None,
            "matricula": a.matricula,
            "turma_id": a.turma_id,
            "turma_nome": a.turma.nome if a.turma else None,
        }
        for a in q.order_by(Usuario.nome).all()
        if a.usuario and a.usuario.ativo
    ]


@router.put("/alunos/{aluno_id}/turma")
def designar_aluno_turma(
    aluno_id: int,
    body: dict,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(coord_or_admin),
):
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno nao encontrado")
    turma_id = body.get("turma_id")
    if not turma_id:
        raise HTTPException(400, "Turma nao informada")
    turma = db.query(Turma).filter(Turma.id == turma_id, Turma.ativo == True).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    if current_user.perfil.value != "admin" and current_user.escola_id:
        aluno_escola_id = aluno.usuario.escola_id if aluno.usuario else None
        if aluno_escola_id and aluno_escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado para este aluno")
        if turma.escola_id and turma.escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado para esta turma")
    aluno.turma_id = turma.id
    db.commit()
    return {"message": "Aluno designado para a turma", "aluno_id": aluno.id, "turma_id": turma.id}


@router.get("/professores")
def list_professores(db: Session = Depends(get_db), current_user: Usuario = Depends(coord_or_admin)):
    q = db.query(Professor).join(Usuario, Professor.usuario_id == Usuario.id)
    if current_user.perfil.value != "admin" and current_user.escola_id:
        q = q.filter(Usuario.escola_id == current_user.escola_id)
    profs = q.order_by(Usuario.nome).all()
    return [
        {
            "id": p.id,
            "nome": p.usuario.nome,
            "email": p.usuario.email,
            "registro": p.registro,
            "formacao": p.formacao,
        }
        for p in profs
        if p.usuario and p.usuario.ativo
    ]


@router.get("/disciplinas")
def list_disciplinas(
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(coord_or_admin),
):
    q = db.query(Disciplina).filter(Disciplina.ativo == True)
    if current_user.perfil.value != "admin" and current_user.escola_id:
        q = q.join(Turma, Disciplina.turma_id == Turma.id).filter(Turma.escola_id == current_user.escola_id)
    if turma_id:
        q = q.filter(Disciplina.turma_id == turma_id)
    return [
        {
            "id": d.id,
            "nome": d.nome,
            "turma_id": d.turma_id,
            "turma_nome": d.turma.nome if d.turma else None,
            "professor_id": d.professor_id,
            "professor_nome": d.professor.usuario.nome if d.professor else None,
            "carga_horaria": d.carga_horaria,
        }
        for d in q.all()
    ]


@router.post("/disciplinas", response_model=DisciplinaOut)
def create_disciplina(
    body: DisciplinaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(coord_or_admin),
):
    turma = db.query(Turma).filter(Turma.id == body.turma_id, Turma.ativo == True).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    _ensure_school_access(current_user, turma.escola_id)

    disc = Disciplina(**body.model_dump())
    db.add(disc)
    db.commit()
    db.refresh(disc)
    return disc


@router.put("/disciplinas/{disc_id}/professor")
def atribuir_professor(
    disc_id: int,
    body: dict,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(coord_or_admin),
):
    disc = db.query(Disciplina).filter(Disciplina.id == disc_id).first()
    if not disc:
        raise HTTPException(404, "Disciplina nao encontrada")
    _ensure_school_access(current_user, disc.turma.escola_id if disc.turma else None)

    professor_id = body.get("professor_id")
    if professor_id is not None:
        prof = db.query(Professor).filter(Professor.id == professor_id).first()
        if not prof:
            raise HTTPException(404, "Professor nao encontrado")
        _ensure_school_access(current_user, prof.usuario.escola_id if prof.usuario else None)
    disc.professor_id = professor_id
    db.commit()
    return {"message": "Professor atribuido", "professor_id": disc.professor_id}


@router.delete("/disciplinas/{disc_id}")
def delete_disciplina(
    disc_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(coord_or_admin),
):
    disc = db.query(Disciplina).filter(Disciplina.id == disc_id).first()
    if not disc:
        raise HTTPException(404, "Disciplina nao encontrada")
    _ensure_school_access(current_user, disc.turma.escola_id if disc.turma else None)
    disc.ativo = False
    db.commit()
    return {"message": "Disciplina removida"}
