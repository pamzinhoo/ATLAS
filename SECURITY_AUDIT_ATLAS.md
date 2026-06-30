# SECURITY AUDIT ATLAS

## Resumo executivo

Estado geral da seguranca: **fraco**.

O backend ja possui controles importantes: JWT assinado, refresh token rotativo em banco, cookies `HttpOnly`, checagem de usuario ativo, bloqueio de cadastro pendente em `get_current_user`, CSRF basico para cookies, MFA obrigatorio para admin/diretor/coordenador e validacao razoavel de uploads principais.

Mesmo assim, ha falhas reais de autorizacao e isolamento: algumas rotas escolares aceitam `admin` como acesso global sem separar admin global de contexto escolar, algumas consultas permitem aluno/responsavel enxergar dados de outra turma da mesma escola, uma rota PDF autentica manualmente e ignora o gate central, reunioes expoem dados de agendamento indevidos, e alguns endpoints retornam dados sensiveis demais para o perfil.

## Principais riscos encontrados

### CRITICO - Perfil `admin` mistura admin global com acesso escolar global

- Arquivo: `backend/routers/admin.py`, `backend/utils/security.py`, varios routers.
- Rota ou funcao afetada: `_eid`, `require_same_school`, rotas `/api/admin/*`, `/api/notas/*`, `/api/frequencia/*`, `/api/documentos/*`, `/api/comunicados/*`, `/api/mural/*`, `/api/tarefas/*`, `/api/diario/*`, `/api/ranking/*`.
- Perfis impactados: admin global, diretor, coordenador, professores, alunos, responsaveis.
- Por que isso e perigoso: o sistema trata `admin` como bypass global em muitos pontos. Isso pode estar correto para admin global, mas o mesmo perfil tambem aparece nas rotas escolares. Se algum usuario de escola receber perfil `admin`, ele passa a consultar/alterar dados de todas as escolas. O proprio comentario em `backend/routers/admin.py` diz `admin = DEV global`.
- Como corrigir: separar perfil/capacidade de admin global de qualquer papel escolar. Rotas escolares devem usar `escola_id` obrigatorio ou uma dependencia explicita de contexto escolar. Rotas globais devem ficar somente em `/api/admin-global/*`.

### ALTO - `GET /api/diario/pdf` ignora `get_current_user`

- Arquivo: `backend/routers/diario.py`.
- Rota ou funcao afetada: `GET /api/diario/pdf`, `_resolve_current_user`.
- Perfis impactados: aluno, responsavel, professor, coordenador, diretor, admin.
- Por que isso e perigoso: a rota aceita token por query string (`token`) ou header e decodifica manualmente. Ela nao aplica `get_current_user`, entao nao executa o bloqueio de cadastro pendente de aluno/responsavel. Token em query tambem tende a vazar em historico, logs e referer.
- Como corrigir: trocar por `current_user: Usuario = Depends(get_current_user)` e remover token por query string. Se download por navegador precisar de cookie, usar cookie `HttpOnly` ja existente.

### ALTO - Responsavel pode ver slots/agendamentos de outros responsaveis

- Arquivo: `backend/routers/reunioes.py`.
- Rota ou funcao afetada: `GET /api/reunioes/slots`.
- Perfis impactados: responsavel, aluno, professor.
- Por que isso e perigoso: a resposta inclui `agendamento.responsavel_id`, `responsavel_nome` e `aluno_nome` para slots agendados. Responsavel autenticado na escola pode listar agenda e dados de outros responsaveis/alunos.
- Como corrigir: para responsavel, retornar somente slots disponiveis ou mascarar/remover dados de agendamento que nao pertencem ao proprio responsavel. Para aluno, provavelmente bloquear a rota ou retornar apenas disponibilidade sem dados pessoais.

### ALTO - Responsavel pode agendar reuniao em slot de outra escola

- Arquivo: `backend/routers/reunioes.py`.
- Rota ou funcao afetada: `POST /api/reunioes/agendar/{slot_id}`.
- Perfis impactados: responsavel, aluno, professor, escolas.
- Por que isso e perigoso: a rota exige perfil responsavel, mas nao valida se o slot pertence a escola do aluno vinculado. Se souber o `slot_id`, o responsavel pode reservar horario de professor de outra escola.
- Como corrigir: obter a escola do aluno vinculado e validar `slot.escola_id == aluno.usuario.escola_id` antes de agendar.

