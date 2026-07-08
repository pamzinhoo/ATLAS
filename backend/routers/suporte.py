from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models.models import Auditoria, TicketSuporte, Usuario
from schemas.schemas import TicketSuporteCreate, TicketSuporteUpdate
from utils.security import block_support_mode, get_current_user, require_perfil, clamp_pagination

router = APIRouter(tags=["Suporte"])


def _normalize_school_id(current_user: Usuario):
    if current_user.escola_id:
        return current_user.escola_id
    if current_user.aluno and current_user.aluno.usuario:
        return current_user.aluno.usuario.escola_id
    if current_user.responsavel and current_user.responsavel.aluno and current_user.responsavel.aluno.usuario:
        return current_user.responsavel.aluno.usuario.escola_id
    return None


def _build_protocol(prefix: str, identifier: int) -> str:
    return f"{prefix}-{datetime.utcnow().strftime('%Y%m%d')}-{identifier:05d}"


@router.post("/tickets")
def criar_ticket(
    body: TicketSuporteCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
    _: Usuario = Depends(block_support_mode),
):
    titulo = (body.titulo or "").strip()
    categoria = (body.categoria or "").strip()
    descricao = (body.descricao or "").strip()
    prioridade = (body.prioridade or "media").strip().lower()
    if prioridade not in {"baixa", "media", "alta", "urgente"}:
        raise HTTPException(400, "Prioridade invalida")
    if not titulo or not categoria or len(descricao) < 10:
        raise HTTPException(400, "Titulo, categoria e descricao valida sao obrigatorios")
    escola_id = _normalize_school_id(current_user)
    if current_user.perfil.value != "admin" and not escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")

    ticket = TicketSuporte(
        protocolo="tmp",
        escola_id=escola_id,
        criador_id=current_user.id,
        titulo=titulo,
        categoria=categoria,
        descricao=descricao,
        prioridade=prioridade,
        status="aberto",
        pessoal=bool(body.pessoal),
    )
    db.add(ticket)
    db.flush()
    ticket.protocolo = _build_protocol("SUP", ticket.id)
    db.add(Auditoria(
        escola_id=ticket.escola_id,
        usuario_id=current_user.id,
        acao="ticket_suporte_criado",
        tabela_afetada="tickets_suporte",
        registro_id=ticket.id,
        dados_novos={"protocolo": ticket.protocolo, "titulo": titulo, "categoria": categoria},
    ))
    db.commit()
    db.refresh(ticket)
    return {
        "id": ticket.id,
        "protocolo": ticket.protocolo,
        "status": ticket.status,
        "message": "Ticket criado com sucesso",
    }


@router.get("/tickets")
def listar_tickets(
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(TicketSuporte).order_by(TicketSuporte.created_at.desc())
    perfil = current_user.perfil.value
    escola_id = _normalize_school_id(current_user)

    if perfil == "admin":
        if status:
            q = q.filter(TicketSuporte.status == status)
    elif perfil == "diretor":
        if not escola_id:
            raise HTTPException(403, "Usuario sem escola vinculada")
        # Tickets marcados como pessoais pelo criador nao sao administrativos/
        # escolares: diretor nao deve ver o conteudo, so o admin global e o
        # proprio criador.
        q = q.filter(
            TicketSuporte.escola_id == escola_id,
            TicketSuporte.status != "encerrado",
            TicketSuporte.pessoal.is_(False),
        )
    else:
        q = q.filter(TicketSuporte.criador_id == current_user.id, TicketSuporte.status != "encerrado")

    limit, offset = clamp_pagination(limit, offset, 200)
    tickets = q.offset(offset).limit(limit).all()
    return [
        {
            "id": item.id,
            "protocolo": item.protocolo,
            "titulo": item.titulo,
            "categoria": item.categoria,
            "descricao": item.descricao,
            "prioridade": item.prioridade,
            "status": item.status,
            "pessoal": bool(item.pessoal),
            "escola_id": item.escola_id if perfil == "admin" else None,
            "criador_id": item.criador_id if perfil == "admin" else None,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
            "resposta_admin": item.resposta_admin if perfil == "admin" else None,
        }
        for item in tickets
    ]


@router.put("/tickets/{ticket_id}")
def atualizar_ticket(
    ticket_id: int,
    body: TicketSuporteUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("admin")),
):
    ticket = db.query(TicketSuporte).filter(TicketSuporte.id == ticket_id).first()
    if not ticket:
        raise HTTPException(404, "Ticket nao encontrado")

    novo_status = (body.status or ticket.status).strip().lower()
    if novo_status not in {"aberto", "em_andamento", "respondido", "encerrado"}:
        raise HTTPException(400, "Status invalido")
    resposta = (body.resposta_admin or ticket.resposta_admin or "").strip() or None
    ticket.status = novo_status
    ticket.resposta_admin = resposta
    ticket.encerrado_em = datetime.utcnow() if novo_status == "encerrado" else None
    db.add(Auditoria(
        escola_id=ticket.escola_id,
        usuario_id=current_user.id,
        acao="ticket_suporte_atualizado",
        tabela_afetada="tickets_suporte",
        registro_id=ticket.id,
        dados_novos={"status": novo_status},
    ))
    db.commit()
    return {"message": "Ticket atualizado"}
