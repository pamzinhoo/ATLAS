"""Upload do backup do banco de dados para uma pasta do Google Drive.

Usa OAuth da propria conta Google do usuario (via refresh token), nao uma
conta de servico: contas de servico nao tem cota de armazenamento proprio em
contas Google pessoais (apenas em Google Workspace com Drives Compartilhados),
entao nao conseguem gravar arquivos mesmo em pastas compartilhadas com elas.

As credenciais (GOOGLE_DRIVE_OAUTH_CLIENT_ID/SECRET) vem do OAuth client "App
para computador" criado no Google Cloud Console. O refresh token e gerado uma
unica vez rodando backend/scripts/gerar_refresh_token_drive.py localmente (o
usuario autoriza uma vez no navegador; o token gerado nao expira sozinho).

Se nao houver credenciais configuradas, is_configured() retorna False e o
chamador deve tratar o backup no Google Drive como indisponivel (o backup
local continua funcionando normalmente).
"""
from pathlib import Path
from typing import Optional

from config import settings

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def is_configured() -> bool:
    return bool(
        settings.GOOGLE_DRIVE_OAUTH_CLIENT_ID
        and settings.GOOGLE_DRIVE_OAUTH_CLIENT_SECRET
        and settings.GOOGLE_DRIVE_OAUTH_REFRESH_TOKEN
        and settings.GOOGLE_DRIVE_BACKUP_FOLDER_ID
    )


def _get_drive_service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    credentials = Credentials(
        token=None,
        refresh_token=settings.GOOGLE_DRIVE_OAUTH_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.GOOGLE_DRIVE_OAUTH_CLIENT_ID,
        client_secret=settings.GOOGLE_DRIVE_OAUTH_CLIENT_SECRET,
        scopes=SCOPES,
    )
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def upload_backup(file_path: Path, filename: str) -> Optional[dict]:
    """Envia o arquivo de backup para a pasta configurada no Google Drive.

    Retorna {"id", "name", "webViewLink"} em caso de sucesso, ou None se o
    Google Drive nao estiver configurado. Propaga excecao em caso de falha
    real de upload (credenciais invalidas, pasta inexistente, etc.), para o
    chamador decidir como reportar o erro.
    """
    if not is_configured():
        return None

    from googleapiclient.http import MediaFileUpload

    service = _get_drive_service()
    metadata = {
        "name": filename,
        "parents": [settings.GOOGLE_DRIVE_BACKUP_FOLDER_ID],
    }
    media = MediaFileUpload(str(file_path), resumable=True)
    arquivo = service.files().create(
        body=metadata,
        media_body=media,
        fields="id, name, webViewLink",
    ).execute()
    return {
        "id": arquivo.get("id"),
        "name": arquivo.get("name"),
        "webViewLink": arquivo.get("webViewLink"),
    }