### ALTO - Aluno/responsavel pode consultar ranking de outra turma da mesma escola

- Arquivo: `backend/routers/ranking.py`.
- Rota ou funcao afetada: `GET /api/ranking/{turma_id}`.
- Perfis impactados: aluno, responsavel.
- Por que isso e perigoso: a rota valida apenas a escola. Aluno/responsavel podem informar qualquer `turma_id` da mesma escola e ver nomes, `aluno_id`, media geral e percentual de frequencia de outros alunos.
- Como corrigir: para aluno/responsavel, permitir somente a turma do aluno vinculado; para professor, permitir somente turmas/disciplinas vinculadas; manter coordenador/diretor por escola.

### ALTO - Conquistas de qualquer aluno podem ser listadas por perfis autenticados

- Arquivo: `backend/routers/conquistas.py`.
- Rota ou funcao afetada: `GET /api/conquistas?aluno_id=...`.
- Perfis impactados: professor, coordenador, diretor, admin, alunos.
- Por que isso e perigoso: aluno e responsavel sao restringidos ao proprio vinculo, mas outros perfis podem passar qualquer `aluno_id` sem checar escola, turma ou disciplina.
- Como corrigir: aplicar a mesma matriz de acesso de boletim/notas: professor apenas alunos de suas disciplinas/turmas; coordenador/diretor apenas escola; admin global somente rota global explicita.

### ALTO - `GET /api/diario` permite aluno/responsavel ler diario da escola

- Arquivo: `backend/routers/diario.py`.
- Rota ou funcao afetada: `GET /api/diario`.
- Perfis impactados: aluno, responsavel.
- Por que isso e perigoso: a rota usa apenas `get_current_user`, nao exige perfil. Para aluno/responsavel vinculados, `_query_diario` filtra por escola, mas nao por turma/vinculo. Isso permite ler conteudo de diarios de outras turmas da mesma escola.
- Como corrigir: restringir aluno/responsavel a propria turma ou bloquear esses perfis se diario for modulo apenas profissional.

### ALTO - `GET /api/laboratorios/reservas` expoe reservas de toda a escola a qualquer usuario

- Arquivo: `backend/routers/laboratorios.py`.
- Rota ou funcao afetada: `GET /api/laboratorios/reservas`.
- Perfis impactados: aluno, responsavel, professor.
- Por que isso e perigoso: qualquer usuario autenticado ve objetivo, turma, solicitante e status das reservas de laboratorios da escola. Pode expor rotina de professores e atividades.
- Como corrigir: para aluno/responsavel, retornar apenas disponibilidade agregada ou bloquear; para professor, retornar proprias reservas e talvez grade anonima.

### MEDIO - `GET /api/auth/me` retorna codigo de responsavel do aluno

- Arquivo: `backend/routers/auth.py`.
- Rota ou funcao afetada: `GET /api/auth/me`, `POST /api/auth/cadastro`, `POST /api/auth/refresh`.
- Perfis impactados: aluno, responsavel.
- Por que isso e perigoso: o token de vinculacao do responsavel aparece em respostas autenticadas. Para aluno pendente isso parece necessario para UX, mas para aluno ja vinculado aumenta risco de reuso/exposicao se a conta for comprometida.
- Como corrigir: retornar `codigo_responsavel` somente enquanto o aluno estiver pendente de responsavel, ou permitir regeneracao/rotacao apos vinculo.

### MEDIO - `AlunoOut` expoe `codigo_responsavel` em listagens administrativas

- Arquivo: `backend/schemas/schemas.py`, `backend/routers/admin.py`.
- Rota ou funcao afetada: `GET /api/admin/alunos`.
- Perfis impactados: coordenador, diretor, admin.
- Por que isso e perigoso: o codigo de vinculo familiar e segredo operacional. Coordenadores recebem lista de alunos com `codigo_responsavel` via `AlunoOut`.
- Como corrigir: remover `codigo_responsavel` de `AlunoOut` padrao e criar endpoint especifico com permissao forte para regenerar/visualizar token quando necessario.

### MEDIO - `GET /api/conquistas/catalogo` e publico

- Arquivo: `backend/routers/conquistas.py`.
- Rota ou funcao afetada: `GET /api/conquistas/catalogo`.
- Perfis impactados: publico.
- Por que isso e perigoso: baixo impacto, mas e uma rota de API escolar sem autenticacao. Pode revelar regras internas de gamificacao.
- Como corrigir: exigir autenticacao ou mover para conteudo publico intencional/documentado.

