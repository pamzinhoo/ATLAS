from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from database import get_db
from models.models import Disciplina, Frequencia, Aluno, Justificativa, Notificacao, Usuario
from schemas.schemas import FrequenciaCreate, FrequenciaOut, FrequenciaBatch, JustificativaCreate, JustificativaOut
from services.notificacoes import criar_notificacao
from services import alertas
from utils.security import block_support_mode, get_current_user, require_perfil
import logging

logger = logging.getLogger("atlas.frequencia")


def _scope_aluno_escola(q, model_aluno_id, current_user: Usuario):
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    if not current_user.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return q.join(Aluno, model_aluno_id == Aluno.id).join(
        Usuario, Aluno.usuario_id == Usuario.id
    ).filter(Usuario.escola_id == current_user.escola_id)


def _ensure_aluno_escola(db: Session, aluno_id: int, current_user: Usuario) -> Aluno:
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno nao encontrado")
    if current_user.perfil.value == "admin":
        raise HTTPException(403, "Acesso negado para este perfil")
    if current_user.perfil.value not in {"aluno", "responsavel"}:
        if not current_user.escola_id:
            raise HTTPException(403, "Usuario sem escola vinculada")
        escola_id = aluno.usuario.escola_id if aluno.usuario else None
        if escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado para aluno de outra escola")
    return aluno


def _professor_disciplina_ids(current_user: Usuario) -> list[int]:
    if current_user.perfil.value != "professor":
        return []
    if not current_user.professor:
        raise HTTPException(403, "Professor sem vinculo")
    return [d.id for d in current_user.professor.disciplinas if d.ativo]


def _ensure_professor_disciplina(current_user: Usuario, disciplina_id: int) -> None:
    if current_user.perfil.value == "professor" and disciplina_id not in _professor_disciplina_ids(current_user):
        raise HTTPException(403, "Professor nao vinculado a esta disciplina")

router = APIRouter(tags=["Frequência"])


@router.get("/", response_model=List[FrequenciaOut])
def list_frequencia(
    aluno_id: Optional[int] = None,
    disciplina_id: Optional[int] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Frequencia)
    if current_user.perfil.value == "aluno":
        if not current_user.aluno:
            return []
        q = q.filter(Frequencia.aluno_id == current_user.aluno.id)
    elif current_user.perfil.value == "responsavel":
        if not current_user.responsavel or not current_user.responsavel.aluno_id:
            return []
        q = q.filter(Frequencia.aluno_id == current_user.responsavel.aluno_id)
    elif current_user.perfil.value == "professor":
        disc_ids = _professor_disciplina_ids(current_user)
        if not disc_ids:
            return []
        q = q.filter(Frequencia.disciplina_id.in_(disc_ids))
        if aluno_id:
            _ensure_aluno_escola(db, aluno_id, current_user)
            q = q.filter(Frequencia.aluno_id == aluno_id)
    else:
        if current_user.perfil.value not in {"coordenador", "diretor"}:
            raise HTTPException(403, "Acesso negado para este perfil")
        if aluno_id:
            q = q.filter(Frequencia.aluno_id == aluno_id)
        q = _scope_aluno_escola(q, Frequencia.aluno_id, current_user)
    if disciplina_id:
        _ensure_professor_disciplina(current_user, disciplina_id)
        q = q.filter(Frequencia.disciplina_id == disciplina_id)
    if data_inicio:
        q = q.filter(Frequencia.data >= data_inicio)
    if data_fim:
        q = q.filter(Frequencia.data <= data_fim)
    return q.order_by(Frequencia.data.desc()).all()


