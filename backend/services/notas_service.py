"""Recalculo da media do bimestre somando as provas (Nota.nota_1/nota_2, cada
uma com sua propria recuperacao) com as notas de Tarefa e Atividade (Mural)
que o professor vinculou a uma disciplina/bimestre. Decisao de produto: media
simples de tudo que existir (provas + cada entrega corrigida), sem peso
diferente entre elas.
"""
from sqlalchemy.orm import Session

from models.models import Nota, NotaComponente

SLOTS_VALIDOS = {"nota_1", "nota_2", "nota_recuperacao", "nota_recuperacao_2"}


def _melhor_nota(nota: float | None, recuperacao: float | None) -> float | None:
    """Vale o maior entre a nota e sua recuperacao (cada par avaliado
    separado: nota_1 com nota_recuperacao, nota_2 com nota_recuperacao_2)."""
    if nota is None:
        return recuperacao
    if recuperacao is None:
        return nota
    return max(nota, recuperacao)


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

    valor_1 = _melhor_nota(nota.nota_1, nota.nota_recuperacao)
    valor_2 = _melhor_nota(nota.nota_2, nota.nota_recuperacao_2)
    valores = [v for v in (valor_1, valor_2) if v is not None]
    valores.extend(c.valor for c in componentes)
    nota.media = round(sum(valores) / len(valores), 2) if valores else None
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


def aplicar_nota_slot(
    db: Session, *, aluno_id: int, disciplina_id: int, bimestre: int, ano_letivo: int,
    slot: str, valor: float,
) -> None:
    """Escreve o valor direto numa das colunas de Nota (nota_1/nota_2/
    nota_recuperacao/nota_recuperacao_2), substituindo o que estiver la, e
    recalcula a media do bimestre. Nao comita - quem chama controla a
    transacao."""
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
    setattr(nota, slot, valor)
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
