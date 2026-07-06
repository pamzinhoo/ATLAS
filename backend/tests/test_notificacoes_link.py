"""Regressao: ao clicar num item da Caixa de Entrada, o front navega usando
`item.link` (ex.: "#tarefas") e cai em "avisos" quando o link vem vazio
(frontend/assets/js/prompt3.js). A notificacao de "Nova Tarefa" nao setava
`link`, entao clicar nela sempre abria Avisos em vez da aba Tarefas dentro de
Turmas - mesmo bug existia em Tarefa Corrigida, Justificativa avaliada,
Reuniao Agendada e Conquista desbloqueada.
"""
from conftest import auth_headers, mk_aluno, mk_coordenador_ou_diretor, mk_disciplina, mk_escola, mk_professor, mk_turma
from models.models import Notificacao, PerfilEnum


def test_nova_tarefa_notifica_aluno_com_link_para_tarefas(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)

    resp = client.post(
        "/api/tarefas/",
        data={"titulo": "Tarefa 1", "disciplina_id": str(disciplina.id), "turma_id": str(turma.id), "pontuacao_max": "10", "bimestre": "1"},
        headers=auth_headers(professor),
    )
    assert resp.status_code == 200, resp.text

    notif = db.query(Notificacao).filter(
        Notificacao.usuario_id == aluno.id, Notificacao.tipo == "tarefa"
    ).first()
    assert notif is not None
    assert notif.link == "#tarefas"


def test_justificativa_avaliada_linka_para_frequencia_nao_rota_bloqueada(client, db):
    from models.models import Frequencia, Justificativa

    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    professor = mk_professor(db, escola)
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)

    freq = Frequencia(aluno_id=aluno.aluno.id, disciplina_id=disciplina.id, data="2026-01-01", presente=False)
    db.add(freq)
    db.commit()
    db.refresh(freq)
    just = Justificativa(frequencia_id=freq.id, aluno_id=aluno.aluno.id, descricao="Atestado medico", status="pendente")
    db.add(just)
    db.commit()
    db.refresh(just)

    resp = client.put(
        f"/api/frequencia/justificativas/{just.id}",
        params={"status": "aprovada"},
        headers=auth_headers(coordenador),
    )
    assert resp.status_code == 200, resp.text

    notif = db.query(Notificacao).filter(
        Notificacao.usuario_id == aluno.id, Notificacao.tipo == "justificativa"
    ).first()
    assert notif is not None
    # "justificativas" nao e uma rota liberada pro aluno (so ve mensagem
    # generica la); linkar pra ela abriria "ACESSO INDISPONIVEL" no front.
    assert notif.link == "#frequencia"
