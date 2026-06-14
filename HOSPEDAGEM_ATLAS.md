# ATLAS - checklist de hospedagem

## Arquitetura recomendada

- Frontend do sistema: Vercel, Netlify ou Hostinger.
- Landing page: Vercel, Netlify ou Hostinger.
- Backend FastAPI: Render, Railway, Fly.io ou VPS.
- Banco de dados: Supabase PostgreSQL.
- Uploads: para producao real, migrar para Supabase Storage/Cloudinary/S3.

## Variaveis do backend em producao

Configure no painel da hospedagem do backend, nao em arquivo `.env`:

```env
DATABASE_URL=postgresql+psycopg2://postgres:SENHA@db.xxxxx.supabase.co:5432/postgres
SECRET_KEY=troque-por-uma-chave-grande-e-secreta
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=7
DEV_MODE=false
FRONTEND_URL=https://seu-frontend.vercel.app
BACKEND_URL=https://seu-backend.onrender.com
ALLOWED_ORIGINS=https://seu-frontend.vercel.app,https://sua-landing.vercel.app
COOKIE_SAMESITE=none
COOKIE_SECURE=true
```

## Configuracao do frontend

No arquivo `frontend/config.js`, troque:

```js
https://URL-DO-SEU-BACKEND/api
```

pela URL real da API, por exemplo:

```js
https://atlas-api.onrender.com/api
```

Opcionalmente, defina antes do `frontend/config.js`:

```js
window.ATLAS_API_URL = 'https://atlas-api.onrender.com/api';
```

## Supabase

No Supabase, deixe o banco em Sao Paulo. Para o uso com FastAPI, o frontend nao deve acessar o banco direto.

Recomendado:

- Data API: desativado.
- Automatically expose new tables: desativado.
- Automatic RLS: ativado.

## Observacao sobre backups

O endpoint de backup manual por arquivo local funciona apenas com SQLite. Em producao com Supabase/PostgreSQL, use backup nativo do Supabase ou `pg_dump` agendado.

## Observacao sobre uploads

O projeto ainda grava uploads em pasta local `uploads/`. Isso funciona para teste, mas nao e confiavel em hospedagem gratuita com disco temporario. Antes de vender para escola, migre uploads para Supabase Storage, Cloudinary ou S3.
