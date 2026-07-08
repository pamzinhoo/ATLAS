# ATLAS - Auditoria de Permissoes Backend

Data: 2026-06-30

Escopo: `backend/`, `backend/routers/`, `backend/models/`, `backend/middleware/`, `backend/utils/security.py`, `backend/seed.py`.

## Resumo executivo

- O backend ja possui um gate central em `utils.security.get_current_user`, com bloqueio para aluno/responsavel pendente fora da allowlist de cadastro.
- A separacao entre `admin` global e perfis escolares esta razoavelmente aplicada nas rotas escolares principais (`admin.py`, `notas.py`, `frequencia.py`, `documentos.py`, `mural.py`, `calendario.py`).
- Foi corrigido um bypass critico no chat WebSocket, que nao passava pelo mesmo controle de usuario ativo/status de acesso e aceitava `admin`/professor fora da turma.
- Permanecem riscos importantes em modo suporte/impersonacao, exposicao de codigo de responsavel, health check de banco publico e consistencia de `block_support_mode` nas rotas de escrita.

## Arquivos inspecionados

- `backend/main.py`
- `backend/utils/security.py`
- `backend/middleware/security.py`
- `backend/models/models.py`
- `backend/schemas/schemas.py`
- `backend/seed.py`
- `backend/routers/admin.py`
- `backend/routers/admin_global.py`
- `backend/routers/atlas_ai.py`
- `backend/routers/auth.py`
- `backend/routers/biblioteca.py`
- `backend/routers/calendario.py`
- `backend/routers/chat.py`
- `backend/routers/comunicados.py`
- `backend/routers/conquistas.py`
- `backend/routers/contracts.py`
- `backend/routers/coordenador.py`
- `backend/routers/cronograma.py`
- `backend/routers/diario.py`
- `backend/routers/documentos.py`
- `backend/routers/frequencia.py`
- `backend/routers/laboratorios.py`
- `backend/routers/mural.py`
- `backend/routers/notas.py`
- `backend/routers/push_notifications.py`
- `backend/routers/ranking.py`
- `backend/routers/reunioes.py`
- `backend/routers/risco.py`
- `backend/routers/saude.py`
- `backend/routers/suporte.py`
- `backend/routers/tarefas.py`

## Matriz de rotas protegidas

