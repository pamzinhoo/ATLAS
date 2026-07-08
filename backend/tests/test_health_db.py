"""Regressao: `/health/db` executa uma query real no banco e antes desta
auditoria era publico em qualquer ambiente. Agora so responde sem segredo
quando `settings.debug_endpoints_enabled()` (DEV local); fora disso exige o
mesmo segredo compartilhado do endpoint de backup (`X-Backup-Secret`).
"""
import main
from config import settings


def test_health_db_publico_em_dev(client):
    resp = client.get("/health/db")
    assert resp.status_code == 200
    assert resp.json()["database"] == "ok"


def test_health_db_exige_segredo_fora_de_dev(client, monkeypatch):
    monkeypatch.setattr(settings, "DEV_MODE", False)
    monkeypatch.setattr(settings, "BACKUP_CRON_SECRET", "segredo-teste")

    resp_sem_segredo = client.get("/health/db")
    assert resp_sem_segredo.status_code == 404

    resp_segredo_errado = client.get("/health/db", headers={"X-Backup-Secret": "errado"})
    assert resp_segredo_errado.status_code == 404

    resp_ok = client.get("/health/db", headers={"X-Backup-Secret": "segredo-teste"})
    assert resp_ok.status_code == 200
    assert resp_ok.json()["database"] == "ok"


def test_health_db_sem_segredo_configurado_fica_bloqueado(client, monkeypatch):
    monkeypatch.setattr(settings, "DEV_MODE", False)
    monkeypatch.setattr(settings, "BACKUP_CRON_SECRET", "")

    resp = client.get("/health/db", headers={"X-Backup-Secret": ""})
    assert resp.status_code == 404