### MEDIO - Uploads dependem de MIME declarado pelo cliente

- Arquivo: `backend/routers/comunicados.py`, `backend/routers/mural.py`, `backend/routers/tarefas.py`, `backend/routers/documentos.py`.
- Rota ou funcao afetada: uploads de comunicados, mural, tarefas e documentos.
- Perfis impactados: todos que consomem arquivos.
- Por que isso e perigoso: ha checagem de extensao, tamanho e assinatura magica para formatos principais, o que e bom. Ainda assim, MIME vem do cliente e nao deve ser fonte confiavel. Arquivos PDF podem conter conteudo ativo; imagens podem conter metadados sensiveis.
- Como corrigir: manter allowlist, servir arquivos com `Content-Disposition: attachment` quando apropriado, considerar sanitizacao/reescrita de PDFs e imagens, e registrar ownership por escola/tabela.

### BAIXO - Rate limit e bloqueios em memoria

- Arquivo: `backend/middleware/security.py`, `backend/routers/auth.py`.
- Rota ou funcao afetada: login, MFA, password reset, magic link, contratos.
- Perfis impactados: todos.
- Por que isso e perigoso: em ambiente multi-instancia, restart ou escalonamento remove contadores. Isso enfraquece protecao contra brute force.
- Como corrigir: usar Redis/servico compartilhado em producao.

## Mapa de rotas