| Area | Rotas protegidas | Perfis permitidos observados |
|---|---|---|
| Uploads privados | `GET /uploads/{file_path:path}`, `GET /uploads/mural/{file_path:path}` | usuario autenticado, com validacao especifica por recurso |
| Calendario seed em `main.py` | `POST /api/calendario/sync-seed` | `admin`, `diretor`, `coordenador` (rota duplicada; ver observacao) |
| Admin escolar | `/api/admin/metricas`, `/api/admin/alunos*`, `/api/admin/professores*`, `/api/admin/turmas*`, `/api/admin/disciplinas*`, `/api/admin/auditoria`, `/api/admin/usuarios*`, `/api/admin/profissionais*` | diretor; algumas leituras tambem coordenador; admin global nao entra pelas dependencias atuais |
| Admin global | `/api/admin-global/dashboard`, `/escolas*`, `/suporte/*`, `/usuarios*`, `/planos*`, `/auditoria`, `/sistema`, `/comunicacao`, `/atlas-ai/*`, `/backups*`, `/sistema/reset-*` | `admin` |
| Atualizacoes | `GET /api/admin-global/atualizacoes` | `admin`, `diretor`, `coordenador` |
| Auth autenticado | `/api/auth/me`, `/logout`, `/logout-all`, `/consentimento`, `/mfa/disable`, `/mfa/backup-codes/regenerate`, `/mfa/status` | usuario autenticado |
| Vinculos auth | `/api/auth/aluno/vincular-escola*`, `/api/auth/responsavel/vincular`, `/api/auth/escola/codigo` | aluno, responsavel ou diretor conforme rota |
| Biblioteca | `/api/biblioteca/livros*`, `/emprestimos*` | autenticado para leitura; coordenador/diretor para acervo; aluno/coordenador/diretor para emprestimo; responsavel ve emprestimos do aluno vinculado |
| Calendario | `/api/calendario/*` | autenticado para leitura; professor/coordenador/diretor para criar/editar; diretor/coordenador para excluir/sync |
| Chat | `WS /api/chat/ws/{turma_id}`, `GET /api/chat/historico/{turma_id}` | aluno/responsavel da turma; professor vinculado; coordenador/diretor da escola; admin bloqueado apos correcao |
| Comunicados | `/api/comunicados/*`, `/notificacoes*` | autenticado para leitura/notificacoes; professor/coordenador/diretor cria/upload; coordenador/diretor exclui |
| Conquistas | `/api/conquistas/`, `/verificar/{aluno_id}` | autenticado com vinculo ao aluno; professor/coordenador/diretor para verificar |
| Contracts admin | `/api/contracts/admin*` | `admin` |
| Coordenador | `/api/coordenador/*` | coordenador/diretor para consultas; diretor para mutacoes estruturais |
| Cronograma | `/api/cronograma/` | autenticado para leitura; coordenador/diretor para salvar |
| Diario | `/api/diario/*` | professor/coordenador/diretor; exclusao/relatorio apenas coordenador/diretor |
| Documentos | `/api/documentos/*` | aluno/responsavel/coordenador/diretor para listar/baixar; aluno/responsavel solicitam; coordenador/diretor assinam |
| Frequencia | `/api/frequencia/*` | autenticado para leitura; professor/coordenador/diretor lancam; responsavel/professor/coordenador/diretor justificam; coordenador/diretor revisam |
| Laboratorios | `/api/laboratorios/*` | autenticado para lista; professor/coordenador/diretor para reservas; coordenador/diretor para laboratorio |
| Mural | `/api/mural/*` | autenticado para leitura; professor/coordenador/diretor para criar/fixar/excluir |
| Notas | `/api/notas/*` | autenticado para leitura/boletim; professor/coordenador/diretor para lancar/editar |
| Push | `/api/push/subscribe`, `/unsubscribe` | usuario autenticado |
| Ranking | `/api/ranking/{turma_id}`, `/recalcular/{turma_id}` | autenticado com acesso a turma; professor/coordenador/diretor recalculam |
| Reunioes | `/api/reunioes/*` | responsavel/professor/coordenador/diretor conforme rota |
| Analytics/risco | `/api/analytics/risco-reprovacao`, `/desempenho-turma/{turma_id}` | professor/coordenador/diretor |
| Saude | `/api/saude/chamados*` | aluno/responsavel criam; aluno/responsavel veem proprios; coordenador/diretor veem escola |
| Suporte | `/api/suporte/tickets*` | autenticado cria/lista; diretor ve tickets da escola; admin atualiza |
| Tarefas | `/api/tarefas/*` | autenticado para lista; professor/coordenador/diretor gerenciam/corrigem; aluno entrega |
| ATLAS AI | `/api/atlas-ai/chat` | usuario autenticado |

## Rotas publicas observadas

| Rota | Status esperado |
|---|---|
| `GET /`, `GET /health` | publico aceitavel |
| `GET /health/db` | publico, risco pendente |
| `GET /uploads/fotos/{file_path:path}` | publico por design atual |
| `GET /api/push/vapid-public-key` | publico por design |
| `POST /api/contracts/`, `POST /api/contracts/public` | publico por design comercial |
| `POST /api/auth/login`, `/cadastro`, `/refresh`, `/password-reset/*`, `/magic-link/*`, `/mfa/verify`, `/mfa/backup-verify`, `GET /google/*`, `GET /verify-email` | publico/controlado por token proprio |

## Achados

