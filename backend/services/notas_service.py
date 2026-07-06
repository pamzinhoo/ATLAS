"""Recalculo da media do bimestre somando as provas (Nota.nota_1/nota_2)
com as notas de Tarefa e Atividade (Mural) que o professor vinculou a uma
disciplina/bimestre. Decisao de produto: media simples de tudo que existir
(provas + cada entrega corrigida), sem peso diferente entre elas.
"""
from sqlalchemy.orm import Session

from models.models import Nota, NotaComponente


def _media_simples(valores: list[float], nota_recuperacao: float | None) -> float | None:
    if not valores:
        return None
    base = sum(valores) / len(valores)
    if base < 6.0 and nota_recuperacao is not None:
        return round(max(base, nota_recuperacao), 2)
    return round(base, 2)


def recalcular_media(db: Session, aluno_id: int, disciplina_id: int, bimestre: int, ano_letivo: int) -> Nota:
    nota = db.query(Nota).filter(
        Nota.aluno_id == aluno_id,
        Nota.disciplina_id == disciplina_id,
        Nota.bimestre == bimestre,
        Nota.ano_letivo == ano_letivo,
    ).first()
    if not nota:
        nota = Nota(aluno_id=aluno_id, disciplina_id=disciplina_id, bimestre=bimestre, ano_letivo=ano_letivo)
        db.add(nota)
        db.flush()

    componentes = db.query(NotaComponente).filter(
        NotaComponente.aluno_id == aluno_id,
        NotaComponente.disciplina_id == disciplina_id,
        NotaComponente.bimestre == bimestre,
        NotaComponente.ano_letivo == ano_letivo,
    ).all()

    valores = [v for v in (nota.nota_1, nota.nota_2) if v is not None]
    valores.extend(c.valor for c in componentes)
    nota.media = _media_simples(valores, nota.nota_recuperacao)
    db.flush()
    return nota


def upsert_componente(
    db: Session, *, aluno_id: int, disciplina_id: int, bimestre: int, ano_letivo: int,
    origem: str, origem_entrega_id: int, valor: float,
) -> None:
    """Cria/atualiza a nota de uma entrega (Tarefa ou Atividade) e recalcula
    a media do bimestre. Nao comita - quem chama controla a transacao."""
    comp = db.query(NotaComponente).filter(
        NotaComponente.origem == origem,
        NotaComponente.origem_entrega_id == origem_entrega_id,
    ).first()
    if comp:
        comp.aluno_id = aluno_id
        comp.disciplina_id = disciplina_id
        comp.bimestre = bimestre
        comp.ano_letivo = ano_letivo
        comp.valor = valor
    else:
        comp = NotaComponente(
            aluno_id=aluno_id, disciplina_id=disciplina_id, bimestre=bimestre,
            ano_letivo=ano_letivo, origem=origem, origem_entrega_id=origem_entrega_id, valor=valor,
        )
        db.add(comp)
    db.flush()
    recalcular_media(db, aluno_id, disciplina_id, bimestre, ano_letivo)


def remover_componentes_de_origem(db: Session, *, origem: str, origem_entrega_ids: list[int]) -> None:
    """Remove os componentes de uma lista de entregas (ex.: tarefa/atividade
    apagada) e recalcula a media de cada combinacao aluno/disciplina/bimestre
    afetada. Nao comita - quem chama controla a transacao."""
    if not origem_entrega_ids:
        return
    afetados = db.query(NotaComponente).filter(
        NotaComponente.origem == origem,
        NotaComponente.origem_entrega_id.in_(origem_entrega_ids),
    ).all()
    chaves = {(c.aluno_id, c.disciplina_id, c.bimestre, c.ano_letivo) for c in afetados}
    for c in afetados:
        db.delete(c)
    db.flush()
    for aluno_id, disciplina_id, bimestre, ano_letivo in chaves:
        recalcular_media(db, aluno_id, disciplina_id, bimestre, ano_letivo)
