"""Regressao: admin em modo suporte (impersonando um usuario escolar) deve
ser bloqueado em toda rota de escrita, nao apenas nas que ja tinham
`block_support_mode` antes desta auditoria.

O token de modo suporte carrega `sub` = id do usuario impersonado e a flag
`modo_suporte=True` (mesmo formato emitido por
`admin_global.entrar_como_usuario`). Sem `block_support_mode` na rota, um
admin em sessao de suporte conseguia escrever dados como se fosse o usuario
alvo em varios modulos (biblioteca, calendario, frequencia, diario,
laboratorios, ranking, reunioes, saude, suporte).
"""
from datetime import timedelta

from models.models import PerfilEnum, Responsavel
from conftest import (
    mk_aluno,
    mk_coordenador_ou_diretor,
    mk_disciplina,
    mk_escola,
    mk_professor,
    mk_turma,
)
from utils.security import create_access_token


def support_headers(usuario) -> dict:
    token = create_access_token(
        {
            "sub": str(usuario.id),
            "perfil": usuario.perfil.value,
            "escola_id": usuario.escola_id,
            "session_version": usuario.session_version or 0,
            "modo_suporte": True,
            "impersonated_by": "1",
            "suporte_sessao_id": "1",
        },
        expires_delta=timedelta(minutes=30),
    )
    return {"Authorization": f"Bearer {token}"}


def _assert_blocked(resp):
    assert resp.status_code == 403, resp.text
    assert "modo suporte" in resp.json()["detail"].lower()


def _montar_escola(db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola, "Turma 9A")
    professor = mk_professor(db, escola, "Prof Teste")
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma, "Aluno Teste")
    responsavel = db.query(Responsavel).filter(Responsavel.aluno_id == aluno.aluno.id).first().usuario
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador, "Coord Teste")
    diretor = mk_coordenador_ou_diretor(db, escola, PerfilEnum.diretor, "Diretor Teste")
    return dict(
        escola=escola, turma=turma, professor=professor, disciplina=disciplina,
        aluno=aluno, responsavel=responsavel, coordenador=coordenador, diretor=diretor,
    )


def test_biblioteca_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["diretor"])
    _assert_blocked(client.post("/api/biblioteca/livros", json={
        "titulo": "Livro", "autor": "Autor", "quantidade_total": 1,
    }, headers=h))
    _assert_blocked(client.post("/api/biblioteca/emprestimos", json={
        "livro_id": 1, "aluno_id": ctx["aluno"].aluno.id,
        "data_emprestimo": "2026-01-01", "data_devolucao_prevista": "2026-01-10",
    }, headers=h))


def test_calendario_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["diretor"])
    _assert_blocked(client.post("/api/calendario/", json={
        "titulo": "Evento", "tipo": "geral", "data_inicio": "2026-01-01",
    }, headers=h))
    _assert_blocked(client.post("/api/calendario/sync-seed", headers=h))


def test_frequencia_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["professor"])
    _assert_blocked(client.post("/api/frequencia/batch", json={
        "disciplina_id": ctx["disciplina"].id,
        "data": "2026-01-01",
        "registros": [{"aluno_id": ctx["aluno"].aluno.id, "presente": True}],
    }, headers=h))


def test_diario_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["professor"])
    resp = client.post(
        "/api/diario/",
        params={
            "data": "2026-01-01",
            "disciplina_id": ctx["disciplina"].id,
            "turma_id": ctx["turma"].id,
            "conteudo_ministrado": "Aula teste",
        },
        headers=h,
    )
    _assert_blocked(resp)


def test_laboratorios_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["diretor"])
    _assert_blocked(client.post("/api/laboratorios/", json={
        "nome": "Lab Teste", "tipo": "informatica",
    }, headers=h))


def test_ranking_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["professor"])
    resp = client.post(
        f"/api/ranking/recalcular/{ctx['turma'].id}",
        params={"mes": "2026-01"},
        headers=h,
    )
    _assert_blocked(resp)


def test_reunioes_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h_prof = support_headers(ctx["professor"])
    resp = client.post(
        "/api/reunioes/slots",
        params={"data": "2026-01-01", "horario": "10:00"},
        headers=h_prof,
    )
    _assert_blocked(resp)

    h_resp = support_headers(ctx["responsavel"])
    resp_agendar = client.post("/api/reunioes/agendar/1", headers=h_resp)
    _assert_blocked(resp_agendar)


def test_saude_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["aluno"])
    _assert_blocked(client.post("/api/saude/chamados", json={
        "categoria": "acolhimento", "descricao": "Preciso de apoio pedagogico",
    }, headers=h))


def test_suporte_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["professor"])
    _assert_blocked(client.post("/api/suporte/tickets", json={
        "titulo": "Problema", "categoria": "bug", "descricao": "Algo nao funciona direito",
    }, headers=h))
