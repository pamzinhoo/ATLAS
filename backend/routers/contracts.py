import re
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from database import get_db
from models.models import Auditoria, ContractLead, Usuario
from schemas.schemas import ContractLeadPublicCreate, ContractLeadStatusUpdate
from utils.security import require_perfil, clamp_pagination

router = APIRouter(tags=["Contracts"])
admin_only = require_perfil("admin")
ALLOWED_STATUS = {"novo", "em_contato", "reuniao_marcada", "proposta_enviada", "em_implantacao", "ativo", "perdido", "em análise", "contatado", "fechado", "recusado"}
EMAIL_RE = re.compile(r"^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$", re.IGNORECASE)
RECUSADO_EXPIRA_DIAS = 5


def _visible_leads_query(db: Session):
    """Esconde contratos recusados ha mais de RECUSADO_EXPIRA_DIAS dias."""
    limite = datetime.utcnow() - timedelta(days=RECUSADO_EXPIRA_DIAS)
    return db.query(ContractLead).filter(
        or_(
            ContractLead.status != "recusado",
            func.coalesce(ContractLead.updated_at, ContractLead.created_at) >= limite,
        )
    )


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
    aliases = {
        "em analise": "em análise",
        "em contato": "em_contato",
        "reuniao marcada": "reuniao_marcada",
        "reunião marcada": "reuniao_marcada",
        "proposta enviada": "proposta_enviada",
        "em implantacao": "em_implantacao",
        "em implantação": "em_implantacao",
    }
    return aliases.get(status, status)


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
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    _: Usuario = Depends(admin_only),
):
    limit, offset = clamp_pagination(limit, offset, 200)
    q = _visible_leads_query(db)
    if status:
        q = q.filter(ContractLead.status == _clean_status(status))
    leads = q.order_by(ContractLead.created_at.desc(), ContractLead.id.desc()).offset(offset).limit(limit).all()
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


@router.delete("/admin/{lead_id}")
def delete_contract_lead(
    lead_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(admin_only),
):
    lead = db.query(ContractLead).filter(ContractLead.id == lead_id).first()
    if not lead:
        raise HTTPException(404, "Solicitacao nao encontrada")

    db.add(Auditoria(
        usuario_id=current_user.id,
        acao="delete_contract_lead",
        tabela_afetada="contract_leads",
        registro_id=lead.id,
        dados_anteriores={"nome": lead.nome, "escola": lead.escola, "status": lead.status},
    ))
    db.delete(lead)
    db.commit()
    return {"success": True, "message": "Solicitacao excluida com sucesso."}
