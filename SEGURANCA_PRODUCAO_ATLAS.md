# Segurança e produção — ATLAS

Este pacote recebeu endurecimento de segurança e escalabilidade para produção.

## Variáveis obrigatórias no Render

```env
DEV_MODE=False
SECRET_KEY=<gere uma chave aleatória com 48+ caracteres>
DATABASE_URL=<URL do Supabase/PostgreSQL>
FRONTEND_URL=https://seu-front.com
BACKEND_URL=https://seu-backend.onrender.com
ALLOWED_ORIGINS=https://seu-front.com,https://sua-landing.com
COOKIE_SECURE=True
COOKIE_SAMESITE=none
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=5
DB_POOL_TIMEOUT=30
DB_POOL_RECYCLE=1800
DB_POOL_PRE_PING=True
ENABLE_DANGEROUS_ADMIN_ACTIONS=False
```

## Para aguentar mais usuários

- Usuários simultâneos não são iguais a conexões abertas no banco.
- Comece com `DB_POOL_SIZE=10` e `DB_MAX_OVERFLOW=5` enquanto estiver no Supabase Session Pooler.
- Depois que trocar para Transaction Pooler, suba com cautela, por exemplo `DB_POOL_SIZE=20` e `DB_MAX_OVERFLOW=40`.
- Não use `uvicorn --workers 4` agora, porque multiplica conexões.

## Mudanças aplicadas

- Pool do SQLAlchemy configurável.
- Sessões do banco fechadas corretamente.
- WebSocket do chat sem segurar conexão aberta.
- Limite e rate limit no chat.
- CSRF mais rígido em produção.
- Headers de segurança: HSTS, CSP para API, Permissions-Policy, nosniff, DENY frame.
- Rate limit ampliado para login, cadastro, refresh, contratos públicos, suporte e saúde.
- Senhas mínimas de 8 caracteres e bloqueio de senhas óbvias.
- Códigos de escola/responsável usando `secrets.choice`.
- `/api/calendario/sync-seed` bloqueado para aluno/responsável.
- Schemas Pydantic com `extra="forbid"` em payloads sensíveis.
- Paginação em contratos, suporte e saúde.
- Índices de banco para campos críticos.
- Seed destrutivo bloqueado em produção sem confirmação explícita.
- Backup local real para SQLite e tentativa real com `pg_dump` para PostgreSQL/Supabase quando disponível.

## Observação honesta

Ainda recomendo uma auditoria endpoint por endpoint para garantir isolamento por `escola_id` em 100% dos routers. Este pacote corrige os pontos mais perigosos e adiciona helpers, mas multi-escola precisa ser testado com usuários reais de escolas diferentes antes de vender como produção final.
