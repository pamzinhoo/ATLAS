from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from database import get_db
from models.models import Aluno, Auditoria, Notificacao, Usuario
from utils.security import get_current_user, require_perfil

router = APIRouter(tags=["Saude"])


@router.post("/psicologo")
def criar_chamado_psicologo(
    body: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("aluno")),
):
    mensagem = (body.get("mensagem") or "").strip()
    if len(mensagem) < 10:
        raise HTTPException(400, "Descreva brevemente o motivo do atendimento.")

    aluno = current_user.aluno
    log = Auditoria(
        escola_id=current_user.escola_id,
        usuario_id=current_user.id,
        acao="chamado_psicologo",
        tabela_afetada="saude_psicologo",
        ip=request.client.host if request.client else None,
        dados_novos={
            "aluno_id": aluno.id if aluno else None,
            "aluno_nome": current_user.nome,
            "turma": aluno.turma.nome if aluno and aluno.turma else None,
            "mensagem": mensagem,
            "status": "pendente",
        },
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return {"message": "Chamado enviado para a equipe escolar.", "id": log.id}


@router.get("/psicologo")
def listar_chamados_psicologo(
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor", "admin")),
):
    q = (
        db.query(Auditoria)
        .filter(Auditoria.acao == "chamado_psicologo")
        .order_by(Auditoria.created_at.desc())
    )
    if current_user.perfil.value != "admin" and current_user.escola_id:
        q = q.filter(Auditoria.escola_id == current_user.escola_id)

    logs = q.limit(max(1, min(limit, 500))).all()
    return [
        {
            "id": log.id,
            "created_at": log.created_at,
            "usuario_id": log.usuario_id,
            "aluno_nome": (log.dados_novos or {}).get("aluno_nome") or (log.usuario.nome if log.usuario else "-"),
            "turma": (log.dados_novos or {}).get("turma"),
            "mensagem": (log.dados_novos or {}).get("mensagem"),
            "status": (log.dados_novos or {}).get("status", "pendente"),
        }
        for log in logs
    ]


@router.post("/psicologo/agendamentos")
def criar_agendamento_psicologo(
    body: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor", "admin")),
):
    aluno_id = int(body.get("aluno_id") or 0)
    data = (body.get("data") or "").strip()
    horario = (body.get("horario") or "").strip()
    profissional = (body.get("profissional") or "").strip()
    observacoes = (body.get("observacoes") or "").strip()
    if not aluno_id or not data or not horario or not profissional:
        raise HTTPException(400, "Aluno, data, horario e profissional sao obrigatorios.")

    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno or not aluno.usuario:
        raise HTTPException(404, "Aluno nao encontrado")
    if current_user.perfil.value != "admin" and current_user.escola_id and aluno.usuario.escola_id != current_user.escola_id:
        raise HTTPException(403, "Acesso negado para aluno de outra escola")

    log = Auditoria(
        escola_id=aluno.usuario.escola_id,
        usuario_id=current_user.id,
        acao="agendamento_psicologo",
        tabela_afetada="saude_psicologo",
        ip=request.client.host if request.client else None,
        dados_novos={
            "aluno_id": aluno.id,
            "aluno_nome": aluno.usuario.nome,
            "turma": aluno.turma.nome if aluno.turma else None,
            "data": data,
            "horario": horario,
            "profissional": profissional,
            "observacoes": observacoes,
            "status": "agendado",
        },
    )
    db.add(log)
    db.add(Notificacao(
        usuario_id=aluno.usuario_id,
        titulo="Atendimento psicologico agendado",
        mensagem=f"{data} as {horario} com {profissional}",
        tipo="saude",
        link="saude",
    ))
    db.commit()
    db.refresh(log)
    return {"message": "Agendamento criado", "id": log.id}


@router.get("/psicologo/agendamentos")
def listar_agendamentos_psicologo(
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Auditoria).filter(Auditoria.acao == "agendamento_psicologo")
    aluno_id = current_user.aluno.id if current_user.perfil.value == "aluno" and current_user.aluno else None
    if current_user.perfil.value != "admin" and current_user.escola_id:
        q = q.filter(Auditoria.escola_id == current_user.escola_id)
    if current_user.perfil.value not in {"admin", "coordenador", "diretor", "aluno"}:
        raise HTTPException(403, "Acesso negado")
    logs = q.order_by(Auditoria.created_at.desc()).limit(max(1, min(limit, 500))).all()
    if aluno_id:
        logs = [log for log in logs if (log.dados_novos or {}).get("aluno_id") == aluno_id]
    return [
        {
            "id": log.id,
            "created_at": log.created_at,
            **(log.dados_novos or {}),
        }
        for log in logs
    ]
