from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func
from sqlalchemy.orm import Session, joinedload
from typing import Optional
from datetime import date, datetime, timedelta

from database import get_db
from models.models import Aluno, Nota, Frequencia, Turma, Usuario, Disciplina, Professor, Comunicado
from utils.security import get_current_user

router = APIRouter(tags=["Risco e Desempenho"])


def _notas_por_aluno(db: Session, aluno_ids: list[int], turma_id: Optional[int], ano: int, disciplina_ids: Optional[list[int]] = None):
    """Busca as notas de varios alunos em uma unica query, agrupadas por aluno_id.

    Substitui o antigo padrao de 1 query por aluno (N+1) por 1 query no total.
    """
    if not aluno_ids or (disciplina_ids is not None and not disciplina_ids):
        return {}
    q = (
        db.query(Nota)
        .options(joinedload(Nota.disciplina))
        .join(Disciplina, Nota.disciplina_id == Disciplina.id)
        .filter(Nota.aluno_id.in_(aluno_ids), Nota.ano_letivo == ano)
    )
    if turma_id:
        q = q.filter(Disciplina.turma_id == turma_id)
    if disciplina_ids is not None:
        q = q.filter(Disciplina.id.in_(disciplina_ids))
    por_aluno: dict[int, list[Nota]] = {}
    for n in q.all():
        por_aluno.setdefault(n.aluno_id, []).append(n)
    return por_aluno


def _school_scope(current_user: Usuario) -> Optional[int]:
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
    if current_user.perfil.value not in ("professor", "coordenador", "diretor"):
        raise HTTPException(403, "Acesso negado para este perfil")
    escola_id = _school_scope(current_user)
    professor_scope = _professor_scope(db, current_user)
    q = db.query(Aluno)
    q = q.join(Aluno.usuario).filter(Aluno.usuario.has(escola_id=escola_id))
    if turma_id:
        turma = db.query(Turma).filter(Turma.id == turma_id).first()
        if not turma:
            raise HTTPException(404, "Turma nao encontrada")
        if turma.escola_id != escola_id:
            raise HTTPException(403, "Acesso negado")
        if professor_scope is not None and turma_id not in professor_scope["turma_ids"]:
            raise HTTPException(403, "Acesso negado para turma nao vinculada")
        q = q.filter(Aluno.turma_id == turma_id)
    elif professor_scope is not None:
        if not professor_scope["turma_ids"]:
            return []
        q = q.filter(Aluno.turma_id.in_(professor_scope["turma_ids"]))

    alunos = q.options(joinedload(Aluno.usuario), joinedload(Aluno.turma)).all()
    resultado = []
    ano = date.today().year

    disciplina_ids = professor_scope["disciplina_ids"] if professor_scope is not None else None
    aluno_ids = [a.id for a in alunos]

    # Alunos de turmas diferentes precisam ser agrupados separadamente pois
    # _notas_por_aluno filtra notas pela(s) disciplina(s) da turma informada.
    notas_por_turma: dict[Optional[int], dict[int, list[Nota]]] = {}
    for tid in {a.turma_id for a in alunos}:
        ids_da_turma = [a.id for a in alunos if a.turma_id == tid]
        notas_por_turma[tid] = _notas_por_aluno(db, ids_da_turma, tid, ano, disciplina_ids)

    freq_agg_q = db.query(
        Frequencia.aluno_id,
        func.count(Frequencia.id).label("total"),
        func.sum(case((Frequencia.presente == True, 1), else_=0)).label("presentes"),
    ).filter(Frequencia.aluno_id.in_(aluno_ids))
    if disciplina_ids is not None:
        freq_agg_q = freq_agg_q.filter(Frequencia.disciplina_id.in_(disciplina_ids))
    freq_map = {}
    if aluno_ids and not (disciplina_ids is not None and not disciplina_ids):
        freq_map = {
            row.aluno_id: (row.total or 0, row.presentes or 0)
            for row in freq_agg_q.group_by(Frequencia.aluno_id).all()
        }

    for aluno in alunos:
        notas = notas_por_turma.get(aluno.turma_id, {}).get(aluno.id, [])
        total_freq, presencas = freq_map.get(aluno.id, (0, 0))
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
    if current_user.perfil.value not in ("professor", "coordenador", "diretor"):
        raise HTTPException(403, "Acesso negado para este perfil")
    escola_id = _school_scope(current_user)
    professor_scope = _professor_scope(db, current_user)
    turma = db.query(Turma).filter(Turma.id == turma_id).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    if turma.escola_id != escola_id:
        raise HTTPException(403, "Acesso negado")
    if professor_scope is not None and turma_id not in professor_scope["turma_ids"]:
        raise HTTPException(403, "Acesso negado para turma nao vinculada")
    alunos_q = db.query(Aluno).filter(Aluno.turma_id == turma_id)
    alunos_q = alunos_q.join(Aluno.usuario).filter(Aluno.usuario.has(escola_id=escola_id))
    alunos = alunos_q.all()
    ano = date.today().year

    disciplina_ids = professor_scope["disciplina_ids"] if professor_scope is not None else None
    aluno_ids = [a.id for a in alunos]
    notas_por_aluno = _notas_por_aluno(db, aluno_ids, turma_id, ano, disciplina_ids)

    por_disciplina = {}
    all_notas = []
    for aluno in alunos:
        notas = notas_por_aluno.get(aluno.id, [])
        for n in notas:
            disc = n.disciplina.nome if n.disciplina else str(n.disciplina_id)
            if disc not in por_disciplina:
                por_disciplina[disc] = {1: [], 2: [], 3: [], 4: []}
            if n.media is not None:
                por_disciplina[disc][n.bimestre].append(n.media)
        medias = [n.media for n in notas if n.media is not None]
        if medias:
            all_notas.append(sum(medias) / len(medias))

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

    return {
        "turma": turma.nome if turma else str(turma_id),
        "turma_id": turma_id,
        "total_alunos": total_alunos,
        "media_geral_turma": round(sum(all_notas) / len(all_notas), 2) if all_notas else None,
        "disciplinas": resultado_disc,
    }