@router.post("/batch")
def register_batch(
    body: FrequenciaBatch,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    _ensure_professor_disciplina(current_user, body.disciplina_id)
    disciplina = db.query(Disciplina).filter(Disciplina.id == body.disciplina_id, Disciplina.ativo == True).first()
    if not disciplina:
        raise HTTPException(404, "Disciplina nao encontrada")
    if current_user.perfil.value in {"coordenador", "diretor"}:
        turma = disciplina.turma
        if not current_user.escola_id or not turma or turma.escola_id != current_user.escola_id:
            raise HTTPException(403, "Disciplina de outra escola")
    salvos = 0
    for reg in body.registros:
        aluno = _ensure_aluno_escola(db, reg.aluno_id, current_user)
        if aluno.turma_id and disciplina.turma_id != aluno.turma_id:
            raise HTTPException(403, "Disciplina nao pertence a turma do aluno")
        existing = db.query(Frequencia).filter(
            Frequencia.aluno_id == reg.aluno_id,
            Frequencia.disciplina_id == body.disciplina_id,
            Frequencia.data == body.data,
        ).first()
        presente = True if reg.justificado else reg.presente
        if existing:
            existing.presente = presente
            existing.observacao = reg.observacao
        else:
            freq = Frequencia(
                aluno_id=reg.aluno_id,
                disciplina_id=body.disciplina_id,
                data=body.data,
                presente=presente,
                observacao=reg.observacao,
            )
            db.add(freq)
            salvos += 1
    db.commit()
    faltaram = [reg.aluno_id for reg in body.registros if not (True if reg.justificado else reg.presente)]
    if faltaram:
        try:
            alertas.alertar_apos_chamada(db, faltaram, body.data)
            db.commit()
        except Exception:
            db.rollback()
            logger.warning("alertas.falha_apos_chamada", exc_info=True)
    return {"message": f"{salvos} registros salvos"}


@router.get("/percentual/{aluno_id}")
def get_percentual(
    aluno_id: int,
    disciplina_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    # V-05: valida dono/responsável/escola antes de expor frequência
    perfil = current_user.perfil.value
    if perfil == "aluno":
        if not current_user.aluno or current_user.aluno.id != aluno_id:
            raise HTTPException(403, "Sem permissão")
    elif perfil == "responsavel":
        if not current_user.responsavel or current_user.responsavel.aluno_id != aluno_id:
            raise HTTPException(403, "Sem permissão")
    else:
        aluno = _ensure_aluno_escola(db, aluno_id, current_user)
        # Professor so ve alunos de turmas em que leciona (mesma regra do boletim).
        if perfil == "professor":
            leciona = (
                current_user.professor and aluno.turma_id and db.query(Disciplina).filter(
                    Disciplina.turma_id == aluno.turma_id,
                    Disciplina.professor_id == current_user.professor.id,
                ).first()
            )
            if not leciona:
                raise HTTPException(403, "Sem permissão")

    q = db.query(Frequencia).filter(Frequencia.aluno_id == aluno_id)
    if disciplina_id:
        q = q.filter(Frequencia.disciplina_id == disciplina_id)
    registros = q.all()
    if not registros:
        return {"total": 0, "presentes": 0, "faltas": 0, "percentual": 100.0}
    presentes = sum(1 for f in registros if f.presente)
    total = len(registros)
    return {
        "total": total,
        "presentes": presentes,
        "faltas": total - presentes,
        "percentual": round(presentes / total * 100, 1),
    }


# ── Justificativas ────────────────────────────────────────────────────────────
@router.post("/justificativas", response_model=JustificativaOut)
def create_justificativa(
    body: JustificativaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("responsavel", "professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    aluno_id = None
    if current_user.perfil.value == "responsavel" and current_user.responsavel:
        aluno_id = current_user.responsavel.aluno_id
    elif current_user.perfil.value in ("professor", "coordenador", "diretor"):
        aluno_id = body.aluno_id
    if not aluno_id:
        raise HTTPException(400, "Aluno nao informado ou nao vinculado")
    _ensure_aluno_escola(db, aluno_id, current_user)
    payload = body.model_dump(exclude={"aluno_id"})
    just = Justificativa(aluno_id=aluno_id, status="pendente", criado_por=current_user.id, **payload)
    if just.frequencia_id:
        freq = db.query(Frequencia).filter(Frequencia.id == just.frequencia_id, Frequencia.aluno_id == aluno_id).first()
        if not freq:
            raise HTTPException(404, "Registro de frequencia nao encontrado para este aluno")
    db.add(just)
    db.commit()
    db.refresh(just)
    return just


@router.get("/justificativas", response_model=List[JustificativaOut])
def list_justificativas(
    aluno_id: Optional[int] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    q = db.query(Justificativa)
    if current_user.perfil.value in ("aluno", "responsavel"):
        aid = (current_user.aluno.id if current_user.aluno
               else current_user.responsavel.aluno_id if current_user.responsavel else None)
        if aid:
            q = q.filter(Justificativa.aluno_id == aid)
    elif current_user.perfil.value == "professor":
        q = q.filter(Justificativa.criado_por == current_user.id)
        q = _scope_aluno_escola(q, Justificativa.aluno_id, current_user)
    elif aluno_id:
        q = q.filter(Justificativa.aluno_id == aluno_id)
        q = _scope_aluno_escola(q, Justificativa.aluno_id, current_user)
    else:
        q = _scope_aluno_escola(q, Justificativa.aluno_id, current_user)
    if status:
        q = q.filter(Justificativa.status == status)
    return q.order_by(Justificativa.created_at.desc()).all()


@router.put("/justificativas/{just_id}")
def review_justificativa(
    just_id: int,
    status: str,
    obs: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    if status not in ("aprovada", "rejeitada", "pendente"):
        raise HTTPException(400, "Status invalido")
    just = db.query(Justificativa).filter(Justificativa.id == just_id).first()
    if not just:
        raise HTTPException(404, "Justificativa não encontrada")
    _ensure_aluno_escola(db, just.aluno_id, current_user)
    just.status = status
    just.coordenador_obs = obs
    if just.frequencia:
        just.frequencia.presente = (status == "aprovada")
    criar_notificacao(
        db,
        usuario_id=just.aluno.usuario_id,
        titulo="Justificativa avaliada",
        mensagem=f"Sua justificativa foi {status}. {obs or ''}",
        tipo="justificativa",
        # Aluno nao tem rota propria de justificativas (so ve mensagem
        # generica em "justificativas"); a frequencia mostra o historico dele.
        link="#frequencia",
    )
    db.commit()
    return {"message": f"Justificativa {status}"}