| Rota/arquivo | Risco encontrado | Perfil afetado | Impacto | Severidade | Recomendacao objetiva | Status |
|---|---|---|---|---|---|---|
| `backend/routers/chat.py` - `WS /api/chat/ws/{turma_id}` e `GET /api/chat/historico/{turma_id}` | WebSocket usava `decode_token` direto, nao validava usuario ativo/status pendente, permitia `admin` global e deixava professor acessar qualquer turma da mesma escola. | admin, professor, aluno/responsavel pendente | Vazamento de mensagens de turma e acesso interno sem vinculo completo. | critica | Reusar a mesma regra do HTTP: usuario ativo, cadastro ok, admin bloqueado, professor vinculado a disciplina/turma. | corrigido |
| Varias rotas de escrita sem `block_support_mode` | O modo suporte adiciona `modo_suporte` ao usuario, mas muitas mutacoes nao dependem de `block_support_mode`. Exemplos: `biblioteca.py`, `calendario.py`, `frequencia.py`, `diario.py`, `laboratorios.py`, `ranking.py`, `reunioes.py`, `saude.py`, `suporte.py`, parte de `auth.py`. | admin em suporte, diretor/coordenador/professor/aluno/responsavel impersonado | Admin global em suporte pode executar alteracoes como se fosse o usuario alvo em rotas que nao bloqueiam suporte. | critica | Criar dependencia unica para mutacoes (`require_not_support_mode`) ou aplicar `block_support_mode` em todos os POST/PUT/PATCH/DELETE que alteram dados escolares/usuario. | corrigido em duas rodadas (2026-07-08). 1ª rodada: `biblioteca.py`, `calendario.py`, `frequencia.py`, `diario.py`, `laboratorios.py`, `ranking.py`, `reunioes.py`, `saude.py`, `suporte.py`. 2ª rodada (varredura completa de todos os routers, apos constatar que a auditoria original nao cobriu 100% dos arquivos): `admin.py` (12 endpoints — criar/editar/excluir aluno, professor, turma, disciplina, editar usuario — o maior gap real encontrado, nao estava na lista original), `notas.py` (lancar/editar nota), `coordenador.py` (6 endpoints — tambem fora da lista original), `conquistas.py`, `cronograma.py`, `push_notifications.py` (subscribe/unsubscribe — evita que o admin passe a receber notificacoes do usuario impersonado), `comunicados.py` (excluir/marcar notificacao como lida, alem do que ja estava coberto), `documentos.py` (`POST /solicitar`), `tarefas.py` (`PUT .../corrigir`), e em `auth.py`: vincular escola/responsavel, `logout-all`, `consentimento` (LGPD) e todo o fluxo de MFA (`setup`, `confirm`, `disable`, `setup/cancel`, `backup-codes/regenerate` — o mfa/setup e mfa/confirm passam por um helper `_get_mfa_setup_user` que nao usa `get_current_user`, entao ganhou checagem propria da claim `modo_suporte` do token). Teste de regressao (21 casos) em `backend/tests/test_block_support_mode.py`. |
| `backend/schemas/schemas.py` + `backend/routers/admin.py` - `GET /api/admin/alunos` | `AlunoOut` expoe `codigo_responsavel` integral. Esse codigo vincula responsavel ao aluno. | diretor, coordenador | Coordenador/diretor consegue visualizar token de vinculo familiar; se vazado, permite associacao indevida. | alta | Mascarar por padrao, exibir codigo completo apenas em fluxo explicito de regeneracao/entrega controlada e auditada. | corrigido: `admin.py` ja mascara com `_mask_codigo_responsavel` antes desta auditoria. |
| `backend/main.py` - `POST /api/calendario/sync-seed` | Rota duplicada permite `admin` global no decorator, enquanto `backend/routers/calendario.py` permite apenas diretor/coordenador. | admin global | Se a rota duplicada for alcançada por ordem de registro futura, admin global atua em calendario escolar, contrariando "admin global nao e diretor". | media | Remover a rota duplicada em `main.py` ou alinhar perfis para diretor/coordenador. | corrigido (2026-07-08): rota duplicada removida de `main.py`; so existe a versao de `calendario.py` (diretor/coordenador). |
| `backend/main.py` - `GET /health/db` | Health check de banco esta sem autenticacao e executa query real. | publico | Permite enumerar disponibilidade do banco e diferenciar falha de API vs banco. | media | Manter `/health` publico e proteger `/health/db` ou disponibilizar apenas em DEV/ambiente interno. | corrigido (2026-07-08): fora de DEV local exige o segredo compartilhado `X-Backup-Secret` (mesmo do endpoint de backup); sem segredo configurado, responde 404. Teste em `backend/tests/test_health_db.py`. |
| `backend/routers/chat.py` antes da correcao; padrao a verificar em futuros WS | WebSocket nao usava `get_current_user`, portanto nao herdava gates de pendencia. | aluno/responsavel sem vinculo | Bypass potencial da regra "sem vinculo nao acessa dados internos". | critica | Para novos WebSockets, centralizar autenticacao WebSocket com status de acesso e usuario ativo. | corrigido no chat atual |
| `backend/routers/laboratorios.py` - `ensure_reservation_profile` | Coordenador/diretor que reserva laboratorio ganha registro `Professor` sintetico. | coordenador, diretor | Mistura papel administrativo com entidade professor; pode afetar consultas que assumem `Professor` como docente real. | media | Criar modelo/campo de solicitante separado no futuro ou marcar registros sinteticos de gestao; por ora auditar uso em relatorios. | pendente (decisao de modelagem de dados, nao tratada nesta rodada). |
| `backend/routers/biblioteca.py` - `POST /emprestimos` | Aluno pode criar emprestimo para si mesmo diretamente se livro disponivel. | aluno | Pode registrar retirada sem validacao operacional da biblioteca. Nao e vazamento entre escolas, mas e alteracao indevida possivel. | media | Se emprestimo exige aprovacao/operador, restringir criacao a coordenador/diretor e criar solicitacao separada para aluno. | corrigido (2026-07-08) preservando o autoatendimento como recurso de produto: adicionado teto de `MAX_EMPRESTIMOS_ATIVOS_AUTOATENDIMENTO = 5` emprestimos ativos simultaneos quando o proprio aluno se autoatende (nao se aplica quando coordenador/diretor registra em nome do aluno), mais log de auditoria `emprestimo_autoatendimento`. Testes em `backend/tests/test_biblioteca_emprestimos.py`. |
| `backend/routers/suporte.py` - `GET /tickets` | Diretor ve tickets abertos da escola com descricao completa. | diretor | Pode expor conteudo sensivel de suporte pessoal se o ticket nao for escolar/administrativo. | media | Classificar tickets pessoais vs escolares ou restringir diretor a categorias escolares. | corrigido (2026-07-08): novo campo `TicketSuporte.pessoal` (migracao aditiva, default `False` = comportamento antigo preservado). O criador marca o ticket como pessoal na abertura (checkbox no formulario); tickets pessoais somem da listagem do diretor mas continuam visiveis para o admin global e para o proprio criador. Testes em `backend/tests/test_suporte_tickets.py`. |
| `backend/routers/admin_global.py` - suporte/impersonacao | Modo suporte permite entrar como perfis escolares; ha auditoria, mas permissao efetiva depende de cada rota bloquear mutacao. | admin global e usuario alvo | Acao feita pelo admin pode parecer acao do usuario alvo nos dados de negocio. | alta | Alem de bloquear mutacoes, incluir `impersonated_by` em logs de auditoria de rotas sensiveis. | corrigido (2026-07-08): com a cobertura completa de `block_support_mode` (achado acima), praticamente nao sobra mutacao de negocio executavel em modo suporte para "parecer acao do usuario alvo". Alem disso, `utils.security.block_support_mode` agora grava um evento de auditoria (`modo_suporte_mutacao_bloqueada`) toda vez que bloqueia uma tentativa, incluindo `impersonated_by` (admin real) no payload — e `_log_acesso_negado` (usado tambem por `require_perfil`/`require_coord_features`/`require_director_features`) passou a incluir `impersonated_by` sempre que o usuario atual esta em modo suporte. `suporte_iniciado`/`suporte_finalizado` (inicio/fim da sessao) ja registravam o admin real desde antes desta auditoria. Teste em `backend/tests/test_block_support_mode.py::test_bloqueio_de_modo_suporte_registra_impersonated_by_na_auditoria`. |
| `backend/routers/coordenador.py` | Ha ramos `if current_user.perfil.value == "admin"` em helpers/listagens, mas as dependencias `require_coord_features`/`require_director_features` nao permitem admin. | manutencao | Codigo morto pode confundir futuras alteracoes e reintroduzir admin em rotas escolares. | baixa | Remover ramos de admin em refatoracao futura ou adicionar teste que garanta admin bloqueado. | corrigido (2026-07-08): ramos mortos removidos de `_ensure_school_access` e `create_turma`. Durante a limpeza foi encontrado um achado real nao relacionado ao codigo morto em si: `coordenador.py` inteiro (6 endpoints de escrita) nao tinha `block_support_mode` — ja corrigido junto no achado de modo suporte acima. |
| `backend/routers/atlas_ai.py` | Chat autenticado aceita qualquer perfil com cadastro completo e pode enviar historico/mensagem a provedor externo se `OPENAI_API_KEY` existir. | todos os perfis | Possivel envio de dados pessoais digitados pelo usuario para terceiro. | media | Informar/limitar dados pessoais no backend, aplicar filtro de PII basico ou termo explicito para uso de IA. | resolvido por remocao: o router `atlas_ai.py` e o endpoint `/api/atlas-ai/chat` foram removidos do sistema no commit `17c0aaa` ("remove chatbot Atlas AI do sistema"). Nao ha mais endpoint de IA nem superficie de prompt injection associada. `OPENAI_API_KEY` continua declarada em `config.py` mas sem uso. |
| `backend/utils/link_preview.py` - `fetch_link_preview` | Validava o host contra IP privado/metadata de nuvem, mas fazia a requisicao HTTP na URL original, deixando o httpx resolver o DNS de novo — janela de TOCTOU/DNS rebinding entre a validacao e a conexao real. | professor/coordenador/diretor que criam atividades/mural com link | Um DNS malicioso com TTL curto podia responder IP publico na validacao e IP interno (ex. metadata AWS/GCP) na conexao real feita pelo httpx. | media | Pinar a conexao HTTP no IP ja validado (extensao `sni_hostname` do httpx/httpcore preserva SNI/verificacao de certificado pelo hostname original). | corrigido (2026-07-08). Testes em `backend/tests/test_atividades.py` (caminho feliz com IP pinado + revalidacao a cada redirect). |

