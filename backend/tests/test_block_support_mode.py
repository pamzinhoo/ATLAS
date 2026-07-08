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

from models.models import Auditoria, PerfilEnum, Responsavel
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


def test_admin_bloqueia_modo_suporte(client, db):
    """admin.py nao tinha nenhum block_support_mode: diretor impersonado
    conseguia criar/editar/excluir aluno, professor, turma, disciplina e
    editar usuario direto."""
    ctx = _montar_escola(db)
    h = support_headers(ctx["diretor"])
    _assert_blocked(client.post("/api/admin/alunos", json={
        "nome": "Novo Aluno", "email": "novoaluno@escola.pr.gov.br",
        "senha": "Sup3rS3nha!", "matricula": "MAT999", "turma_id": ctx["turma"].id,
    }, headers=h))
    _assert_blocked(client.put(f"/api/admin/alunos/{ctx['aluno'].aluno.id}", json={
        "nome": "Nome Alterado",
    }, headers=h))
    _assert_blocked(client.delete(f"/api/admin/alunos/{ctx['aluno'].aluno.id}", headers=h))
    _assert_blocked(client.post("/api/admin/turmas", json={
        "nome": "Turma Nova", "serie": "9 ano", "turno": "manha", "ano_letivo": 2026,
    }, headers=h))
    _assert_blocked(client.put(f"/api/admin/usuarios/{ctx['professor'].id}", json={
        "nome": "Nome Alterado",
    }, headers=h))


def test_notas_bloqueia_modo_suporte(client, db):
    """notas.py nao tinha block_support_mode: professor impersonado
    conseguia lancar/editar nota do aluno direto."""
    ctx = _montar_escola(db)
    h = support_headers(ctx["professor"])
    _assert_blocked(client.post("/api/notas/", json={
        "aluno_id": ctx["aluno"].aluno.id,
        "disciplina_id": ctx["disciplina"].id,
        "bimestre": 1,
        "nota_1": 8.5,
        "ano_letivo": 2026,
    }, headers=h))


def test_push_notifications_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["aluno"])
    _assert_blocked(client.post("/api/push/subscribe", json={
        "endpoint": "https://fcm.googleapis.com/fcm/send/exemplo-de-endpoint-valido",
        "p256dh": "x" * 40,
        "auth_key": "y" * 16,
    }, headers=h))


def test_comunicados_notificacoes_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["aluno"])
    _assert_blocked(client.delete("/api/comunicados/notificacoes/1", headers=h))
    _assert_blocked(client.delete("/api/comunicados/notificacoes", headers=h))
    _assert_blocked(client.put("/api/comunicados/notificacoes/1/lida", headers=h))
    _assert_blocked(client.put("/api/comunicados/notificacoes/lidas", headers=h))


def test_documentos_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["aluno"])
    resp = client.post("/api/documentos/solicitar", params={"tipo": "declaracao_matricula"}, headers=h)
    _assert_blocked(resp)


def test_tarefas_corrigir_entrega_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["professor"])
    resp = client.put(
        "/api/tarefas/1/entregas/1/corrigir",
        params={"nota": 8.0},
        headers=h,
    )
    _assert_blocked(resp)


def test_auth_vinculos_e_sessao_bloqueiam_modo_suporte(client, db):
    ctx = _montar_escola(db)

    aluno_sem_escola = mk_aluno(db, ctx["escola"], ctx["turma"], "Aluno Sem Escola")
    aluno_sem_escola.escola_id = None
    db.commit()

    h_aluno = support_headers(aluno_sem_escola)
    _assert_blocked(client.post("/api/auth/aluno/vincular-escola", json={
        "codigo_escolar": "ABCDE",
    }, headers=h_aluno))

    # vincular-escola-legado nao esta na allowlist de acesso pendente, entao
    # usa um aluno ja com escola/vinculo completo (o gate de pendencia nao
    # interfere e block_support_mode e' o unico motivo do bloqueio aqui).
    h_aluno_completo = support_headers(ctx["aluno"])
    _assert_blocked(client.post("/api/auth/aluno/vincular-escola-legado", json={
        "codigo_escolar": "ABCDE",
    }, headers=h_aluno_completo))

    h_resp = support_headers(ctx["responsavel"])
    _assert_blocked(client.post("/api/auth/responsavel/vincular", json={
        "codigo": "ABCDE12345",
    }, headers=h_resp))

    h_prof = support_headers(ctx["professor"])
    _assert_blocked(client.post("/api/auth/logout-all", headers=h_prof))
    _assert_blocked(client.put("/api/auth/consentimento", json={"consentimento": True}, headers=h_prof))