@router.get("/dashboard-geral")
def dashboard_geral(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Dashboard analitico cross-domain (frequencia + notas + comunicados)
    agregado no nivel da escola. Restrito a coordenador/diretor, sempre
    escopado pela escola do usuario logado (nunca cruza escolas)."""
    if current_user.perfil.value not in ("coordenador", "diretor"):
        raise HTTPException(403, "Acesso negado para este perfil")
    escola_id = _school_scope(current_user)
    ano = date.today().year

    turmas = (
        db.query(Turma)
        .filter(Turma.escola_id == escola_id, Turma.ativo == True)
        .order_by(Turma.nome)
        .all()
    )
    turma_ids = [t.id for t in turmas]

    # Totais gerais (uma query agregada por metrica, sem carregar linhas em Python).
    total_turmas_ativas = len(turmas)

    total_alunos_ativos = (
        db.query(func.count(Aluno.id))
        .join(Aluno.usuario)
        .filter(Usuario.escola_id == escola_id, Usuario.ativo == True)
        .scalar()
    ) or 0

    total_professores_ativos = (
        db.query(func.count(Professor.id))
        .join(Professor.usuario)
        .filter(Usuario.escola_id == escola_id, Usuario.ativo == True)
        .scalar()
    ) or 0

    comunicados_ultimos_30_dias = (
        db.query(func.count(Comunicado.id))
        .filter(
            Comunicado.escola_id == escola_id,
            Comunicado.created_at >= datetime.utcnow() - timedelta(days=30),
        )
        .scalar()
    ) or 0

    # Frequencia e notas agregadas na escola inteira (uma query cada).
    freq_total, freq_presentes = (
        db.query(
            func.count(Frequencia.id),
            func.sum(case((Frequencia.presente == True, 1), else_=0)),
        )
        .join(Aluno, Frequencia.aluno_id == Aluno.id)
        .join(Aluno.usuario)
        .filter(Usuario.escola_id == escola_id)
        .first()
    ) or (0, 0)
    freq_total = freq_total or 0
    freq_presentes = freq_presentes or 0
    frequencia_media_percentual = (
        round(freq_presentes / freq_total * 100, 1) if freq_total > 0 else None
    )

    media_geral_notas = (
        db.query(func.avg(Nota.media))
        .join(Aluno, Nota.aluno_id == Aluno.id)
        .join(Aluno.usuario)
        .filter(
            Usuario.escola_id == escola_id,
            Nota.ano_letivo == ano,
            Nota.media.isnot(None),
        )
        .scalar()
    )
    media_geral_notas = round(media_geral_notas, 2) if media_geral_notas is not None else None

    # Agregacoes por turma (uma query agregada por metrica, agrupada por turma_id).
    alunos_por_turma = dict(
        db.query(Aluno.turma_id, func.count(Aluno.id))
        .join(Aluno.usuario)
        .filter(Usuario.escola_id == escola_id, Usuario.ativo == True, Aluno.turma_id.in_(turma_ids))
        .group_by(Aluno.turma_id)
        .all()
    ) if turma_ids else {}

    freq_por_turma = {}
    if turma_ids:
        for tid, total, presentes in (
            db.query(
                Aluno.turma_id,
                func.count(Frequencia.id),
                func.sum(case((Frequencia.presente == True, 1), else_=0)),
            )
            .join(Frequencia, Frequencia.aluno_id == Aluno.id)
            .join(Aluno.usuario)
            .filter(Usuario.escola_id == escola_id, Aluno.turma_id.in_(turma_ids))
            .group_by(Aluno.turma_id)
            .all()
        ):
            total = total or 0
            presentes = presentes or 0
            freq_por_turma[tid] = round(presentes / total * 100, 1) if total > 0 else None

    notas_por_turma = {}
    if turma_ids:
        for tid, media in (
            db.query(Aluno.turma_id, func.avg(Nota.media))
            .join(Nota, Nota.aluno_id == Aluno.id)
            .join(Aluno.usuario)
            .filter(
                Usuario.escola_id == escola_id,
                Nota.ano_letivo == ano,
                Nota.media.isnot(None),
                Aluno.turma_id.in_(turma_ids),
            )
            .group_by(Aluno.turma_id)
            .all()
        ):
            notas_por_turma[tid] = round(media, 2) if media is not None else None

    por_turma = [
        {
            "turma_id": t.id,
            "turma_nome": t.nome,
            "serie": t.serie,
            "total_alunos": alunos_por_turma.get(t.id, 0),
            "frequencia_percentual": freq_por_turma.get(t.id),
            "media_geral": notas_por_turma.get(t.id),
        }
        for t in turmas
    ]

    return {
        "escola_id": escola_id,
        "ano_letivo": ano,
        "totais": {
            "turmas_ativas": total_turmas_ativas,
            "alunos_ativos": total_alunos_ativos,
            "professores_ativos": total_professores_ativos,
            "comunicados_ultimos_30_dias": comunicados_ultimos_30_dias,
        },
        "frequencia_media_percentual": frequencia_media_percentual,
        "media_geral_notas": media_geral_notas,
        "por_turma": por_turma,
    }
