"""
Cria os logins de teste.
Execute:
  python seed.py          -> garante logins de teste sem apagar dados
  python seed.py --reset  -> limpa o banco inteiro e deixa apenas os logins de teste
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from database import Base, SessionLocal, engine
from models.models import Aluno, Coordenador, PerfilEnum, Professor, Responsavel, Usuario, Escola
from sqlalchemy import inspect, text
from utils.security import hash_password


TEST_USERS = [
    {
        "nome": "Administrador ATLAS",
        "email": "admin@escola.pr.gov.br",
        "senha": "admin123",
        "perfil": PerfilEnum.admin,
    },
    {
        "nome": "Diretor Roberto Lima",
        "email": "diretor@escola.pr.gov.br",
        "senha": "diretor123",
        "perfil": PerfilEnum.diretor,
        "registro": "DIR001",
    },
    {
        "nome": "Coordenadora Ana Paula",
        "email": "coordenacao@escola.pr.gov.br",
        "senha": "coord123",
        "perfil": PerfilEnum.coordenador,
        "registro": "COORD001",
    },
    {
        "nome": "Prof. Joao Silva",
        "email": "joao.silva@escola.pr.gov.br",
        "senha": "prof123",
        "perfil": PerfilEnum.professor,
        "registro": "PROF001",
    },
    {
        "nome": "Carlos Eduardo Alves",
        "email": "carlos.alves@escola.pr.gov.br",
        "senha": "aluno123",
        "perfil": PerfilEnum.aluno,
    },
    {
        "nome": "Responsavel de Teste",
        "email": "responsavel1@escola.pr.gov.br",
        "senha": "resp123",
        "perfil": PerfilEnum.responsavel,
    },
]


def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def ensure_seed_migrations():
    insp = inspect(engine)
    if "escolas" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("escolas")}
    with engine.begin() as conn:
        if "pix_chave" not in cols:
            conn.execute(text("ALTER TABLE escolas ADD COLUMN pix_chave VARCHAR(200)"))


def seed(reset: bool = False):
    if reset:
        print("Limpando banco de dados...")
        reset_database()
    else:
        Base.metadata.create_all(bind=engine)
    ensure_seed_migrations()

    db = SessionLocal()
    try:
        print("Garantindo logins de teste...")
        
        # Criar escola de teste
        escola = db.query(Escola).filter(Escola.nome == "Escola Teste ATLAS").first()
        if not escola:
            escola = Escola(
                nome="Escola Teste ATLAS",
                codigo="ATLAS001",
                ativo=True,
            )
            db.add(escola)
            db.flush()
        
        for item in TEST_USERS:
            user = db.query(Usuario).filter(Usuario.email == item["email"]).first()
            if not user:
                user = Usuario(
                    nome=item["nome"],
                    email=item["email"],
                    senha_hash=hash_password(item["senha"]),
                    perfil=item["perfil"],
                    ativo=True,
                    escola_id=escola.id,
                )
                db.add(user)
                db.flush()

            if item["perfil"] in (PerfilEnum.coordenador, PerfilEnum.diretor) and not user.coordenador:
                db.add(Coordenador(usuario_id=user.id, registro=item["registro"]))
            elif item["perfil"] == PerfilEnum.professor and not user.professor:
                db.add(Professor(usuario_id=user.id, registro=item["registro"]))
            elif item["perfil"] == PerfilEnum.aluno and not user.aluno:
                from routers.auth import _generate_unique_responsavel_code
                aluno = Aluno(
                    usuario_id=user.id,
                    matricula=f"USR{user.id:06d}",
                    codigo_responsavel=_generate_unique_responsavel_code(db),
                )
                db.add(aluno)
                db.flush()
            elif item["perfil"] == PerfilEnum.responsavel and not user.responsavel:
                responsavel = Responsavel(usuario_id=user.id)
                db.add(responsavel)
                db.flush()
                
                # Vincular responsável ao aluno de teste
                aluno = db.query(Aluno).join(Usuario).filter(Usuario.email == "carlos.alves@escola.pr.gov.br").first()
                if aluno and responsavel not in aluno.responsaveis:
                    aluno.responsaveis.append(responsavel)

        db.commit()
    finally:
        db.close()

    print("OK - Logins de teste criados.")
    print("\nCredenciais de teste:")
    print("  Admin:        admin@escola.pr.gov.br / admin123")
    print("  Diretor:      diretor@escola.pr.gov.br / diretor123")
    print("  Coordenador:  coordenacao@escola.pr.gov.br / coord123")
    print("  Professor:    joao.silva@escola.pr.gov.br / prof123")
    print("  Aluno:        carlos.alves@escola.pr.gov.br / aluno123")
    print("  Responsavel:  responsavel1@escola.pr.gov.br / resp123")


def reset_to_test_logins():
    print("Limpando banco de dados...")
    reset_database()
    seed(reset=False)


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
