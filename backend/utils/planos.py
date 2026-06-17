from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from models.models import Aluno, Escola, EscolaPlano, PlanoSistema, Professor, Responsavel, Usuario

_LABELS = {"alunos": "alunos", "professores": "professores", "responsaveis": "responsaveis"}


def planos_da_escola(db: Session, escola_id: Optional[int]) -> list[PlanoSistema]:
    """Retorna todos os planos que contam para o limite da escola: o plano
    principal (Escola.plano, por nome) + qualquer plano adicional vinculado
    em EscolaPlano. Os beneficios (limites) de todos eles se somam."""
    if not escola_id:
        return []
    escola = db.query(Escola).filter(Escola.id == escola_id).first()
    if not escola:
        return []

    planos: dict[int, PlanoSistema] = {}
    if escola.plano:
        principal = db.query(PlanoSistema).filter(PlanoSistema.nome == escola.plano).first()
        if principal:
            planos[principal.id] = principal

    adicionais = (
        db.query(PlanoSistema)
        .join(EscolaPlano, EscolaPlano.plano_id == PlanoSistema.id)
        .filter(EscolaPlano.escola_id == escola_id)
        .all()
    )
    for p in adicionais:
        planos[p.id] = p

    return list(planos.values())


def check_limite_plano(db: Session, escola_id: Optional[int], tipo: str) -> None:
    """Bloqueia a operacao se a escola ja atingiu o limite somado de todos
    os seus planos (principal + adicionais) contratados.

    tipo: "alunos" | "professores" | "responsaveis"
    Sem escola vinculada ou sem nenhum plano reconhecido (legado), nao bloqueia.
    """
    planos = planos_da_escola(db, escola_id)
    if not planos:
        return

    if tipo == "alunos":
        limite = sum(p.limite_alunos or 0 for p in planos)
        atual = (
            db.query(Aluno)
            .join(Usuario, Usuario.id == Aluno.usuario_id)
            .filter(Usuario.escola_id == escola_id, Usuario.ativo == True)  # noqa: E712
            .count()
        )
    elif tipo == "professores":
        limite = sum(p.limite_professores or 0 for p in planos)
        atual = (
            db.query(Professor)
            .join(Usuario, Usuario.id == Professor.usuario_id)
            .filter(Usuario.escola_id == escola_id, Usuario.ativo == True)  # noqa: E712
            .count()
        )
    elif tipo == "responsaveis":
        limite = sum(p.limite_responsaveis or 0 for p in planos)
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
        nomes = ", ".join(p.nome for p in planos)
        raise HTTPException(
            403,
            f"Limite de {_LABELS[tipo]} dos planos contratados ({nomes}) atingido ({limite}). "
            "Fale com o suporte para fazer upgrade do plano ou contratar um pacote adicional.",
        )
