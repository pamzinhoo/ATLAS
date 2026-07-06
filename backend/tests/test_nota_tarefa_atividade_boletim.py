"""Regressao/feature: nota de Tarefa e de Atividade (Mural) tem que somar com
a media do bimestre no boletim do aluno. Decisao de produto: media simples de
tudo (nota_1 + nota_2 + cada entrega corrigida daquele bimestre/disciplina).
"""
from conftest import auth_headers, mk_aluno, mk_disciplina, mk_escola, mk_professor, mk_turma
from models.models import Nota, NotaComponente


def _png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\n" + b"0" * 32


def test_nota_de_tarefa_corrigida_vira_media_do_bimestre(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_tarefa = client.post(
        "/api/tarefas/",
        data={
            "titulo": "Tarefa 1", "disciplina_id": str(disciplina.id),
            "turma_id": str(turma.id), "bimestre": "1", "ano_letivo": "2026",
        },
        headers=auth_headers(professor),
    )
    assert resp_tarefa.status_code == 200, resp_tarefa.text
    tarefa_id = resp_tarefa.json()["id"]

    resp_entrega = client.post(
        f"/api/tarefas/{tarefa_id}/entregar",
        data={"conteudo": "Minha resposta"},
        headers=auth_headers(aluno),
    )
    entrega_id = resp_entrega.json()["id"]

    resp_corrigir = client.put(
        f"/api/tarefas/{tarefa_id}/entregas/{entrega_id}/corrigir",
        params={"nota": 8},
        headers=auth_headers(professor),
    )
    assert resp_corrigir.status_code == 200, resp_corrigir.text

    nota = db.query(Nota).filter(
        Nota.aluno_id == aluno.aluno.id, Nota.disciplina_id == disciplina.id,
        Nota.bimestre == 1, Nota.ano_letivo == 2026,
    ).first()
    assert nota is not None
    assert nota.media == 8.0

    resp_boletim = client.get(
        f"/api/notas/boletim/{aluno.aluno.id}", params={"ano_letivo": 2026}, headers=auth_headers(aluno),
    )
    assert resp_boletim.status_code == 200, resp_boletim.text
    disc_nome = disciplina.nome
    assert resp_boletim.json()["disciplinas"][disc_nome]["bimestre_1"]["media"] == 8.0


def test_nota_de_prova_soma_com_nota_de_tarefa_media_simples(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    # Prova (nota_1 = 5) lancada primeiro via Lancar Notas
    resp_nota = client.post(
        "/api/notas/",
        json={
            "aluno_id": aluno.aluno.id, "disciplina_id": disciplina.id, "bimestre": 1,
            "nota_1": 5, "ano_letivo": 2026,
        },
        headers=auth_headers(professor),
    )
    assert resp_nota.status_code == 200, resp_nota.text
    assert resp_nota.json()["media"] == 5.0

    # Tarefa do mesmo bimestre/disciplina, nota 8
    resp_tarefa = client.post(
        "/api/tarefas/",
        data={
            "titulo": "Tarefa 1", "disciplina_id": str(disciplina.id),
            "turma_id": str(turma.id), "bimestre": "1", "ano_letivo": "2026",
        },
        headers=auth_headers(professor),
    )
    tarefa_id = resp_tarefa.json()["id"]
    resp_entrega = client.post(
        f"/api/tarefas/{tarefa_id}/entregar", data={"conteudo": "x"}, headers=auth_headers(aluno),
    )
    entrega_id = resp_entrega.json()["id"]
    client.put(
        f"/api/tarefas/{tarefa_id}/entregas/{entrega_id}/corrigir",
        params={"nota": 8}, headers=auth_headers(professor),
    )

    nota = db.query(Nota).filter(
        Nota.aluno_id == aluno.aluno.id, Nota.disciplina_id == disciplina.id,
        Nota.bimestre == 1, Nota.ano_letivo == 2026,
    ).first()
    # media simples: (5 + 8) / 2 = 6.5
    assert nota.media == 6.5


def test_nota_de_atividade_mural_soma_na_media(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_ativ = client.post(
        "/api/atividades/",
        data={
            "titulo": "Resumo", "descricao": "ate 30 chars", "turma_ids": str(turma.id),
            "disciplina_id": str(disciplina.id), "bimestre": "2", "ano_letivo": "2026",
        },
        headers=auth_headers(professor),
    )
    assert resp_ativ.status_code == 200, resp_ativ.text
    atividade_id = resp_ativ.json()["id"]
    assert resp_ativ.json()["disciplina_nome"] == disciplina.nome

    resp_entrega = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("foto.png", _png_bytes(), "image/png"))],
        headers=auth_headers(aluno),
    )
    entrega_id = resp_entrega.json()["id"]

    resp_avaliar = client.put(
        f"/api/atividades/{atividade_id}/entregas/{entrega_id}/avaliar",
        data={"nota": 9}, headers=auth_headers(professor),
    )
    assert resp_avaliar.status_code == 200, resp_avaliar.text

    nota = db.query(Nota).filter(
        Nota.aluno_id == aluno.aluno.id, Nota.disciplina_id == disciplina.id,
        Nota.bimestre == 2, Nota.ano_letivo == 2026,
    ).first()
    assert nota is not None
    assert nota.media == 9.0


