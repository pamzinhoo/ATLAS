"""Alertas automaticos para o responsavel do aluno.

Usa a mesma notificacao do sistema (Caixa de Entrada + aviso no celular).
Regras:
  - faltas:   3 ou mais faltas nos ultimos 7 dias (ao salvar a chamada)
  - presenca: presenca do ano abaixo de 75% com pelo menos 10 aulas (ao salvar a chamada)
  - nota:     media do bimestre abaixo de 6 (ao lancar/alterar a nota)
  - tarefa:   tarefa com prazo vencido ha ate 3 dias e sem entrega (rotina diaria)

Para nao incomodar:
  - cada tipo de alerta repete no maximo uma vez por periodo (DEDUPE_DIAS);
  - entre 21h e 7h (horario de Brasilia) o aviso fica na Caixa de Entrada,
    sem tocar no celular;
  - o responsavel pode desligar cada tipo (Responsavel.alertas_desligados).
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from models.models import Aluno, EntregaTarefa, Frequencia, Notificacao, Tarefa
from services.notificacoes import criar_notificacao

logger = logging.getLogger("atlas.alertas")

# Brasil sem horario de verao desde 2019.
BRASILIA = timezone(timedelta(hours=-3))

TIPOS = {
    "alerta_faltas": "Muitas faltas na semana",
    "alerta_presenca": "Presença abaixo de 75%",
    "alerta_nota": "Nota abaixo da média",
    "alerta_tarefa": "Tarefa não entregue",
}
DEDUPE_DIAS = {"alerta_faltas": 7, "alerta_presenca": 14, "alerta_nota": 60, "alerta_tarefa": 30}

LIMITE_FALTAS_SEMANA = 3
LIMITE_PRESENCA = 75.0
MIN_AULAS_PRESENCA = 10
MEDIA_MINIMA = 6.0
DIAS_TAREFA_ATRASADA = 3


def agora_brasilia() -> datetime:
    return datetime.now(BRASILIA)


def horario_silencioso(momento: Optional[datetime] = None) -> bool:
    hora = (momento or agora_brasilia()).hour
    return hora >= 21 or hora < 7


def _primeiro_nome(aluno: Aluno) -> str:
    nome = (aluno.usuario.nome if aluno.usuario else "") or "O aluno"
    return nome.strip().split()[0]


def _ja_avisado(db: Session, usuario_id: int, tipo: str, chave: Optional[str] = None) -> bool:
    """Ja existe aviso deste tipo (e desta chave, quando houver) no periodo?"""
    desde = datetime.now(timezone.utc) - timedelta(days=DEDUPE_DIAS[tipo])
    q = db.query(Notificacao.id).filter(
        Notificacao.usuario_id == usuario_id,
        Notificacao.tipo == tipo,
        Notificacao.created_at >= desde.replace(tzinfo=None),
    )
    if chave:
        q = q.filter(Notificacao.link.like(f"%#{chave}"))
    return db.query(q.exists()).scalar()


def _avisar_responsaveis(db: Session, aluno: Aluno, tipo: str, titulo: str, mensagem: str,
                         rota: str, chave: Optional[str] = None) -> int:
    """Cria o aviso para cada responsavel do aluno que nao desligou o tipo."""
    enviados = 0
    silencioso = horario_silencioso()
    for resp in aluno.responsaveis or []:
        if not resp.usuario_id:
            continue
        if tipo in (resp.alertas_desligados or []):
            continue
        if _ja_avisado(db, resp.usuario_id, tipo, chave):
            continue
        # A chave fica no fim do link (depois de um segundo '#') so para evitar
        # repetir o mesmo aviso; o app abre a rota antes dela.
        link = f"#{rota}" + (f"#{chave}" if chave else "")
        criar_notificacao(
            db,
            usuario_id=resp.usuario_id,
            titulo=titulo,
            mensagem=mensagem,
            tipo=tipo,
            link=link,
            enviar_push=not silencioso,
        )
        enviados += 1
    return enviados


def alertar_apos_chamada(db: Session, aluno_ids: Iterable[int], data_chamada: str) -> int:
    """Depois de salvar a chamada: muitas faltas na semana e presenca do ano."""
    hoje = agora_brasilia().date()
    try:
        dia = datetime.strptime(str(data_chamada)[:10], "%Y-%m-%d").date()
    except ValueError:
        return 0
    # Chamada de data antiga (lancamento atrasado) nao gera alerta de "semana".
    chamada_recente = (hoje - dia).days <= 7
    inicio_semana = (hoje - timedelta(days=6)).isoformat()
    inicio_ano = f"{hoje.year}-01-01"
    enviados = 0
    for aluno_id in set(aluno_ids):
        aluno = db.query(Aluno).filter(Aluno.id == aluno_id).first()
        if not aluno or not aluno.responsaveis:
            continue
        nome = _primeiro_nome(aluno)
        registros = db.query(Frequencia.data, Frequencia.presente).filter(
            Frequencia.aluno_id == aluno_id,
            Frequencia.data >= inicio_ano,
            Frequencia.data <= hoje.isoformat(),
        ).all()
        if chamada_recente:
            # Conta dias com falta (3 aulas perdidas no mesmo dia = 1 dia).
            faltas_semana = len({str(d)[:10] for d, p in registros if not p and str(d) >= inicio_semana})
            if faltas_semana >= LIMITE_FALTAS_SEMANA:
                enviados += _avisar_responsaveis(
                    db, aluno, "alerta_faltas",
                    f"{nome} faltou {faltas_semana} dias esta semana",
                    f"{nome} teve faltas em {faltas_semana} dias nos últimos 7 dias. "
                    "Se houver um motivo, você pode enviar a justificativa pelo ATLAS.",
                    "justificativas",
                )
        total = len(registros)
        if total >= MIN_AULAS_PRESENCA:
            presentes = sum(1 for _, p in registros if p)
            pct = presentes * 100.0 / total
            if pct < LIMITE_PRESENCA:
                pct_txt = f"{int(pct * 10) / 10:.1f}".replace(".", ",").replace(",0", "")
                enviados += _avisar_responsaveis(
                    db, aluno, "alerta_presenca",
                    f"A presença de {nome} está em {pct_txt}%",
                    f"O mínimo é 75%. Abaixo disso {nome} pode reprovar por falta. "
                    "Converse com a escola se precisar de ajuda.",
                    "frequencia",
                )
    return enviados


def alertar_nota_baixa(db: Session, aluno: Aluno, disciplina_id: int, disciplina_nome: str,
                       bimestre: int, media: Optional[float]) -> int:
    """Ao lancar ou alterar a nota: media do bimestre abaixo de 6."""
    if media is None or media >= MEDIA_MINIMA or not aluno.responsaveis:
        return 0
    nome = _primeiro_nome(aluno)
    media_txt = f"{int(media * 10) / 10:.1f}".replace(".", ",")
    return _avisar_responsaveis(
        db, aluno, "alerta_nota",
        f"{nome} ficou abaixo da média em {disciplina_nome}",
        f"Média do {bimestre}º bimestre: {media_txt}. A média para passar é 6,0.",
        "notas",
        chave=f"nota-{disciplina_id}-{bimestre}",
    )


def rodar_alertas_diarios(db: Session) -> dict:
    """Rotina diaria: tarefas vencidas ha poucos dias e sem entrega."""
    hoje = agora_brasilia().date()
    desde = (hoje - timedelta(days=DIAS_TAREFA_ATRASADA)).isoformat()
    tarefas = db.query(Tarefa).filter(
        Tarefa.ativo == True,  # noqa: E712
        Tarefa.prazo != None,  # noqa: E711
        Tarefa.prazo >= desde,
        Tarefa.prazo < hoje.isoformat(),
        Tarefa.turma_id != None,  # noqa: E711
    ).all()
    enviados = 0
    for tarefa in tarefas:
        entregaram = {
            aid for (aid,) in db.query(EntregaTarefa.aluno_id).filter(EntregaTarefa.tarefa_id == tarefa.id).all()
        }
        alunos = db.query(Aluno).filter(Aluno.turma_id == tarefa.turma_id).all()
        try:
            prazo_txt = datetime.strptime(str(tarefa.prazo)[:10], "%Y-%m-%d").strftime("%d/%m")
        except ValueError:
            prazo_txt = str(tarefa.prazo)
        materia = tarefa.disciplina.nome if getattr(tarefa, "disciplina", None) else ""
        for aluno in alunos:
            if aluno.id in entregaram or not aluno.responsaveis:
                continue
            nome = _primeiro_nome(aluno)
            enviados += _avisar_responsaveis(
                db, aluno, "alerta_tarefa",
                f"{nome} não entregou uma tarefa",
                f"\"{tarefa.titulo}\"{f' ({materia})' if materia else ''}: o prazo era {prazo_txt}.",
                "tarefas",
                chave=f"tarefa-{tarefa.id}-{aluno.id}",
            )
    db.commit()
    logger.info("alertas.diarios tarefas=%s avisos=%s", len(tarefas), enviados)
    return {"tarefas_verificadas": len(tarefas), "avisos_enviados": enviados}
