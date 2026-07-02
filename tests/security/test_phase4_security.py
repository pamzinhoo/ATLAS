import os
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
for local_deps in (ROOT / ".venv" / "Lib" / "site-packages", ROOT / ".testdeps"):
    if local_deps.exists():
        sys.path.insert(0, str(local_deps))
sys.path.insert(0, str(BACKEND))

_db_file = tempfile.NamedTemporaryFile(prefix="atlas_phase4_", suffix=".db", delete=False)
_db_file.close()

os.environ["DATABASE_URL"] = f"sqlite:///{_db_file.name}"
os.environ["SECRET_KEY"] = "phase4-test-secret-" + ("x" * 64)
os.environ["DEV_MODE"] = "True"
os.environ["ENABLE_DANGEROUS_ADMIN_ACTIONS"] = "False"
os.environ["FRONTEND_URL"] = "http://localhost:3000"
os.environ["BACKEND_URL"] = "http://localhost:8000"

from fastapi.testclient import TestClient

from database import Base, SessionLocal, engine
from main import app
from models.models import Aluno, Escola, PerfilEnum, RefreshToken, Responsavel, Turma, Usuario
from utils.security import create_access_token, create_refresh_token, hash_password, hash_token


class Phase4SecurityTest(unittest.TestCase):
    def setUp(self):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def _headers(self, user: Usuario) -> dict:
        token = create_access_token({
            "sub": str(user.id),
            "perfil": user.perfil.value,
            "escola_id": user.escola_id,
            "session_version": int(user.session_version or 0),
        })
        return {"Authorization": f"Bearer {token}"}

    def _user(self, db, perfil: PerfilEnum, email: str, escola_id=None, ativo=True) -> Usuario:
        user = Usuario(
            nome=f"Usuario {perfil.value}",
            email=email,
            senha_hash=hash_password("StrongPass1!"),
            perfil=perfil,
            escola_id=escola_id,
            ativo=ativo,
            session_version=0,
        )
        db.add(user)
        db.flush()
        return user

    def _school_fixture(self, db):
        escola_a = Escola(nome="Escola A", codigo="ESCOLA-A", ativo=True)
        escola_b = Escola(nome="Escola B", codigo="ESCOLA-B", ativo=True)
        db.add_all([escola_a, escola_b])
        db.flush()
        turma_a = Turma(escola_id=escola_a.id, nome="1A", serie="1", turno="manha", ano_letivo=2026)
        turma_b = Turma(escola_id=escola_b.id, nome="1B", serie="1", turno="manha", ano_letivo=2026)
        db.add_all([turma_a, turma_b])
        db.flush()
        return escola_a, escola_b, turma_a, turma_b

    def test_diretor_nao_acessa_admin_global(self):
        with SessionLocal() as db:
            escola, _, _, _ = self._school_fixture(db)
            diretor = self._user(db, PerfilEnum.diretor, "diretor@escola.pr.gov.br", escola.id)
            db.commit()

        res = self.client.get("/api/admin-global/usuarios", headers=self._headers(diretor))
        self.assertEqual(res.status_code, 403)

    def test_responsavel_sem_vinculo_nao_acessa_dados_internos(self):
        with SessionLocal() as db:
            responsavel_user = self._user(db, PerfilEnum.responsavel, "resp@example.com")
            db.add(Responsavel(usuario_id=responsavel_user.id, aluno_id=None))
            db.commit()

        res = self.client.get("/api/tarefas/", headers=self._headers(responsavel_user))
        self.assertEqual(res.status_code, 403)

    def test_aluno_sem_vinculo_nao_acessa_modulos_internos(self):
        with SessionLocal() as db:
            aluno_user = self._user(db, PerfilEnum.aluno, "aluno@escola.pr.gov.br")
            db.add(Aluno(usuario_id=aluno_user.id, matricula="A001", codigo_responsavel="RESP001"))
            db.commit()

        res = self.client.get("/api/tarefas/", headers=self._headers(aluno_user))
        self.assertEqual(res.status_code, 403)

    def test_usuario_desativado_nao_mantem_acesso(self):
        with SessionLocal() as db:
            escola, _, _, _ = self._school_fixture(db)
            user = self._user(db, PerfilEnum.diretor, "ativo@escola.pr.gov.br", escola.id)
            headers = self._headers(user)
            user.ativo = False
            db.commit()

        res = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(res.status_code, 401)

    def test_auth_me_nao_retorna_campos_sensiveis(self):
        with SessionLocal() as db:
            escola, _, _, _ = self._school_fixture(db)
            diretor = self._user(db, PerfilEnum.diretor, "me@escola.pr.gov.br", escola.id)
            db.commit()

        res = self.client.get("/api/auth/me", headers=self._headers(diretor))
        self.assertEqual(res.status_code, 200)
        data = res.json()
        forbidden = {"senha", "senha_hash", "password", "access_token", "refresh_token"}
        self.assertTrue(forbidden.isdisjoint(data.keys()))

    def test_admin_escolar_lista_apenas_alunos_da_propria_escola(self):
        with SessionLocal() as db:
            escola_a, escola_b, turma_a, turma_b = self._school_fixture(db)
            diretor = self._user(db, PerfilEnum.diretor, "dir-a@escola.pr.gov.br", escola_a.id)
            aluno_a_user = self._user(db, PerfilEnum.aluno, "aluno-a@escola.pr.gov.br", escola_a.id)
            aluno_b_user = self._user(db, PerfilEnum.aluno, "aluno-b@escola.pr.gov.br", escola_b.id)
            db.add_all([
                Aluno(usuario_id=aluno_a_user.id, matricula="A100", turma_id=turma_a.id, codigo_responsavel="RESP100"),
                Aluno(usuario_id=aluno_b_user.id, matricula="B100", turma_id=turma_b.id, codigo_responsavel="RESP200"),
            ])
            db.commit()

        res = self.client.get("/api/admin/alunos", headers=self._headers(diretor))
        self.assertEqual(res.status_code, 200)
        matriculas = {item["matricula"] for item in res.json()}
        self.assertEqual(matriculas, {"A100"})

    def test_reset_destrutivo_bloqueado_sem_dev_explicitamente_seguro(self):
        with SessionLocal() as db:
            admin = self._user(db, PerfilEnum.admin, "admin@escola.pr.gov.br")
            db.commit()

        res = self.client.post("/api/admin-global/sistema/reset-all-data", headers=self._headers(admin))
        self.assertEqual(res.status_code, 403)

    def test_codigo_responsavel_nao_exposto_para_diretor(self):
        with SessionLocal() as db:
            escola, _, _, _ = self._school_fixture(db)
            diretor = self._user(db, PerfilEnum.diretor, "codigo@escola.pr.gov.br", escola.id)
            db.commit()

        res = self.client.get("/api/auth/me", headers=self._headers(diretor))
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.json().get("codigo_responsavel"))
        self.assertIsNone(res.json().get("access_token_responsavel"))

    def test_refresh_sem_registro_nao_autentica(self):
        with SessionLocal() as db:
            escola, _, _, _ = self._school_fixture(db)
            user = self._user(db, PerfilEnum.diretor, "refresh@escola.pr.gov.br", escola.id)
            db.commit()

        refresh = create_refresh_token({
            "sub": str(user.id),
            "perfil": user.perfil.value,
            "escola_id": user.escola_id,
            "session_version": 0,
        })
        self.client.cookies.set("atlas_refresh", refresh)
        res = self.client.post("/api/auth/refresh")
        self.assertEqual(res.status_code, 401)

    def test_reset_admin_revoga_sessao_existente(self):
        with SessionLocal() as db:
            admin = self._user(db, PerfilEnum.admin, "admin2@escola.pr.gov.br")
            escola, _, _, _ = self._school_fixture(db)
            target = self._user(db, PerfilEnum.diretor, "target@escola.pr.gov.br", escola.id)
            target_headers = self._headers(target)
            refresh = create_refresh_token({
                "sub": str(target.id),
                "perfil": target.perfil.value,
                "escola_id": target.escola_id,
                "session_version": 0,
            })
            db.add(RefreshToken(
                usuario_id=target.id,
                token_hash=hash_token(refresh),
                family_id=str(uuid.uuid4()),
                expires_at=datetime.utcnow() + timedelta(days=1),
            ))
            db.commit()
            target_id = target.id

        res = self.client.put(
            f"/api/admin-global/usuarios/{target_id}/senha",
            json={"senha": "NewStrongPass1!"},
            headers=self._headers(admin),
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers=target_headers).status_code, 401)
        with SessionLocal() as db:
            active = db.query(RefreshToken).filter(
                RefreshToken.usuario_id == target_id,
                RefreshToken.revoked_at.is_(None),
            ).count()
            self.assertEqual(active, 0)


if __name__ == "__main__":
    unittest.main()
