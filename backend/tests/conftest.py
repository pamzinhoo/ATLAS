"""Infraestrutura minima de testes pytest para o backend do ATLAS.

Nao existia suite de testes no projeto ate agora. Este conftest:
  - garante que o diretorio `backend/` esta no sys.path (os modulos do projeto
    usam imports "soltos" como `from database import get_db`, entao precisam
    do backend como raiz do sys.path, igual acontece quando se roda
    `uvicorn main:app` de dentro de `backend/`);
  - aponta DATABASE_URL para um arquivo sqlite dedicado a teste
    (`backend/atlas_test.db`) ANTES de importar `database`/`main`, para nunca
    tocar no `atlas.db` de desenvolvimento;
  - recria as tabelas e limpa os dados entre os testes.
"""
import os
import sys
from datetime import timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEST_DB_PATH = BACKEND_DIR / "atlas_test.db"
# Remove qualquer resquicio de execucao anterior antes de importar o engine.
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["ATLAS_DISABLE_RATE_LIMIT"] = "1"
os.environ.setdefault("DEV_MODE", "true")

import pytest
from fastapi.testclient import TestClient

from database import Base, SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402  (importa depois do DATABASE_URL configurado)
from models.models import (  # noqa: E402
    Aluno,
    Atividade,
    AtividadeEntrega,
    AtividadeEntregaArquivo,
    AtividadeTurma,
    CantinaProduto,
    ChamadoSaude,
    Comunicado,
    Coordenador,
    Disciplina,
    Emprestimo,
    EntregaTarefa,
    Escola,
    Frequencia,
    Livro,
    Nota,
    NotaComponente,
    Notificacao,
    PerfilEnum,
    Professor,
    Responsavel,
    Tarefa,
    TicketSuporte,
    Turma,
    Usuario,
)
from utils.security import create_access_token  # noqa: E402

_TABLES_EM_ORDEM_DE_LIMPEZA = [
    Notificacao,
    Comunicado,
    NotaComponente,
    Nota,
    Frequencia,
    EntregaTarefa,
    Tarefa,
    AtividadeEntregaArquivo,
    AtividadeEntrega,
    AtividadeTurma,
    Atividade,
    Emprestimo,
    Livro,
    TicketSuporte,
    ChamadoSaude,
    CantinaProduto,
    Disciplina,
    Responsavel,
    Aluno,
    Professor,
    Coordenador,
    Usuario,
    Turma,
    Escola,
]


@pytest.fixture()
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        for model in _TABLES_EM_ORDEM_DE_LIMPEZA:
            session.query(model).delete()
        session.commit()
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    with TestClient(app) as c:
        yield c


_contador = {"n": 0}


def _proximo(prefixo: str) -> str:
    _contador["n"] += 1
    return f"{prefixo}{_contador['n']}"


def mk_escola(db, codigo: str | None = None) -> Escola:
    escola = Escola(nome="Escola Teste", codigo=codigo or _proximo("ESC"))
    db.add(escola)
    db.commit()
    db.refresh(escola)
    return escola


def mk_turma(db, escola: Escola, nome: str = "Turma A") -> Turma:
    turma = Turma(escola_id=escola.id, nome=nome, serie="9 ano", turno="manha", ano_letivo=2026, ativo=True)
    db.add(turma)
    db.commit()
    db.refresh(turma)
    return turma


def mk_usuario(db, perfil: PerfilEnum, escola: Escola | None, nome: str = "Usuario Teste") -> Usuario:
    usuario = Usuario(
        nome=nome,
        email=_proximo("user") + "@escola.pr.gov.br",
        senha_hash="hash-fake-nao-usado-em-teste",
        perfil=perfil,
        ativo=True,
        escola_id=escola.id if escola else None,
        session_version=0,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


def mk_professor(db, escola: Escola, nome: str = "Professor Teste") -> Usuario:
    usuario = mk_usuario(db, PerfilEnum.professor, escola, nome)
    professor = Professor(usuario_id=usuario.id, registro=_proximo("REGP"))
    db.add(professor)
    db.commit()
    db.refresh(usuario)
    return usuario


def mk_coordenador_ou_diretor(db, escola: Escola, perfil: PerfilEnum, nome: str = "Coord Teste") -> Usuario:
    usuario = mk_usuario(db, perfil, escola, nome)
    if perfil == PerfilEnum.coordenador:
        coord = Coordenador(usuario_id=usuario.id, registro=_proximo("REGC"))
        db.add(coord)
        db.commit()
    db.refresh(usuario)
    return usuario


def mk_aluno(db, escola: Escola, turma: Turma, nome: str = "Aluno Teste") -> Usuario:
    """Cria aluno com escola_id e ao menos 1 responsavel vinculado, para que
    `get_user_access_status` (utils/security.py) nao bloqueie o acesso dele
    como "pending_responsible"/"pending_school"."""
    usuario = mk_usuario(db, PerfilEnum.aluno, escola, nome)
    aluno = Aluno(usuario_id=usuario.id, turma_id=turma.id, matricula=_proximo("MAT"))
    db.add(aluno)
    db.commit()
    db.refresh(aluno)

    usuario_responsavel = mk_usuario(db, PerfilEnum.responsavel, escola, "Responsavel de " + nome)
    responsavel = Responsavel(usuario_id=usuario_responsavel.id, aluno_id=aluno.id)
    db.add(responsavel)
    db.commit()

    db.refresh(usuario)
    return usuario


def mk_disciplina(db, professor_usuario: Usuario, turma: Turma, ativo: bool = True) -> Disciplina:
    disciplina = Disciplina(
        nome="Disciplina Teste",
        turma_id=turma.id,
        professor_id=professor_usuario.professor.id,
        ativo=ativo,
    )
    db.add(disciplina)
    db.commit()
    db.refresh(disciplina)
    return disciplina


def auth_headers(usuario: Usuario) -> dict:
    token = create_access_token(
        {"sub": str(usuario.id), "session_version": usuario.session_version or 0},
        expires_delta=timedelta(minutes=30),
    )
    return {"Authorization": f"Bearer {token}"}