## Pontos positivos confirmados

- `utils.security.get_current_user` bloqueia aluno sem responsavel, aluno sem escola e responsavel sem aluno para rotas fora da allowlist.
- `require_perfil` separa `admin` de `diretor` nas rotas escolares principais.
- `admin.py` usa `escola_admin = require_perfil("diretor")`; admin global nao gerencia escola por esse router.
- `notas.py`, `frequencia.py`, `documentos.py`, `ranking.py`, `risco.py` e `tarefas.py` fazem filtros por aluno/turma/escola na maior parte dos fluxos sensiveis.
- Uploads privados em `main.py` tem validacao por tipo de recurso e usuario atual.
- `seed.py` nao cria credenciais hardcoded e bloqueia reset em producao sem flag explicita.

## Contrato de refresh token

- Web em producao/staging: `/api/auth/refresh` deve usar somente o cookie HttpOnly `atlas_refresh`.
- Desenvolvimento local: body com `refresh_token` permanece apenas como fallback de teste quando `settings.local_dev_runtime()` e verdadeiro.
- Mobile/Capacitor: ainda nao ha fluxo dedicado seguro. Nao usar body generico em producao; se o app nativo precisar renovar sessao fora de cookie, criar endpoint/contrato separado com deteccao explicita do cliente nativo e armazenamento seguro.
- O frontend web atual usa cookie e nao precisa armazenar refresh token em JavaScript.

