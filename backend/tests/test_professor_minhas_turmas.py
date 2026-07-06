"""Regressao: professor cadastrado na escola certa mas sem enxergar turma/
disciplina em Lancar Notas, Diario, Frequencia e Tarefas porque essas telas
usavam /admin/turmas, /admin/disciplinas e /admin/alunos - rotas restritas a
coordenador/diretor. Cobre as novas rotas /admin/minhas-turmas,
/admin/minhas-disciplinas e /admin/minhas-turmas/{id}/alunos.
"""
from conftest import (
    auth_headers,
    mk_aluno,
    mk_coordenador_ou_diretor,
    mk_disciplina,
    mk_escola,
    mk_professor,
    mk_turma,
)
from models.models import PerfilEnum


def test_professor_ve_apenas_suas_turmas(client, db):
    escola = mk_escola(db)
    turma_com_prof = mk_turma(db, escola, "Turma 9A")
    turma_sem_prof = mk_turma(db, escola, "Turma 9B")
    professor = mk_professor(db, escola, "Prof Teste")
    mk_disciplina(db, professor, turma_com_prof)

    h = auth_headers(professor)
    resp = client.get("/api/admin/minhas-turmas", headers=h)
    assert resp.status_code == 200, resp.text
    ids = [t["id"] for t in resp.json()]
    assert ids == [turma_com_prof.id]
    assert turma_sem_prof.id not in ids


def test_professor_sem_disciplina_nao_ve_turmas(client, db):
    escola = mk_escola(db)
    mk_turma(db, escola, "Turma 9A")
    professor = mk_professor(db, escola, "Prof Sem Turma")

    resp = client.get("/api/admin/minhas-turmas", headers=auth_headers(professor))
    assert resp.status_code == 200, resp.text
    assert resp.json() == []


def test_professor_alunos_e_disciplinas_da_turma(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola, "Turma 9A")
    professor = mk_professor(db, escola, "Prof Teste")
    disciplina = mk_disciplina(db, professor, turma)
    aluno = mk_aluno(db, escola, turma, "Aluno Teste")

    h = auth_headers(professor)

    resp_disc = client.get(f"/api/admin/minhas-disciplinas?turma_id={turma.id}", headers=h)
    assert resp_disc.status_code == 200, resp_disc.text
    assert [d["id"] for d in resp_disc.json()] == [disciplina.id]

    resp_alunos = client.get(f"/api/admin/minhas-turmas/{turma.id}/alunos", headers=h)
    assert resp_alunos.status_code == 200, resp_alunos.text
    assert [a["id"] for a in resp_alunos.json()] == [aluno.aluno.id]


def test_professor_nao_acessa_alunos_de_turma_que_nao_leciona(client, db):
    escola = mk_escola(db)
    turma_prof = mk_turma(db, escola, "Turma 9A")
    turma_outra = mk_turma(db, escola, "Turma 9B")
    professor = mk_professor(db, escola, "Prof Teste")
    mk_disciplina(db, professor, turma_prof)

    resp = client.get(f"/api/admin/minhas-turmas/{turma_outra.id}/alunos", headers=auth_headers(professor))
    assert resp.status_code == 403, resp.text


def test_coordenador_ve_todas_turmas_da_escola(client, db):
    escola = mk_escola(db)
    turma1 = mk_turma(db, escola, "Turma 9A")
    turma2 = mk_turma(db, escola, "Turma 9B")
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador, "Coord Teste")

    resp = client.get("/api/admin/minhas-turmas", headers=auth_headers(coordenador))
    assert resp.status_code == 200, resp.text
    ids = {t["id"] for t in resp.json()}
    assert ids == {turma1.id, turma2.id}
