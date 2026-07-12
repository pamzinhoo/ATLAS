import asyncio
import socket

import httpx

from models.models import PerfilEnum
from conftest import (
    auth_headers,
    mk_aluno,
    mk_coordenador_ou_diretor,
    mk_disciplina,
    mk_escola,
    mk_professor,
    mk_turma,
)
from utils.link_preview import fetch_link_preview


def _criar_atividade(client, headers, **overrides):
    data = {
        "titulo": "Atividade 1",
        "descricao": "ate 30 chars",
    }
    data.update(overrides)
    return client.post("/api/atividades/", data=data, headers=headers)


def test_professor_sem_vinculo_na_turma_nao_pode_criar_atividade(client, db):
    escola = mk_escola(db)
    outra_escola = mk_escola(db)
    professor = mk_professor(db, escola)
    turma_de_outra_escola = mk_turma(db, outra_escola)

    resp = _criar_atividade(
        client, auth_headers(professor),
        turma_ids=str(turma_de_outra_escola.id),
    )
    assert resp.status_code == 403


def test_professor_sem_disciplina_na_turma_da_mesma_escola_nao_pode_criar(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    turma = mk_turma(db, escola)  # nenhuma Disciplina vinculando professor a essa turma

    resp = _criar_atividade(client, auth_headers(professor), turma_ids=str(turma.id))
    assert resp.status_code == 403


def test_todas_turmas_resolve_apenas_turmas_do_professor_logado(client, db):
    escola = mk_escola(db)
    professor_a = mk_professor(db, escola, "Professor A")
    professor_b = mk_professor(db, escola, "Professor B")
    turma_a = mk_turma(db, escola, "Turma A")
    turma_b = mk_turma(db, escola, "Turma B")
    mk_disciplina(db, professor_a, turma_a)
    mk_disciplina(db, professor_b, turma_b)

    resp = _criar_atividade(client, auth_headers(professor_a), todas_turmas="true")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["turma_ids"] == [turma_a.id]
    assert turma_b.id not in body["turma_ids"]


def test_descricao_maior_que_30_caracteres_e_rejeitada(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    turma = mk_turma(db, escola)
    mk_disciplina(db, professor, turma)

    resp = _criar_atividade(
        client, auth_headers(professor),
        descricao="x" * 31,
        turma_ids=str(turma.id),
    )
    assert resp.status_code == 422


def test_link_privado_nao_gera_preview_mas_nao_quebra_criacao(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    turma = mk_turma(db, escola)
    mk_disciplina(db, professor, turma)

    resp = _criar_atividade(
        client, auth_headers(professor),
        link="http://127.0.0.1:9999/algo",
        turma_ids=str(turma.id),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["link_preview_titulo"] is None


def test_fetch_link_preview_retorna_none_para_ip_privado_e_metadata_cloud():
    async def _run():
        assert await fetch_link_preview("http://127.0.0.1/") is None
        assert await fetch_link_preview("http://169.254.169.254/latest/meta-data") is None
        assert await fetch_link_preview("http://10.0.0.5/") is None
        assert await fetch_link_preview("ftp://example.com/") is None

    asyncio.run(_run())


def test_fetch_link_preview_conecta_no_ip_pinado_e_extrai_metadados(monkeypatch):
    """Caminho feliz da correcao de DNS rebinding: a conexao real deve ser
    feita no IP ja validado (nao no hostname), mas o Host/SNI enviados devem
    continuar sendo o hostname original, e o parser deve extrair titulo/icone
    normalmente."""
    monkeypatch.setattr(
        socket, "getaddrinfo",
        lambda host, *a, **k: [(socket.AF_INET, None, None, "", ("93.184.216.34", 0))],
    )

    def handler(request: httpx.Request) -> httpx.Response:
        # A conexao precisa ter sido pinada no IP resolvido, nao no hostname.
        assert request.url.host == "93.184.216.34"
        assert request.headers["host"] == "site-exemplo.test"
        assert request.extensions.get("sni_hostname") == "site-exemplo.test"
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            content=b"<html><head>"
                    b'<meta property="og:title" content="Pagina de Exemplo">'
                    b'<link rel="icon" href="/favicon-custom.ico">'
                    b"</head></html>",
        )

    transport = httpx.MockTransport(handler)

    async def _run():
        return await fetch_link_preview("https://site-exemplo.test/pagina", transport=transport)

    result = asyncio.run(_run())
    assert result == {
        "titulo": "Pagina de Exemplo",
        "icone_url": "https://site-exemplo.test/favicon-custom.ico",
    }


def test_fetch_link_preview_revalida_ip_pinado_a_cada_redirect(monkeypatch):
    """Um redirect para um IP privado deve ser bloqueado mesmo que o host
    original seja publico, sem seguir automaticamente o redirect do httpx."""
    def fake_getaddrinfo(host, *a, **k):
        if host == "publico.test":
            return [(socket.AF_INET, None, None, "", ("93.184.216.34", 0))]
        raise AssertionError(f"host inesperado: {host}")

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://127.0.0.1/interno"})

    transport = httpx.MockTransport(handler)

    async def _run():
        return await fetch_link_preview("https://publico.test/", transport=transport)

    assert asyncio.run(_run()) is None


def _criar_atividade_para_turma(db, client, escola, professor, turma):
    mk_disciplina(db, professor, turma)
    resp = _criar_atividade(client, auth_headers(professor), turma_ids=str(turma.id))
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def test_aluno_envia_arquivos_alem_do_limite_e_rejeitado(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    turma = mk_turma(db, escola)
    aluno = mk_aluno(db, escola, turma)
    atividade_id = _criar_atividade_para_turma(db, client, escola, professor, turma)

    def _files(qtd, start=0):
        return [
            ("arquivos", (f"foto{start + i}.png", _png_bytes(), "image/png"))
            for i in range(qtd)
        ]

    resp1 = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=_files(5),
        headers=auth_headers(aluno),
    )
    assert resp1.status_code == 200, resp1.text
    assert len(resp1.json()["arquivos"]) == 5

    resp2 = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=_files(1, start=5),
        headers=auth_headers(aluno),
    )
    assert resp2.status_code == 422

    from models.models import AtividadeEntrega
    entrega = db.query(AtividadeEntrega).filter(AtividadeEntrega.atividade_id == atividade_id).first()
    assert len(entrega.arquivos) == 5


def _png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\n" + b"0" * 32


def test_arquivo_com_extensao_png_mas_conteudo_invalido_e_rejeitado(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    turma = mk_turma(db, escola)
    aluno = mk_aluno(db, escola, turma)
    atividade_id = _criar_atividade_para_turma(db, client, escola, professor, turma)

    resp = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("fake.png", b"nao-e-um-png-de-verdade", "image/png"))],
        headers=auth_headers(aluno),
    )
    assert resp.status_code == 400


