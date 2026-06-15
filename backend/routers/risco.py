from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
from datetime import date

from database import get_db
from models.models import Aluno, Nota, Frequencia, Turma, Usuario, Disciplina
from utils.security import get_current_user

router = APIRouter(tags=["Risco e Desempenho"])


def _notas_da_turma(db: Session, aluno_id: int, turma_id: Optional[int], ano: int, disciplina_ids: Optional[list[int]] = None):
    q = db.query(Nota).filter(Nota.aluno_id == aluno_id, Nota.ano_letivo == ano)
    if turma_id or disciplina_ids is not None:
        q = q.join(Disciplina)
    if turma_id:
        q = q.filter(Disciplina.turma_id == turma_id)
    if disciplina_ids is not None:
        if not disciplina_ids:
            return []
        q = q.filter(Disciplina.id.in_(disciplina_ids))
    return q.all()


def _school_scope(current_user: Usuario) -> Optional[int]:
    if current_user.perfil.value == "admin":
        return None
    if not current_user.escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return current_user.escola_id


def _professor_scope(db: Session, current_user: Usuario):
    if current_user.perfil.value != "professor":
        return None
    if not current_user.professor:
        raise HTTPException(403, "Professor sem vinculo")
    disciplinas = db.query(Disciplina).filter(
        Disciplina.professor_id == current_user.professor.id,
        Disciplina.ativo == True,
    ).all()
    disciplina_ids = [d.id for d in disciplinas]
    turma_ids = sorted({d.turma_id for d in disciplinas if d.turma_id})
    return {"disciplina_ids": disciplina_ids, "turma_ids": turma_ids}