| metodo | rota | arquivo | exige autenticacao | exige perfil | filtra por escola/vinculo | risco |
|---|---|---|---|---|---|---|
| GET | `/` | `backend/main.py` | nao | nao | nao | publico ok |
| GET | `/health` | `backend/main.py` | nao | nao | nao | publico ok |
| GET | `/health/db` | `backend/main.py` | nao | nao | nao | suspeito: revela DB ok |
| GET | `/uploads/fotos/{file_path}` | `backend/main.py` | nao | nao | nao | publico intencional, validar uso |
| GET | `/uploads/mural/{file_path}` | `backend/main.py` | sim | nao | escola/turma | baixo |
| GET | `/uploads/{file_path}` | `backend/main.py` | sim | nao | por tipo/registro | medio |
| POST | `/api/auth/login` | `backend/routers/auth.py` | nao | nao | nao | baixo |
| POST | `/api/auth/cadastro` | `backend/routers/auth.py` | nao | aluno/responsavel permitido no body | vinculo por codigo | medio |
| GET | `/api/auth/verify-email` | `backend/routers/auth.py` | nao | token email | token | baixo |
| POST | `/api/auth/resend-verification` | `backend/routers/auth.py` | sim | responsavel | usuario atual | baixo |
| GET | `/api/auth/google/start` | `backend/routers/auth.py` | nao | nao | dominio Google | baixo |
| GET | `/api/auth/google/callback` | `backend/routers/auth.py` | nao | nao | dominio/usuario existente | baixo |
| POST | `/api/auth/refresh` | `backend/routers/auth.py` | refresh token | nao | usuario/token DB | baixo |
| GET | `/api/auth/me` | `backend/routers/auth.py` | sim | nao | usuario atual | medio: codigo responsavel |
| POST | `/api/auth/aluno/vincular-escola-legado` | `backend/routers/auth.py` | sim | aluno | codigo escola | medio: legado |
| GET | `/api/auth/escola/codigo` | `backend/routers/auth.py` | sim | diretor | escola do diretor | medio: codigo de vinculo |
| POST | `/api/auth/responsavel/vincular` | `backend/routers/auth.py` | sim | responsavel | codigo aluno | baixo |
| POST | `/api/auth/aluno/vincular-escola` | `backend/routers/auth.py` | sim | aluno | codigo escola + gate responsavel | baixo |
| POST | `/api/auth/logout` | `backend/routers/auth.py` | sim | nao | usuario atual | baixo |
| POST | `/api/auth/logout-all` | `backend/routers/auth.py` | sim | nao | usuario atual | baixo |
| POST | `/api/auth/mfa/verify` | `backend/routers/auth.py` | cookie MFA | nao | usuario pendente | baixo |
| POST | `/api/auth/mfa/backup-verify` | `backend/routers/auth.py` | cookie MFA | nao | usuario pendente | baixo |
| POST | `/api/auth/mfa/setup` | `backend/routers/auth.py` | sim ou cookie MFA | perfis obrigatorios no bootstrap | usuario atual | baixo |
| POST | `/api/auth/mfa/confirm` | `backend/routers/auth.py` | sim ou cookie MFA | nao | usuario atual | baixo |
| POST | `/api/auth/mfa/disable` | `backend/routers/auth.py` | sim | nao | usuario atual | baixo |
| POST | `/api/auth/mfa/backup-codes/regenerate` | `backend/routers/auth.py` | sim | nao | usuario atual | baixo |
| GET | `/api/auth/mfa/status` | `backend/routers/auth.py` | sim | nao | usuario atual | baixo |
| POST | `/api/auth/password-reset/request` | `backend/routers/auth.py` | nao | nao | email | baixo |
| POST | `/api/auth/password-reset/confirm` | `backend/routers/auth.py` | nao | token reset | token DB | baixo |
| PUT | `/api/auth/consentimento` | `backend/routers/auth.py` | sim | nao | usuario atual | baixo |
| POST | `/api/auth/magic-link/request` | `backend/routers/auth.py` | nao | nao | email | baixo |
| POST | `/api/auth/magic-link/confirm` | `backend/routers/auth.py` | nao | token magic link | token DB | baixo |
| GET | `/api/admin/metricas` | `backend/routers/admin.py` | sim | admin/diretor | diretor por escola, admin global | critico: admin global misturado |
| GET | `/api/admin/alunos` | `backend/routers/admin.py` | sim | coordenador/diretor/admin | diretor/coordenador por escola, admin global | medio: codigo responsavel |
| POST | `/api/admin/alunos` | `backend/routers/admin.py` | sim | admin/diretor | escola | alto: turma_id nao valida escola no create |
| PUT | `/api/admin/alunos/{aluno_id}` | `backend/routers/admin.py` | sim | admin/diretor | aluno por escola | medio: turma_id nao valida escola ao trocar |
| DELETE | `/api/admin/alunos/{aluno_id}` | `backend/routers/admin.py` | sim | admin/diretor | aluno por escola | baixo |
| GET | `/api/admin/responsaveis-vinculados` | `backend/routers/admin.py` | sim | coordenador/diretor/admin | filtro em memoria por escola | medio |
| GET | `/api/admin/professores` | `backend/routers/admin.py` | sim | coordenador/diretor/admin | escola | baixo |
| POST | `/api/admin/professores` | `backend/routers/admin.py` | sim | admin/diretor | escola | medio |
| DELETE | `/api/admin/professores/{prof_id}` | `backend/routers/admin.py` | sim | admin/diretor | escola | baixo |
| GET | `/api/admin/turmas` | `backend/routers/admin.py` | sim | coordenador/diretor/admin | escola | baixo |
| POST | `/api/admin/turmas` | `backend/routers/admin.py` | sim | diretor/admin | escola | medio |
| PUT | `/api/admin/turmas/{turma_id}` | `backend/routers/admin.py` | sim | diretor/admin | escola | baixo |
| DELETE | `/api/admin/turmas/{turma_id}` | `backend/routers/admin.py` | sim | diretor/admin | escola | baixo |
| GET | `/api/admin/disciplinas` | `backend/routers/admin.py` | sim | coordenador/diretor/admin | escola | baixo |
| POST | `/api/admin/disciplinas` | `backend/routers/admin.py` | sim | admin/diretor | turma por escola se nao admin | medio: professor_id sem escola |
| DELETE | `/api/admin/disciplinas/{disc_id}` | `backend/routers/admin.py` | sim | admin/diretor | escola | baixo |
| GET | `/api/admin/auditoria` | `backend/routers/admin.py` | sim | admin/diretor | escola | medio: admin global |
| GET | `/api/admin/usuarios` | `backend/routers/admin.py` | sim | admin/diretor | escola | medio |
| GET | `/api/admin/profissionais` | `backend/routers/admin.py` | sim | diretor/admin | escola obrigatoria | baixo |
| POST | `/api/admin/profissionais` | `backend/routers/admin.py` | sim | diretor/admin | escola obrigatoria | baixo |
| PUT | `/api/admin/usuarios/{user_id}` | `backend/routers/admin.py` | sim | admin/diretor | escola | medio: update generico de ativo/foto/telefone |
| Todas | `/api/admin-global/*` | `backend/routers/admin_global.py` | sim, exceto finalizar suporte por token/cookie | admin salvo excecao atualizacoes | global | alto por impacto, parece restrito a admin |
| POST | `/api/atlas-ai/chat` | `backend/routers/atlas_ai.py` | sim | nao | usuario atual | medio: revisar dados enviados ao LLM |
| GET/POST/PUT/DELETE | `/api/biblioteca/*` | `backend/routers/biblioteca.py` | sim | varia | escola/aluno | baixo/medio |
| GET/POST/PUT/DELETE | `/api/calendario/*` | `backend/routers/calendario.py` | sim | varia | escola/turma | medio: sync-seed permite aluno/responsavel |
| GET | `/api/chat/historico/{turma_id}` | `backend/routers/chat.py` | sim | nao | turma/vinculo | baixo |
| WebSocket | `/api/chat/ws/{turma_id}` | `backend/routers/chat.py` | token/cookie | nao | turma/vinculo | baixo |
| GET/POST/DELETE | `/api/comunicados/*` | `backend/routers/comunicados.py` | sim | varia | escola/segmento/turma | baixo/medio |
| GET | `/api/conquistas` | `backend/routers/conquistas.py` | sim | nao | aluno/responsavel apenas | alto |
| POST | `/api/conquistas/verificar/{aluno_id}` | `backend/routers/conquistas.py` | sim | professor/coordenador/diretor/admin | nao valida escola | alto |
| GET | `/api/conquistas/catalogo` | `backend/routers/conquistas.py` | nao | nao | nao | medio |
| POST | `/api/contracts`, `/api/contracts/public` | `backend/routers/contracts.py` | nao | nao | nao | publico esperado, exigir rate limit |
| GET/PATCH | `/api/contracts/admin*` | `backend/routers/contracts.py` | sim | admin | global | medio |
| Todas | `/api/coordenador/*` | `backend/routers/coordenador.py` | sim | coordenador/diretor/admin conforme rota | escola | baixo/medio |
| GET/PUT | `/api/cronograma` | `backend/routers/cronograma.py` | sim | GET todos, PUT coord/diretor/admin | escola suspeita | medio |
| GET | `/api/diario` | `backend/routers/diario.py` | sim | nao | escola/professor, nao turma aluno | alto |
| POST/PUT/DELETE | `/api/diario*` | `backend/routers/diario.py` | sim | professor/coordenador/diretor/admin | escola/professor parcial | medio |
| GET | `/api/diario/pdf` | `backend/routers/diario.py` | token manual | professor/coordenador/diretor/admin manual | escola/professor parcial | alto |
| GET | `/api/documentos` | `backend/routers/documentos.py` | sim | aluno/responsavel/coord/diretor/admin | aluno/escola | baixo |
| POST | `/api/documentos/solicitar` | `backend/routers/documentos.py` | sim | aluno/responsavel | proprio aluno/vinculo | baixo |
| POST | `/api/documentos/{id}/assinar` | `backend/routers/documentos.py` | sim | coordenador/diretor/admin | escola | baixo |
| GET | `/api/documentos/{id}/pdf` | `backend/routers/documentos.py` | sim | por vinculo/perfil | aluno/escola | baixo |
| Todas | `/api/frequencia/*` | `backend/routers/frequencia.py` | sim | varia | aluno/escola | baixo/medio |
| GET | `/api/laboratorios` | `backend/routers/laboratorios.py` | sim | nao | escola | baixo |
| GET | `/api/laboratorios/reservas` | `backend/routers/laboratorios.py` | sim | nao | escola | alto |
| POST/DELETE | `/api/laboratorios/reservas*` | `backend/routers/laboratorios.py` | sim | professor/coordenador/diretor/admin | escola/professor | medio |
| GET/POST/PUT/DELETE | `/api/mural/*` | `backend/routers/mural.py` | sim | varia | escola/turma | baixo |
| GET/POST/PUT | `/api/notas/*` | `backend/routers/notas.py` | sim | varia | aluno/escola/professor | baixo |
| POST/DELETE/GET | `/api/push/*` | `backend/routers/push_notifications.py` | subscribe sim, public key publico | nao | usuario atual | baixo |
| GET/POST | `/api/ranking/*` | `backend/routers/ranking.py` | sim | GET todos, POST prof/coord/diretor/admin | escola apenas | alto |
| Todas | `/api/reunioes/*` | `backend/routers/reunioes.py` | sim | varia | parcial | alto |
| GET | `/api/analytics/risco-reprovacao` | `backend/routers/risco.py` | sim | nao | escola/professor, nao bloqueia aluno/responsavel explicitamente | medio |
| GET | `/api/analytics/desempenho-turma/{turma_id}` | `backend/routers/risco.py` | sim | nao | escola/professor, nao bloqueia aluno/responsavel explicitamente | medio |
| POST/GET | `/api/saude/chamados` | `backend/routers/saude.py` | sim | POST aluno/responsavel, GET todos com escopo | escola/usuario | medio por dados sensiveis |
| POST/GET/PUT | `/api/suporte/tickets` | `backend/routers/suporte.py` | sim | PUT admin | escola/usuario | medio |
| Todas | `/api/tarefas/*` | `backend/routers/tarefas.py` | sim | varia | escola/turma/professor/aluno | baixo/medio |