## Pentest ao vivo (2026-07-08)

Investigacao motivada por 4 pontos reportados como criticos em conversa anterior:
open redirect, bypass de CSRF, problemas de JWT e prompt injection no endpoint
de IA. Backend rodado localmente (SQLite de teste, `DEV_MODE=true`) e atacado
via HTTP real, alem de revisao de codigo. Resultado: nenhum dos 4 seguia
explorável.

- **Open redirect**: os dois pontos de redirect controlados por parametro
  (`_google_finish_redirect`/`_frontend_url_with_query` em `auth.py` e
  `_safe_redirect_target` em `admin_global.py`) ja validam o destino contra a
  allowlist de origens do frontend (`settings.cors_origins()`/
  `PRODUCTION_FRONTEND_ORIGINS`) e caem para `FRONTEND_URL` se o alvo nao bate.
  Sem redirect client-side controlado por query string no frontend.
- **CSRF**: `CsrfProtectionMiddleware` (`backend/middleware/security.py`) exige
  Origin/Referer valido em toda escrita (POST/PUT/PATCH/DELETE) quando ha
  cookie de sessao. Testado ao vivo: `Origin: https://evil.com` com cookies
  validos -> `403 Origem CSRF invalida`; `Origin` da allowlist -> aceito. A
  excecao de Origin ausente so vale em `local_dev_runtime()` (loopback puro),
  nao em producao/Render.
