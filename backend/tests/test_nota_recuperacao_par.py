"""Regressao 1: PUT /notas/{id} quebrava com 422 "[object Object]" quando o
front reenviava aluno_id/disciplina_id/bimestre/ano_letivo (campos que
NotaUpdate nao aceita, extra=forbid) - acontecia sempre que uma Nota ja
existia antes do professor editar (ex.: criada automaticamente por uma
Tarefa/Atividade avaliada). Regressao 2/feature: recuperacao vira par com
nota_1 e nota_2 (nota_recuperacao/nota_recuperacao_2); vale o maior de cada
par, e o resultado entra na mesma media simples do bimestre.
"""
from conftest import auth_headers, mk_aluno, mk_disciplina, mk_escola, mk_professor, mk_turma
from models.models import Nota


def test_put_nota_so_com_campos_editaveis_nao_da_422(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_create = client.post(
        "/api/notas/",
        json={"aluno_id": aluno.aluno.id, "disciplina_id": disciplina.id, "bimestre": 1, "nota_1": 5, "ano_letivo": 2026},
        headers=auth_headers(professor),
    )
    assert resp_create.status_code == 200, resp_create.text
    nota_id = resp_create.json()["id"]

    # Exatamente o payload problematico: so os campos que NotaUpdate aceita,
    # sem aluno_id/disciplina_id/bimestre/ano_letivo.
    resp_update = client.put(
        f"/api/notas/{nota_id}",
        json={"nota_1": 2, "nota_2": 8, "nota_recuperacao": 6, "observacao": None},
        headers=auth_headers(professor),
    )
    assert resp_update.status_code == 200, resp_update.text


def test_put_nota_com_campos_extras_e_rejeitado(client, db):
    """Confirma o formato do bug original: se alguem reenviar os campos que
    soh fazem sentido no create, o backend rejeita com 422 (nao 500) -
    o problema real era o FRONT mandar esses campos indevidamente."""
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_create = client.post(
        "/api/notas/",
        json={"aluno_id": aluno.aluno.id, "disciplina_id": disciplina.id, "bimestre": 1, "nota_1": 5, "ano_letivo": 2026},
        headers=auth_headers(professor),
    )
    nota_id = resp_create.json()["id"]

    resp_update = client.put(
        f"/api/notas/{nota_id}",
        json={
            "aluno_id": aluno.aluno.id, "disciplina_id": disciplina.id, "bimestre": 1, "ano_letivo": 2026,
            "nota_1": 2, "nota_2": 8, "nota_recuperacao": 6,
        },
        headers=auth_headers(professor),
    )
    assert resp_update.status_code == 422


def test_recuperacao_1_e_2_valem_o_maior_do_par(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    # nota_1=2, recuperacao_1=6 -> vale 6 / nota_2=8, recuperacao_2=5 -> vale 8
    # media = (6 + 8) / 2 = 7.0
    resp = client.post(
        "/api/notas/",
        json={
            "aluno_id": aluno.aluno.id, "disciplina_id": disciplina.id, "bimestre": 1, "ano_letivo": 2026,
            "nota_1": 2, "nota_2": 8, "nota_recuperacao": 6, "nota_recuperacao_2": 5,
        },
        headers=auth_headers(professor),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["media"] == 7.0


def test_nota_maior_que_recuperacao_permanece_a_nota(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    # nota_1=9 > recuperacao_1=4 -> vale 9 / nota_2=7 > recuperacao_2=3 -> vale 7
    # media = (9 + 7) / 2 = 8.0
    resp = client.post(
        "/api/notas/",
        json={
            "aluno_id": aluno.aluno.id, "disciplina_id": disciplina.id, "bimestre": 1, "ano_letivo": 2026,
            "nota_1": 9, "nota_2": 7, "nota_recuperacao": 4, "nota_recuperacao_2": 3,
        },
        headers=auth_headers(professor),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["media"] == 8.0


def test_recuperacao_atualizada_via_put_recalcula_media(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_create = client.post(
        "/api/notas/",
        json={"aluno_id": aluno.aluno.id, "disciplina_id": disciplina.id, "bimestre": 1, "ano_letivo": 2026, "nota_1": 3, "nota_2": 4},
        headers=auth_headers(professor),
    )
    nota_id = resp_create.json()["id"]
    assert resp_create.json()["media"] == 3.5

    resp_update = client.put(
        f"/api/notas/{nota_id}",
        json={"nota_recuperacao": 9, "nota_recuperacao_2": 9},
        headers=auth_headers(professor),
    )
    assert resp_update.status_code == 200, resp_update.text
    # (max(3,9) + max(4,9)) / 2 = 9.0
    assert resp_update.json()["media"] == 9.0

    nota = db.query(Nota).filter(Nota.id == nota_id).first()
    assert nota.media == 9.0