## Falhas de autenticacao

- `GET /api/diario/pdf` faz autenticacao manual e aceita token em query string.
- `logout` revoga refresh atual e limpa cookies, mas access tokens Bearer ja emitidos continuam validos ate expirar. Isso e esperado para JWT stateless, mas deve ser assumido no modelo de risco.
- `logout` depende de `get_current_user`; se o access token expirar mas refresh ainda existir, logout pode falhar sem antes refresh no cliente.
- Bloqueios de login/MFA/reset/magic link sao em memoria; em producao multi-instancia perdem consistencia.
- Responsavel tem verificacao de e-mail desativada no codigo. Se for decisao temporaria, e risco de identidade fraca para acesso a dados de menor.

## Falhas de autorizacao

- `admin` e bypass global em muitas rotas escolares.
- `GET /api/diario` nao restringe aluno/responsavel por turma.
- `GET /api/ranking/{turma_id}` nao restringe aluno/responsavel a propria turma.
- `GET /api/conquistas` e `POST /api/conquistas/verificar/{aluno_id}` nao validam escola/turma para perfis profissionais.
- `GET /api/reunioes/slots` revela agendamentos de terceiros.
- `POST /api/reunioes/agendar/{slot_id}` nao valida escola do slot contra aluno vinculado.
- `GET /api/laboratorios/reservas` permite usuario comum ver reservas da escola.
- Rotas de analytics (`/api/analytics/*`) usam `get_current_user`, nao `require_perfil`; aluno/responsavel podem tentar consultar indicadores de turma. Ha escopo por escola, mas falta regra de perfil explicita.

