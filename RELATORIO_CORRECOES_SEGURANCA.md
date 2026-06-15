# RELATÓRIO — Correções de Segurança ATLAS

## Escopo aplicado
Correções aplicadas sobre a versão com ícones globais corrigidos. O foco foi reduzir riscos críticos apontados na auditoria: exposição de rotas, IDOR, XSS, mass assignment, uploads públicos, CSRF básico, headers e escopo por perfil/escola.

## Arquivos alterados/validados

### Backend
- `backend/main.py`
- `backend/config.py`
- `backend/middleware/security.py`
- `backend/utils/security.py`
- `backend/routers/admin.py`
- `backend/routers/notas.py`
- `backend/routers/documentos.py`
- `backend/routers/comunicados.py`
- `backend/routers/risco.py`

### Frontend
- `frontend/assets/js/comunicados.js`
- `frontend/assets/js/tarefas.js`
- `frontend/assets/js/documentos.js`
- `frontend/_headers`

## Correções implementadas

### 1. OpenAPI/docs em produção
- `docs_url`, `redoc_url` e `openapi_url` ficam ativos somente quando `DEV_MODE=True`.
- Em produção (`DEV_MODE=False`), `/docs`, `/redoc` e `/openapi.json` ficam desativados.

### 2. Headers de segurança
Adicionado middleware com:
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `X-XSS-Protection`
- `Referrer-Policy`

No frontend/Netlify (`frontend/_headers`) foi adicionada CSP inicial com bloqueio de frame, object-src, base-uri, form-action e restrição de origem.

### 3. CSRF básico para autenticação por cookie
- Adicionado middleware que valida `Origin`/`Referer` em métodos sensíveis quando há cookie de autenticação.
- Isso reduz risco de ações disparadas por sites externos quando o usuário estiver autenticado por cookie.

### 4. Rate limit no login
- Adicionado rate limit simples para `/api/auth/login`.
- Reduz força bruta básica contra senha.

### 5. Bloqueio backend para usuários pendentes
- `get_current_user` agora bloqueia rotas sensíveis para aluno/responsável pendente.
- Aluno sem responsável/escola e responsável sem vínculo não devem acessar dados internos apenas chamando a API diretamente.

### 6. Mass assignment em aluno
- `update_aluno` deixou de aceitar `body: dict` livre.
- Criado schema restrito `AlunoUpdateRestrito` com `extra="forbid"`.
- Alteração limitada a campos permitidos: nome, email, telefone, foto_url, matrícula, turma, nascimento, CPF e endereço.
- Campos sensíveis como `id`, `usuario_id`, `perfil`, `senha`, `escola_id`, `codigo_responsavel` e datas não são aceitos.

### 7. IDOR em boletins/PDFs
- `GET /api/notas/boletim/{aluno_id}/pdf` passou a usar `get_current_user`.
- Foi aplicada validação por perfil:
  - aluno: apenas próprio boletim;
  - responsável: apenas aluno vinculado;
  - professor: apenas alunos de turmas/disciplinas vinculadas;
  - diretor/coordenador: apenas escola própria;
  - admin: acesso global.

### 8. IDOR em documentos
- `GET /api/documentos/{documento_id}/pdf` passou a validar acesso antes de gerar PDF.
- `POST /api/documentos/{id}/assinar` valida escola do documento.
- Professor só acessa documento se houver vínculo pedagógico com a turma do aluno.
- Aluno/responsável só acessam documentos próprios/vinculados.

### 9. Validação real de PDF
- Assinatura de documento valida extensão, MIME, tamanho e magic bytes `%PDF`.
- Reduz risco de upload com extensão falsa.

### 10. Uploads privados
- `/uploads/mural` e `/uploads/fotos` continuam públicos.
- `/uploads/documentos`, `/uploads/comunicados`, `/uploads/tarefas` e `/uploads/justificativas` são servidos por rota autenticada.
- O backend valida permissão antes de retornar o arquivo.

### 11. Comunicados por escola/autoria
- Upload de anexo valida se o comunicado pertence à escola do usuário.
- Professor só pode anexar arquivo em comunicado próprio.
- Coordenador/diretor só podem apagar comunicado da própria escola.
- Turma informada em comunicado é validada contra a escola do usuário.

### 12. XSS em comunicados, tarefas e documentos
- Sanitização/escape aplicado nos campos renderizados no frontend.
- URLs de anexo são validadas para permitir somente `http:` e `https:`.
- Conteúdo como `<script>alert(1)</script>` deve aparecer como texto e não executar.

### 13. Analytics limitado por professor
- Professor só acessa analytics de turmas/disciplinas vinculadas.
- Diretor/coordenador ficam restritos à própria escola.
- Admin mantém acesso global.

### 14. Código de responsável mascarado
- `codigo_responsavel` em `/api/admin/responsaveis-vinculados` é mascarado.
- Não retorna o token completo para coordenação/direção.

## Validações feitas aqui
- Compilação Python dos arquivos principais de backend com `py_compile`.
- Checagem sintática dos módulos JS alterados via Node em modo módulo.

## Atenção crítica: segredos no ZIP original
O ZIP enviado continha `backend/.env` com credenciais reais de banco, JWT, Google OAuth e SMTP.
Por segurança, o ZIP corrigido **não inclui** `backend/.env`.

Você precisa ROTACIONAR imediatamente:
- senha do banco/Supabase;
- `SECRET_KEY` JWT;
- Google OAuth Client Secret;
- senha/token SMTP/Brevo.

Depois crie um `.env` local a partir de `backend/.env.example`.

## Testes manuais obrigatórios

### Perfil professor
- Tentar acessar `/api/admin/alunos` deve retornar 403.
- Tentar acessar analytics de turma não vinculada deve retornar 403.
- Tentar baixar boletim/documento de aluno fora de turma/disciplina vinculada deve retornar 403.

### Perfil aluno
- Baixar próprio boletim deve funcionar.
- Trocar `aluno_id` na URL do boletim deve retornar 403.
- Acessar documento de outro aluno deve retornar 403.

### Perfil responsável
- Baixar documento/boletim do aluno vinculado deve funcionar.
- Trocar ID para aluno não vinculado deve retornar 403.
- Responsável sem vínculo deve ser bloqueado no backend.

### Perfil diretor/coordenador
- Deve acessar dados da própria escola.
- Deve receber 403 ao tentar acessar dados de outra escola.
- Deve conseguir apagar/anexar apenas comunicados da própria escola.

### XSS
Cadastrar comunicado/tarefa/documento com:
`<script>alert(1)</script>`
Resultado esperado: aparecer como texto, sem executar.

### Produção
Com `DEV_MODE=False`:
- `/docs` deve sumir.
- `/redoc` deve sumir.
- `/openapi.json` deve sumir.
