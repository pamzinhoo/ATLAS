from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models.models import Auditoria, ChamadoSaude, Usuario
from schemas.schemas import ChamadoSaudeCreate, ChamadoSaudeUpdate
from utils.security import block_support_mode, get_current_user, require_perfil, clamp_pagination

STATUS_VALIDOS = {"pendente", "agendado", "em_atendimento", "concluido"}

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
    _: Usuario = Depends(block_support_mode),
):
    categoria = (body.categoria or "acolhimento").strip().lower()
    descricao = (body.descricao or "").strip()
    if len(descricao) < 10:
        raise HTTPException(400, "Descreva brevemente o motivo do atendimento.")
    escola_id = _normalize_school_id(current_user)
    if not escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")

    chamado = ChamadoSaude(
        protocolo="tmp",
        escola_id=escola_id,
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
    elif perfil in {"coordenador", "diretor", "admin"}:
        if perfil != "admin":
            if not escola_id:
                raise HTTPException(403, "Usuario sem escola vinculada")
            q = q.filter(ChamadoSaude.escola_id == escola_id)
    else:
        raise HTTPException(403, "Acesso negado")

    limit, offset = clamp_pagination(limit, offset, 200)
    chamados = q.offset(offset).limit(limit).all()

    if perfil in {"coordenador", "diretor", "admin"}:
        return [
            {
                "id": item.id,
                "protocolo": item.protocolo,
                "categoria": item.categoria,
                "descricao": item.descricao,
                "data": item.created_at,
                "status": item.status,
                "solicitante_nome": item.solicitante.nome if item.solicitante else None,
                "perfil_solicitante": item.solicitante.perfil.value if item.solicitante else None,
                "turma": (
                    item.solicitante.aluno.turma.nome
                    if item.solicitante and item.solicitante.aluno and item.solicitante.aluno.turma
                    else None
                ),
            }
            for item in chamados
        ]

    return [
        {
            "id": item.id,
            "protocolo": item.protocolo,
            "categoria": item.categoria,
            "descricao": item.descricao,
            "data": item.created_at,
            "status": item.status,
        }
        for item in chamados
    ]


@router.put("/chamados/{chamado_id}")
def atualizar_chamado_saude(
    chamado_id: int,
    body: ChamadoSaudeUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor", "admin")),
    _: Usuario = Depends(block_support_mode),
):
    chamado = db.query(ChamadoSaude).filter(ChamadoSaude.id == chamado_id).first()
    if not chamado:
        raise HTTPException(404, "Chamado nao encontrado")

    if current_user.perfil.value != "admin":
        escola_id = _normalize_school_id(current_user)
        if not escola_id or chamado.escola_id != escola_id:
            raise HTTPException(403, "Acesso negado: chamado de outra escola")

    novo_status = (body.status or "").strip().lower()
    if novo_status not in STATUS_VALIDOS:
        raise HTTPException(400, "Status invalido")

    chamado.status = novo_status
    db.add(Auditoria(
        escola_id=chamado.escola_id,
        usuario_id=current_user.id,
        acao="chamado_saude_atualizado",
        tabela_afetada="chamados_saude",
        registro_id=chamado.id,
        dados_novos={"status": novo_status},
    ))
    db.commit()
    return {"message": "Chamado atualizado", "status": novo_status}
