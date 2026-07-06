"""Regressao: a tela "Minhas Notas" do aluno mostrava "Disciplina 1" (o ID
numerico) em vez do nome real da materia, porque NotaOut/FrequenciaOut so
tinham disciplina_id e o front nunca resolvia o nome. Adiciona
`disciplina_nome` (via property no model) nos dois schemas.
"""
from conftest import auth_headers, mk_aluno, mk_disciplina, mk_escola, mk_professor, mk_turma
from models.models import Frequencia, Nota


def test_lista_notas_do_aluno_inclui_nome_da_disciplina(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    disciplina.nome = "Matematica"
    db.commit()
    aluno = mk_aluno(db, escola, turma)

    nota = Nota(aluno_id=aluno.aluno.id, disciplina_id=disciplina.id, bimestre=1, nota_1=8, ano_letivo=2026)
    db.add(nota)
    db.commit()

    resp = client.get("/api/notas/", headers=auth_headers(aluno))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) == 1
    assert body[0]["disciplina_nome"] == "Matematica"


def test_lista_frequencia_do_aluno_inclui_nome_da_disciplina(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    disciplina.nome = "Historia"
    db.commit()
    aluno = mk_aluno(db, escola, turma)

    freq = Frequencia(aluno_id=aluno.aluno.id, disciplina_id=disciplina.id, data="2026-01-01", presente=True)
    db.add(freq)
    db.commit()

    resp = client.get("/api/frequencia/", headers=auth_headers(aluno))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) == 1
    assert body[0]["disciplina_nome"] == "Historia"
