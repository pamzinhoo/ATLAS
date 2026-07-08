from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional

from database import get_db
from models.models import Ranking, Aluno, Turma, Nota, Frequencia, Usuario, Disciplina
from utils.security import block_support_mode, get_current_user, require_perfil

router = APIRouter(tags=["Ranking"])


def _ensure_ranking_access(db: Session, turma: Turma, current_user: Usuario) -> None:
    perfil = current_user.perfil.value
    if perfil == "aluno":
        if not current_user.aluno or current_user.aluno.turma_id != turma.id:
            raise HTTPException(403, "Acesso negado")
        return
    if perfil == "responsavel":
        aluno = current_user.responsavel.aluno if current_user.responsavel else None
        if not aluno or aluno.turma_id != turma.id:
            raise HTTPException(403, "Acesso negado")
        return
    if perfil == "professor":
        if not current_user.professor:
            raise HTTPException(403, "Acesso negado")
        vinculo = db.query(Disciplina).filter(
            Disciplina.turma_id == turma.id,
            Disciplina.professor_id == current_user.professor.id,
            Disciplina.ativo == True,
        ).first()
        if not vinculo:
            raise HTTPException(403, "Acesso negado")
        return
    if perfil in {"coordenador", "diretor"}:
        if not current_user.escola_id or turma.escola_id != current_user.escola_id:
            raise HTTPException(403, "Acesso negado")
        return
    raise HTTPException(403, "Acesso negado para este perfil")


@router.get("/{turma_id}")
def get_ranking(
    turma_id: int,
    mes: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    turma = db.query(Turma).filter(Turma.id == turma_id).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    _ensure_ranking_access(db, turma, current_user)

    q = db.query(Ranking).filter(Ranking.turma_id == turma_id)
    if mes:
        q = q.filter(Ranking.mes_referencia == mes)
    registros = q.order_by(Ranking.posicao).limit(10).all()
    result = []
    for r in registros:
        nome = ""
        aluno = db.query(Aluno).filter(Aluno.id == r.aluno_id).first() if r.aluno_id else None
        if aluno and aluno.usuario:
            nome = aluno.usuario.nome
        result.append({
            "posicao": r.posicao,
            "aluno_id": r.aluno_id,
            "nome": nome,
            "media_geral": r.media_geral,
            "frequencia_percentual": r.frequencia_percentual,
            "mes_referencia": r.mes_referencia,
        })
    return result


@router.post("/recalcular/{turma_id}")
def recalcular_ranking(
    turma_id: int,
    mes: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor")),
    _: Usuario = Depends(block_support_mode),
):
    turma = db.query(Turma).filter(Turma.id == turma_id).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    _ensure_ranking_access(db, turma, current_user)

    alunos = db.query(Aluno).filter(Aluno.turma_id == turma_id).all()
    dados = []
    for aluno in alunos:
        notas = db.query(Nota).join(Disciplina).filter(
            Nota.aluno_id == aluno.id,
            Disciplina.turma_id == turma_id,
        ).all()
        medias = [n.media for n in notas if n.media is not None]
        media_geral = round(sum(medias) / len(medias), 2) if medias else 0.0

        freqs = db.query(Frequencia).join(Disciplina).filter(
            Frequencia.aluno_id == aluno.id,
            Disciplina.turma_id == turma_id,
        ).all()
        freq_pct = 100.0
        faltas = 0
        if freqs:
            presentes = sum(1 for f in freqs if f.presente)
            faltas = len(freqs) - presentes
            freq_pct = round(presentes / len(freqs) * 100, 1)

        dados.append({
            "aluno_id": aluno.id,
            "media_geral": media_geral,
            "frequencia_percentual": freq_pct,
            "faltas": faltas,
        })

    dados.sort(key=lambda x: (x["faltas"], -x["media_geral"], -x["frequencia_percentual"], x["aluno_id"]))

    db.query(Ranking).filter(Ranking.turma_id == turma_id, Ranking.mes_referencia == mes).delete()
    for i, d in enumerate(dados[:10], 1):
        db.add(Ranking(
            aluno_id=d["aluno_id"],
            turma_id=turma_id,
            posicao=i,
            media_geral=d["media_geral"],
            frequencia_percentual=d["frequencia_percentual"],
            mes_referencia=mes,
        ))
    db.commit()
    return {"message": f"Ranking recalculado para {len(dados[:10])} alunos"}
