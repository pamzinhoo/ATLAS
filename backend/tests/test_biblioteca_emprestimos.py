"""Regressao: autoatendimento de emprestimo pelo proprio aluno (sem aprovacao
de coordenador/diretor) tem um teto de emprestimos ativos simultaneos, para
que um aluno sozinho nao consiga esvaziar o acervo so pedindo livro apos
livro. Coordenador/diretor registrando emprestimo para o aluno nao tem esse
teto (fica a criterio do operador)."""
from models.models import Livro
from conftest import auth_headers, mk_aluno, mk_coordenador_ou_diretor, mk_escola, mk_turma, PerfilEnum
from routers.biblioteca import MAX_EMPRESTIMOS_ATIVOS_AUTOATENDIMENTO


def _mk_livro(db, escola, quantidade_total=50):
    livro = Livro(
        titulo="Livro Teste", autor="Autor Teste", categoria="geral",
        quantidade_total=quantidade_total, quantidade_disponivel=quantidade_total,
        escola_id=escola.id,
    )
    db.add(livro)
    db.commit()
    db.refresh(livro)
    return livro


def test_aluno_atinge_limite_de_autoatendimento(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    aluno = mk_aluno(db, escola, turma)
    livro = _mk_livro(db, escola)
    h = auth_headers(aluno)

    for i in range(MAX_EMPRESTIMOS_ATIVOS_AUTOATENDIMENTO):
        resp = client.post("/api/biblioteca/emprestimos", json={
            "livro_id": livro.id,
            "data_emprestimo": "2026-01-01",
            "data_devolucao_prevista": "2026-01-10",
        }, headers=h)
        assert resp.status_code == 200, f"emprestimo {i}: {resp.text}"

    resp_excedente = client.post("/api/biblioteca/emprestimos", json={
        "livro_id": livro.id,
        "data_emprestimo": "2026-01-01",
        "data_devolucao_prevista": "2026-01-10",
    }, headers=h)
    assert resp_excedente.status_code == 409, resp_excedente.text


def test_coordenador_nao_tem_limite_de_autoatendimento(client, db):
    escola = mk_escola(db)
    turma = mk_turma(db, escola)
    aluno = mk_aluno(db, escola, turma)
    coordenador = mk_coordenador_ou_diretor(db, escola, PerfilEnum.coordenador)
    livro = _mk_livro(db, escola)
    h = auth_headers(coordenador)

    for i in range(MAX_EMPRESTIMOS_ATIVOS_AUTOATENDIMENTO + 2):
        resp = client.post("/api/biblioteca/emprestimos", json={
            "livro_id": livro.id,
            "aluno_id": aluno.aluno.id,
            "data_emprestimo": "2026-01-01",
            "data_devolucao_prevista": "2026-01-10",
        }, headers=h)
        assert resp.status_code == 200, f"emprestimo {i}: {resp.text}"
