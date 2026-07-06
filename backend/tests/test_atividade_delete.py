"""Regressao: nao existia como apagar uma Atividade do Mural - so o post
normal (/mural/{id}) tinha DELETE, /atividades/ nao tinha nenhum. O professor
que postou a atividade nao tinha opcao nenhuma de remove-la na tela.
"""
from conftest import auth_headers, mk_aluno, mk_coordenador_ou_diretor, mk_disciplina, mk_escola, mk_professor, mk_turma
from models.models import Atividade, AtividadeEntrega, PerfilEnum


def _png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\n" + b"0" * 32


def _criar_atividade(client, headers, turma_id):
    resp = client.post(
        "/api/atividades/",
        data={"titulo": "Atividade 1", "descricao": "ate 30 chars", "turma_ids": str(turma_id)},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def test_professor_autor_apaga_propria_atividade(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)
    atividade_id = _criar_atividade(client, auth_headers(professor), turma.id)

    resp_entrega = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("foto.png", _png_bytes(), "image/png"))],
        headers=auth_headers(aluno),
    )
    assert resp_entrega.status_code == 200, resp_entrega.text

    resp = client.delete(f"/api/atividades/{atividade_id}", headers=auth_headers(professor))
    assert resp.status_code == 200, resp.text

    assert db.query(Atividade).filter(Atividade.id == atividade_id).first() is None
    assert db.query(AtividadeEntrega).filter(AtividadeEntrega.atividade_id == atividade_id).count() == 0


def test_professor_colega_nao_apaga_atividade_de_outro(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    autor = mk_professor(db, escola, "Professor Autor")
    colega = mk_professor(db, escola, "Professor Colega")
    mk_disciplina(db, autor, turma)
    mk_disciplina(db, colega, turma)
    atividade_id = _criar_atividade(client, auth_headers(autor), turma.id)

    resp = client.delete(f"/api/atividades/{atividade_id}", headers=auth_headers(colega))
    assert resp.status_code == 403, resp.text
    assert db.query(Atividade).filter(Atividade.id == atividade_id).first() is not None


def test_coordenador_apaga_atividade_de_qualquer_professor(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    mk_disciplina(db, professor, turma)
    atividade_id = _criar_atividade(client, auth_headers(professor), turma.id)

    resp = client.delete(f"/api/atividades/{atividade_id}", headers=auth_headers(coordenador))
    assert resp.status_code == 200, resp.text
    assert db.query(Atividade).filter(Atividade.id == atividade_id).first() is None
