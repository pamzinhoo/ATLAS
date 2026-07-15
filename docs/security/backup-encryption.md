# Criptografia dos backups no Google Drive

## Ativar

1. Gere uma chave: `python -c "from secrets import token_urlsafe; print(token_urlsafe(48))"`.
2. Configure `BACKUP_ENCRYPTION_KEY` no ambiente de produção (Render) com esse valor.
3. Guarde essa chave em local seguro fora do repositório (gerenciador de senhas).
   **Se ela se perder, os backups já enviados ao Drive ficam irrecuperáveis.**

Sem essa variável definida, o comportamento é o mesmo de antes (backup sobe em
texto puro para o Drive) — não quebra nada em ambientes que ainda não a
configuraram.

## O que fica cifrado

Só a cópia enviada ao Google Drive (`*.enc`). A cópia local em `backups/`
(usada pelo botão "Baixar" no painel admin) continua em texto puro — ela já
está atrás de autenticação de admin e normalmente é apagada/efêmera junto
com o disco do servidor.

## Restaurar um backup cifrado

```python
from cryptography.fernet import Fernet
import base64
from hashlib import sha256

key = base64.urlsafe_b64encode(sha256(b"SUA_BACKUP_ENCRYPTION_KEY").digest())
data = Fernet(key).decrypt(open("atlas-backup-XXXX.dump.enc", "rb").read())
open("atlas-backup-XXXX.dump", "wb").write(data)
```

Depois, restaure normalmente:
- SQLite: substitua o arquivo `.db`.
- PostgreSQL: `pg_restore --clean --if-exists -d <dbname> atlas-backup-XXXX.dump`.
