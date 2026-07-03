import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


try:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
except ModuleNotFoundError as exc:  # pragma: no cover - exercised in minimal local Python
    FASTAPI_IMPORT_ERROR = exc
else:
    FASTAPI_IMPORT_ERROR = None


@unittest.skipIf(FASTAPI_IMPORT_ERROR is not None, f"backend test dependencies unavailable: {FASTAPI_IMPORT_ERROR}")
class Phase32AuthorizationDynamicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import database
        from database import Base
        from models.models import (
            Aluno,
            ChatMensagem,
            CronogramaAula,
            DiarioClasse,
            Disciplina,
            Documento,
            Emprestimo,
            Escola,
            Livro,
            MuralPost,
            Nota,
            PerfilEnum,
            Professor,
            Responsavel,
            Tarefa,
            Turma,
            Usuario,
        )
        from routers import admin, admin_global, atlas_ai, biblioteca, chat, coordenador, cronograma, diario, documentos, mural, notas, tarefas
        from utils.security import create_access_token, get_current_user

        cls.database = database
        cls.models = {
            "Aluno": Aluno,
            "ChatMensagem": ChatMensagem,
            "CronogramaAula": CronogramaAula,
            "DiarioClasse": DiarioClasse,
            "Disciplina": Disciplina,
            "Documento": Documento,
            "Emprestimo": Emprestimo,
            "Escola": Escola,
            "Livro": Livro,
            "MuralPost": MuralPost,
            "Nota": Nota,
            "PerfilEnum": PerfilEnum,
            "Professor": Professor,
            "Responsavel": Responsavel,
            "Tarefa": Tarefa,
            "Turma": Turma,
            "Usuario": Usuario,
        }
        cls.create_access_token = staticmethod(create_access_token)
        cls.tempdir = tempfile.TemporaryDirectory()
        db_path = Path(cls.tempdir.name) / "atlas_phase32.sqlite"
        cls.engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        cls.SessionTesting = sessionmaker(bind=cls.engine, autocommit=False, autoflush=False, expire_on_commit=False)
        Base.metadata.create_all(bind=cls.engine)

        def override_get_db():
            db = cls.SessionTesting()
            try:
                yield db
            finally:
                db.close()

        app = FastAPI()
        for router, prefix in [
            (admin_global.router, "/api/admin-global"),
            (admin.router, "/api/admin"),
            (coordenador.router, "/api/coordenador"),
            (notas.router, "/api/notas"),
            (tarefas.router, "/api/tarefas"),
            (mural.router, "/api/mural"),
            (chat.router, "/api/chat"),
            (documentos.router, "/api/documentos"),
            (biblioteca.router, "/api/biblioteca"),
            (cronograma.router, "/api/cronograma"),
            (diario.router, "/api/diario"),
            (atlas_ai.router, "/api/atlas-ai"),
        ]:
            app.include_router(router, prefix=prefix)
        app.dependency_overrides[database.get_db] = override_get_db
        app.dependency_overrides[get_current_user.__globals__["get_db"]] = override_get_db
        cls.client = TestClient(app)
        cls.ids = cls._seed()

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.engine.dispose()
        cls.tempdir.cleanup()

    @classmethod
    def _seed(cls):
        M = cls.models
        db = cls.SessionTesting()
        try:
            escola_a = M["Escola"](nome="Escola A", codigo="ESCA001", ativo=True)
            escola_b = M["Escola"](nome="Escola B", codigo="ESCB001", ativo=True)
            db.add_all([escola_a, escola_b])
            db.flush()

            def user(nome, email, perfil, escola=None):
                u = M["Usuario"](
                    nome=nome,
                    email=email,
                    senha_hash="test",
                    perfil=perfil,
                    ativo=True,
                    email_verificado=True,
                    session_version=0,
                    escola_id=escola.id if escola else None,
                )
                db.add(u)
                db.flush()
                return u

            admin = user("Admin Global", "admin@example.com", M["PerfilEnum"].admin)
            diretor_a = user("Diretor A", "diretor.a@example.com", M["PerfilEnum"].diretor, escola_a)
            diretor_b = user("Diretor B", "diretor.b@example.com", M["PerfilEnum"].diretor, escola_b)
            coordenador_a = user("Coord A", "coord.a@example.com", M["PerfilEnum"].coordenador, escola_a)
            professor_user_a = user("Professor A", "prof.a@example.com", M["PerfilEnum"].professor, escola_a)
            professor_user_b = user("Professor B", "prof.b@example.com", M["PerfilEnum"].professor, escola_b)
            aluno_user_a = user("Aluno A", "aluno.a@example.com", M["PerfilEnum"].aluno, escola_a)
            aluno_user_b = user("Aluno B", "aluno.b@example.com", M["PerfilEnum"].aluno, escola_b)
            aluno_sem_turma_user = user("Aluno Sem Turma", "aluno.sem@example.com", M["PerfilEnum"].aluno, escola_a)
            resp_user_a = user("Resp A", "resp.a@example.com", M["PerfilEnum"].responsavel)
            resp_user_b = user("Resp B", "resp.b@example.com", M["PerfilEnum"].responsavel)
            resp_sem_user = user("Resp Sem", "resp.sem@example.com", M["PerfilEnum"].responsavel)

            turma_a = M["Turma"](escola_id=escola_a.id, nome="Turma A", serie="1", turno="manha", ano_letivo=2026, ativo=True)
            turma_b = M["Turma"](escola_id=escola_b.id, nome="Turma B", serie="1", turno="manha", ano_letivo=2026, ativo=True)
            db.add_all([turma_a, turma_b])
            db.flush()

            aluno_a = M["Aluno"](usuario_id=aluno_user_a.id, turma_id=turma_a.id, matricula="A001", codigo_responsavel=None)
            aluno_b = M["Aluno"](usuario_id=aluno_user_b.id, turma_id=turma_b.id, matricula="B001", codigo_responsavel=None)
            aluno_sem_turma = M["Aluno"](usuario_id=aluno_sem_turma_user.id, turma_id=None, matricula="A999", codigo_responsavel=None)
            professor_a = M["Professor"](usuario_id=professor_user_a.id, registro="PROFA")
            professor_b = M["Professor"](usuario_id=professor_user_b.id, registro="PROFB")
            db.add_all([aluno_a, aluno_b, aluno_sem_turma, professor_a, professor_b])
            db.flush()

            resp_a = M["Responsavel"](usuario_id=resp_user_a.id, aluno_id=aluno_a.id)
            resp_b = M["Responsavel"](usuario_id=resp_user_b.id, aluno_id=aluno_b.id)
            resp_sem = M["Responsavel"](usuario_id=resp_sem_user.id, aluno_id=None)
            db.add_all([resp_a, resp_b, resp_sem])
            db.flush()

            disciplina_a = M["Disciplina"](nome="Mat A", turma_id=turma_a.id, professor_id=professor_a.id, ativo=True)
            disciplina_b = M["Disciplina"](nome="Mat B", turma_id=turma_b.id, professor_id=professor_b.id, ativo=True)
            db.add_all([disciplina_a, disciplina_b])
            db.flush()

            nota_a = M["Nota"](aluno_id=aluno_a.id, disciplina_id=disciplina_a.id, bimestre=1, nota_1=9, nota_2=8, media=8.5, ano_letivo=2026)
            nota_b = M["Nota"](aluno_id=aluno_b.id, disciplina_id=disciplina_b.id, bimestre=1, nota_1=7, nota_2=7, media=7, ano_letivo=2026)
            tarefa_a = M["Tarefa"](escola_id=escola_a.id, disciplina_id=disciplina_a.id, turma_id=turma_a.id, criado_por=professor_user_a.id, titulo="Tarefa A", ativo=True)
            tarefa_b = M["Tarefa"](escola_id=escola_b.id, disciplina_id=disciplina_b.id, turma_id=turma_b.id, criado_por=professor_user_b.id, titulo="Tarefa B", ativo=True)
            mural_a = M["MuralPost"](escola_id=escola_a.id, turma_id=turma_a.id, autor_id=professor_user_a.id, titulo="Mural A", conteudo="A")
            doc_a = M["Documento"](escola_id=escola_a.id, aluno_id=aluno_a.id, titulo="Doc A", tipo="declaracao_matricula", conteudo="ok")
            livro_a = M["Livro"](escola_id=escola_a.id, titulo="Livro A", autor="Autor", quantidade_total=1, quantidade_disponivel=1)
            cron_a = M["CronogramaAula"](escola_id=escola_a.id, turma_id=turma_a.id, dia_semana=1, aula=1, ano_letivo=2026, criado_por=diretor_a.id)
            diario_b = M["DiarioClasse"](escola_id=escola_b.id, disciplina_id=disciplina_b.id, turma_id=turma_b.id, criado_por=professor_user_b.id, data="2026-03-01", conteudo_ministrado="Aula B")
            chat_a = M["ChatMensagem"](turma_id=turma_a.id, usuario_id=aluno_user_a.id, conteudo="ola", tipo="texto")
            db.add_all([nota_a, nota_b, tarefa_a, tarefa_b, mural_a, doc_a, livro_a, cron_a, diario_b, chat_a])
            db.flush()
            emp_a = M["Emprestimo"](livro_id=livro_a.id, aluno_id=aluno_a.id, data_emprestimo="2026-03-01", data_devolucao_prevista="2026-03-10")
            db.add(emp_a)
            db.commit()

            users = {
                "admin": admin,
                "diretor_a": diretor_a,
                "diretor_b": diretor_b,
                "coordenador_a": coordenador_a,
                "professor_a": professor_user_a,
                "professor_b": professor_user_b,
                "aluno_a": aluno_user_a,
                "aluno_b": aluno_user_b,
                "aluno_sem_turma": aluno_sem_turma_user,
                "responsavel_a": resp_user_a,
                "responsavel_b": resp_user_b,
                "responsavel_sem_vinculo": resp_sem_user,
            }
            return {
                "users": {name: user.id for name, user in users.items()},
                "escola_a": escola_a.id,
                "escola_b": escola_b.id,
                "turma_a": turma_a.id,
                "turma_b": turma_b.id,
                "aluno_a": aluno_a.id,
                "aluno_b": aluno_b.id,
                "tarefa_a": tarefa_a.id,
                "tarefa_b": tarefa_b.id,
                "diario_b": diario_b.id,
            }
        finally:
            db.close()

    def auth_headers(self, user_key):
        user_id = self.ids["users"][user_key]
        token = self.create_access_token(
            {"sub": str(user_id), "session_version": 0},
            expires_delta=timedelta(minutes=15),
        )
        return {"Authorization": f"Bearer {token}"}

    def test_admin_endpoint_allows_admin_and_blocks_non_admin(self):
        self.assertEqual(self.client.get("/api/admin-global/planos", headers=self.auth_headers("admin")).status_code, 200)
        self.assertEqual(self.client.get("/api/admin-global/planos", headers=self.auth_headers("diretor_a")).status_code, 403)

    def test_director_and_coordinator_are_scoped_to_own_school(self):
        res = self.client.get("/api/admin/alunos", headers=self.auth_headers("diretor_a"))
        self.assertEqual(res.status_code, 200)
        aluno_ids = {item["id"] for item in res.json()}
        self.assertIn(self.ids["aluno_a"], aluno_ids)
        self.assertNotIn(self.ids["aluno_b"], aluno_ids)

        res = self.client.get("/api/coordenador/alunos", headers=self.auth_headers("coordenador_a"))
        self.assertEqual(res.status_code, 200)
        aluno_ids = {item["id"] for item in res.json()}
        self.assertIn(self.ids["aluno_a"], aluno_ids)
        self.assertNotIn(self.ids["aluno_b"], aluno_ids)

    def test_professor_cannot_cross_school_or_edit_other_professor_diario(self):
        res = self.client.get("/api/tarefas", headers=self.auth_headers("professor_a"))
        self.assertEqual(res.status_code, 200)
        tarefa_ids = {item["id"] for item in res.json()}
        self.assertIn(self.ids["tarefa_a"], tarefa_ids)
        self.assertNotIn(self.ids["tarefa_b"], tarefa_ids)

        res = self.client.put(
            f"/api/diario/{self.ids['diario_b']}",
            params={"conteudo_ministrado": "alterado"},
            headers=self.auth_headers("professor_a"),
        )
        self.assertEqual(res.status_code, 403)

    def test_student_own_data_and_unlinked_student_blocks(self):
        own = self.client.get(
            f"/api/notas/boletim/{self.ids['aluno_a']}",
            params={"ano_letivo": 2026},
            headers=self.auth_headers("aluno_a"),
        )
        self.assertEqual(own.status_code, 200)

        other = self.client.get(
            f"/api/notas/boletim/{self.ids['aluno_b']}",
            params={"ano_letivo": 2026},
            headers=self.auth_headers("aluno_a"),
        )
        self.assertEqual(other.status_code, 403)

        no_turma = self.client.get("/api/tarefas", headers=self.auth_headers("aluno_sem_turma"))
        self.assertEqual(no_turma.status_code, 403)

    def test_responsavel_linked_student_and_manual_aluno_id_forcing(self):
        own = self.client.get(
            f"/api/notas/boletim/{self.ids['aluno_a']}",
            params={"ano_letivo": 2026},
            headers=self.auth_headers("responsavel_a"),
        )
        self.assertEqual(own.status_code, 200)

        other = self.client.get(
            f"/api/notas/boletim/{self.ids['aluno_b']}",
            params={"ano_letivo": 2026},
            headers=self.auth_headers("responsavel_a"),
        )
        self.assertEqual(other.status_code, 403)

        forced = self.client.get(
            "/api/notas",
            params={"aluno_id": self.ids["aluno_b"]},
            headers=self.auth_headers("responsavel_a"),
        )
        self.assertEqual(forced.status_code, 200)
        self.assertTrue(all(item["aluno_id"] == self.ids["aluno_a"] for item in forced.json()))

        no_link = self.client.get("/api/mural", headers=self.auth_headers("responsavel_sem_vinculo"))
        self.assertEqual(no_link.status_code, 403)

    def test_internal_modules_enforce_school_and_links(self):
        self.assertEqual(
            self.client.get("/api/chat/historico/" + str(self.ids["turma_a"]), headers=self.auth_headers("aluno_a")).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/chat/historico/" + str(self.ids["turma_b"]), headers=self.auth_headers("aluno_a")).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/api/cronograma",
                params={"ano_letivo": 2026, "turma_id": self.ids["turma_a"]},
                headers=self.auth_headers("aluno_a"),
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                "/api/cronograma",
                params={"ano_letivo": 2026, "turma_id": self.ids["turma_b"]},
                headers=self.auth_headers("aluno_a"),
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/documentos", headers=self.auth_headers("responsavel_sem_vinculo")).status_code, 403)
        self.assertEqual(self.client.get("/api/biblioteca/emprestimos", headers=self.auth_headers("responsavel_sem_vinculo")).status_code, 403)
        self.assertEqual(self.client.post("/api/atlas-ai/chat", json={"mensagem": "nota"}, headers=self.auth_headers("responsavel_a")).status_code, 200)


if __name__ == "__main__":
    unittest.main()
