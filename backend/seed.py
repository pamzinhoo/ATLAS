"""
Seed operacional sem credenciais hardcoded.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from database import Base, SessionLocal, engine
from models.models import Escola


def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def seed(reset: bool = False):
    if reset:
        print("Limpando banco de dados...")
        reset_database()
    else:
        Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        print("Garantindo dados operacionais...")

        escola = db.query(Escola).filter(Escola.nome == "Escola ATLAS").first()
        if not escola:
            escola = Escola(
                nome="Escola ATLAS",
                codigo="ATLAS001",
                ativo=True,
            )
            db.add(escola)

        db.commit()
    finally:
        db.close()

    print("OK - Seed concluido. Nenhuma credencial foi criada ou exibida.")


def reset_to_clean_seed():
    print("Limpando banco de dados...")
    reset_database()
    seed(reset=False)


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
