from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
from datetime import date
from database import get_db
from models.models import Conquista, Aluno, Ranking, Frequencia, Nota, Notificacao, Usuario
from utils.security import get_current_user, require_perfil

router = APIRouter(tags=["Conquistas"])

BADGE_CATALOG = {
    "frequencia_100":   {"titulo": "Presença Total",       "icone": "🏆", "descricao": "100% de frequência no mês"},
    "top1_turma":       {"titulo": "Melhor da Turma",       "icone": "🥇", "descricao": "1º lugar no ranking da turma"},
    "top3_turma":       {"titulo": "Pódio",                 "icone": "🥉", "descricao": "Top 3 no ranking da turma"},
    "media_10":         {"titulo": "Nota Máxima",           "icone": "⭐", "descricao": "Média 10 em uma disciplina"},
    "media_acima_9":    {"titulo": "Excelência Acadêmica",  "icone": "🎯", "descricao": "Média acima de 9 em uma disciplina"},
    "todas_aprovado":   {"titulo": "Aprovado em Tudo",      "icone": "🎓", "descricao": "Aprovado em todas as disciplinas"},
    "entrega_tarefa":   {"titulo": "Dedicado",              "icone": "📝", "descricao": "Entregou 5 tarefas em dia"},
}


@router.get("/")
def list_conquistas(
    aluno_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    if current_user.perfil.value == "aluno":
        if not current_user.aluno:
            return []
        aluno_id = current_user.aluno.id
    elif current_user.perfil.value == "responsavel":
        if not current_user.responsavel:
            return []
        aluno_id = current_user.responsavel.aluno_id

    q = db.query(Conquista)
    if aluno_id:
        q = q.filter(Conquista.aluno_id == aluno_id)
    return [{
        "id": c.id, "tipo": c.tipo, "titulo": c.titulo,
        "descricao": c.descricao, "icone": c.icone,
        "data_conquista": c.data_conquista,
    } for c in q.order_by(Conquista.created_at.desc()).all()]


@router.post("/verificar/{aluno_id}")
def verificar_e_conceder(
    aluno_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_perfil("professor", "coordenador", "diretor", "admin")),
):
    aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
    if not aluno:
        raise HTTPException(404, "Aluno não encontrado")

    concedidas = []
    hoje = str(date.today())
    existentes = {c.tipo for c in db.query(Conquista).filter(Conquista.aluno_id == aluno_id).all()}

    def award(tipo):
        if tipo in existentes:
            return
        b = BADGE_CATALOG[tipo]
        c = Conquista(aluno_id=aluno_id, tipo=tipo, titulo=b["titulo"],
                      descricao=b["descricao"], icone=b["icone"], data_conquista=hoje)
        db.add(c)
        db.add(Notificacao(
            usuario_id=aluno.usuario_id,
            titulo=f"Conquista desbloqueada: {b['titulo']}",
            mensagem=b["descricao"], tipo="conquista",
        ))
        concedidas.append(tipo)

    # Verifica frequência 100%
    mes_atual = hoje[:7]
    from sqlalchemy import func, extract
    total = db.query(Frequencia).filter(
        Frequencia.aluno_id == aluno_id,
        Frequencia.data.like(f"{mes_atual}%"),
    ).count()
    presentes = db.query(Frequencia).filter(
        Frequencia.aluno_id == aluno_id,
        Frequencia.data.like(f"{mes_atual}%"),
        Frequencia.presente == True,
    ).count()
    if total > 0 and presentes == total:
        award("frequencia_100")

    # Verifica ranking
    ranking = db.query(Ranking).filter(Ranking.aluno_id == aluno_id).order_by(Ranking.created_at.desc()).first()
    if ranking:
        if ranking.posicao == 1:
            award("top1_turma")
        if ranking.posicao <= 3:
            award("top3_turma")

    # Verifica notas
    ano = int(hoje[:4])
    notas = db.query(Nota).filter(Nota.aluno_id == aluno_id, Nota.ano_letivo == ano).all()
    if notas:
        medias = [n.media for n in notas if n.media is not None]
        if any(m >= 10 for m in medias):
            award("media_10")
        if any(m >= 9 for m in medias):
            award("media_acima_9")
        # Aprovado em tudo: pelo menos 1 nota por bim e média >= 6 em todas
        disc_medias = {}
        for n in notas:
            if n.disciplina_id not in disc_medias:
                disc_medias[n.disciplina_id] = []
            if n.media is not None:
                disc_medias[n.disciplina_id].append(n.media)
        if disc_medias and all(
            len(ms) > 0 and sum(ms) / len(ms) >= 6
            for ms in disc_medias.values()
        ):
            award("todas_aprovado")

    db.commit()
    return {"concedidas": concedidas, "total": len(concedidas)}


@router.get("/catalogo")
def get_catalogo():
    return BADGE_CATALOG
