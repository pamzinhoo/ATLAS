from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from database import get_db
from models.models import Laboratorio, Reserva, Usuario, Professor
from schemas.schemas import LaboratorioCreate, LaboratorioOut, ReservaCreate, ReservaOut
from utils.security import get_current_user, require_perfil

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
def list_labs(db: Session = Depends(get_db), _=Depends(get_current_user)):
    ensure_default_labs(db)
    return db.query(Laboratorio).filter(Laboratorio.ativo == True).all()


@router.post("/", response_model=LaboratorioOut)
def create_lab(
    body: LaboratorioCreate,
    db: Session = Depends(get_db),
    _=Depends(require_perfil("admin", "diretor", "coordenador")),
):
    lab = Laboratorio(**body.model_dump())
    db.add(lab)
    db.commit()
    db.refresh(lab)
    return lab


@router.get("/reservas", response_model=List[ReservaOut])
def list_reservas(
    laboratorio_id: Optional[int] = None,
    data: Optional[str] = None,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    q = db.query(Reserva)
    if laboratorio_id:
        q = q.filter(Reserva.laboratorio_id == laboratorio_id)
    if data:
        q = q.filter(Reserva.data == data)
    return q.order_by(Reserva.data, Reserva.horario_inicio).all()


@router.post("/reservas", response_model=ReservaOut)
def create_reserva(
    body: ReservaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    prof = ensure_reservation_profile(db, current_user)

    conflict = db.query(Reserva).filter(
        Reserva.laboratorio_id == body.laboratorio_id,
        Reserva.data == body.data,
        Reserva.status == "confirmada",
        Reserva.horario_inicio < body.horario_fim,
        Reserva.horario_fim > body.horario_inicio,
    ).first()
    if conflict:
        raise HTTPException(400, "Conflito de horário. Laboratório já reservado neste período.")

    reserva = Reserva(**body.model_dump(), professor_id=prof.id)
    db.add(reserva)
    db.commit()
    db.refresh(reserva)
    return reserva


@router.delete("/reservas/{reserva_id}")
def cancel_reserva(
    reserva_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    reserva = db.query(Reserva).filter(Reserva.id == reserva_id).first()
    if not reserva:
        raise HTTPException(404, "Reserva não encontrada")
    reserva.status = "cancelada"
    db.commit()
    return {"message": "Reserva cancelada"}