@router.get("/risco-reprovacao")
def dashboard_risco(
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    if current_user.perfil.value not in ("professor", "coordenador", "diretor", "admin"):
        raise HTTPException(403, "Acesso negado para este perfil")
    escola_id = _school_scope(current_user)
    professor_scope = _professor_scope(db, current_user)
    q = db.query(Aluno)
    if escola_id:
        q = q.join(Aluno.usuario).filter(Aluno.usuario.has(escola_id=escola_id))
    if turma_id:
        turma = db.query(Turma).filter(Turma.id == turma_id).first()
        if escola_id and turma and turma.escola_id != escola_id:
            raise HTTPException(403, "Acesso negado")
        if professor_scope is not None and turma_id not in professor_scope["turma_ids"]:
            raise HTTPException(403, "Acesso negado para turma nao vinculada")
        q = q.filter(Aluno.turma_id == turma_id)
    elif professor_scope is not None:
        if not professor_scope["turma_ids"]:
            return []
        q = q.filter(Aluno.turma_id.in_(professor_scope["turma_ids"]))

    alunos = q.all()
    resultado = []
    ano = date.today().year

    for aluno in alunos:
        notas = _notas_da_turma(
            db,
            aluno.id,
            aluno.turma_id,
            ano,
            professor_scope["disciplina_ids"] if professor_scope is not None else None,
        )
        freq_q = db.query(Frequencia).filter(Frequencia.aluno_id == aluno.id)
        if professor_scope is not None:
            freq_q = freq_q.filter(Frequencia.disciplina_id.in_(professor_scope["disciplina_ids"]))
        total_freq = freq_q.count()
        presencas = freq_q.filter(
            Frequencia.aluno_id == aluno.id, Frequencia.presente == True
        ).count()
        freq_pct = round(presencas / total_freq * 100, 1) if total_freq > 0 else None

        medias = [n.media for n in notas if n.media is not None]
        media_geral = round(sum(medias) / len(medias), 2) if medias else None

        disc_risco = []
        for n in notas:
            if n.media is not None and n.media < 6:
                disc_risco.append({
                    "disciplina": n.disciplina.nome if n.disciplina else str(n.disciplina_id),
                    "bimestre": n.bimestre,
                    "media": n.media,
                })

        nivel_risco = "ok"
        motivos = []
        if freq_pct is not None and freq_pct < 75:
            nivel_risco = "alto"
            motivos.append(f"Frequencia {freq_pct}% (minimo 75%)")
        if media_geral is not None and media_geral < 5:
            nivel_risco = "alto"
            motivos.append(f"Media geral {media_geral}")
        elif media_geral is not None and media_geral < 6:
            if nivel_risco != "alto":
                nivel_risco = "medio"
            motivos.append(f"Media geral {media_geral}")
        if disc_risco:
            if nivel_risco == "ok":
                nivel_risco = "medio"
            motivos.append(f"{len(disc_risco)} disciplina(s) com media abaixo de 6")

        resultado.append({
            "aluno_id": aluno.id,
            "aluno_nome": aluno.usuario.nome if aluno.usuario else f"Aluno {aluno.id}",
            "matricula": aluno.matricula,
            "turma": aluno.turma.nome if aluno.turma else None,
            "turma_id": aluno.turma_id,
            "media_geral": media_geral,
            "frequencia_percentual": freq_pct,
            "disciplinas_risco": disc_risco,
            "nivel_risco": nivel_risco,
            "motivos": motivos,
        })

    resultado.sort(key=lambda x: (
        {"alto": 0, "medio": 1, "ok": 2}.get(x["nivel_risco"], 3),
        x["media_geral"] if x["media_geral"] is not None else 99,
    ))
    return resultado


@router.get("/desempenho-turma/{turma_id}")
def relatorio_desempenho(
    turma_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    if current_user.perfil.value not in ("professor", "coordenador", "diretor", "admin"):
        raise HTTPException(403, "Acesso negado para este perfil")
    escola_id = _school_scope(current_user)
    professor_scope = _professor_scope(db, current_user)
    turma = db.query(Turma).filter(Turma.id == turma_id).first()
    if escola_id and turma and turma.escola_id != escola_id:
        raise HTTPException(403, "Acesso negado")
    if professor_scope is not None and turma_id not in professor_scope["turma_ids"]:
        raise HTTPException(403, "Acesso negado para turma nao vinculada")
    alunos_q = db.query(Aluno).filter(Aluno.turma_id == turma_id)
    if escola_id:
        alunos_q = alunos_q.join(Aluno.usuario).filter(Aluno.usuario.has(escola_id=escola_id))
    alunos = alunos_q.all()
    ano = date.today().year

    por_disciplina = {}
    for aluno in alunos:
        notas = _notas_da_turma(
            db,
            aluno.id,
            turma_id,
            ano,
            professor_scope["disciplina_ids"] if professor_scope is not None else None,
        )
        for n in notas:
            disc = n.disciplina.nome if n.disciplina else str(n.disciplina_id)
            if disc not in por_disciplina:
                por_disciplina[disc] = {1: [], 2: [], 3: [], 4: []}
            if n.media is not None:
                por_disciplina[disc][n.bimestre].append(n.media)

    resultado_disc = []
    for disc, bimestres in por_disciplina.items():
        entry = {"disciplina": disc}
        for b in [1, 2, 3, 4]:
            ms = bimestres[b]
            entry[f"bim{b}_media"] = round(sum(ms) / len(ms), 2) if ms else None
            entry[f"bim{b}_aprovados"] = sum(1 for m in ms if m >= 6)
            entry[f"bim{b}_total"] = len(ms)
        resultado_disc.append(entry)

    total_alunos = len(alunos)
    all_notas = []
    for aluno in alunos:
        notas = _notas_da_turma(
            db,
            aluno.id,
            turma_id,
            ano,
            professor_scope["disciplina_ids"] if professor_scope is not None else None,
        )
        medias = [n.media for n in notas if n.media is not None]
        if medias:
            all_notas.append(sum(medias) / len(medias))

    return {
        "turma": turma.nome if turma else str(turma_id),
        "turma_id": turma_id,
        "total_alunos": total_alunos,
        "media_geral_turma": round(sum(all_notas) / len(all_notas), 2) if all_notas else None,
        "disciplinas": resultado_disc,
    }
