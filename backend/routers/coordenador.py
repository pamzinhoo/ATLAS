from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import Numeric, case, cast, func
from typing import List, Optional

from database import get_db
from models.models import (
    Aluno,
    CronogramaAula,
    Disciplina,
    Frequencia,
    Justificativa,
    Nota,
    Professor,
    Reserva,
    Responsavel,
    Turma,
    Usuario,
)
from schemas.schemas import (
    AlunoConsultaOut,
    CentralPedagogicaOut,
    DisciplinaCreate,
    DisciplinaOut,
    TurmaCreate,
    TurmaEstruturaOut,
    TurmaOut,
)
from utils.security import block_support_mode, normalizar_escola_id_usuario, require_coord_features, require_director_features

router = APIRouter(tags=["Coordenador"])


def _ensure_school_access(current_user: Usuario, escola_id: Optional[int]) -> None:
    # Nao ha ramo para perfil "admin" aqui de proposito: toda rota deste
    # router exige require_coord_features/require_director_features, que
    # nunca permitem admin global (admin global nao e diretor/coordenador
    # de escola). Ver docs/security-audit.md.
    user_escola_id = normalizar_escola_id_usuario(current_user)
    if not user_escola_id or escola_id != user_escola_id:
        raise HTTPException(403, "Acesso negado para outra escola")


def _require_user_school(current_user: Usuario) -> int:
    escola_id = normalizar_escola_id_usuario(current_user)
    if not escola_id:
        raise HTTPException(403, "Usuario sem escola vinculada")
    return escola_id


def _professor_na_mesma_escola_da_turma(disciplina: Disciplina) -> bool:
    if not disciplina.professor or not disciplina.professor.usuario or not disciplina.turma:
        return False
    return normalizar_escola_id_usuario(disciplina.professor.usuario) == disciplina.turma.escola_id


@router.get("/turmas", response_model=List[TurmaEstruturaOut])
def list_turmas(db: Session = Depends(get_db), current_user: Usuario = Depends(require_coord_features)):
    q = db.query(Turma).filter(Turma.ativo == True)
    if current_user.perfil.value != "admin":
        escola_id = _require_user_school(current_user)
        q = q.filter(Turma.escola_id == escola_id)
    turmas = q.order_by(Turma.nome).all()
    turma_ids = [t.id for t in turmas]
    if not turma_ids:
        return []

    alunos_por_turma = dict(
        db.query(Aluno.turma_id, func.count(Aluno.id))
        .join(Usuario, Aluno.usuario_id == Usuario.id)
        .filter(Aluno.turma_id.in_(turma_ids), Usuario.ativo == True)
        .group_by(Aluno.turma_id)
        .all()
    )

    disciplinas_raw = (
        db.query(Disciplina)
        .filter(Disciplina.turma_id.in_(turma_ids), Disciplina.ativo == True)
        .all()
    )
    disciplinas_por_turma = {}
    professores_por_turma = {}
    for disc in disciplinas_raw:
        disciplinas_por_turma.setdefault(disc.turma_id, []).append(disc.nome)
        if disc.professor and disc.professor.usuario and disc.professor.usuario.ativo and _professor_na_mesma_escola_da_turma(disc):
            professores_por_turma.setdefault(disc.turma_id, set()).add(disc.professor.usuario.nome)

    cronogramas = (
        db.query(CronogramaAula)
        .filter(CronogramaAula.turma_id.in_(turma_ids))
        .order_by(CronogramaAula.dia_semana, CronogramaAula.aula)
        .all()
    )
    horarios_por_turma = {}
    dias = {
        1: "Seg",
        2: "Ter",
        3: "Qua",
        4: "Qui",
        5: "Sex",
        6: "Sab",
        7: "Dom",
    }
    for item in cronogramas:
        resumo = f"{dias.get(item.dia_semana, item.dia_semana)} {item.aula}a aula"
        if item.disciplina:
            resumo += f" - {item.disciplina}"
        if item.horario:
            resumo += f" ({item.horario})"
        horarios_por_turma.setdefault(item.turma_id, []).append(resumo)

    return [
        {
            "id": turma.id,
            "nome": turma.nome,
            "serie": turma.serie,
            "turno": turma.turno,
            "ano_letivo": turma.ano_letivo,
            "sala": turma.sala,
            "quantidade_alunos": alunos_por_turma.get(turma.id, 0),
            "professores": sorted(professores_por_turma.get(turma.id, set())),
            "disciplinas": sorted(disciplinas_por_turma.get(turma.id, [])),
            "horarios": horarios_por_turma.get(turma.id, []),
        }
        for turma in turmas
    ]


