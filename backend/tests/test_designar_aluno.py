from models.models import Aluno, PerfilEnum
from conftest import (
    auth_headers,
    mk_coordenador_ou_diretor,
    mk_escola,
    mk_turma,
    mk_usuario,
)


def _aluno_sem_turma(db, escola, nome="Aluno Sem Turma"):
    """Simula o fluxo real: aluno se cadastra, vincula a escola pelo codigo
    (Usuario.escola_id setado), mas ainda nao tem turma (turma_id None) ate
    o diretor/coordenador designar pela tela "Designar aluno"."""
    usuario = mk_usuario(db, PerfilEnum.aluno, escola, nome)
    aluno = Aluno(usuario_id=usuario.id, turma_id=None, matricula=f"MAT-{usuario.id}")
    db.add(aluno)
    db.commit()
    db.refresh(usuario)
    return usuario


def test_diretor_ve_aluno_sem_turma_e_turma_ativa_para_designar(client, db):
    escola = mk_escola(db)
    diretor = mk_coordenador_ou_diretor(db, escola, PerfilEnum.diretor)
    turma = mk_turma(db, escola, "Turma Nova")
    aluno = _aluno_sem_turma(db, escola)

    resp_alunos = client.get("/api/coordenador/alunos", headers=auth_headers(diretor))
    assert resp_alunos.status_code == 200, resp_alunos.text
    nomes = [a["nome"] for a in resp_alunos.json()]
    assert aluno.nome in nomes, f"aluno nao apareceu na lista: {resp_alunos.json()}"

    resp_turmas = client.get("/api/coordenador/turmas", headers=auth_headers(diretor))
    assert resp_turmas.status_code == 200, resp_turmas.text
    turma_ids = [t["id"] for t in resp_turmas.json()]
    assert turma.id in turma_ids, f"turma nao apareceu na lista: {resp_turmas.json()}"

    aluno_id = next(a["id"] for a in resp_alunos.json() if a["nome"] == aluno.nome)
    resp_designar = client.put(
        f"/api/coordenador/alunos/{aluno_id}/turma",
        json={"turma_id": turma.id},
        headers=auth_headers(diretor),
    )
    assert resp_designar.status_code == 200, resp_designar.text