## Falhas multi-escola

- A maior falha multi-escola e conceitual: `admin` sem `escola_id` ve tudo em rotas escolares.
- `POST /api/admin/alunos` e `PUT /api/admin/alunos/{aluno_id}` aceitam `turma_id` sem confirmar que a turma pertence a escola do aluno/diretor.
- `POST /api/admin/disciplinas` valida turma para diretor, mas nao valida explicitamente se `professor_id` pertence a mesma escola.
- `POST /api/reunioes/agendar/{slot_id}` nao valida escola do slot.
- Rotas com `current_user.escola_id` vazio tendem a virar acesso global ou retorno vazio dependendo do arquivo; isso precisa ser padronizado.

## Vazamento de dados

- `GET /api/admin/alunos` pode retornar `codigo_responsavel`.
- `GET /api/auth/me`, `cadastro` e `refresh` retornam `codigo_responsavel`/`access_token_responsavel` para aluno.
- `GET /api/reunioes/slots` retorna nome de responsavel e aluno de agendamentos.
- `GET /api/ranking/{turma_id}` retorna nome, `aluno_id`, media e frequencia para top 10.
- `GET /api/laboratorios/reservas` retorna objetivo, turma e solicitante.
- `UsuarioOut` retorna telefone em varias respostas administrativas. Pode ser aceitavel para gestao, mas deve ser minimizado por perfil.
- Nao encontrei retorno direto de `senha_hash`, refresh token bruto armazenado em banco, token de reset ou secrets.

## Uploads e arquivos