- **JWT**: testado ao vivo alg confusion (`alg: none` forjado com claim
  `perfil: admin`) e adulteracao de payload sem reassinar — ambos rejeitados
  com `401 Token invalido` (python-jose valida contra `algorithms=[settings.ALGORITHM]`
  fixo e a assinatura HMAC). `get_current_user` tambem nunca confia no claim
  `perfil` do token: sempre busca o perfil atual do usuario no banco por
  `sub`. Expiracao, `session_version` (invalidação de sessão) e rotação de
  refresh token com deteccao de reuso (revoga a família inteira) revisados e
  corretos.
- **Prompt injection / endpoint de IA**: o router `atlas_ai.py` e o endpoint
  `/api/atlas-ai/chat` nao existem mais no codigo — foram removidos no commit
  `17c0aaa`. Nao ha superficie de IA para injetar prompt hoje.

Achados reais desta rodada (corrigidos, ver linhas correspondentes na tabela
de achados acima e no changelog do commit): `block_support_mode` faltando em
9 routers de escrita, rota `/api/calendario/sync-seed` duplicada/morta,
`/health/db` publico e janela de DNS rebinding em `link_preview.py`. Outros
itens testados e sem achado: forca bruta de login/MFA (lockout progressivo
confirmado), path traversal em `/uploads/...` (bloqueado), CORS com allowlist
estrita (bloqueado para origem nao permitida), SQL injection (sem SQL
interpolado por string em nenhum router).

### Segunda rodada — fechamento dos itens pendentes (2026-07-08, mesmo dia)

Ao fechar os 5 itens que sobraram "pendente" acima, uma varredura completa de
`block_support_mode` em **todos** os routers (nao so nos 9 ja citados) achou
que a lista original estava incompleta: `admin.py` (12 endpoints — inclui
criar/excluir aluno, professor, turma, disciplina e editar usuario, o gap
de maior impacto encontrado em toda a auditoria), `notas.py` (lancar/editar
nota), `coordenador.py` (6 endpoints) e mais alguns endpoints pontuais em
`comunicados.py`, `documentos.py`, `tarefas.py`, `push_notifications.py` e
`auth.py` (destaque para o fluxo de MFA inteiro, que passava por um caminho
de autenticacao proprio que nao herdava o gate de modo suporte) nao tinham
nenhuma protecao. Todos corrigidos e cobertos por teste nesta rodada — ver
`backend/tests/test_block_support_mode.py` (21 casos).

Isso reforca uma licao pratica: a lista de arquivos de uma auditoria manual
tende a nao ser exaustiva. O ideal e reexecutar a varredura por assinatura
(`grep` por `@router.post|put|patch|delete` sem `block_support_mode` no
mesmo bloco) a cada nova rota adicionada, nao so quando alguem lembra de
revisar.

## Security Hardening Phase 4

