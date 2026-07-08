"""Cadastro de livro na biblioteca: restrito a coordenador/diretor, com
capa (imagem) opcional e escopo por turma (turma especifica ou toda a
escola)."""
from models.models import PerfilEnum
from conftest import auth_headers, mk_aluno, mk_coordenador_ou_diretor, mk_escola, mk_professor, mk_turma

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 32
JPEG_BYTES = b"\xff\xd8\xff" + b"0" * 32
WEBP_BYTES = b"RIFF" + b"0000" + b"WEBP" + b"0" * 32


def test_professor_nao_pode_cadastrar_livro(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    resp = client.post("/api/biblioteca/livros", data={"titulo": "Livro X"}, headers=auth_headers(professor))
    assert resp.status_code == 403


def test_diretor_pode_cadastrar_livro_com_capa(client, db):
    escola = mk_escola(db)
    diretor = mk_coordenador_ou_diretor(db, escola, PerfilEnum.diretor)
    resp = client.post(
        "/api/biblioteca/livros",
        data={"titulo": "O Pequeno Principe", "descricao": "Um classico da literatura infantil.", "quantidade_total": "3"},
        files=[("capa", ("capa.png", PNG_BYTES, "image/png"))],
        headers=auth_headers(diretor),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["titulo"] == "O Pequeno Principe"
    assert body["capa_url"] and body["capa_url"].startswith("/uploads/biblioteca/")
    assert body["quantidade_disponivel"] == 3
    assert body["turma_id"] is None


def test_capa_com_conteudo_invalido_e_rejeitada(client, db):
    escola = mk_escola(db)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    resp = client.post(
        "/api/biblioteca/livros",
        data={"titulo": "Livro Y"},
        files=[("capa", ("capa.png", b"isso-nao-e-um-png-de-verdade", "image/png"))],
        headers=auth_headers(coordenador),
    )
    assert resp.status_code == 400


def test_capa_webp_e_jpeg_tambem_sao_aceitas(client, db):
    escola = mk_escola(db)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    resp_webp = client.post(
        "/api/biblioteca/livros",
        data={"titulo": "Livro WEBP"},
        files=[("capa", ("capa.webp", WEBP_BYTES, "image/webp"))],
        headers=auth_headers(coordenador),
    )
    assert resp_webp.status_code == 200, resp_webp.text

    resp_jpeg = client.post(
        "/api/biblioteca/livros",
        data={"titulo": "Livro JPEG"},
        files=[("capa", ("capa.jpg", JPEG_BYTES, "image/jpeg"))],
        headers=auth_headers(coordenador),
    )
    assert resp_jpeg.status_code == 200, resp_jpeg.text


def test_livro_restrito_a_turma_so_aparece_para_aluno_da_turma_certa(client, db):
    escola = mk_escola(db)
    turma_a = mk_turma(db, escola, "Turma A")
    turma_b = mk_turma(db, escola, "Turma B")
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    aluno_a = mk_aluno(db, escola, turma_a, "Aluno A")
    aluno_b = mk_aluno(db, escola, turma_b, "Aluno B")

    resp = client.post(
        "/api/biblioteca/livros",
        data={"titulo": "So para Turma A", "turma_id": str(turma_a.id)},
        headers=auth_headers(coordenador),
    )
    assert resp.status_code == 200, resp.text

    titulos_a = {l["titulo"] for l in client.get("/api/biblioteca/livros", headers=auth_headers(aluno_a)).json()}
    titulos_b = {l["titulo"] for l in client.get("/api/biblioteca/livros", headers=auth_headers(aluno_b)).json()}
    assert "So para Turma A" in titulos_a
    assert "So para Turma A" not in titulos_b


def test_livro_sem_turma_aparece_para_toda_a_escola(client, db):
    escola = mk_escola(db)
    turma_a = mk_turma(db, escola, "Turma A")
    turma_b = mk_turma(db, escola, "Turma B")
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    aluno_a = mk_aluno(db, escola, turma_a, "Aluno A")
    aluno_b = mk_aluno(db, escola, turma_b, "Aluno B")

    resp = client.post(
        "/api/biblioteca/livros",
        data={"titulo": "Livro Geral"},
        headers=auth_headers(coordenador),
    )
    assert resp.status_code == 200, resp.text

    titulos_a = {l["titulo"] for l in client.get("/api/biblioteca/livros", headers=auth_headers(aluno_a)).json()}
    titulos_b = {l["titulo"] for l in client.get("/api/biblioteca/livros", headers=auth_headers(aluno_b)).json()}
    assert "Livro Geral" in titulos_a
    assert "Livro Geral" in titulos_b


def test_turma_de_outra_escola_e_rejeitada(client, db):
    escola_a = mk_escola(db)
    escola_b = mk_escola(db)
    turma_de_b = mk_turma(db, escola_b, "Turma de outra escola")
    coordenador_a = mk_coordenador_ou_diretor(db, escola_a, PerfilEnum.coordenador)

    resp = client.post(
        "/api/biblioteca/livros",
        data={"titulo": "Livro Invasor", "turma_id": str(turma_de_b.id)},
        headers=auth_headers(coordenador_a),
    )
    assert resp.status_code == 404


def test_capa_upload_so_acessivel_para_aluno_da_turma_certa(client, db):
    escola = mk_escola(db)
    turma_a = mk_turma(db, escola, "Turma A")
    turma_b = mk_turma(db, escola, "Turma B")
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    aluno_a = mk_aluno(db, escola, turma_a, "Aluno A")
    aluno_b = mk_aluno(db, escola, turma_b, "Aluno B")

    resp = client.post(
        "/api/biblioteca/livros",
        data={"titulo": "Livro com capa restrita", "turma_id": str(turma_a.id)},
        files=[("capa", ("capa.png", PNG_BYTES, "image/png"))],
        headers=auth_headers(coordenador),
    )
    assert resp.status_code == 200, resp.text
    capa_url = resp.json()["capa_url"]
    assert capa_url

    resp_a = client.get(capa_url, headers=auth_headers(aluno_a))
    assert resp_a.status_code == 200

    resp_b = client.get(capa_url, headers=auth_headers(aluno_b))
    assert resp_b.status_code == 403


def test_capa_upload_bloqueada_para_outra_escola(client, db):
    escola_a = mk_escola(db)
    escola_b = mk_escola(db)
    coordenador_a = mk_coordenador_ou_diretor(db, escola_a, PerfilEnum.coordenador)
    turma_b = mk_turma(db, escola_b, "Turma B")
    aluno_b = mk_aluno(db, escola_b, turma_b, "Aluno B")

    resp = client.post(
        "/api/biblioteca/livros",
        data={"titulo": "Livro Escola A"},
        files=[("capa", ("capa.png", PNG_BYTES, "image/png"))],
        headers=auth_headers(coordenador_a),
    )
    assert resp.status_code == 200, resp.text
    capa_url = resp.json()["capa_url"]

    resp_outra_escola = client.get(capa_url, headers=auth_headers(aluno_b))
    assert resp_outra_escola.status_code == 403
