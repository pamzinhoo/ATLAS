from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session
from typing import List, Optional
from database import get_db
from models.models import Laboratorio, Reserva, Usuario, Professor
from schemas.schemas import LaboratorioCreate, LaboratorioOut, ReservaCreate, ReservaOut
from utils.security import get_current_user, normalizar_escola_id_usuario, require_perfil

DEFAULT_LABS = [
    {
        "nome": "Laboratorio de Informatica",
        "tipo": "informatica",
        "capacidade": 30,
        "descricao": "Computadores para aulas, pesquisas e atividades digitais.",
    },
    {
        "nome": "Laboratorio de Ciencias",
        "tipo": "ciencias",
        "capacidade": 24,
        "descricao": "Espaco para experimentos de fisica, quimica e biologia.",
    },
    {
        "nome": "Laboratorio de Notebooks",
        "tipo": "notebooks",
        "capacidade": 30,
        "descricao": "Carrinho de notebooks para aulas moveis e atividades digitais.",
    },
    {
        "nome": "Laboratorio de Tablets",
        "tipo": "tablets",
        "capacidade": 30,
        "descricao": "Tablets para atividades interativas, leitura e pesquisas orientadas.",
    },
    {
        "nome": "Quadra Poliesportiva",
        "tipo": "quadra",
        "capacidade": 80,
        "descricao": "Espaco para aulas praticas, treinos e atividades esportivas.",
    },
]


def ensure_default_labs(db: Session):
    for item in DEFAULT_LABS:
        exists = db.query(Laboratorio).filter(Laboratorio.nome == item["nome"]).first()
        if not exists:
            db.add(Laboratorio(**item))
    db.commit()


def ensure_reservation_profile(db: Session, user: Usuario) -> Professor:
    if user.professor:
        return user.professor
    registro = f"GESTOR{user.id:04d}"
    prof = db.query(Professor).filter(Professor.registro == registro).first()
    if prof:
        return prof
    prof = Professor(usuario_id=user.id, registro=registro, formacao="Gestao escolar")
    db.add(prof)
    db.flush()
    return prof

router = APIRouter(tags=["Laboratórios"])


@router.get("/", response_model=List[LaboratorioOut])
def list_labs(db: Session = Depends(get_db), current_user: Usuario = Depends(get_current_user)):
    ensure_default_labs(db)
    q = db.query(Laboratorio).filter(Laboratorio.ativo == True)
    escola_id = normalizar_escola_id_usuario(current_user)
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    if escola_id is None:
        raise HTTPException(403, "Usuario sem escola vinculada")
    q = q.filter(or_(Laboratorio.escola_id.is_(None), Laboratorio.escola_id == escola_id))
    return q.all()


@router.post("/", response_model=LaboratorioOut)
def create_lab(
    body: LaboratorioCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("diretor", "coordenador")),
):
    escola_id = normalizar_escola_id_usuario(current_user)
    if escola_id is None:
        raise HTTPException(403, "Usuario sem escola vinculada")
    lab = Laboratorio(**body.model_dump(), escola_id=escola_id)
    db.add(lab)
    db.commit()
    db.refresh(lab)
    return lab


@router.get("/reservas", response_model=List[ReservaOut])
def list_reservas(
    laboratorio_id: Optional[int] = None,
    data: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    perfil = current_user.perfil.value
    if perfil not in {"professor", "coordenador", "diretor"}:
        raise HTTPException(403, "Acesso negado para este perfil")
    q = db.query(Reserva).join(Reserva.professor).join(Professor.usuario)
    escola_id = normalizar_escola_id_usuario(current_user)
    if escola_id is None:
        raise HTTPException(403, "Usuario sem escola vinculada")
    q = q.filter(Usuario.escola_id == escola_id)
    if perfil == "professor":
        if not current_user.professor:
            raise HTTPException(403, "Acesso negado")
        q = q.filter(Reserva.professor_id == current_user.professor.id)
    if laboratorio_id:
        q = q.filter(Reserva.laboratorio_id == laboratorio_id)
    if data:
        q = q.filter(Reserva.data == data)
    reservas = q.order_by(Reserva.data, Reserva.horario_inicio).all()
    return [reserva_to_out(r) for r in reservas]


@router.post("/reservas", response_model=ReservaOut)
def create_reserva(
    body: ReservaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
):
    prof = ensure_reservation_profile(db, current_user)
    lab = db.query(Laboratorio).filter(Laboratorio.id == body.laboratorio_id, Laboratorio.ativo == True).first()
    if not lab:
        raise HTTPException(404, "Espaco reservavel nao encontrado")
    escola_id = normalizar_escola_id_usuario(current_user)
    if escola_id is None:
        raise HTTPException(403, "Usuario sem escola vinculada")
    if lab.escola_id and lab.escola_id != escola_id:
        raise HTTPException(403, "Acesso negado para espaco de outra escola")

    conflict_q = db.query(Reserva).join(Reserva.professor).join(Professor.usuario).filter(
        Reserva.laboratorio_id == body.laboratorio_id,
        Reserva.data == body.data,
        Reserva.status == "confirmada",
        Reserva.horario_inicio < body.horario_fim,
        Reserva.horario_fim > body.horario_inicio,
    )
    conflict_q = conflict_q.filter(Usuario.escola_id == escola_id)
    conflict = conflict_q.first()
    if conflict:
        raise HTTPException(400, "Conflito de horário. Laboratório já reservado neste período.")

    reserva = Reserva(**body.model_dump(), professor_id=prof.id)
    db.add(reserva)
    db.commit()
    db.refresh(reserva)
    return reserva_to_out(reserva)


@router.delete("/reservas/{reserva_id}")
def cancel_reserva(
    reserva_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
):
    reserva = db.query(Reserva).filter(Reserva.id == reserva_id).first()
    if not reserva:
        raise HTTPException(404, "Reserva não encontrada")
    usuario = reserva.professor.usuario if reserva.professor and reserva.professor.usuario else None
    escola_id = normalizar_escola_id_usuario(current_user)
    if escola_id is None:
        raise HTTPException(403, "Usuario sem escola vinculada")
    if not usuario or usuario.escola_id != escola_id:
        raise HTTPException(403, "Acesso negado para reserva de outra escola")
    if current_user.perfil.value == "professor" and current_user.professor and reserva.professor_id != current_user.professor.id:
        raise HTTPException(403, "Acesso negado para cancelar reserva de outro usuario")
    reserva.status = "cancelada"
    db.commit()
    return {"message": "Reserva cancelada"}


def reserva_to_out(reserva: Reserva):
    usuario = reserva.professor.usuario if reserva.professor and reserva.professor.usuario else None
    return {
        "id": reserva.id,
        "laboratorio_id": reserva.laboratorio_id,
        "data": reserva.data,
        "horario_inicio": reserva.horario_inicio,
        "horario_fim": reserva.horario_fim,
        "turma_id": reserva.turma_id,
        "objetivo": reserva.objetivo,
        "professor_id": reserva.professor_id,
        "solicitante_nome": usuario.nome if usuario else None,
        "solicitante_perfil": usuario.perfil.value if usuario and hasattr(usuario.perfil, "value") else (usuario.perfil if usuario else None),
        "status": reserva.status,
        "created_at": reserva.created_at,
    }
