"""Regressao: o modal de Novo Comunicado so mostrava a opcao "Sala especifica"
para coordenador/diretor/admin. Professor conseguia publicar aviso (podeEscrever
= true), mas nunca via a opcao de segmentar por turma, entao so conseguia
mandar aviso pra escola inteira (segmento geral/aluno/professor/responsavel),
nunca so pra propria turma. O backend ja validava certo (_ensure_turma_school);
faltava so a opcao aparecer pro professor e o dropdown de turma carregar.
"""
from conftest import auth_headers, mk_aluno, mk_disciplina, mk_escola, mk_professor, mk_turma
from models.models import Notificacao


def test_professor_publica_comunicado_para_propria_turma(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola, "Turma 9A")
    professor = mk_professor(db, escola, "Prof Teste")
    mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma, "Aluno Teste")

    resp = client.post(
        "/api/comunicados/",
        json={"titulo": "Prova semana que vem", "conteudo": "Estudem o capitulo 3", "segmento": "turma", "turma_id": turma.id},
        headers=auth_headers(professor),
    )
    assert resp.status_code == 200, resp.text
    comunicado_id = resp.json()["id"]

    notif = db.query(Notificacao).filter(
        Notificacao.comunicado_id == comunicado_id,
        Notificacao.usuario_id == aluno.id,
    ).first()
    assert notif is not None, "aluno da turma deveria receber notificacao do aviso"

    resp_list = client.get("/api/comunicados/", headers=auth_headers(aluno))
    assert resp_list.status_code == 200, resp_list.text
    assert any(c["id"] == comunicado_id for c in resp_list.json())


def test_professor_nao_publica_para_turma_que_nao_leciona(client, db):
    escola = mk_escola(db)
    turma_prof = mk_turma(db, escola, "Turma 9A")
    turma_outra = mk_turma(db, escola, "Turma 9B")
    professor = mk_professor(db, escola, "Prof Teste")
    mk_disciplina(db, professor, turma_prof)

    resp = client.post(
        "/api/comunicados/",
        json={"titulo": "X", "conteudo": "Y", "segmento": "turma", "turma_id": turma_outra.id},
        headers=auth_headers(professor),
    )
    assert resp.status_code == 403, resp.text
