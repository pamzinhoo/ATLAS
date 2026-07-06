"""Smoke test de regressao: para cada perfil (aluno, responsavel, professor,
coordenador, diretor), bate nos principais endpoints de listagem/leitura e
confere que respondem 200 (sem 500/403 inesperado) com uma escola minima
mas realista (turma, disciplina, aluno, responsavel).

Isto NAO substitui teste manual de UI (nao temos navegador aqui) - cobre
apenas a camada de API/permissao. Um endpoint aqui verde nao garante que a
tela React/JS correspondente renderiza certo, so que o backend responde.
"""
from models.models import PerfilEnum, Responsavel
from conftest import (
    auth_headers,
    mk_aluno,
    mk_coordenador_ou_diretor,
    mk_disciplina,
    mk_escola,
    mk_professor,
    mk_turma,
)


def _responsavel_de(db, aluno_usuario):
    resp = db.query(Responsavel).filter(Responsavel.aluno_id == aluno_usuario.aluno.id).first()
    return resp.usuario


def _montar_escola(db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola, "Turma 9A")
    professor = mk_professor(db, escola, "Prof Teste")
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma, "Aluno Teste")
    responsavel = _responsavel_de(db, aluno)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador, "Coord Teste")
    diretor = mk_coordenador_ou_diretor(db, escola, PerfilEnum.diretor, "Diretor Teste")
    return dict(
        escola=escola, turma=turma, professor=professor, disciplina=disciplina,
        aluno=aluno, responsavel=responsavel, coordenador=coordenador, diretor=diretor,
    )


def _get_ok(client, path, headers, quem):
    resp = client.get(path, headers=headers)
    assert resp.status_code == 200, f"[{quem}] GET {path} -> {resp.status_code}: {resp.text}"
    return resp


def test_smoke_aluno(client, db):
    ctx = _montar_escola(db)
    h = auth_headers(ctx["aluno"])
    for path in [
        "/api/notas/", "/api/frequencia/", "/api/mural/", "/api/tarefas/",
        "/api/atividades/", "/api/conquistas/", "/api/conquistas/catalogo",
        "/api/biblioteca/livros", "/api/calendario/", "/api/comunicados/",
        "/api/documentos/", "/api/auth/me",
    ]:
        _get_ok(client, path, h, "aluno")
    _get_ok(client, f"/api/ranking/{ctx['turma'].id}", h, "aluno")


def test_smoke_responsavel(client, db):
    ctx = _montar_escola(db)
    h = auth_headers(ctx["responsavel"])
    for path in [
        "/api/notas/", "/api/frequencia/", "/api/mural/", "/api/tarefas/",
        "/api/atividades/", "/api/conquistas/", "/api/biblioteca/livros",
        "/api/calendario/", "/api/comunicados/", "/api/documentos/", "/api/auth/me",
    ]:
        _get_ok(client, path, h, "responsavel")


def test_smoke_professor(client, db):
    ctx = _montar_escola(db)
    h = auth_headers(ctx["professor"])
    for path in [
        "/api/notas/", "/api/frequencia/", "/api/mural/", "/api/tarefas/",
        "/api/atividades/", "/api/atividades/minhas-turmas", "/api/biblioteca/livros",
        "/api/calendario/", "/api/comunicados/", "/api/diario/",
        "/api/analytics/risco-reprovacao", "/api/auth/me",
        f"/api/cronograma/?ano_letivo=2026",
    ]:
        _get_ok(client, path, h, "professor")
    _get_ok(client, f"/api/ranking/{ctx['turma'].id}", h, "professor")


def test_smoke_coordenador(client, db):
    ctx = _montar_escola(db)
    h = auth_headers(ctx["coordenador"])
    for path in [
        "/api/coordenador/turmas", "/api/coordenador/alunos",
        "/api/coordenador/professores", "/api/coordenador/central-pedagogica",
        "/api/coordenador/disciplinas", "/api/notas/", "/api/frequencia/",
        "/api/mural/", "/api/tarefas/", "/api/atividades/",
        "/api/atividades/minhas-turmas", "/api/biblioteca/livros",
        "/api/calendario/", "/api/comunicados/", "/api/diario/",
        "/api/analytics/risco-reprovacao", "/api/documentos/", "/api/auth/me",
    ]:
        _get_ok(client, path, h, "coordenador")


def test_smoke_diretor(client, db):
    ctx = _montar_escola(db)
    h = auth_headers(ctx["diretor"])
    for path in [
        "/api/coordenador/turmas", "/api/coordenador/alunos",
        "/api/coordenador/professores", "/api/coordenador/central-pedagogica",
        "/api/admin/turmas", "/api/admin/professores", "/api/admin/alunos",
        "/api/notas/", "/api/frequencia/", "/api/mural/", "/api/tarefas/",
        "/api/atividades/", "/api/atividades/minhas-turmas", "/api/biblioteca/livros",
        "/api/calendario/", "/api/comunicados/", "/api/diario/",
        "/api/analytics/risco-reprovacao", "/api/documentos/", "/api/auth/me",
    ]:
        _get_ok(client, path, h, "diretor")


def test_smoke_professor_cria_tarefa_e_aluno_entrega(client, db):
    ctx = _montar_escola(db)
    resp = client.post(
        "/api/tarefas/",
        data={
            "titulo": "Tarefa smoke",
            "disciplina_id": str(ctx["disciplina"].id),
            "pontuacao_max": "10",
            "bimestre": "1",
        },
        headers=auth_headers(ctx["professor"]),
    )
    assert resp.status_code == 200, resp.text
    tarefa_id = resp.json()["id"]

    resp_entrega = client.post(
        f"/api/tarefas/{tarefa_id}/entregar",
        data={"conteudo": "Minha resposta"},
        headers=auth_headers(ctx["aluno"]),
    )
    assert resp_entrega.status_code == 200, resp_entrega.text


def test_smoke_diretor_cria_disciplina_e_atribui_professor(client, db):
    # Criar/editar disciplina e atribuir professor sao acoes de diretor
    # (require_director_features); coordenador so consulta (GET /disciplinas).
    ctx = _montar_escola(db)
    turma2 = mk_turma(db, ctx["escola"], "Turma 9B")
    resp = client.post(
        "/api/coordenador/disciplinas",
        json={"nome": "Matematica", "turma_id": turma2.id},
        headers=auth_headers(ctx["diretor"]),
    )
    assert resp.status_code == 200, resp.text
    disc_id = resp.json()["id"]

    resp2 = client.put(
        f"/api/coordenador/disciplinas/{disc_id}/professor",
        json={"professor_id": ctx["professor"].professor.id},
        headers=auth_headers(ctx["diretor"]),
    )
    assert resp2.status_code == 200, resp2.text

    resp3 = client.get(
        "/api/coordenador/disciplinas",
        headers=auth_headers(ctx["coordenador"]),
    )
    assert resp3.status_code == 200, resp3.text
