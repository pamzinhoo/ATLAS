import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def parse(rel: str) -> ast.AST:
    return ast.parse(read(rel), filename=rel)


class SourceSecurityTests(unittest.TestCase):
    def test_rate_limit_covers_phase4_sensitive_routes(self):
        text = read("backend/middleware/security.py")
        for route in [
            "/api/auth/mfa/setup",
            "/api/auth/mfa/confirm",
            "/api/auth/responsavel/vincular",
            "/api/push/subscribe",
        ]:
            self.assertIn(route, text)
        self.assertIn("ATLAS_DISABLE_RATE_LIMIT", text)

    def test_auth_masks_sensitive_audit_payloads(self):
        text = read("backend/routers/auth.py")
        for name in ["_mask_token", "_mask_email", "_safe_audit_payload"]:
            self.assertIn(f"def {name}", text)
        for key in ["refresh_token", "codigo_responsavel", "mfa_secret", "auth_key"]:
            self.assertIn(f'"{key}"', text)
        self.assertIn("dados_novos=_safe_audit_payload(dados)", text)

    def test_auth_audits_sensitive_failures_without_raw_code(self):
        text = read("backend/routers/auth.py")
        for action in [
            "login_falha",
            "refresh_body_rejeitado",
            "refresh_usuario_inativo",
            "refresh_session_version_antigo",
            "vincular_responsavel_falha",
            "mfa_setup_iniciado",
        ]:
            self.assertIn(action, text)

    def test_frequencia_batch_has_typed_registros(self):
        text = read("backend/schemas/schemas.py")
        self.assertIn("class FrequenciaBatchRegistro", text)
        self.assertIn('model_config = ConfigDict(extra="forbid")', text)
        self.assertIn("registros: List[FrequenciaBatchRegistro]", text)
        self.assertIn("Field(min_length=1, max_length=200)", text)

        freq_router = read("backend/routers/frequencia.py")
        self.assertIn("reg.aluno_id", freq_router)
        self.assertIn("reg.justificado", freq_router)
        self.assertNotIn('reg["aluno_id"]', freq_router)

    def test_push_hardening_is_present(self):
        text = read("backend/routers/push_notifications.py")
        self.assertIn("MAX_SUBSCRIPTIONS_PER_USER = 5", text)
        self.assertIn('parsed.scheme != "https"', text)
        self.assertIn("endpoint: str = Field(min_length=20, max_length=500)", text)
        self.assertIn("deleted = db.query(PushSubscription)", text)
        self.assertIn("push_subscription_criada", text)
        self.assertIn("push_subscription_removida", text)

    def test_responsavel_duplicate_audit_script_is_read_only(self):
        text = read("tools/audit_responsavel_duplicates.py")
        query = text.split('QUERY = text("""', 1)[1].split('""")', 1)[0].upper()
        self.assertIn("SELECT", query)
        self.assertNotIn("DELETE", query)
        self.assertNotIn("UPDATE", query)
        self.assertNotIn("INSERT", query)
        self.assertIn("return 1", text)

    def test_laboratorio_cross_school_rejections_are_audited(self):
        text = read("backend/routers/laboratorios.py")
        for action in [
            "reserva_rejeitada",
            "laboratorio_outra_escola",
            "turma_outra_escola",
            "professor_sem_turma",
        ]:
            self.assertIn(action, text)


class SyntaxSmokeTests(unittest.TestCase):
    def test_changed_python_files_parse(self):
        for rel in [
            "backend/main.py",
            "backend/models/models.py",
            "backend/middleware/security.py",
            "backend/routers/auth.py",
            "backend/routers/frequencia.py",
            "backend/routers/laboratorios.py",
            "backend/routers/push_notifications.py",
            "backend/schemas/schemas.py",
            "tools/audit_responsavel_duplicates.py",
        ]:
            with self.subTest(rel=rel):
                parse(rel)


if __name__ == "__main__":
    unittest.main()