@router.post("/turmas", response_model=TurmaOut)
def create_turma(
    body: TurmaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
    _: Usuario = Depends(block_support_mode),
):
    escola_id = _require_user_school(current_user)
    turma = Turma(**body.model_dump(), escola_id=escola_id)
    db.add(turma)
    db.commit()
    db.refresh(turma)
    return turma


@router.delete("/turmas/{turma_id}")
def delete_turma(
    turma_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
    _: Usuario = Depends(block_support_mode),
):
    turma = db.query(Turma).filter(Turma.id == turma_id, Turma.ativo == True).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    _ensure_school_access(current_user, turma.escola_id)
    turma.ativo = False
    db.commit()
    return {"message": "Turma removida"}


@router.get("/alunos", response_model=List[AlunoConsultaOut])
def list_alunos(db: Session = Depends(get_db), current_user: Usuario = Depends(require_coord_features)):
    q = db.query(Aluno).join(Usuario, Aluno.usuario_id == Usuario.id)
    if current_user.perfil.value != "admin":
        escola_id = _require_user_school(current_user)
        q = q.filter(Usuario.escola_id == escola_id)
    alunos = [a for a in q.order_by(Usuario.nome).all() if a.usuario and a.usuario.ativo]
    aluno_ids = [a.id for a in alunos]
    if not aluno_ids:
        return []

    medias = dict(
        db.query(Nota.aluno_id, func.round(cast(func.avg(Nota.media), Numeric), 2))
        .filter(Nota.aluno_id.in_(aluno_ids), Nota.media.isnot(None))
        .group_by(Nota.aluno_id)
        .all()
    )

    freq_rows = (
        db.query(
            Frequencia.aluno_id,
            func.count(Frequencia.id),
            func.sum(case((Frequencia.presente == True, 1), else_=0)),
        )
        .filter(Frequencia.aluno_id.in_(aluno_ids))
        .group_by(Frequencia.aluno_id)
        .all()
    )
    frequencias = {}
    for aluno_id, total, presentes in freq_rows:
        if total:
            frequencias[aluno_id] = round((presentes or 0) * 100 / total, 2)

    responsaveis = (
        db.query(Responsavel)
        .join(Usuario, Responsavel.usuario_id == Usuario.id)
        .filter(Responsavel.aluno_id.in_(aluno_ids), Usuario.ativo == True)
        .order_by(Usuario.nome)
        .all()
    )
    responsaveis_por_aluno = {}
    for resp in responsaveis:
        responsaveis_por_aluno.setdefault(resp.aluno_id, resp)

    return [
        {
            "id": aluno.id,
            "nome": aluno.usuario.nome,
            "email": aluno.usuario.email,
            "matricula": aluno.matricula,
            "turma_id": aluno.turma_id,
            "turma_nome": aluno.turma.nome if aluno.turma else None,
            "responsavel_nome": responsaveis_por_aluno[aluno.id].usuario.nome if responsaveis_por_aluno.get(aluno.id) and responsaveis_por_aluno[aluno.id].usuario else None,
            "responsavel_email": responsaveis_por_aluno[aluno.id].usuario.email if responsaveis_por_aluno.get(aluno.id) and responsaveis_por_aluno[aluno.id].usuario else None,
            "vinculo_responsavel": "vinculado" if responsaveis_por_aluno.get(aluno.id) else "pendente",
            "frequencia_geral": frequencias.get(aluno.id),
            "media_geral": medias.get(aluno.id),
            "status": "ativo",
        }
        for aluno in alunos
    ]


@router.put("/alunos/{aluno_id}/turma")
def designar_aluno_turma(
    aluno_id: int,
    body: dict,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
    _: Usuario = Depends(block_support_mode),
):
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno nao encontrado")
    turma_id = body.get("turma_id")
    if not turma_id:
        raise HTTPException(400, "Turma nao informada")
    turma = db.query(Turma).filter(Turma.id == turma_id, Turma.ativo == True).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    if current_user.perfil.value != "admin":
        escola_id = _require_user_school(current_user)
        aluno_escola_id = aluno.usuario.escola_id if aluno.usuario else None
        if aluno_escola_id != escola_id:
            raise HTTPException(403, "Acesso negado para este aluno")
        if turma.escola_id != escola_id:
            raise HTTPException(403, "Acesso negado para esta turma")
    aluno.turma_id = turma.id
    db.commit()
    return {"message": "Aluno designado para a turma", "aluno_id": aluno.id, "turma_id": turma.id}


