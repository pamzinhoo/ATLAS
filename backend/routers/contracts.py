import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models.models import Auditoria, ContractLead, Usuario
from schemas.schemas import ContractLeadPublicCreate, ContractLeadStatusUpdate
from utils.security import require_perfil

router = APIRouter(tags=["Contracts"])
admin_only = require_perfil("admin")
ALLOWED_STATUS = {"novo", "em análise", "contatado", "fechado", "recusado"}
EMAIL_RE = re.compile(r"^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$", re.IGNORECASE)


def _clean_text(value: str | None, max_len: int, required: bool = False) -> str | None:
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    text = text.replace("<", "").replace(">", "")
    if required and not text:
        raise HTTPException(400, "Campos obrigatorios nao informados")
    if len(text) > max_len:
        raise HTTPException(400, "Um ou mais campos excedem o limite permitido")
    return text or None


def _clean_phone(value: str) -> str:
    telefone = _clean_text(value, 20, required=True) or ""
    digits = re.sub(r"\D", "", telefone)
    if len(digits) < 10 or len(digits) > 11:
        raise HTTPException(400, "Telefone invalido")
    return telefone


def _clean_email(value: str) -> str:
    email = (_clean_text(value, 200, required=True) or "").lower()
    if not EMAIL_RE.fullmatch(email):
        raise HTTPException(400, "Email invalido")
    return email


def _clean_status(value: str) -> str:
    status = (_clean_text(value, 20, required=True) or "").lower()
    if status == "em analise":
        return "em análise"
    return status


def _create_contract_lead(body: ContractLeadPublicCreate, db: Session):
    quantidade_alunos = body.quantidade_alunos
    if quantidade_alunos is not None and quantidade_alunos < 0:
        raise HTTPException(400, "Quantidade de alunos invalida")

    lead = ContractLead(
        nome=_clean_text(body.nome, 200, required=True),
        cargo=_clean_text(body.cargo, 120, required=True),
        escola=_clean_text(body.escola, 200, required=True),
        email=_clean_email(body.email),
        telefone=_clean_phone(body.telefone),
        tipo_escola=_clean_text(body.tipo_escola, 100, required=True),
        plano_interesse=_clean_text(body.plano_interesse, 80, required=True),
        quantidade_alunos=quantidade_alunos,
        mensagem=_clean_text(body.mensagem, 2000),
        status="novo",
    )
    db.add(lead)
    db.commit()
    return {
        "success": True,
        "message": "Solicitacao recebida com sucesso.",
    }


@router.post("/")
def create_contract_lead(body: ContractLeadPublicCreate, db: Session = Depends(get_db)):
    return _create_contract_lead(body, db)


@router.post("/public")
def create_contract_lead_public(body: ContractLeadPublicCreate, db: Session = Depends(get_db)):
    return _create_contract_lead(body, db)


@router.get("/admin")
def list_contract_leads(
    db: Session = Depends(get_db),
    _: Usuario = Depends(admin_only),
):
    leads = db.query(ContractLead).order_by(ContractLead.created_at.desc(), ContractLead.id.desc()).all()
    return [
        {
            "id": lead.id,
            "nome": lead.nome,
            "cargo": lead.cargo,
            "escola": lead.escola,
            "email": lead.email,
            "telefone": lead.telefone,
            "tipo_escola": lead.tipo_escola,
            "plano_interesse": lead.plano_interesse,
            "quantidade_alunos": lead.quantidade_alunos,
            "mensagem": lead.mensagem,
            "status": lead.status,
            "created_at": lead.created_at,
            "updated_at": lead.updated_at,
        }
        for lead in leads
    ]


@router.patch("/admin/{lead_id}/status")
def update_contract_lead_status(
    lead_id: int,
    body: ContractLeadStatusUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(admin_only),
):
    status = _clean_status(body.status)
    if status not in ALLOWED_STATUS:
        raise HTTPException(400, "Status invalido")

    lead = db.query(ContractLead).filter(ContractLead.id == lead_id).first()
    if not lead:
        raise HTTPException(404, "Solicitacao nao encontrada")

    lead.status = status
    db.add(Auditoria(
        usuario_id=current_user.id,
        acao="update_contract_lead_status",
        tabela_afetada="contract_leads",
        registro_id=lead.id,
        dados_novos={"status": status},
    ))
    db.commit()
    return {"success": True, "message": "Status atualizado com sucesso."}
