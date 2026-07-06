"""Regressao para a otimizacao de N+1 em routers/risco.py: o resultado dos
endpoints de risco/desempenho precisa ser identico ao comportamento anterior
(1 query por aluno), so que agora usando queries em lote. Cobre 2 turmas
diferentes na mesma escola para validar o agrupamento por turma_id.
"""
from datetime import date

from models.models import Frequencia, Nota, PerfilEnum
from conftest import (
    auth_headers,
    mk_aluno,
    mk_coordenador_ou_diretor,
    mk_disciplina,
    mk_escola,
    mk_professor,
    mk_turma,
)


def _add_nota(db, aluno, disciplina, bimestre, media):
    db.add(Nota(
        aluno_id=aluno.aluno.id,
        disciplina_id=disciplina.id,
        bimestre=bimestre,
        media=media,
        ano_letivo=date.today().year,
    ))
    db.commit()


def _add_frequencia(db, aluno, disciplina, presente, n=1):
    for _ in range(n):
        db.add(Frequencia(aluno_id=aluno.aluno.id, disciplina_id=disciplina.id, data="2026-01-01", presente=presente))
    db.commit()


def test_risco_reprovacao_agrupa_por_turma_corretamente(client, db):
    escola = mk_escola(db)
    turma_a = mk_turma(db, escola, "Turma A")
    turma_b = mk_turma(db, escola, "Turma B")
    professor = mk_professor(db, escola, "Prof")
    disc_a = mk_disciplina(db, professor, turma_a)
    disc_b = mk_disciplina(db, professor, turma_b)

    aluno_a = mk_aluno(db, escola, turma_a, "Aluno A")
    aluno_b = mk_aluno(db, escola, turma_b, "Aluno B")

    # aluno_a: media baixa (risco), frequencia boa
    _add_nota(db, aluno_a, disc_a, 1, 4.0)
    _add_frequencia(db, aluno_a, disc_a, True, n=8)
    _add_frequencia(db, aluno_a, disc_a, False, n=2)

    # aluno_b: media boa, frequencia baixa (risco)
    _add_nota(db, aluno_b, disc_b, 1, 8.0)
    _add_frequencia(db, aluno_b, disc_b, True, n=5)
    _add_frequencia(db, aluno_b, disc_b, False, n=5)

    diretor = mk_coordenador_ou_diretor(db, escola, PerfilEnum.diretor, "Diretor")
    diretor_headers = auth_headers(diretor)

    resp = client.get("/api/analytics/risco-reprovacao", headers=diretor_headers)
    assert resp.status_code == 200
    by_nome = {r["aluno_nome"]: r for r in resp.json()}

    assert by_nome["Aluno A"]["media_geral"] == 4.0
    assert by_nome["Aluno A"]["frequencia_percentual"] == 80.0
    assert by_nome["Aluno A"]["nivel_risco"] == "alto"

    assert by_nome["Aluno B"]["media_geral"] == 8.0
    assert by_nome["Aluno B"]["frequencia_percentual"] == 50.0
    assert by_nome["Aluno B"]["nivel_risco"] == "alto"

    # notas de disc_b nao devem vazar para o calculo do aluno_a (agrupamento por turma):
    # cada aluno so pode ter, no maximo, as notas da sua propria disciplina/turma
    assert len(by_nome["Aluno A"]["disciplinas_risco"]) == 1
    assert len(by_nome["Aluno B"]["disciplinas_risco"]) == 0


def test_desempenho_turma_agrega_notas_da_turma(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola, "Turma C")
    professor = mk_professor(db, escola, "Prof C")
    disciplina = mk_disciplina(db, professor, turma)

    aluno1 = mk_aluno(db, escola, turma, "Aluno 1")
    aluno2 = mk_aluno(db, escola, turma, "Aluno 2")
    _add_nota(db, aluno1, disciplina, 1, 6.0)
    _add_nota(db, aluno2, disciplina, 1, 8.0)

    diretor = mk_coordenador_ou_diretor(db, escola, PerfilEnum.diretor, "Diretor C")
    headers = auth_headers(diretor)

    resp = client.get(f"/api/analytics/desempenho-turma/{turma.id}", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_alunos"] == 2
    assert data["media_geral_turma"] == 7.0
    disc_entry = next(d for d in data["disciplinas"] if d["disciplina"] == disciplina.nome)
    assert disc_entry["bim1_media"] == 7.0
    assert disc_entry["bim1_total"] == 2
    assert disc_entry["bim1_aprovados"] == 2
