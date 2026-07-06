"""Regressao: com o proxy do Netlify, o cookie httpOnly da sessao normal fica
escopado ao dominio do front e nao acompanha o handshake do WebSocket feito
direto contra o backend. /chat/ws-ticket emite um token de 30s para esse caso.
"""
from conftest import auth_headers, mk_escola, mk_professor
from utils.security import decode_token


def test_ws_ticket_emite_token_valido_de_curta_duracao(client, db):
    escola = mk_escola(db)
    professor = mk_professor(db, escola, "Prof Teste")

    resp = client.get("/api/chat/ws-ticket", headers=auth_headers(professor))
    assert resp.status_code == 200, resp.text

    token = resp.json()["token"]
    payload = decode_token(token)
    assert payload["type"] == "access"
    assert int(payload["sub"]) == professor.id


def test_ws_ticket_exige_autenticacao(client, db):
    resp = client.get("/api/chat/ws-ticket")
    assert resp.status_code == 401