def test_auth_mfa_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["diretor"])
    _assert_blocked(client.post("/api/auth/mfa/setup", json={"senha": "qualquercoisa"}, headers=h))
    _assert_blocked(client.post("/api/auth/mfa/confirm", json={"totp_code": "123456"}, headers=h))
    _assert_blocked(client.post("/api/auth/mfa/disable", json={
        "senha": "qualquercoisa", "totp_code": "123456",
    }, headers=h))
    _assert_blocked(client.post("/api/auth/mfa/setup/cancel", headers=h))
    _assert_blocked(client.post("/api/auth/mfa/backup-codes/regenerate", json={
        "totp_code": "123456",
    }, headers=h))


def test_coordenador_bloqueia_modo_suporte(client, db):
    """coordenador.py nao tinha nenhum block_support_mode: diretor
    impersonado conseguia criar/excluir turma e disciplina, mover aluno de
    turma e atribuir professor direto."""
    ctx = _montar_escola(db)
    h = support_headers(ctx["diretor"])
    _assert_blocked(client.post("/api/coordenador/turmas", json={
        "nome": "Turma Nova", "serie": "9 ano", "turno": "manha", "ano_letivo": 2026,
    }, headers=h))
    _assert_blocked(client.delete(f"/api/coordenador/turmas/{ctx['turma'].id}", headers=h))
    _assert_blocked(client.put(f"/api/coordenador/alunos/{ctx['aluno'].aluno.id}/turma", json={
        "turma_id": ctx["turma"].id,
    }, headers=h))
    _assert_blocked(client.post("/api/coordenador/disciplinas", json={
        "nome": "Disciplina Nova", "turma_id": ctx["turma"].id,
    }, headers=h))
    _assert_blocked(client.put(f"/api/coordenador/disciplinas/{ctx['disciplina'].id}/professor", json={
        "professor_id": ctx["professor"].professor.id,
    }, headers=h))
    _assert_blocked(client.delete(f"/api/coordenador/disciplinas/{ctx['disciplina'].id}", headers=h))


def test_conquistas_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["professor"])
    _assert_blocked(client.post(f"/api/conquistas/verificar/{ctx['aluno'].aluno.id}", headers=h))


def test_cronograma_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["coordenador"])
    _assert_blocked(client.put("/api/cronograma/", json={
        "turma_id": ctx["turma"].id, "ano_letivo": 2026, "aulas": [],
    }, headers=h))


def test_bloqueio_de_modo_suporte_registra_impersonated_by_na_auditoria(client, db):
    """A tentativa bloqueada precisa deixar rastro de qual admin estava por
    tras da impersonacao, nao so o usuario alvo, senao a trilha de auditoria
    de uma tentativa de mutacao em modo suporte fica indistinguivel de uma
    acao normal do usuario alvo."""
    ctx = _montar_escola(db)
    h = support_headers(ctx["diretor"])
    resp = client.post("/api/coordenador/turmas", json={
        "nome": "Turma X", "serie": "9 ano", "turno": "manha", "ano_letivo": 2026,
    }, headers=h)
    _assert_blocked(resp)

    log = (
        db.query(Auditoria)
        .filter(Auditoria.acao == "modo_suporte_mutacao_bloqueada", Auditoria.usuario_id == ctx["diretor"].id)
        .order_by(Auditoria.id.desc())
        .first()
    )
    assert log is not None
    assert log.dados_novos.get("impersonated_by") == 1
    assert log.dados_novos.get("path") == "/api/coordenador/turmas"


def test_cantina_bloqueia_modo_suporte(client, db):
    ctx = _montar_escola(db)
    h = support_headers(ctx["diretor"])
    _assert_blocked(client.post("/api/cantina/produtos", json={
        "nome": "Suco", "valor": 3.0, "quantidade_disponivel": 5,
    }, headers=h))