@router.get("/professores")
def list_professores(db: Session = Depends(get_db), current_user: Usuario = Depends(require_coord_features)):
    q = db.query(Professor).join(Usuario, Professor.usuario_id == Usuario.id)
    if current_user.perfil.value != "admin":
        escola_id = _require_user_school(current_user)
        q = q.filter(Usuario.escola_id == escola_id)
    profs = q.order_by(Usuario.nome).all()
    return [
        {
            "id": p.id,
            "nome": p.usuario.nome,
            "email": p.usuario.email,
            "registro": p.registro,
            "formacao": p.formacao,
        }
        for p in profs
        if p.usuario and p.usuario.ativo
    ]


@router.get("/disciplinas")
def list_disciplinas(
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_coord_features),
):
    q = db.query(Disciplina).filter(Disciplina.ativo == True)
    if current_user.perfil.value != "admin":
        escola_id = _require_user_school(current_user)
        q = q.join(Turma, Disciplina.turma_id == Turma.id).filter(Turma.escola_id == escola_id)
    if turma_id:
        q = q.filter(Disciplina.turma_id == turma_id)
    return [
        {
            "id": d.id,
            "nome": d.nome,
            "turma_id": d.turma_id,
            "turma_nome": d.turma.nome if d.turma else None,
            "professor_id": d.professor_id if _professor_na_mesma_escola_da_turma(d) else None,
            "professor_nome": d.professor.usuario.nome if _professor_na_mesma_escola_da_turma(d) else None,
            "carga_horaria": d.carga_horaria,
        }
        for d in q.all()
    ]


@router.post("/disciplinas", response_model=DisciplinaOut)
def create_disciplina(
    body: DisciplinaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
    _: Usuario = Depends(block_support_mode),
):
    turma = db.query(Turma).filter(Turma.id == body.turma_id, Turma.ativo == True).first()
    if not turma:
        raise HTTPException(404, "Turma nao encontrada")
    _ensure_school_access(current_user, turma.escola_id)

    professor_id = getattr(body, "professor_id", None)
    if professor_id is not None:
        prof = db.query(Professor).filter(Professor.id == professor_id).first()
        if not prof:
            raise HTTPException(404, "Professor nao encontrado")
        if normalizar_escola_id_usuario(prof.usuario) != turma.escola_id:
            raise HTTPException(403, "Professor pertence a outra escola")

    disc = Disciplina(**body.model_dump())
    db.add(disc)
    db.commit()
    db.refresh(disc)
    return disc


@router.put("/disciplinas/{disc_id}/professor")
def atribuir_professor(
    disc_id: int,
    body: dict,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
    _: Usuario = Depends(block_support_mode),
):
    disc = db.query(Disciplina).filter(Disciplina.id == disc_id).first()
    if not disc:
        raise HTTPException(404, "Disciplina nao encontrada")
    _ensure_school_access(current_user, disc.turma.escola_id if disc.turma else None)

    professor_id = body.get("professor_id")
    if professor_id is not None:
        prof = db.query(Professor).filter(Professor.id == professor_id).first()
        if not prof:
            raise HTTPException(404, "Professor nao encontrado")
        _ensure_school_access(current_user, prof.usuario.escola_id if prof.usuario else None)
    disc.professor_id = professor_id
    db.commit()
    return {"message": "Professor atribuido", "professor_id": disc.professor_id}


@router.delete("/disciplinas/{disc_id}")
def delete_disciplina(
    disc_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_director_features),
    _: Usuario = Depends(block_support_mode),
):
    disc = db.query(Disciplina).filter(Disciplina.id == disc_id).first()
    if not disc:
        raise HTTPException(404, "Disciplina nao encontrada")
    _ensure_school_access(current_user, disc.turma.escola_id if disc.turma else None)
    disc.ativo = False
    db.commit()
    return {"message": "Disciplina removida"}


