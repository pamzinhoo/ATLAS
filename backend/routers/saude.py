from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models.models import Auditoria, ChamadoSaude, Usuario
from schemas.schemas import ChamadoSaudeCreate
from utils.security import get_current_user, require_perfil, clamp_pagination

router = APIRouter(tags=["Saude"])


def _normalize_school_id(current_user: Usuario):
    if current_user.escola_id:
        return current_user.escola_id
    if current_user.aluno and current_user.aluno.usuario:
        return current_user.aluno.usuario.escola_id
    if current_user.responsavel and current_user.responsavel.aluno and current_user.responsavel.aluno.usuario:
        return current_user.responsavel.aluno.usuario.escola_id
    return None


def _protocol(identifier: int) -> str:
    return f"SAU-{datetime.utcnow().strftime('%Y%m%d')}-{identifier:05d}"


@router.post("/chamados")
def criar_chamado_saude(
    body: ChamadoSaudeCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("aluno", "responsavel")),
):
    categoria = (body.categoria or "acolhimento").strip().lower()
    descricao = (body.descricao or "").strip()
    if len(descricao) < 10:
        raise HTTPException(400, "Descreva brevemente o motivo do atendimento.")

    chamado = ChamadoSaude(
        protocolo="tmp",
        escola_id=_normalize_school_id(current_user),
        solicitante_id=current_user.id,
        categoria=categoria,
        descricao=descricao,
        status="pendente",
    )
    db.add(chamado)
    db.flush()
    chamado.protocolo = _protocol(chamado.id)
    db.add(Auditoria(
        escola_id=chamado.escola_id,
        usuario_id=current_user.id,
        acao="chamado_saude_criado",
        tabela_afetada="chamados_saude",
        registro_id=chamado.id,
        dados_novos={"protocolo": chamado.protocolo, "categoria": categoria},
    ))
    db.commit()
    return {"message": "Chamado enviado para a equipe escolar.", "protocolo": chamado.protocolo}


@router.get("/chamados")
def listar_chamados_saude(
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(ChamadoSaude).order_by(ChamadoSaude.created_at.desc())
    perfil = current_user.perfil.value
    escola_id = _normalize_school_id(current_user)

    if perfil in {"aluno", "responsavel"}:
        q = q.filter(ChamadoSaude.solicitante_id == current_user.id)
    elif perfil in {"coordenador", "diretor"}:
        q = q.filter(ChamadoSaude.escola_id == escola_id)
    elif perfil != "admin":
        raise HTTPException(403, "Acesso negado")

    limit, offset = clamp_pagination(limit, offset, 200)
    chamados = q.offset(offset).limit(limit).all()

    if perfil in {"coordenador", "diretor"}:
        return [
            {
                "protocolo": item.protocolo,
                "categoria": item.categoria,
                "descricao": item.descricao,
                "data": item.created_at,
                "status": item.status,
            }
            for item in chamados
        ]

    if perfil == "admin":
        return [
            {
                "protocolo": item.protocolo,
                "categoria": item.categoria,
                "descricao": item.descricao,
                "data": item.created_at,
                "status": item.status,
                "solicitante_nome": item.solicitante.nome if item.solicitante else "-",
                "solicitante_email": item.solicitante.email if item.solicitante else "-",
                "perfil_solicitante": item.solicitante.perfil.value if item.solicitante and item.solicitante.perfil else "-",
            }
            for item in chamados
        ]

    return [
        {
            "protocolo": item.protocolo,
            "categoria": item.categoria,
            "descricao": item.descricao,
            "data": item.created_at,
            "status": item.status,
        }
        for item in chamados
    ]
