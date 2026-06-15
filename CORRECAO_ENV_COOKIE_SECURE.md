# Correção do erro COOKIE_SECURE / .env

Este pacote corrige:

- marcador inválido `=======` que havia entrado no `.env.example`;
- `COOKIE_SECURE=` vazio quebrando o Pydantic Settings;
- leitura de `COOKIE_SECURE` no `backend/config.py` para aceitar vazio em desenvolvimento.

Se você já tinha um `backend/.env` local antigo, apague ou ajuste manualmente:

```env
COOKIE_SECURE=False
```

E remova qualquer linha com:

```txt
=======
```