def test_aluno_de_turma_nao_destinataria_nao_ve_nem_envia_entrega(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    turma_destinataria = mk_turma(db, escola, "Turma X")
    turma_do_aluno = mk_turma(db, escola, "Turma Y")
    aluno = mk_aluno(db, escola, turma_do_aluno)
    atividade_id = _criar_atividade_para_turma(db, client, escola, professor, turma_destinataria)

    resp_get = client.get(f"/api/atividades/{atividade_id}", headers=auth_headers(aluno))
    assert resp_get.status_code == 403

    resp_post = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("foto.png", _png_bytes(), "image/png"))],
        headers=auth_headers(aluno),
    )
    assert resp_post.status_code == 403


def test_download_negado_para_quem_nao_e_dono_autor_nem_coord_diretor(client, db):
    escola = mk_escola(db)
    outro_professor = mk_professor(db, escola, "Outro Professor")
    professor = mk_professor(db, escola)
    turma = mk_turma(db, escola)
    aluno = mk_aluno(db, escola, turma)
    atividade_id = _criar_atividade_para_turma(db, client, escola, professor, turma)

    resp = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("foto.png", _png_bytes(), "image/png"))],
        headers=auth_headers(aluno),
    )
    assert resp.status_code == 200, resp.text
    arquivo_url = resp.json()["arquivos"][0]["url"]
    file_path = arquivo_url.split("/uploads/atividades/", 1)[1]

    resp_negado = client.get(f"/uploads/atividades/{file_path}", headers=auth_headers(outro_professor))
    assert resp_negado.status_code == 403

    resp_dono = client.get(f"/uploads/atividades/{file_path}", headers=auth_headers(aluno))
    assert resp_dono.status_code == 200

    resp_autor = client.get(f"/uploads/atividades/{file_path}", headers=auth_headers(professor))
    assert resp_autor.status_code == 200


def test_coordenador_avalia_atividade_mesmo_sem_ser_autor(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    turma = mk_turma(db, escola)
    aluno = mk_aluno(db, escola, turma)
    atividade_id = _criar_atividade_para_turma(db, client, escola, professor, turma)

    resp_entrega = client.post(
        f"/api/atividades/{atividade_id}/entregas",
        files=[("arquivos", ("foto.png", _png_bytes(), "image/png"))],
        headers=auth_headers(aluno),
    )
    assert resp_entrega.status_code == 200, resp_entrega.text
    entrega_id = resp_entrega.json()["id"]

    resp = client.put(
        f"/api/atividades/{atividade_id}/entregas/{entrega_id}/avaliar",
        data={"nota": 9.5},
        headers=auth_headers(coordenador),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "avaliado"
    assert resp.json()["nota"] == 9.5
