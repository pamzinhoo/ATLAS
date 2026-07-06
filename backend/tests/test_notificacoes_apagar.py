"""Regressao: nao existia como apagar o historico da Caixa de Entrada, so
"marcar como lida". Adiciona DELETE /comunicados/notificacoes/{id} (uma) e
DELETE /comunicados/notificacoes (todas). Notificacoes de comunicado sao
"escondidas" (oculta=True) em vez de removidas de verdade, porque
_backfill_comunicado_notificacoes recria a notificacao se o registro sumir -
apagar de verdade ressuscitaria o item na proxima visita a caixa de entrada.
"""
from conftest import auth_headers, mk_aluno, mk_escola, mk_professor, mk_turma
from models.models import Notificacao


def test_apagar_uma_notificacao_some_da_lista(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    aluno = mk_aluno(db, escola, turma)

    notif = Notificacao(usuario_id=aluno.id, titulo="Oi", mensagem="Teste", tipo="reuniao")
    db.add(notif)
    db.commit()
    db.refresh(notif)

    resp_antes = client.get("/api/comunicados/notificacoes", headers=auth_headers(aluno))
    assert resp_antes.status_code == 200
    assert any(n["id"] == notif.id for n in resp_antes.json()["notificacoes"])

    resp_del = client.delete(f"/api/comunicados/notificacoes/{notif.id}", headers=auth_headers(aluno))
    assert resp_del.status_code == 200, resp_del.text

    resp_depois = client.get("/api/comunicados/notificacoes", headers=auth_headers(aluno))
    assert not any(n["id"] == notif.id for n in resp_depois.json()["notificacoes"])


def test_apagar_todas_zera_a_caixa_de_entrada(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    aluno = mk_aluno(db, escola, turma)

    for i in range(3):
        db.add(Notificacao(usuario_id=aluno.id, titulo=f"N{i}", mensagem="Teste", tipo="reuniao"))
    db.commit()

    resp = client.delete("/api/comunicados/notificacoes", headers=auth_headers(aluno))
    assert resp.status_code == 200, resp.text

    resp_lista = client.get("/api/comunicados/notificacoes", headers=auth_headers(aluno))
    assert resp_lista.json()["notificacoes"] == []
    assert resp_lista.json()["nao_lidas"] == 0


def test_apagar_notificacao_de_comunicado_nao_ressuscita_no_backfill(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    aluno = mk_aluno(db, escola, turma)

    resp_com = client.post(
        "/api/comunicados/",
        json={"titulo": "Aviso geral", "conteudo": "Conteudo", "segmento": "geral"},
        headers=auth_headers(professor),
    )
    assert resp_com.status_code == 200, resp_com.text

    resp_inicial = client.get("/api/comunicados/notificacoes", headers=auth_headers(aluno))
    ids_iniciais = [n["id"] for n in resp_inicial.json()["notificacoes"]]
    assert len(ids_iniciais) == 1
    notif_id = ids_iniciais[0]

    resp_del = client.delete(f"/api/comunicados/notificacoes/{notif_id}", headers=auth_headers(aluno))
    assert resp_del.status_code == 200, resp_del.text

    # Chamar de novo (dispara o backfill outra vez) nao pode trazer o item de volta.
    resp_depois = client.get("/api/comunicados/notificacoes", headers=auth_headers(aluno))
    assert resp_depois.json()["notificacoes"] == []


def test_nao_apaga_notificacao_de_outro_usuario(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    aluno1 = mk_aluno(db, escola, turma, "Aluno 1")
    aluno2 = mk_aluno(db, escola, turma, "Aluno 2")

    notif = Notificacao(usuario_id=aluno1.id, titulo="Oi", mensagem="Teste", tipo="reuniao")
    db.add(notif)
    db.commit()
    db.refresh(notif)

    resp = client.delete(f"/api/comunicados/notificacoes/{notif.id}", headers=auth_headers(aluno2))
    assert resp.status_code == 200

    db.refresh(notif)
    assert notif.oculta is False
