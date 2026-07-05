from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models.models import Aluno, Auditoria, Escola, TransferenciaAluno, Usuario
from schemas.schemas import TransferenciaAlunoCreate, TransferenciaAlunoDecisao
from utils.security import block_support_mode, require_director_features

router = APIRouter(tags=["Transferencias"])


def _aluno_escola_atual(aluno: Aluno) -> int | None:
    return aluno.usuario.escola_id if aluno.usuario else None


def _transferencia_payload(t: TransferenciaAluno) -> dict:
    return {
        "id": t.id,
        "aluno_id": t.aluno_id,
        "aluno_nome": t.aluno.usuario.nome if t.aluno and t.aluno.usuario else None,
        "escola_origem_id": t.escola_origem_id,
        "escola_origem_nome": t.escola_origem.nome if t.escola_origem else None,
        "escola_destino_id": t.escola_destino_id,
        "escola_destino_nome": t.escola_destino.nome if t.escola_destino else None,
        "status": t.status,
        "motivo": t.motivo,
        "iniciado_por_id": t.iniciado_por_id,
        "decidido_por_id": t.decidido_por_id,
        "created_at": t.created_at,
        "decidido_em": t.decidido_em,
    }


@router.post("/")
def iniciar_transferencia(
    body: TransferenciaAlunoCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
    _: Usuario = Depends(block_support_mode),
):
    aluno = db.query(Aluno).filter(Aluno.id == body.aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno nao encontrado")

    escola_origem_id = _aluno_escola_atual(aluno)
    if not escola_origem_id or (current_user.perfil.value != "admin" and current_user.escola_id != escola_origem_id):
        raise HTTPException(403, "Acesso negado para este aluno")

    escola_destino = db.query(Escola).filter(Escola.id == body.escola_destino_id, Escola.ativo == True).first()
    if not escola_destino:
        raise HTTPException(404, "Escola de destino nao encontrada")
    if escola_destino.id == escola_origem_id:
        raise HTTPException(400, "Aluno ja esta matriculado nesta escola")

    ja_pendente = db.query(TransferenciaAluno).filter(
        TransferenciaAluno.aluno_id == aluno.id,
        TransferenciaAluno.status == "pendente",
    ).first()
    if ja_pendente:
        raise HTTPException(409, "Ja existe uma transferencia pendente para este aluno")

    transferencia = TransferenciaAluno(
        aluno_id=aluno.id,
        escola_origem_id=escola_origem_id,
        escola_destino_id=escola_destino.id,
        iniciado_por_id=current_user.id,
        status="pendente",
        motivo=(body.motivo or "").strip() or None,
    )
    db.add(transferencia)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Ja existe uma transferencia pendente para este aluno")

    db.add(Auditoria(
        usuario_id=current_user.id,
        escola_id=escola_origem_id,
        acao="transferencia_iniciada",
        tabela_afetada="transferencias_aluno",
        registro_id=transferencia.id,
        ip=request.client.host if request.client else None,
        dados_novos={
            "aluno_id": aluno.id,
            "escola_origem_id": escola_origem_id,
            "escola_destino_id": escola_destino.id,
        },
    ))
    db.commit()
    db.refresh(transferencia)
    return _transferencia_payload(transferencia)


@router.get("/pendentes")
def listar_transferencias_pendentes(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
):
    q = db.query(TransferenciaAluno).filter(TransferenciaAluno.status == "pendente")
    if current_user.perfil.value != "admin":
        q = q.filter(TransferenciaAluno.escola_destino_id == current_user.escola_id)
    transferencias = q.order_by(TransferenciaAluno.created_at.desc()).all()
    return [_transferencia_payload(t) for t in transferencias]


def _carregar_transferencia_pendente(db: Session, transferencia_id: int) -> TransferenciaAluno:
    transferencia = db.query(TransferenciaAluno).filter(TransferenciaAluno.id == transferencia_id).first()
    if not transferencia:
        raise HTTPException(404, "Transferencia nao encontrada")
    if transferencia.status != "pendente":
        raise HTTPException(409, "Esta transferencia ja foi decidida")
    return transferencia


def _exigir_diretor_destino(current_user: Usuario, transferencia: TransferenciaAluno) -> None:
    if current_user.perfil.value == "admin":
        return
    if current_user.escola_id != transferencia.escola_destino_id:
        raise HTTPException(403, "Apenas o diretor da escola de destino pode decidir esta transferencia")


@router.post("/{transferencia_id}/aprovar")
def aprovar_transferencia(
    transferencia_id: int,
    body: TransferenciaAlunoDecisao,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
    _: Usuario = Depends(block_support_mode),
):
    transferencia = _carregar_transferencia_pendente(db, transferencia_id)
    _exigir_diretor_destino(current_user, transferencia)

    aluno = transferencia.aluno
    escola_atual = _aluno_escola_atual(aluno)
    if escola_atual != transferencia.escola_origem_id:
        raise HTTPException(409, "Aluno nao esta mais matriculado na escola de origem registrada")

    aluno.usuario.escola_id = transferencia.escola_destino_id
    aluno.usuario.escola_vinculada_em = datetime.utcnow()
    # A turma pertence a escola de origem; o aluno so recebe nova turma quando
    # a nova escola o designar (ver designar_aluno_turma em coordenador.py).
    aluno.turma_id = None

    transferencia.status = "aprovada"
    transferencia.decidido_por_id = current_user.id
    transferencia.decidido_em = datetime.utcnow()
    if body.motivo:
        transferencia.motivo = f"{transferencia.motivo or ''}\n[decisao] {body.motivo}".strip()

    db.add(Auditoria(
        usuario_id=current_user.id,
        escola_id=transferencia.escola_destino_id,
        acao="transferencia_aprovada",
        tabela_afetada="transferencias_aluno",
        registro_id=transferencia.id,
        ip=request.client.host if request.client else None,
        dados_novos={
            "aluno_id": aluno.id,
            "escola_origem_id": transferencia.escola_origem_id,
            "escola_destino_id": transferencia.escola_destino_id,
        },
    ))
    db.commit()
    db.refresh(transferencia)
    return _transferencia_payload(transferencia)


@router.post("/{transferencia_id}/recusar")
def recusar_transferencia(
    transferencia_id: int,
    body: TransferenciaAlunoDecisao,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
    _: Usuario = Depends(block_support_mode),
):
    transferencia = _carregar_transferencia_pendente(db, transferencia_id)
    _exigir_diretor_destino(current_user, transferencia)

    transferencia.status = "recusada"
    transferencia.decidido_por_id = current_user.id
    transferencia.decidido_em = datetime.utcnow()
    if body.motivo:
        transferencia.motivo = f"{transferencia.motivo or ''}\n[recusa] {body.motivo}".strip()

    db.add(Auditoria(
        usuario_id=current_user.id,
        escola_id=transferencia.escola_destino_id,
        acao="transferencia_recusada",
        tabela_afetada="transferencias_aluno",
        registro_id=transferencia.id,
        ip=request.client.host if request.client else None,
        dados_novos={"aluno_id": transferencia.aluno_id},
    ))
    db.commit()
    db.refresh(transferencia)
    return _transferencia_payload(transferencia)
