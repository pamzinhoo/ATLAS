"""Regressao: tickets marcados como `pessoal` pelo criador nao devem aparecer
na listagem do diretor da escola (que ve tickets administrativos/escolares),
mas continuam visiveis para o admin global e para o proprio criador.
"""
from models.models import PerfilEnum
from conftest import (
    auth_headers,
    mk_coordenador_ou_diretor,
    mk_escola,
    mk_professor,
    mk_usuario,
)


def test_diretor_nao_ve_ticket_pessoal_de_professor(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    diretor = mk_coordenador_ou_diretor(db, escola, PerfilEnum.diretor)

    resp_pessoal = client.post("/api/suporte/tickets", json={
        "titulo": "Assunto pessoal",
        "categoria": "rh",
        "descricao": "Preciso falar sobre algo particular meu.",
        "pessoal": True,
    }, headers=auth_headers(professor))
    assert resp_pessoal.status_code == 200, resp_pessoal.text

    resp_escolar = client.post("/api/suporte/tickets", json={
        "titulo": "Impressora quebrada",
        "categoria": "infraestrutura",
        "descricao": "A impressora da sala dos professores nao funciona.",
        "pessoal": False,
    }, headers=auth_headers(professor))
    assert resp_escolar.status_code == 200, resp_escolar.text

    resp_lista_diretor = client.get("/api/suporte/tickets", headers=auth_headers(diretor))
    assert resp_lista_diretor.status_code == 200
    titulos = {t["titulo"] for t in resp_lista_diretor.json()}
    assert "Impressora quebrada" in titulos
    assert "Assunto pessoal" not in titulos


def test_admin_ve_todos_os_tickets_incluindo_pessoais(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)
    admin = mk_usuario(db, PerfilEnum.admin, None, "Admin Teste")

    client.post("/api/suporte/tickets", json={
        "titulo": "Assunto pessoal do professor",
        "categoria": "rh",
        "descricao": "Preciso falar sobre algo particular meu.",
        "pessoal": True,
    }, headers=auth_headers(professor))

    resp_lista_admin = client.get("/api/suporte/tickets", headers=auth_headers(admin))
    assert resp_lista_admin.status_code == 200
    titulos = {t["titulo"] for t in resp_lista_admin.json()}
    assert "Assunto pessoal do professor" in titulos


def test_criador_continua_vendo_o_proprio_ticket_pessoal(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola)

    client.post("/api/suporte/tickets", json={
        "titulo": "Meu assunto pessoal",
        "categoria": "rh",
        "descricao": "Preciso falar sobre algo particular meu.",
        "pessoal": True,
    }, headers=auth_headers(professor))

    resp = client.get("/api/suporte/tickets", headers=auth_headers(professor))
    assert resp.status_code == 200
    titulos = {t["titulo"] for t in resp.json()}
    assert "Meu assunto pessoal" in titulos