- Testes: `tests/security/test_phase4_security.py` cobre, de forma estatica e executavel no runtime empacotado, os controles de rate limit, mascaramento de auditoria, schemas de frequencia, push subscriptions, rejeicoes cross-school de reservas e auditoria read-only de duplicados responsavel/aluno.
- Rate limit: o middleware existente agora cobre tambem `/api/auth/mfa/setup`, `/api/auth/mfa/confirm`, `/api/auth/responsavel/vincular` e `/api/push/subscribe`. Para testes locais controlados, `ATLAS_DISABLE_RATE_LIMIT=true` desativa esse middleware.
- Auditoria: novos eventos sensiveis de auth/MFA/vinculo/reserva/push devem passar por payload seguro, sem senha, tokens, segredo MFA, codigo completo de responsavel ou chaves push completas.
- Limitacao atual: os testes sao estaticos porque o runtime empacotado nao possui FastAPI/SQLAlchemy e os venvs locais retornaram `Acesso negado`. Migrar para TestClient quando o ambiente backend estiver executavel.

## Correcao aplicada nesta auditoria

Arquivo alterado: `backend/routers/chat.py`

- `admin` global deixou de acessar chat de turmas.
- Usuario inativo nao abre WebSocket.
- Aluno/responsavel pendente nao abre WebSocket.
- Profissional sem `escola_id` nao acessa turma.
- Professor so acessa chat da turma se tiver disciplina ativa vinculada.
- `GET /api/chat/historico/{turma_id}` passou a usar a mesma regra de professor/turma.

Motivo: era uma falha critica pequena e isolada, com bypass direto de permissao no backend.

## Validacoes

- Comando solicitado: `py -m compileall backend`
- Resultado: nao executado com sucesso porque `py` nao esta instalado/disponivel no PATH deste ambiente (`No installed Python found!`).
- Tentativa adicional: `python --version`
- Resultado: `python` tambem nao esta disponivel no PATH.
- Testes encontrados: `test_student_access.py`, `tests/login.spec.ts`, `tests/example.spec.ts`, `tests/config-api-base.test.js`.
- Nao ha script `npm test` em `package.json`.
- `node --test tests/config-api-base.test.js`: executado; 2 passaram e 1 falhou porque `frontend/config.js` acessa `localStorage`, mas o teste VM nao fornece mock de `localStorage`.
- `test_student_access.py`: nao executado pelo bloqueio de Python no PATH.
- `tests/login.spec.ts`: nao executado; depende de servidor local em `http://localhost:3000` e credenciais E2E.
- `tests/example.spec.ts`: nao executado; teste de exemplo acessa `https://playwright.dev/`, fora do escopo backend/local.

## Proximos passos recomendados

Todos os itens abaixo foram concluidos em 2026-07-08 (ver achados e "Segunda
rodada" acima):

1. ~~Corrigir o bloqueio de modo suporte em todas as rotas de escrita antes de novas features.~~ Feito para todos os routers do backend.
2. ~~Remover/alinhar a rota duplicada `POST /api/calendario/sync-seed` em `main.py`.~~
3. ~~Mascarar ou retirar `codigo_responsavel` de respostas listadas.~~
4. ~~Proteger `GET /health/db` fora de DEV.~~
5. ~~Criar testes backend minimos para: admin global bloqueado em rotas escolares, diretor limitado a escola, professor limitado a turma/disciplina, aluno/responsavel sem vinculo bloqueados.~~ Cobertura ja existia (`tests/security/test_phase32_authorization_dynamic.py`) e foi ampliada com `test_block_support_mode.py`, `test_health_db.py`, `test_suporte_tickets.py`, `test_biblioteca_emprestimos.py` e os testes de SSRF em `test_atividades.py`.

Itens de menor severidade que continuam pendentes por serem decisao de
produto/modelagem de dados, nao falha de autorizacao:

- `backend/routers/laboratorios.py` - `ensure_reservation_profile`: coordenador/diretor que reserva laboratorio ganha registro `Professor` sintetico. Requer decisao de modelagem (campo de solicitante separado) antes de mexer.
- Reexecutar periodicamente a varredura de `block_support_mode` (`grep` por rotas de escrita sem a dependencia no mesmo bloco) a cada novo router/endpoint adicionado — ver nota no fim da secao "Segunda rodada" acima.
