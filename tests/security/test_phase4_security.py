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
            "refresh_admin_bloqueado",
            "vincular_responsavel_falha",
            "mfa_setup_iniciado",
        ]:
            self.assertIn(action, text)

    def test_google_oauth_callback_uses_redirect_without_inline_script(self):
        text = read("backend/routers/auth.py")
        self.assertIn("def _google_finish_redirect", text)
        self.assertIn("redirect_url = _frontend_url_with_query(query)", text)
        self.assertIn("RedirectResponse(redirect_url, status_code=302)", text)
        self.assertIn("return _google_finish_redirect(user, provider=\"google\", db=db, request=request)", text)
        self.assertNotIn("def _google_finish_html", text)
        self.assertNotIn("window.location.replace", text)
        self.assertNotIn("#atlas_google=", text)

    def test_user_active_flag_is_not_changed_by_session_expiration(self):
        model = read("backend/models/models.py")
        auth_router = read("backend/routers/auth.py")
        self.assertIn("ativo = Column(Boolean, default=True)", model)
        self.assertIn("ativo=True", auth_router)
        self.assertIn("def _create_default_user", auth_router)
        self.assertIn("refresh_token_expirado", auth_router)
        self.assertIn("_clear_auth_cookies(response)", auth_router)
        self.assertIn("Token expirado", read("backend/utils/security.py"))
        self.assertNotIn("ativo = False", auth_router)
        self.assertNotIn("user.ativo = False", auth_router)
        self.assertNotIn("usuario.ativo = False", auth_router)

    def test_inactive_user_has_distinct_auth_error(self):
        auth_router = read("backend/routers/auth.py")
        frontend_api = read("frontend/assets/js/api.js")
        frontend_app = read("frontend/assets/js/app.js")

        self.assertIn('detail="usuario_inativo"', auth_router)
        self.assertIn("if not user.ativo:", auth_router)
        self.assertIn('"login_usuario_inativo"', auth_router)
        self.assertIn('"login_google_usuario_inativo"', auth_router)
        self.assertIn('return _google_finish_redirect(user, provider="google", db=db, request=request)', auth_router)
        self.assertIn('"usuario_inativo"', auth_router)
        self.assertIn("usuario_inativo", frontend_api)
        self.assertIn("Usuário inativo. Procure a direção ou o administrador da escola.", frontend_api)
        self.assertIn("usuario_inativo", frontend_app)
        self.assertIn("Sua sessão expirou. Faça login novamente.", frontend_app)

    def test_user_deactivation_is_administrative_and_audited(self):
        admin_router = read("backend/routers/admin.py")
        admin_global = read("backend/routers/admin_global.py")

        self.assertIn("def _audit_user_active_change", admin_router)
        self.assertIn("usuario_desativado", admin_router)
        self.assertIn("admin.delete_aluno", admin_router)
        self.assertIn("admin.delete_professor", admin_router)
        self.assertIn("admin.update_usuario", admin_router)
        self.assertIn("def _log_user_active_change", admin_global)
        self.assertIn("admin_global.toggle_usuario", admin_global)

    def test_admin_session_is_short_and_refresh_blocked(self):
        config = read("backend/config.py")
        auth_router = read("backend/routers/auth.py")
        frontend_api = read("frontend/assets/js/api.js")
        frontend_auth = read("frontend/assets/js/auth.js")
        frontend_app = read("frontend/assets/js/app.js")
        render = read("render.yaml")

        self.assertIn("ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES: int = 10", config)
        self.assertIn("ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES: int = 10", config)
        self.assertIn("settings.ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES if _is_admin_user(user)", auth_router)
        self.assertIn("elif _is_admin_user(user):", auth_router)
        self.assertIn("refresh_admin_bloqueado", auth_router)
        self.assertIn("Sessao admin expirada. Faca login novamente.", auth_router)
        self.assertIn("ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES", render)
        self.assertIn("ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES", render)
        self.assertIn("stopRefreshAttempts();", frontend_api)
        self.assertIn("admin_session_expires_at", frontend_auth)
        self.assertIn("scheduleAdminSessionExpiry", frontend_app)
        self.assertIn("auth.logout()", frontend_app)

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

    def test_phase3_school_isolation_guards_internal_modules(self):
        tarefas = read("backend/routers/tarefas.py")
        mural = read("backend/routers/mural.py")
        chat = read("backend/routers/chat.py")

        self.assertIn("normalizar_escola_id_usuario", tarefas)
        self.assertIn('raise HTTPException(403, "Aluno sem turma vinculada")', tarefas)
        self.assertIn('raise HTTPException(403, "Responsavel sem aluno/turma vinculada")', tarefas)
        self.assertIn("Tarefa.escola_id == _school_id(current_user)", tarefas)

        self.assertIn("normalizar_escola_id_usuario", mural)
        self.assertIn('raise HTTPException(403, "Aluno sem turma vinculada")', mural)
        self.assertIn('raise HTTPException(403, "Responsavel sem aluno/turma vinculada")', mural)

        self.assertIn("normalizar_escola_id_usuario(user)", chat)
        self.assertIn("turma.escola_id != escola_id", chat)

    def test_phase31_complementary_permission_guards(self):
        cronograma = read("backend/routers/cronograma.py")
        diario = read("backend/routers/diario.py")
        documentos = read("backend/routers/documentos.py")
        biblioteca = read("backend/routers/biblioteca.py")
        atlas_ai = read("backend/routers/atlas_ai.py")

        self.assertIn("normalizar_escola_id_usuario(current_user)", cronograma)
        self.assertIn("def _linked_turma_id", cronograma)
        self.assertIn('raise HTTPException(403, "Usuario sem turma vinculada")', cronograma)
        self.assertIn("turma_id = linked_turma_id", cronograma)

        self.assertIn('raise HTTPException(403, "Professor nao vinculado a esta entrada")', diario)
        self.assertIn("disciplina.professor_id != current_user.professor.id", diario)

        self.assertIn('raise HTTPException(403, "Responsavel sem aluno vinculado")', documentos)
        self.assertIn('raise HTTPException(403, "Aluno sem escola vinculada")', documentos)
        self.assertIn('raise HTTPException(403, "Responsavel sem aluno/escola vinculada")', biblioteca)

        self.assertIn("normalizar_escola_id_usuario(current_user)", atlas_ai)
        self.assertIn("cfg.get(\"escolas\", {}).get(str(escola_id))", atlas_ai)


class SyntaxSmokeTests(unittest.TestCase):
    def test_changed_python_files_parse(self):
        for rel in [
            "backend/main.py",
            "backend/models/models.py",
            "backend/middleware/security.py",
            "backend/routers/auth.py",
            "backend/routers/atlas_ai.py",
            "backend/routers/biblioteca.py",
            "backend/routers/frequencia.py",
            "backend/routers/chat.py",
            "backend/routers/cronograma.py",
            "backend/routers/diario.py",
            "backend/routers/documentos.py",
            "backend/routers/laboratorios.py",
            "backend/routers/mural.py",
            "backend/routers/push_notifications.py",
            "backend/routers/tarefas.py",
            "backend/schemas/schemas.py",
            "tools/audit_responsavel_duplicates.py",
        ]:
            with self.subTest(rel=rel):
                parse(rel)


if __name__ == "__main__":
    unittest.main()
