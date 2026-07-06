"""Regressao: 'Erro: Apenas o professor autor pode avaliar esta atividade' e
'Arquivo nao encontrado' apareciam pro professor que dava aula na mesma turma
mas nao foi ele quem postou a atividade no Mural (varios professores atendem
a mesma turma, cada um com sua disciplina). A regra so liberava o autor
literal (ou coordenador/diretor); agora libera tambem qualquer professor com
disciplina ativa em alguma das turmas destinatarias da atividade.
"""
from conftest import auth_headers, mk_aluno, mk_disciplina, mk_escola, mk_professor, mk_turma


def _png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\n" + b"0" * 32


def test_professor_da_mesma_turma_avalia_atividade_de_colega(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    autor = mk_professor(db, escola, "Professor Autor")
    colega = mk_professor(db, escola, "Professor Colega")
    mk_disciplina(db, autor, turma)
    mk_disciplina(db, colega, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_ativ = client.post(
        "/api/atividades/",
        data={"titulo": "Atividade 1", "descricao": "ate 30 chars", "turma_ids": str(turma.id)},
        headers=auth_headers(autor),
    )
    assert resp_ativ.status_code == 200, resp_ativ.text
    atividade_id = resp_ativ.json()["id"]

    resp_entrega = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("foto.png", _png_bytes(), "image/png"))],
        headers=auth_headers(aluno),
    )
    assert resp_entrega.status_code == 200, resp_entrega.text
    entrega_id = resp_entrega.json()["id"]
    arquivo_url = resp_entrega.json()["arquivos"][0]["url"]
    file_path = arquivo_url.split("/uploads/atividades/", 1)[1]

    resp_download = client.get(f"/uploads/atividades/{file_path}", headers=auth_headers(colega))
    assert resp_download.status_code == 200, resp_download.text

    resp_avaliar = client.put(
        f"/api/atividades/{atividade_id}/entregas/{entrega_id}/avaliar",
        data={"nota": 8},
        headers=auth_headers(colega),
    )
    assert resp_avaliar.status_code == 200, resp_avaliar.text
    assert resp_avaliar.json()["status"] == "avaliado"
    assert resp_avaliar.json()["nota"] == 8


def test_professor_sem_vinculo_na_turma_continua_bloqueado(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    autor = mk_professor(db, escola, "Professor Autor")
    estranho = mk_professor(db, escola, "Professor de Outra Turma")
    mk_disciplina(db, autor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp_ativ = client.post(
        "/api/atividades/",
        data={"titulo": "Atividade 1", "descricao": "ate 30 chars", "turma_ids": str(turma.id)},
        headers=auth_headers(autor),
    )
    atividade_id = resp_ativ.json()["id"]

    resp_entrega = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("foto.png", _png_bytes(), "image/png"))],
        headers=auth_headers(aluno),
    )
    entrega_id = resp_entrega.json()["id"]
    arquivo_url = resp_entrega.json()["arquivos"][0]["url"]
    file_path = arquivo_url.split("/uploads/atividades/", 1)[1]

    resp_download = client.get(f"/uploads/atividades/{file_path}", headers=auth_headers(estranho))
    assert resp_download.status_code == 403

    resp_avaliar = client.put(
        f"/api/atividades/{atividade_id}/entregas/{entrega_id}/avaliar",
        data={"nota": 8},
        headers=auth_headers(estranho),
    )
    assert resp_avaliar.status_code == 403
