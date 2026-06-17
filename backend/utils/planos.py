from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from models.models import Aluno, Escola, PlanoSistema, Professor, Responsavel, Usuario

_LABELS = {"alunos": "alunos", "professores": "professores", "responsaveis": "responsaveis"}


def check_limite_plano(db: Session, escola_id: Optional[int], tipo: str) -> None:
    """Bloqueia a operacao se a escola ja atingiu o limite do plano contratado.

    tipo: "alunos" | "professores" | "responsaveis"
    Sem escola vinculada ou sem plano reconhecido (legado), nao bloqueia.
    """
    if not escola_id:
        return
    escola = db.query(Escola).filter(Escola.id == escola_id).first()
    if not escola or not escola.plano:
        return
    plano = db.query(PlanoSistema).filter(PlanoSistema.nome == escola.plano).first()
    if not plano:
        return

    if tipo == "alunos":
        limite = plano.limite_alunos
        atual = (
            db.query(Aluno)
            .join(Usuario, Usuario.id == Aluno.usuario_id)
            .filter(Usuario.escola_id == escola_id, Usuario.ativo == True)  # noqa: E712
            .count()
        )
    elif tipo == "professores":
        limite = plano.limite_professores
        atual = (
            db.query(Professor)
            .join(Usuario, Usuario.id == Professor.usuario_id)
            .filter(Usuario.escola_id == escola_id, Usuario.ativo == True)  # noqa: E712
            .count()
        )
    elif tipo == "responsaveis":
        limite = plano.limite_responsaveis
        atual = (
            db.query(Responsavel)
            .join(Aluno, Aluno.id == Responsavel.aluno_id)
            .join(Usuario, Usuario.id == Aluno.usuario_id)
            .filter(Usuario.escola_id == escola_id)
            .count()
        )
    else:
        raise ValueError(f"tipo invalido: {tipo}")

    if limite and limite > 0 and atual >= limite:
        raise HTTPException(
            403,
            f"Limite de {_LABELS[tipo]} do plano '{plano.nome}' atingido ({limite}). "
            "Fale com o suporte para fazer upgrade do plano.",
        )
