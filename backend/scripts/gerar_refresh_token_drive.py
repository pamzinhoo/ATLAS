"""Gera o refresh token do Google Drive para o backup automatico do ATLAS.

Rode este script UMA UNICA VEZ, localmente (nunca no servidor/Render):

    cd backend
    python scripts/gerar_refresh_token_drive.py

Ele abre o navegador para voce autorizar o acesso com a sua propria conta
Google. Depois de autorizar, imprime o refresh token no terminal - copie o
valor para a variavel GOOGLE_DRIVE_OAUTH_REFRESH_TOKEN no .env (local) e nas
variaveis de ambiente do Render (producao).

Requer GOOGLE_DRIVE_OAUTH_CLIENT_ID e GOOGLE_DRIVE_OAUTH_CLIENT_SECRET ja
preenchidos no .env (client "App para computador" criado no Google Cloud
Console).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from config import settings

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def main():
    if not settings.GOOGLE_DRIVE_OAUTH_CLIENT_ID or not settings.GOOGLE_DRIVE_OAUTH_CLIENT_SECRET:
        print("Preencha GOOGLE_DRIVE_OAUTH_CLIENT_ID e GOOGLE_DRIVE_OAUTH_CLIENT_SECRET no backend/.env antes de rodar este script.")
        sys.exit(1)

    from google_auth_oauthlib.flow import InstalledAppFlow

    client_config = {
        "installed": {
            "client_id": settings.GOOGLE_DRIVE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_DRIVE_OAUTH_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }
    flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
    credentials = flow.run_local_server(port=0)

    print("\nAutorizacao concluida.\n")
    print("Adicione esta linha ao backend/.env e as variaveis de ambiente do Render:\n")
    print(f"GOOGLE_DRIVE_OAUTH_REFRESH_TOKEN={credentials.refresh_token}\n")


if __name__ == "__main__":
    main()