@router.get("/central-pedagogica", response_model=CentralPedagogicaOut)
def get_central_pedagogica(
    turma_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_coord_features),
):
    ano_atual = datetime.now().year

    alunos_q = db.query(Aluno).join(Usuario, Aluno.usuario_id == Usuario.id).filter(Usuario.ativo == True)
    professores_q = db.query(Professor).join(Usuario, Professor.usuario_id == Usuario.id).filter(Usuario.ativo == True)
    justificativas_q = db.query(Justificativa).join(Aluno, Justificativa.aluno_id == Aluno.id).join(Usuario, Aluno.usuario_id == Usuario.id)
    reservas_q = db.query(Reserva).join(Professor, Reserva.professor_id == Professor.id).join(Usuario, Professor.usuario_id == Usuario.id)

    escola_id = None
    if current_user.perfil.value != "admin":
        escola_id = _require_user_school(current_user)
        alunos_q = alunos_q.filter(Usuario.escola_id == escola_id)
        professores_q = professores_q.filter(Usuario.escola_id == escola_id)
        justificativas_q = justificativas_q.filter(Usuario.escola_id == escola_id)
        reservas_q = reservas_q.filter(Usuario.escola_id == escola_id)

    turmas_q = db.query(Turma).order_by(Turma.nome)
    if escola_id:
        turmas_q = turmas_q.filter(Turma.escola_id == escola_id)
    turmas_disponiveis = turmas_q.all()

    if turma_id:
        turma = next((t for t in turmas_disponiveis if t.id == turma_id), None)
        if not turma:
            raise HTTPException(404, "Turma nao encontrada")
        alunos_q = alunos_q.filter(Aluno.turma_id == turma_id)

    alunos = alunos_q.order_by(Usuario.nome).all()
    aluno_ids = [a.id for a in alunos]
    medias = {}
    frequencias = {}
    faltas_por_aluno = {}
    if aluno_ids:
        medias = dict(
            db.query(Nota.aluno_id, func.round(cast(func.avg(Nota.media), Numeric), 2))
            .filter(Nota.aluno_id.in_(aluno_ids), Nota.media.isnot(None))
            .group_by(Nota.aluno_id)
            .all()
        )
        freq_rows = (
            db.query(
                Frequencia.aluno_id,
                func.count(Frequencia.id),
                func.sum(case((Frequencia.presente == True, 1), else_=0)),
            )
            .filter(Frequencia.aluno_id.in_(aluno_ids))
            .group_by(Frequencia.aluno_id)
            .all()
        )
        for aluno_id, total, presentes in freq_rows:
            if total:
                presentes = presentes or 0
                frequencias[aluno_id] = round(presentes * 100 / total, 2)
                faltas_por_aluno[aluno_id] = total - presentes

    responsaveis = {}
    if aluno_ids:
        for resp in (
            db.query(Responsavel)
            .join(Usuario, Responsavel.usuario_id == Usuario.id)
            .filter(Responsavel.aluno_id.in_(aluno_ids), Usuario.ativo == True)
            .all()
        ):
            responsaveis.setdefault(resp.aluno_id, resp)

    alunos_em_risco = []
    responsaveis_nao_vinculados = []
    for aluno in alunos:
        motivos = []
        frequencia = frequencias.get(aluno.id)
        media = medias.get(aluno.id)
        tem_responsavel = aluno.id in responsaveis
        nivel_risco = "ok"
        if frequencia is not None and frequencia < 75:
            motivos.append("frequencia abaixo de 75%")
            nivel_risco = "alto"
        if media is not None and media < 5:
            motivos.append("media abaixo de 5")
            nivel_risco = "alto"
        elif media is not None and media < 6:
            motivos.append("media abaixo de 6")
            if nivel_risco != "alto":
                nivel_risco = "medio"
        if not tem_responsavel:
            motivos.append("sem responsavel vinculado")
            if nivel_risco == "ok":
                nivel_risco = "medio"

        if motivos:
            alunos_em_risco.append({
                "id": aluno.id,
                "nome": aluno.usuario.nome,
                "turma": aluno.turma.nome if aluno.turma else "Sem turma",
                "turma_id": aluno.turma_id,
                "frequencia": frequencia,
                "media": media,
                "motivos": motivos,
                "nivel_risco": nivel_risco,
            })

        if not tem_responsavel:
            responsaveis_nao_vinculados.append({
                "id": aluno.id,
                "nome": aluno.usuario.nome,
                "matricula": aluno.matricula,
                "turma": aluno.turma.nome if aluno.turma else "Sem turma",
            })

    alunos_em_risco.sort(key=lambda x: {"alto": 0, "medio": 1}.get(x["nivel_risco"], 2))

    alunos_em_atencao = sorted(
        (
            {
                "id": aluno.id,
                "nome": aluno.usuario.nome,
                "turma": aluno.turma.nome if aluno.turma else "Sem turma",
                "turma_id": aluno.turma_id,
                "frequencia": frequencias.get(aluno.id),
                "faltas": faltas_por_aluno.get(aluno.id),
            }
            for aluno in alunos
            if faltas_por_aluno.get(aluno.id, 0) > 0
        ),
        key=lambda x: (-(x["faltas"] or 0), x["frequencia"] if x["frequencia"] is not None else 100),
    )[:10]

    professores = professores_q.order_by(Usuario.nome).all()
    professores_pendentes = []
    for professor in professores:
        disciplinas = [d for d in professor.disciplinas if d.ativo]
        if current_user.perfil.value != "admin":
            disciplinas = [d for d in disciplinas if d.turma and d.turma.escola_id == escola_id]
        if not disciplinas:
            continue

        pendencias = []
        disciplina_ids = [d.id for d in disciplinas]
        turma_ids = list({d.turma_id for d in disciplinas if d.turma_id})

        notas_count = db.query(func.count(Nota.id)).filter(Nota.disciplina_id.in_(disciplina_ids), Nota.ano_letivo == ano_atual).scalar() or 0
        freq_count = db.query(func.count(Frequencia.id)).filter(Frequencia.disciplina_id.in_(disciplina_ids)).scalar() or 0
        cron_count = 0
        if turma_ids:
            cron_count = db.query(func.count(CronogramaAula.id)).filter(
                CronogramaAula.professor_id == professor.id,
                CronogramaAula.turma_id.in_(turma_ids),
                CronogramaAula.ano_letivo == ano_atual,
            ).scalar() or 0

        if notas_count == 0:
            pendencias.append("notas nao lancadas")
        if freq_count == 0:
            pendencias.append("frequencia nao lancada")
        if cron_count == 0:
            pendencias.append("cronograma incompleto")

        if pendencias:
            professores_pendentes.append({
                "id": professor.id,
                "nome": professor.usuario.nome,
                "disciplinas": [d.nome for d in disciplinas],
                "pendencias": pendencias,
            })

    justificativas_pendentes = [
        {
            "id": item.id,
            "aluno": item.aluno.usuario.nome if item.aluno and item.aluno.usuario else f"Aluno {item.aluno_id}",
            "status": item.status,
            "created_at": item.created_at,
        }
        for item in justificativas_q.filter(Justificativa.status == "pendente").order_by(Justificativa.created_at.desc()).limit(10).all()
    ]

    reservas_pendentes = [
        {
            "id": item.id,
            "professor": item.professor.usuario.nome if item.professor and item.professor.usuario else f"Professor {item.professor_id}",
            "data": item.data,
            "horario_inicio": item.horario_inicio,
            "horario_fim": item.horario_fim,
            "status": item.status,
        }
        for item in reservas_q.filter(Reserva.status == "pendente").order_by(Reserva.created_at.desc()).limit(10).all()
    ]

    cards = [
        {
            "chave": "alunos_risco",
            "titulo": "Alunos em risco",
            "valor": len(alunos_em_risco),
            "descricao": "Frequencia, media ou vinculo familiar exigem acao.",
        },
        {
            "chave": "professores_pendentes",
            "titulo": "Professores com pendencias",
            "valor": len(professores_pendentes),
            "descricao": "Lancamentos ou cronogramas ainda nao concluidos.",
        },
        {
            "chave": "justificativas_pendentes",
            "titulo": "Justificativas aguardando analise",
            "valor": len(justificativas_pendentes),
            "descricao": "Demandas academicas pendentes de decisao.",
        },
        {
            "chave": "reservas_pendentes",
            "titulo": "Reservas aguardando aprovacao",
            "valor": len(reservas_pendentes),
            "descricao": "Solicitacoes de laboratorio aguardando resposta.",
        },
        {
            "chave": "responsaveis_nao_vinculados",
            "titulo": "Responsaveis nao vinculados",
            "valor": len(responsaveis_nao_vinculados),
            "descricao": "Alunos sem vinculo familiar registrado.",
        },
    ]

    return {
        "cards": cards,
        "alunos_em_risco": alunos_em_risco[:10],
        "alunos_em_atencao": alunos_em_atencao,
        "professores_pendentes": professores_pendentes[:10],
        "justificativas_pendentes": justificativas_pendentes,
        "reservas_pendentes": reservas_pendentes,
        "responsaveis_nao_vinculados": responsaveis_nao_vinculados[:10],
        "turmas": [{"id": t.id, "nome": t.nome} for t in turmas_disponiveis],
        "turma_id": turma_id,
    }
