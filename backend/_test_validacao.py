import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATABASE_URL"] = "sqlite:///./test_validacao.db"
os.environ["DEV_MODE"] = "True"

from fastapi.testclient import TestClient
from database import Base, engine
from main import app

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

client = TestClient(app)


def cadastro(nome, email, senha, perfil="aluno", codigo=None):
    body = {"nome": nome, "email": email, "senha": senha, "perfil": perfil}
    if codigo:
        body["codigo_responsavel"] = codigo
    return client.post("/api/auth/cadastro", json=body)


print("=== Casos que DEVEM ser bloqueados (emoji) ===")
r = cadastro("João 😀 Silva", "joao1@teste.local", "Senha123")
print("nome com emoji ->", r.status_code, r.json().get("detail"))
assert r.status_code == 400

r = cadastro("Joao Silva", "joao😀2@teste.local", "Senha123")
print("email com emoji ->", r.status_code, r.json().get("detail"))
assert r.status_code == 400

r = cadastro("Joao Silva", "joao3@teste.local", "Senha😀123")
print("senha com emoji ->", r.status_code, r.json().get("detail"))
assert r.status_code == 400

print("\n=== Casos que DEVEM passar (legitimos) ===")
r = cadastro("José d'Ávila-Costa", "jose.avila@teste.local", "Senh@123!")
print("nome com acento/hifen/apostrofo + senha com simbolos ->", r.status_code)
assert r.status_code == 200, r.text

r = cadastro("Maria Souza", "maria_souza+1@teste.local", "abc123")
print("email com . _ + ->", r.status_code)
assert r.status_code == 200, r.text

print("\n=== Nome com numero (deve bloquear) ===")
r = cadastro("Joao123", "joao4@teste.local", "senha123")
print("nome com numero ->", r.status_code, r.json().get("detail"))
assert r.status_code == 400

print("\nOK: validacao de nome/email/senha funcionando como esperado.")