def test_reenvio_de_atividade_avaliada_remove_nota_da_media(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_ativ = client.post(
        "/api/atividades/",
        data={
            "titulo": "Resumo", "descricao": "ate 30 chars", "turma_ids": str(turma.id),
            "disciplina_id": str(disciplina.id), "bimestre": "1", "ano_letivo": "2026",
        },
        headers=auth_headers(professor),
    )
    atividade_id = resp_ativ.json()["id"]

    resp_entrega = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("foto.png", _png_bytes(), "image/png"))],
        headers=auth_headers(aluno),
    )
    entrega_id = resp_entrega.json()["id"]
    client.put(
        f"/api/atividades/{atividade_id}/entregas/{entrega_id}/avaliar",
        data={"nota": 7}, headers=auth_headers(professor),
    )

    # Aluno reenvia (corrige o trabalho) - a nota antiga nao pode continuar contando
    client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("foto2.png", _png_bytes(), "image/png"))],
        headers=auth_headers(aluno),
    )

    assert db.query(NotaComponente).filter(
        NotaComponente.origem == "atividade", NotaComponente.origem_entrega_id == entrega_id,
    ).first() is None

    nota = db.query(Nota).filter(
        Nota.aluno_id == aluno.aluno.id, Nota.disciplina_id == disciplina.id,
        Nota.bimestre == 1, Nota.ano_letivo == 2026,
    ).first()
    assert nota.media is None


def test_apagar_tarefa_remove_componente_e_recalcula_media(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_nota = client.post(
        "/api/notas/",
        json={"aluno_id": aluno.aluno.id, "disciplina_id": disciplina.id, "bimestre": 1, "nota_1": 6, "ano_letivo": 2026},
        headers=auth_headers(professor),
    )
    assert resp_nota.status_code == 200, resp_nota.text

    resp_tarefa = client.post(
        "/api/tarefas/",
        data={
            "titulo": "Tarefa 1", "disciplina_id": str(disciplina.id),
            "turma_id": str(turma.id), "bimestre": "1", "ano_letivo": "2026",
        },
        headers=auth_headers(professor),
    )
    tarefa_id = resp_tarefa.json()["id"]
    resp_entrega = client.post(
        f"/api/tarefas/{tarefa_id}/entregar", data={"conteudo": "x"}, headers=auth_headers(aluno),
    )
    entrega_id = resp_entrega.json()["id"]
    client.put(
        f"/api/tarefas/{tarefa_id}/entregas/{entrega_id}/corrigir",
        params={"nota": 10}, headers=auth_headers(professor),
    )

    nota = db.query(Nota).filter(
        Nota.aluno_id == aluno.aluno.id, Nota.disciplina_id == disciplina.id,
        Nota.bimestre == 1, Nota.ano_letivo == 2026,
    ).first()
    assert nota.media == 8.0  # (6 + 10) / 2

    resp_del = client.delete(f"/api/tarefas/{tarefa_id}", headers=auth_headers(professor))
    assert resp_del.status_code == 200, resp_del.text

    db.refresh(nota)
    assert nota.media == 6.0  # so a prova continua


def test_tarefa_com_pontuacao_max_diferente_normaliza_para_escala_0_10(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_tarefa = client.post(
        "/api/tarefas/",
        data={
            "titulo": "Tarefa 1", "disciplina_id": str(disciplina.id),
            "turma_id": str(turma.id), "bimestre": "1", "ano_letivo": "2026",
            "pontuacao_max": "5",
        },
        headers=auth_headers(professor),
    )
    tarefa_id = resp_tarefa.json()["id"]
    resp_entrega = client.post(
        f"/api/tarefas/{tarefa_id}/entregar", data={"conteudo": "x"}, headers=auth_headers(aluno),
    )
    entrega_id = resp_entrega.json()["id"]
    # 4 de 5 pontos == 8 numa escala 0-10
    resp_corrigir = client.put(
        f"/api/tarefas/{tarefa_id}/entregas/{entrega_id}/corrigir",
        params={"nota": 4}, headers=auth_headers(professor),
    )
    assert resp_corrigir.status_code == 200, resp_corrigir.text

    nota = db.query(Nota).filter(
        Nota.aluno_id == aluno.aluno.id, Nota.disciplina_id == disciplina.id,
        Nota.bimestre == 1, Nota.ano_letivo == 2026,
    ).first()
    assert nota.media == 8.0


def test_atividade_disciplina_precisa_pertencer_a_turma_selecionada(client, db):
    escola = mk_escola(db)
    turma1 = mk_turma(db, escola, "Turma 9A")
    turma2 = mk_turma(db, escola, "Turma 9B")
    professor = mk_professor(db, escola)
    disciplina_turma1 = mk_disciplina(db, professor, turma1)
    mk_disciplina(db, professor, turma2)

    resp = client.post(
        "/api/atividades/",
        data={
            "titulo": "Resumo", "descricao": "ate 30 chars", "turma_ids": str(turma2.id),
            "disciplina_id": str(disciplina_turma1.id), "bimestre": "1", "ano_letivo": "2026",
        },
        headers=auth_headers(professor),
    )
    assert resp.status_code == 422, resp.text


def test_atividade_disciplina_exige_turma_unica(client, db):
    escola = mk_escola(db)
    turma1 = mk_turma(db, escola, "Turma 9A")
    turma2 = mk_turma(db, escola, "Turma 9B")
    professor = mk_professor(db, escola)
    disciplina1 = mk_disciplina(db, professor, turma1)
    mk_disciplina(db, professor, turma2)

    resp = client.post(
        "/api/atividades/",
        data={
            "titulo": "Resumo", "descricao": "ate 30 chars",
            "turma_ids": f"{turma1.id},{turma2.id}",
            "disciplina_id": str(disciplina1.id), "bimestre": "1", "ano_letivo": "2026",
        },
        headers=auth_headers(professor),
    )
    assert resp.status_code == 422, resp.text