- Positivo: uploads privados passam por `/uploads/{file_path}` com validacao de path traversal e checagem por registro/tabela; nomes sao UUID; documentos exigem PDF com assinatura magica; mural/tarefas/comunicados validam extensao, MIME e tamanho.
- Risco medio: MIME vem do cliente. A assinatura magica reduz risco, mas nao sanitiza PDF/imagem.
- Risco medio: `/uploads/fotos/{file_path}` e publico. Se fotos de alunos forem armazenadas ali, isso e dado pessoal de menor exposto publicamente.
- Risco baixo: `_merge_pdf_if_possible` em documentos transforma URL em path local; hoje usa URL gerada pelo sistema, mas deve continuar proibindo input arbitrario.

## Problemas no frontend

- O frontend usa `localStorage/sessionStorage` para `atlas_user` e historicamente remove `atlas_token/atlas_refresh`, mas a API atual usa cookies `HttpOnly`. Isso e bom para tokens, mas o frontend ainda confia no perfil armazenado para montar navegacao.
- `app.js` decide menus por `auth.getPerfil()`. Isso nao e seguranca; o backend precisa continuar bloqueando tudo.
- Telas chamam APIs administrativas por conveniencia (`api.admin.*`) em modulos de notas/frequencia/ranking. Se o backend falhar, esconder menu nao protege.
- `api.js` usa `credentials: 'include'`, coerente com cookies. CSRF depende de origin/referer no backend.
- Diretor e admin aparecem juntos em varios menus e APIs. Isso reforca o risco de confusao entre admin global e diretor escolar.

## Correcoes recomendadas

### Corrigir imediatamente

- Separar `admin_global` de qualquer papel escolar. Remover bypass `perfil == "admin"` das rotas escolares ou trocar por dependencia explicita.
- Corrigir `GET /api/diario/pdf` para usar `Depends(get_current_user)` e remover token por query.
- Corrigir `GET /api/reunioes/slots` para nao expor agendamentos de terceiros.
- Corrigir `POST /api/reunioes/agendar/{slot_id}` para validar escola do aluno vinculado.
- Corrigir `GET /api/ranking/{turma_id}` para aluno/responsavel acessarem somente propria turma.
- Corrigir `GET /api/diario` para bloquear aluno/responsavel ou filtrar por turma.
- Corrigir `GET/POST /api/conquistas*` com validacao de escola/turma/professor.
- Validar `turma_id` em create/update de aluno e `professor_id` em create de disciplina.

### Corrigir depois

- Remover `codigo_responsavel` de respostas padrao e criar fluxo de rotacao.
- Revisar se `/api/conquistas/catalogo`, `/health/db` e `/uploads/fotos` devem ser publicos.
- Restringir analytics a professor/coordenador/diretor/admin com escopo correto.
- Reduzir dados retornados por reservas, ranking, usuarios e responsaveis conforme perfil.
- Migrar rate limit para armazenamento compartilhado em producao.
- Sanitizar PDFs/imagens ou servir anexos sempre como download quando nao precisarem renderizar inline.

## Plano de implementacao sugerido

### Fase 1

- Corrigir autenticacao e rotas criticas: `diario/pdf`, separacao `admin_global`, bloqueio de token em query.
- Criar dependencias pequenas: `require_admin_global`, `require_school_staff`, `require_student_or_responsible_link`.

### Fase 2

- Corrigir permissoes por perfil: ranking, diario, conquistas, reunioes, laboratorios/reservas e analytics.
- Garantir que diretor nao herde poder de admin global.

### Fase 3

- Corrigir isolamento por escola: validacao de `turma_id`, `professor_id`, `aluno_id`, `slot_id`, `documento_id` e registros relacionados.
- Padronizar comportamento para usuario sem `escola_id`: falhar fechado, exceto fluxos pendentes permitidos.

### Fase 4

- Corrigir frontend e UX de bloqueio: menus coerentes com permissao real, mensagens de 403, remocao de confusao admin/diretor.
- Nao tratar esconder botao como seguranca.

### Fase 5

- Criar testes automaticos de seguranca:
  - Escola A nao acessa Escola B.
  - Responsavel sem vinculo nao acessa dados escolares.
  - Responsavel vinculado acessa somente aluno vinculado.
  - Aluno acessa somente propria turma/dados.
  - Diretor nao acessa `/api/admin-global/*`.
  - Professor acessa somente suas turmas/disciplinas.
  - Logout/refresh/token revogado.
  - Upload bloqueia extensao, MIME, tamanho e path traversal.
