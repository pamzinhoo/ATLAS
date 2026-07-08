"""Catalogo de produtos da cantina: cadastro/edicao restrito a coordenador
e diretor, visivel para todos os usuarios autenticados da escola (aluno,
responsavel, professor, coordenador, diretor)."""
from models.models import PerfilEnum
from conftest import auth_headers, mk_aluno, mk_coordenador_ou_diretor, mk_escola, mk_professor, mk_turma


def _produto_body(**overrides):
    body = {
        "nome": "Suco de laranja",
        "descricao": "Suco natural 300ml",
        "categoria": "Bebidas",
        "valor": 4.5,
        "quantidade_disponivel": 20,
    }
    body.update(overrides)
    return body


def test_professor_nao_pode_cadastrar_produto(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    resp = client.post("/api/cantina/produtos", json=_produto_body(), headers=auth_headers(professor))
    assert resp.status_code == 403


def test_aluno_nao_pode_cadastrar_produto(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    aluno = mk_aluno(db, escola, turma)
    resp = client.post("/api/cantina/produtos", json=_produto_body(), headers=auth_headers(aluno))
    assert resp.status_code == 403


def test_coordenador_cadastra_e_todos_veem_o_produto(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    aluno = mk_aluno(db, escola, turma)

    resp = client.post("/api/cantina/produtos", json=_produto_body(), headers=auth_headers(coordenador))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["nome"] == "Suco de laranja"
    assert body["quantidade_disponivel"] == 20
    assert body["ativo"] is True

    resp_lista = client.get("/api/cantina/produtos", headers=auth_headers(aluno))
    assert resp_lista.status_code == 200
    nomes = {p["nome"] for p in resp_lista.json()}
    assert "Suco de laranja" in nomes


def test_diretor_edita_produto(client, db):
    escola = mk_escola(db)
    diretor = mk_coordenador_ou_diretor(db, escola, PerfilEnum.diretor)
    produto_id = client.post("/api/cantina/produtos", json=_produto_body(), headers=auth_headers(diretor)).json()["id"]

    resp = client.put(
        f"/api/cantina/produtos/{produto_id}",
        json=_produto_body(nome="Suco de uva", valor=5.0, quantidade_disponivel=10),
        headers=auth_headers(diretor),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["nome"] == "Suco de uva"
    assert resp.json()["valor"] == 5.0
    assert resp.json()["quantidade_disponivel"] == 10


def test_remover_produto_e_soft_delete_e_some_da_listagem(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    aluno = mk_aluno(db, escola, turma)
    produto_id = client.post("/api/cantina/produtos", json=_produto_body(), headers=auth_headers(coordenador)).json()["id"]

    resp_delete = client.delete(f"/api/cantina/produtos/{produto_id}", headers=auth_headers(coordenador))
    assert resp_delete.status_code == 200

    nomes = {p["nome"] for p in client.get("/api/cantina/produtos", headers=auth_headers(aluno)).json()}
    assert "Suco de laranja" not in nomes


def test_produto_de_outra_escola_nao_e_editavel(client, db):
    escola_a = mk_escola(db)
    escola_b = mk_escola(db)
    coordenador_a = mk_coordenador_ou_diretor(db, escola_a, PerfilEnum.coordenador)
    coordenador_b = mk_coordenador_ou_diretor(db, escola_b, PerfilEnum.coordenador)
    produto_id = client.post("/api/cantina/produtos", json=_produto_body(), headers=auth_headers(coordenador_a)).json()["id"]

    resp = client.put(
        f"/api/cantina/produtos/{produto_id}",
        json=_produto_body(nome="Produto invadido"),
        headers=auth_headers(coordenador_b),
    )
    assert resp.status_code == 404


def test_valor_invalido_e_rejeitado(client, db):
    escola = mk_escola(db)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    resp = client.post("/api/cantina/produtos", json=_produto_body(valor=0), headers=auth_headers(coordenador))
    assert resp.status_code == 422
    resp_negativo = client.post("/api/cantina/produtos", json=_produto_body(quantidade_disponivel=-1), headers=auth_headers(coordenador))
    assert resp_negativo.status_code == 422
