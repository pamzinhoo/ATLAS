# ATLAS Full Audit Report

Data da auditoria: 2026-07-02

Escopo: auditoria estatica do repositorio ATLAS, com foco em seguranca, autenticacao, sessao admin, permissoes, estabilidade, arquivos de raiz, banco, frontend e deploy. Nenhuma correcao foi aplicada.

## 1. Resumo executivo

O projeto tem varias protecoes importantes ja presentes: JWT com `exp`, cookies HttpOnly, refresh token armazenado por hash e rotacionado, `session_version` para invalidar sessoes, MFA obrigatorio para admin, CORS configurado por ambiente, bloqueio de docs em producao, rate limit de login e bloqueio de rotas destrutivas por `dangerous_admin_actions_allowed()`.

O estado geral e razoavel para um sistema em estabilizacao, mas ainda ha riscos relevantes. O maior problema confirmado e que a regra desejada de sessao admin de 10 minutos nao esta implementada: o codigo usa 20 minutos para access e refresh admin, e o frontend tenta refresh automatico. Tambem ha divergencias entre frontend e backend sobre o que o perfil `admin` pode acessar em modulos escolares, scripts/relatorios soltos na raiz, e arquivos locais sensiveis/gerados presentes no workspace.

Nenhum segredo real foi encontrado por busca textual nos arquivos rastreados, mas existe `backend/atlas.db` local no workspace. Ele nao esta rastreado pelo Git, mas e sensivel e deve continuar fora do repositorio.

## 2. Riscos criticos

| severidade | arquivo | problema | risco | correcao recomendada |
|---|---|---|---|---|
| ALTO | `backend/config.py`, `backend/routers/auth.py`, `render.yaml` | Sessao admin configurada para 20 minutos, nao 10; `render.yaml` nao define `ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES`/`ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES`. | Admin mantem privilegio administrativo alem da regra desejada. Em uso continuo, o frontend pode renovar automaticamente ate o refresh expirar. | Definir 10 minutos nos defaults e no deploy; decidir se refresh de admin deve existir e, se existir, limitar por inatividade/reauth. |
| ALTO | `frontend/assets/js/api.js`, `frontend/assets/js/app.js` | Nao ha timer frontend de inatividade admin de 10 minutos; refresh automatico acontece em 401. | A interface pode permanecer aberta e so cair ao tocar a API; usuario pode acreditar que a sessao acabou quando ainda existe cookie valido. | Implementar guard de inatividade por perfil e limpeza local/cookies via logout seguro. |
| ALTO | `backend/routers/auth.py` | `logout` depende de `get_current_user`; se o access token expirou, o backend pode nao revogar o refresh token atual. | Frontend limpa cache local, mas refresh cookie HttpOnly pode continuar ate expirar. | Permitir logout com refresh token valido mesmo sem access token valido, revogando por hash e limpando cookies. |
| MEDIO | `frontend/assets/js/app.js` | `renderHeaderSocialZone()` foi revisado na Fase 1 e ja usa escape/validacao de URL no codigo atual. | Risco original de XSS armazenado foi considerado mitigado no estado atual. | Manter `safeExternalUrl()`, `safeIconName()` e `esc()` em novos campos dinamicos. |
| MEDIO | `backend/main.py` | `Base.metadata.create_all()` e migracoes manuais rodam no import/startup. | Mudancas automaticas de schema em producao podem mascarar erro de migration, criar schema incompleto ou alterar dados sem janela controlada. | Migrar para Alembic ou comando de migration explicito por ambiente. |
| MEDIO | `backend/atlas.db` local | Banco SQLite local existe no workspace. Nao esta rastreado, mas contem potencialmente dados reais de teste. | Vazamento acidental se for copiado, anexado ou versionado em outro fluxo. | Manter ignorado, mover dados de teste anonimizados para fixtures se necessario. |

## 3. Sessao Admin de 10 minutos

Status atual: PARCIAL / NAO atende a regra de 10 minutos.

Onde esta implementado hoje:

| item | arquivo | comportamento atual |
|---|---|---|
| Access token admin | `backend/config.py`, `backend/routers/auth.py::_build_token_response()` | Usa `ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES`, default 20. |
| Refresh token admin | `backend/config.py`, `backend/routers/auth.py::_build_token_response()` | Usa `ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES`, default 20. |
| Cookie access admin | `backend/routers/auth.py::_access_max_age_seconds()` | Max-age do cookie segue `ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES`, default 20. |
| Cookie refresh admin | `backend/routers/auth.py::_refresh_max_age_seconds()` | Max-age segue `ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES`, default 20. |
| Bloqueio backend apos expirar | `backend/utils/security.py::decode_token()` e `get_current_user()` | Sim, endpoints rejeitam access token expirado. |
| Refresh automatico frontend | `frontend/assets/js/api.js::tryRefresh()` | Sim, tenta renovar em 401 para rotas nao-auth. |
| Timer de inatividade frontend | `frontend/assets/js/app.js` | Nao encontrado para admin. |
| Limpeza de cookies no logout | `backend/routers/auth.py::logout()` | Funciona se access token ainda for valido; se access expirou, logout pode falhar antes de revogar refresh. |

Respostas diretas:

| pergunta | resposta |
|---|---|
| Hoje o admin expira em 10 minutos? | NAO. O padrao atual e 20 minutos para access e refresh admin. |
| Se sim, onde esta implementado? | Nao esta em 10. A implementacao existente esta em `config.py` e `_build_token_response()`, mas com 20. |
| O frontend forca saida do admin? | PARCIAL. Ele reage a 401 e evento `atlas:logout`, mas nao ha timer de 10 minutos/inatividade. |
| O backend bloqueia endpoints admin apos expiracao? | SIM, se o access token expirou e nao foi renovado. |
| O refresh token consegue renovar admin e burlar os 10 minutos? | SIM em relacao a regra de 10 minutos, porque o refresh admin tambem dura 20 minutos e o frontend tenta refresh automatico. |
| Existe diferenca entre expirar sessao e esconder interface? | SIM. Hoje a UI pode ficar aberta com dados ja renderizados; a seguranca real depende do backend rejeitar chamadas com token expirado. |

Conclusao: para a regra desejada, admin deve ter access de 10 minutos e o refresh de admin deve ser desabilitado ou limitado a reautenticacao/MFA apos 10 minutos. Apenas esconder menu no frontend nao basta.

## 4. Arquivos da raiz

| arquivo/pasta | classificacao | motivo | acao recomendada |
|---|---|---|---|
| `.agents` | Necessario para desenvolvimento | Contexto local de agentes. | Manter local; verificar se deve ser rastreado. |
| `.git` | Necessario para desenvolvimento | Repositorio Git. | Manter. |
| `.githooks` | Necessario para desenvolvimento | Hook pre-push citado no `AGENTS.md`. | Manter. |
| `.github` | Necessario para desenvolvimento | CI backend check. | Manter. |
| `.venv` | Temporario/desnecessario | Ambiente virtual local; nao rastreado. | Nao versionar; manter ignorado. |
| `backend` | Necessario para producao | API FastAPI. | Manter. |
| `capacitor` | Precisa verificar manualmente | Config PWA/mobile, mas sem android/ios rastreados. | Manter se mobile/Capacitor continuar no escopo. |
| `docs` | Necessario para documentacao | Contem `security-audit.md`. | Manter; mover relatorios soltos para ca se forem historicos uteis. |
| `frontend` | Necessario para producao | PWA/static frontend. | Manter. |
| `tests` | Necessario para desenvolvimento | Testes Playwright/security. | Manter. |
| `tools` | Necessario para desenvolvimento | Scripts de auditoria/geracao. | Manter, mas revisar scripts nao usados. |
| `uploads` | Sensivel/local | Pasta local de uploads, nao rastreada. | Nao versionar; em producao usar storage persistente/privado. |
| `.gitattributes` | Necessario para desenvolvimento | Metadados Git. | Manter. |
| `.gitignore` | Necessario para desenvolvimento | Ignora `.env`, `.venv`, DB, uploads, logs. | Manter; bom estado geral. |
| `AGENTS.md` | Necessario para desenvolvimento | Regras do projeto. | Manter. |
| `app.js`, `auth.js`, `cronograma.js` | Duplicado ou legado | Duplicam arquivos em `frontend/assets/js`; rastreados. | Verificar manualmente se ainda sao usados; provavel mover/remover em fase propria. |
| `ATLAS_css_para_react.txt` | Precisa verificar manualmente | Documento solto de apoio/migracao. | Mover para `docs/` ou arquivar. |
| `ATLAS_funcionalidades_por_login.txt` | Necessario para documentacao | Documento funcional. | Mover para `docs/`. |
| `ATLAS_funcionalidades_por_perfil.pdf` | Necessario para documentacao | Documento funcional PDF. | Mover para `docs/`. |
| `ATLAS_PITCH_VENDAS.md/.pdf` | Necessario para documentacao/comercial | Material comercial. | Mover para `docs/` ou pasta `docs/comercial/`. |
| `CORRECAO_ENV_COOKIE_SECURE.md` | Documentacao historica | Relatorio/fix antigo. | Mover para `docs/audits/` ou arquivar. |
| `diagnostico.bat` | Necessario para desenvolvimento | Script local de diagnostico. | Verificar uso; manter se documentado. |
| `HOSPEDAGEM_ATLAS.md` | Necessario para documentacao | Guia de hospedagem. | Mover para `docs/`. |
| `MELHORIAS PRO ATLAS.pdf` | Precisa verificar manualmente | Documento solto, nome com espaco. | Mover para `docs/` ou arquivar. |
| `package.json`, `package-lock.json` | Necessario para desenvolvimento | Playwright/testes JS; sem scripts definidos. | Manter; considerar adicionar scripts. |
| `PERFORMANCE_AUDIT_ATLAS.md`, `PERFORMANCE_FIX_PHASE_1.md` | Documentacao historica | Relatorios antigos rastreados na raiz. | Mover para `docs/audits/`. |
| `playwright.config.ts` | Necessario para desenvolvimento | Config dos testes Playwright. | Manter. |
| `RELATORIO_*.md/.pdf`, `SECURITY_*.md`, `SEGURANCA_PRODUCAO_ATLAS.md`, `STABILIZATION_FIX_REPORT.md` | Documentacao historica | Muitos relatorios soltos na raiz. | Mover para `docs/audits/`; nao remover sem confirmar valor historico. |
| `render.yaml` | Necessario para producao | Deploy Render. | Manter; corrigir variaveis admin em fase 2. |
| `start.bat`, `start_frontend.bat` | Necessario para desenvolvimento | Scripts Windows locais. | Manter se usados; verificar se comandos ainda refletem estrutura atual. |
| `test_login_flow.js`, `test_student_access.py` | Necessario para desenvolvimento / legado | Testes soltos fora de `tests/`. | Verificar e mover para `tests/` se ainda validos. |

Achados locais nao rastreados:

| arquivo/pasta | classificacao | motivo | acao recomendada |
|---|---|---|---|
| `backend/atlas.db` | Sensivel e nao deveria estar no repositorio | Banco local SQLite; nao rastreado. | Manter ignorado; nao commitar. |
| `backend/**/__pycache__`, `tests/security/__pycache__`, `tools/__pycache__` | Temporario/desnecessario | Cache Python; nao rastreado. | Pode limpar em tarefa separada, sem impacto funcional. |
| `uploads/*` | Sensivel/local | Arquivos enviados por usuarios; nao rastreados. | Nao versionar. |

## 5. Vulnerabilidades

| severidade | arquivo | problema | risco | como explorar conceitualmente | correcao |
|---|---|---|---|---|---|
| ALTO | `backend/config.py`, `backend/routers/auth.py` | Admin expira em 20 min, nao 10. | Privilegio administrativo dura alem do exigido. | Manter painel admin aberto e realizar chamada antes de 20 min. | Ajustar defaults/deploy para 10 e alinhar refresh. |
| ALTO | `frontend/assets/js/api.js` | Refresh automatico renova access em 401. | Burla a regra de perda de privilegio admin aos 10 min se refresh ainda valido. | Chamar endpoint admin apos access antigo expirar; frontend tenta refresh. | Tratar admin separadamente: sem refresh automatico ou reauth/MFA apos 10 min. |
| ALTO | `backend/routers/auth.py::logout` | Logout exige access token valido. | Refresh cookie pode sobreviver a logout feito apos expiracao do access. | Esperar access expirar, clicar sair; backend retorna 401 e frontend ignora. | Logout deve revogar refresh mesmo sem access valido. |
| MEDIO | `frontend/assets/js/app.js::renderHeaderSocialZone` | Revisado na Fase 1: label, URL, imagem e icone ja passam por `esc()`, `safeExternalUrl()` e `safeIconName()`. | Mitigado no codigo atual; risco volta se novos campos dinamicos forem inseridos sem escape. | Manter escape central e preferir DOM/textContent em novos trechos. |
| MEDIO | `backend/main.py` | Migracoes automaticas no startup. | Alteracao de schema sem controle em producao, risco de inconsistencia. | Deploy com modelo novo executa ALTER/CREATE automaticamente. | Usar Alembic/migrations versionadas. |
| MEDIO | `backend/routers/admin_global.py::_finalizar_suporte_e_restaurar_admin` | Ao restaurar admin do modo suporte, cria refresh cookie sem registrar refresh token no banco. | Sessao restaurada pode falhar no proximo refresh; comportamento instavel. | Finalizar suporte, esperar access expirar e tentar continuar admin. | Armazenar refresh token ou restaurar apenas access curto e exigir login. |
| MEDIO | `backend/routers/auth.py::get_me` | Retorna `codigo_responsavel`/`access_token_responsavel` para aluno pendente. | Codigo de vinculo fica exposto na resposta e memoria do browser. | Usuario com sessao aberta copia/inspeciona o token. | Manter apenas enquanto pendente, mascarar fora do gate e rotacionar apos exibicao/cancelamento. |
| BAIXO | `backend/utils/security.py::decode_token` | Logs incluem metadados do JWT nao verificado (`claim_sub`, `claim_exp`, hash). | Pode expor informacao de diagnostico em logs. | Operador com acesso a logs ve metadados de tokens. | Reduzir nivel para debug ou remover metadados em producao. |
| BAIXO | `frontend/_headers` | CSP permite `unsafe-inline` e varios dominios externos. | Aumenta impacto de XSS caso exista injecao. | Script inline malicioso seria permitido. | Remover `unsafe-inline` gradualmente com nonce/hash. |
| BAIXO | `backend/middleware/security.py` | Rate limit em memoria. | Em multi-instancia, limite fica inconsistente. | Distribuir tentativas entre instancias. | Usar Redis/Upstash se escalar. |

## 6. Permissoes

Matriz sintetica dos endpoints protegidos e status:

| endpoint | metodo | perfis permitidos | status | observacao |
|---|---|---|---|---|
| `/api/auth/login` | POST | publico | OK | Rate limit e MFA admin presentes. |
| `/api/auth/cadastro` | POST | publico aluno/responsavel | OK com ressalva | Cadastro responsavel usa codigo; email verification esta desativado por comentario. |
| `/api/auth/refresh` | POST | refresh cookie/body dev | RISCO | Admin refresh dura 20 min e renova access. |
| `/api/auth/me` | GET | autenticado | OK com ressalva | Exibe codigo responsavel em fluxo pendente. |
| `/api/auth/logout` | POST | autenticado | RISCO | Falha se access expirou. |
| `/api/auth/logout-all` | POST | autenticado | OK | Revoga refresh tokens. |
| `/api/auth/debug-token` | GET | local dev | OK | Bloqueado fora de dev por `debug_endpoints_enabled()`. |
| `/api/auth/responsavel/vincular` | POST | responsavel | OK | Usa codigo e bloqueio de vinculo duplicado. |
| `/api/auth/aluno/vincular-escola` | POST | aluno | OK | Usa codigo escolar e bloqueia se ja vinculado. |
| `/api/admin/metricas` | GET | diretor | OK | Admin global nao acessa; coerente com separacao global/escola. |
| `/api/admin/alunos` | GET | coordenador,diretor | OK | Filtra por escola. |
| `/api/admin/alunos` | POST/PUT/DELETE | diretor | OK | Filtra por escola; delete desativa usuario. |
| `/api/admin/professores` | GET | coordenador,diretor | OK | Filtra por escola. |
| `/api/admin/professores` | POST/DELETE | diretor | OK | Filtra/desativa. |
| `/api/admin/turmas` | GET | coordenador,diretor | OK | Filtra por escola. |
| `/api/admin/turmas` | POST/PUT/DELETE | diretor | OK | Filtra por escola. |
| `/api/admin/disciplinas` | GET | coordenador,diretor | OK | Filtra por escola. |
| `/api/admin/disciplinas` | POST/DELETE | diretor | OK | Verifica turma/professor da escola. |
| `/api/admin/usuarios` | GET/PUT | diretor | OK | Filtra por escola; observar campos editaveis do schema. |
| `/api/admin-global/*` | varios | admin | OK | Rotas globais usam `admin_only`. |
| `/api/admin-global/sistema/reset-*` | POST | admin + flag dev | OK | Bloqueado fora de dev local explicito. |
| `/api/admin-global/backups/*` | GET/POST | admin | OK com ressalva | Download protegido; backups em disco precisam controle operacional. |
| `/api/coordenador/*` | varios | coordenador/diretor conforme helper | OK | Helpers nao incluem admin; intencional, mas frontend deve refletir. |
| `/api/notas/` | GET | autenticado | OK | Aluno/responsavel ve proprio; professor por disciplinas; gestor por escola. |
| `/api/notas/` | POST/PUT | professor,coordenador,diretor | OK | Professor validado por disciplina; gestor por escola. |
| `/api/notas/boletim/{aluno_id}` | GET | autenticado | OK | Verifica aluno/responsavel/professor/gestor. |
| `/api/frequencia/` | GET | autenticado | OK | Escopo por aluno/responsavel/professor/escola. |
| `/api/frequencia/batch` | POST | professor,coordenador,diretor | OK | Verifica disciplina/turma/escola. |
| `/api/frequencia/justificativas` | GET/POST/PUT | conforme perfil | OK | Responsavel sem aluno vinculado recebe bloqueio/lista vazia. |
| `/api/comunicados/` | GET | autenticado nao-admin | OK | Usa escola normalizada; filtra segmento/turma. |
| `/api/comunicados/` | POST/upload | professor,coordenador,diretor | OK | Professor precisa vinculo com turma quando turma especifica. |
| `/api/comunicados/{id}` | DELETE | coordenador,diretor | OK | Filtra escola. |
| `/api/documentos/` | GET | aluno,responsavel,coordenador,diretor | OK | Filtra proprio aluno/escola. |
| `/api/documentos/solicitar` | POST | aluno,responsavel | OK | Responsavel sem vinculo bloqueado. |
| `/api/documentos/{id}/assinar` | POST | coordenador,diretor | OK | PDF validado; escola verificada. |
| `/api/biblioteca/*` | varios | autenticado/gestores | VERIFICAR | Precisa teste de cenarios de emprestimo por perfil; leitura nao indicou exposicao obvia. |
| `/api/calendario/*` | varios | autenticado/gestores/professor | OK | Admin bloqueado; escola/turma filtradas. |
| `/api/calendario/sync-seed` | POST | diretor,coordenador e rota duplicada admin/diretor/coordenador em `main.py` | RISCO BAIXO | Existem duas implementacoes para mesmo caminho; verificar qual registra primeiro. |
| `/api/cronograma/` | GET | autenticado | OK | PUT somente coordenador,diretor. |
| `/api/laboratorios/*` | varios | autenticado/gestores/professor | OK com ressalva | Reservas filtradas por escola; testar professor removendo reserva alheia. |
| `/api/ranking/{turma_id}` | GET | autenticado | OK | Deve validar turma/escola; revisar em teste. |
| `/api/analytics/*` | GET | autenticado | OK com ressalva | Revisar filtros em teste multi-escola. |
| `/api/suporte/tickets` | GET/POST | autenticado | OK | Admin ve global; diretor escola; demais proprio. |
| `/api/suporte/tickets/{id}` | PUT | admin | OK | Somente admin. |
| `/api/contracts/` e `/api/contracts/public` | POST | publico | OK com ressalva | Rate limit no middleware; valida campos. |
| `/api/contracts/admin*` | GET/PATCH | admin | OK | Protegido. |
| `/uploads/fotos/{path}` | GET | publico | OK com ressalva | Fotos sao publicas por design. |
| `/uploads/{path}` privados | GET | autenticado | OK | Valida prefixo, path traversal e permissao por entidade. |

## 7. Bugs funcionais

| prioridade | arquivo | problema | impacto | correcao sugerida |
|---|---|---|---|---|
| ALTA | `frontend/assets/js/api.js` + `backend/routers/auth.py` | Logout apos expiracao de access pode nao limpar refresh cookie no backend. | Usuario acha que saiu, mas cookie refresh ainda pode existir. | Ajustar logout backend para aceitar refresh token. |
| ALTA | `backend/config.py`, `render.yaml` | Divergencia de expiracao geral: codigo default 15 min, Render define 60 min; admin default 20 e Render nao define admin. | Comportamento diferente entre local/producao. | Centralizar politica de sessao no deploy. |
| MEDIA | `backend/main.py` e `backend/routers/calendario.py` | Duas rotas `POST /api/calendario/sync-seed` com permissoes diferentes. | Ambiguidade de rota e comportamento. | Manter uma unica implementacao. |
| MEDIA | `backend/routers/admin_global.py` | Restaurar modo suporte cria refresh cookie nao registrado. | Refresh posterior falha; admin precisa relogar. | Registrar refresh token ou nao emitir refresh. |
| MEDIA | `frontend/assets/js/app.js`, `frontend/assets/js/notas.js`, `frontend/assets/js/tarefas.js`, `frontend/assets/js/mural.js` | Frontend mostra controles para `admin` em modulos onde backend bloqueia admin global. | Botoes/telas quebram para admin. | Alinhar nav/guards com backend. |
| MEDIA | `app.js`, `auth.js`, `cronograma.js` na raiz | Duplicam arquivos do frontend e podem estar desatualizados. | Confusao, edicoes no arquivo errado. | Verificar se sao legados; mover/remover em fase controlada. |
| BAIXA | `package.json` | Nao ha scripts `test`, `dev` ou `lint`. | Verificacao manual fica menos previsivel. | Adicionar scripts em fase de DX, se desejado. |
| BAIXA | varios JS | Uso intenso de `innerHTML`; muitos pontos escapam manualmente, nem todos. | Risco de XSS por esquecimento em novos campos. | Criar helper DOM/escape central e revisar campos dinamicos. |

## 8. Frontend

- Autenticacao usa cookies HttpOnly para JWT; ponto positivo.
- `localStorage/sessionStorage` guardam apenas perfil/dados publicos via `persistableUser()`, mas `auth.user` em memoria ainda contem `codigo_responsavel` enquanto a tela esta aberta.
- Nao ha timer de inatividade admin de 10 minutos.
- `tryRefresh()` renova automaticamente chamadas apos 401, o que conflita com regra curta de admin.
- `frontend/config.js` fixa fallback para `https://atlas-api-dixg.onrender.com/api`; bom para o deploy atual, mas arriscado para outros ambientes.
- `frontend/_headers` tem CSP permissiva com `unsafe-inline`.
- Service worker usa `CACHE = 'atlas-v28'` e estrategia network-first para estaticos; reduz tela antiga, mas precisa bump manual quando necessario.
- UI/nav inclui `admin` em alguns modulos escolares, enquanto backend separa admin global de diretor/coordenador.

## 9. Backend

- `SECRET_KEY` nao tem fallback fraco em producao; se ausente em producao, levanta erro. Ponto positivo.
- `DEV_MODE=True` e default local, mas `local_dev_runtime()` bloqueia comportamento dev quando Render e detectado. Ponto positivo.
- CORS nao usa wildcard em producao por padrao; inclui `FRONTEND_URL`, `ALLOWED_ORIGINS` e origem Netlify conhecida.
- Cookies usam `secure` automatico em deploy HTTPS e `SameSite=None` quando cross-site. Ponto positivo.
- Reset destrutivo existe, mas exige admin e `dangerous_admin_actions_allowed()`, que exige dev local + flag. Ponto positivo.
- Rate limit existe para login e rotas publicas sensiveis, mas e em memoria.
- Rotas de upload privadas verificam prefixo, traversal e permissao por entidade. Ponto positivo.
- Migracoes automaticas no startup precisam ser substituidas por migrations controladas.

## 10. Banco de dados

- Modelos usam constraints importantes em `usuarios.email`, `alunos.usuario_id`, `alunos.matricula`, `codigo_responsavel`, `responsaveis.usuario_id` e `responsaveis.aluno_id`.
- `alunos.matricula` e globalmente unica; para multi-escola pode ser regra incorreta se duas escolas puderem repetir matricula.
- `migration_multiescola.sql` diz que unicidade de matricula por escola e gerenciada pela aplicacao, mas o modelo ainda tem `matricula unique=True`. Inconsistencia confirmada.
- Varias tabelas usam `escola_id` nullable para compatibilidade. Isso exige filtros defensivos constantes; qualquer rota esquecida pode vazar dado multi-escola.
- `Base.metadata.create_all()` em runtime pode criar tabelas sem evolucao versionada.
- Seeds/reset existem; `seed.py` pode limpar banco se chamado com `reset=True`, mas rotas destrutivas estao bloqueadas por flag dev.

## 11. Deploy/producao

- `render.yaml` define `DEV_MODE=false`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none`, `SECRET_KEY` e `DATABASE_URL` como secretos. Ponto positivo.
- `render.yaml` define `ACCESS_TOKEN_EXPIRE_MINUTES=60`, divergente de `config.py` default 15.
- `render.yaml` nao define `ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES=10` nem `ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES=10`.
- `backend/.env.example` ainda mostra `DEV_MODE=True`, `COOKIE_SECURE=False` e admin 20; correto como exemplo local, mas precisa comentario forte para producao.
- `.gitignore` cobre `.env`, `.venv`, DB, uploads, logs e backups.
- `frontend/_headers` aponta para backend especifico Render; se trocar ambiente, precisa atualizar.
- `package.json` nao tem scripts para os testes existentes.

## 12. Plano de correcao por fases

### Fase 1  Seguranca critica

1. Ajustar logout para limpar/revogar refresh mesmo com access expirado.
2. Escapar `renderHeaderSocialZone()` e revisar `innerHTML` com dados configuraveis.
3. Confirmar que `backend/atlas.db`, uploads e backups nunca entram no Git.

### Fase 2  Sessao admin e autenticacao

1. Definir politica: admin sem refresh ou refresh com reautenticacao/MFA apos 10 minutos.
2. Setar `ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES=10` e `ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES=10` ou menor/zero conforme decisao.
3. Criar timer frontend de inatividade admin e limpar estado ao expirar.
4. Testar endpoint admin com access expirado e refresh expirado.

### Fase 3  Permissoes e multi-escola

1. Criar testes de diretor/coordenador/professor/aluno/responsavel por escola.
2. Testar responsavel sem vinculo e aluno sem escola em mural, avisos, documentos, cantina, escola e dados internos.
3. Alinhar frontend para nao mostrar modulos admin global onde backend exige diretor/coordenador.
4. Resolver regra de `matricula` global vs por escola.

### Fase 4  Limpeza da raiz/repositorio

1. Mover relatorios historicos para `docs/audits/`.
2. Verificar `app.js`, `auth.js`, `cronograma.js` da raiz como legado.
3. Mover testes soltos para `tests/`.
4. Manter `.venv`, DB, uploads, caches e backups fora do Git.

### Fase 5  Bugs funcionais

1. Remover duplicidade de `POST /api/calendario/sync-seed`.
2. Corrigir refresh do modo suporte.
3. Adicionar scripts npm para testes existentes.

### Fase 6  Performance e chamadas duplicadas

1. Revisar listas administrativas sem paginacao ampla.
2. Medir queries de dashboard/central pedagogica em bases grandes.
3. Substituir rate limit em memoria se houver multi-instancia.

### Fase 7  Producao/deploy

1. Sincronizar `render.yaml`, `.env.example` e codigo.
2. Documentar variaveis obrigatorias.
3. Validar CSP sem `unsafe-inline` em etapa gradual.
4. Definir storage persistente/privado para uploads/backups.

## 13. O que NAO deve ser mexido agora

- Nao remover relatorios/PDFs da raiz sem confirmar valor historico/comercial.
- Nao remover `app.js`, `auth.js`, `cronograma.js` da raiz sem confirmar se algum deploy antigo ainda os referencia.
- Nao alterar a separacao admin global vs diretor/coordenador sem decisao de produto.
- Nao mudar schema/matricula sem migration e teste com dados reais.
- Nao alterar service worker/cache sem teste em navegador/PWA.
- Nao mudar politica de refresh admin sem decidir se a regra e expiracao absoluta, inatividade, ou reautenticacao por MFA.
- Nao apagar `backend/atlas.db`/uploads automaticamente; apenas garantir que nao sejam versionados.

## 14. Atualizacao apos Fase 1  Seguranca critica

Data da atualizacao: 2026-07-02

Correcoes aplicadas:

| item | status | arquivo | observacao |
|---|---|---|---|
| Logout revoga refresh mesmo com access expirado | CORRIGIDO | `backend/routers/auth.py` | `POST /api/auth/logout` nao depende mais de `get_current_user`; revoga o refresh token atual por hash quando o cookie existe e sempre limpa cookies de autenticacao. |
| XSS em links sociais do header | VALIDADO / JA CORRIGIDO | `frontend/assets/js/app.js` | O codigo atual ja usa `safeExternalUrl()`, `safeIconName()` e `esc(item.label)`. Nenhuma alteracao adicional foi necessaria. |
| DB/uploads/backups/venv no Git | VALIDADO | `.gitignore`, Git index | `git ls-files backend/atlas.db uploads backups .venv` retornou 0 arquivos rastreados. |

Riscos que ficaram pendentes:

| severidade | item | motivo |
|---|---|---|
| ALTO | Sessao admin de 10 minutos | CORRIGIDO na Fase 2: access admin de 10 minutos, refresh admin bloqueado e timer frontend de expiracao visual. |
| MEDIO | Migracoes automaticas no startup | Pertence a fase posterior; alterar agora exigiria mudanca arquitetural/migration. |
| MEDIO | Refresh ao restaurar modo suporte | Listado na Fase 5 do plano; nao foi alterado nesta fase. |
| MEDIO | Codigo responsavel em memoria durante fluxo pendente | Exige decisao de UX/seguranca sobre exibicao/rotacao do codigo. |
| BAIXO | CSP com `unsafe-inline` | Exige revisao gradual do frontend. |

## 15. Atualizacao apos Fase 2  Sessao admin de 10 minutos

Data da atualizacao: 2026-07-02

Arquivos alterados:

| arquivo | alteracao |
|---|---|
| `backend/config.py` | Defaults de `ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES` e `ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES` ajustados para 10. |
| `backend/.env.example` | Exemplo de ambiente atualizado para refletir a regra admin de 10 minutos. |
| `render.yaml` | Deploy passa a declarar `ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES=10` e `ADMIN_REFRESH_TOKEN_EXPIRE_MINUTES=10`. |
| `backend/routers/auth.py` | `/api/auth/refresh` bloqueia refresh de usuario admin, revoga a familia do refresh token, limpa cookies e exige novo login. |
| `frontend/assets/js/api.js` | Falha de refresh com 401/403/429 dispara `atlas:logout`, limpando a UI via fluxo existente. |
| `frontend/assets/js/auth.js` | Cache local de perfil admin passa a guardar `admin_session_expires_at` nao sensivel e invalida cache vencido no reload. |
| `frontend/assets/js/app.js` | Painel agenda logout visual no vencimento da sessao admin e limpa cookies via `/auth/logout`. |
| `tests/security/test_phase4_security.py` | Teste estatico adicionado para garantir access admin curto, refresh admin bloqueado e logout visual/timer no frontend. |

Regra implementada:

| pergunta | resposta |
|---|---|
| Admin expira em 10 minutos? | SIM. O access token admin usa `ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES=10` no default, exemplo e Render. |
| Backend rejeita endpoints admin com token vencido? | SIM. Continua via `decode_token()`/`get_current_user()`; token expirado gera 401. |
| Refresh admin burla a regra? | NAO. `/api/auth/refresh` detecta admin, revoga a familia do refresh, limpa cookies e retorna 401 exigindo novo login. |
| Outros perfis mudaram? | NAO intencionalmente. A rotacao normal de refresh continua no bloco `else` para perfis nao-admin. |
| Frontend limpa tela admin expirada? | SIM. Quando refresh falha com 401/403/429, `stopRefreshAttempts()` dispara `atlas:logout`; alem disso, `app.js` agenda logout visual pelo `admin_session_expires_at` local. |
| MFA foi implementado? | NAO. A arquitetura existente de MFA foi preservada, mas esta fase nao adicionou MFA. |

Comportamento esperado apos 10 minutos:

1. O access cookie admin expira.
2. O timer frontend dispara logout visual, chama `/auth/logout`, limpa cache local e mostra login com mensagem de sessao expirada.
3. Se houver chamada admin antes/apos o timer, o backend rejeita token vencido com 401.
4. O frontend tenta refresh uma vez quando aplicavel.
5. O backend bloqueia refresh de admin, revoga a familia do refresh token, limpa cookies e retorna 401.

Riscos restantes:

| severidade | item | motivo |
|---|---|---|
| BAIXO | Confianca do timer frontend no relogio local | A seguranca real continua no backend; relogio local incorreto pode afetar apenas a saida visual antecipada/tardia. |
| MEDIO | Refresh do modo suporte | Ainda segue apontado para fase posterior; nao foi alterado nesta fase. |
| MEDIO | Migracoes automaticas no startup | Fora do escopo desta fase. |
| BAIXO | CSP com `unsafe-inline` | Fora do escopo desta fase. |

Validacoes desta fase:

| comando | resultado |
|---|---|
| `git status --short` | OK. Mostra alteracoes esperadas e `ATLAS_AUDIT_FULL_REPORT.md` ainda nao rastreado. |
| `git diff --stat` | OK. 8 arquivos rastreados alterados, 119 insercoes e 10 remocoes; o relatorio nao entra no stat por estar untracked. |
| `git diff --check` | OK. Sem erro de whitespace; apenas avisos LF/CRLF do Git no Windows. |
| `python -m compileall backend` | Falhou: `python` nao reconhecido no PATH. |
| `py -m compileall backend` | Falhou: `No installed Python found!`. |
| `.venv\Scripts\python.exe -m compileall backend` | Falhou: `.venv\Scripts\python.exe` nao existe/carrega no PowerShell; `Test-Path` retornou `False`. |
| `C:\Program Files\LibreOffice\program\python.exe -m compileall backend` | OK. Compilou `backend/config.py` e `backend/routers/auth.py`; varreu backend sem erro. |
| `python -m unittest tests.security.test_phase4_security` | Falhou: `python` nao reconhecido no PATH. |
| `py -m unittest tests.security.test_phase4_security` | Falhou: `No installed Python found!`. |
| `.venv\Scripts\python.exe -m unittest tests.security.test_phase4_security` | Falhou: `.venv\Scripts\python.exe` nao existe/carrega no PowerShell; `Test-Path` retornou `False`. |
| `C:\Program Files\LibreOffice\program\python.exe -m unittest tests.security.test_phase4_security` | OK. 9 testes executados em 0.142s; resultado `OK`. |

Teste manual conceitual dos endpoints admin protegidos:

- `admin_global` continua usando `admin_only = require_perfil("admin")`.
- Endpoints admin dependem de `get_current_user()` via `require_perfil`; access token expirado para em `decode_token()`.
- Rotas destrutivas `reset-test-data` e `reset-all-data` continuam exigindo `admin_only` e `settings.dangerous_admin_actions_allowed()`.
- Como `/auth/refresh` agora bloqueia admin, um access token admin vencido nao recebe novo access token silenciosamente.

## 16. Atualizacao apos Fase 3  Permissoes e isolamento multi-escola

Data da atualizacao: 2026-07-02

Arquivos alterados nesta fase:

| arquivo | alteracao |
|---|---|
| `backend/routers/tarefas.py` | Listagem/entrega/criacao de tarefas agora usam escola derivada no backend por `normalizar_escola_id_usuario`; aluno/responsavel sem turma vinculada recebem 403. |
| `backend/routers/mural.py` | Mural agora deriva escola de aluno/responsavel vinculado e bloqueia aluno/responsavel sem turma vinculada com 403. |
| `backend/routers/chat.py` | Chat agora valida escola da turma usando `normalizar_escola_id_usuario`, permitindo responsavel vinculado e bloqueando outra escola. |
| `tests/security/test_phase4_security.py` | Teste estatico da Fase 3 adicionado e smoke parse inclui `chat.py`, `mural.py` e `tarefas.py`. |

Como o usuario atual e identificado:

- `utils.security.get_current_user()` le `atlas_access` httpOnly ou Authorization bearer, valida JWT `type=access`, `sub`, expiracao e `session_version`.
- Perfil e validado por `require_perfil(...)`, `require_coord_features` e `require_director_features`.
- `escola_id` confiavel vem de `Usuario.escola_id` ou, para aluno/responsavel, de `normalizar_escola_id_usuario()`.
- Vinculo responsavel-aluno vem de `current_user.responsavel.aluno_id` e relacionamento `Responsavel.aluno`.
- Vinculo aluno-escola vem do `Usuario.escola_id` do usuario do aluno.

Endpoints analisados e matriz resumida:

| endpoint | metodo | arquivo | perfis permitidos | filtro escola/vinculo | status |
|---|---|---|---|---|---|
| `/api/admin-global/*` | varios | `admin_global.py` | admin | `admin_only`; destrutivos exigem flag | OK |
| `/api/admin/alunos` | GET/POST | `admin.py` | diretor/coordenador ou diretor | `Usuario.escola_id == diretor.escola_id` | OK |
| `/api/admin/turmas` | GET/POST/PUT/DELETE | `admin.py` | diretor/coordenador ou diretor | `Turma.escola_id == usuario.escola_id` | OK |
| `/api/admin/usuarios` | GET/PUT | `admin.py` | diretor | `Usuario.escola_id == diretor.escola_id` | OK |
| `/api/coordenador/*` | varios | `coordenador.py` | diretor/coordenador | `_require_user_school()` e `_ensure_school_access()` | OK |
| `/api/notas` | GET/POST/PUT | `notas.py` | aluno/responsavel/professor/coordenador/diretor | proprio aluno, responsavel vinculado, disciplina professor ou escola | OK |
| `/api/notas/boletim/{aluno_id}` | GET | `notas.py` | aluno/responsavel/professor/coordenador/diretor | `_ensure_boletim_access()` | OK |
| `/api/frequencia` | GET/POST | `frequencia.py` | aluno/responsavel/professor/coordenador/diretor | proprio aluno, responsavel vinculado, disciplina professor ou escola | OK |
| `/api/documentos` | GET/POST/PDF | `documentos.py` | aluno/responsavel/coordenador/diretor | proprio aluno, responsavel vinculado ou escola | OK |
| `/api/biblioteca/*` | varios | `biblioteca.py` | aluno/coordenador/diretor/responsavel em leitura | `normalizar_escola_id_usuario`, aluno proprio/vinculado | OK |
| `/api/comunicados` | GET/POST/DELETE | `comunicados.py` | perfis escolares permitidos | escola normalizada e turma/segmento | OK |
| `/api/mural` | GET/POST/PUT/DELETE | `mural.py` | perfis escolares; criacao por professor/coordenador/diretor | CORRIGIDO: escola normalizada; aluno/responsavel sem turma recebem 403 | OK |
| `/api/tarefas` | GET/POST/DELETE/entregas | `tarefas.py` | aluno/responsavel/professor/coordenador/diretor | CORRIGIDO: escola normalizada; aluno/responsavel sem turma recebem 403; professor tambem filtra por escola | OK |
| `/api/chat/historico/{turma_id}` e WS | GET/WS | `chat.py` | perfis escolares vinculados a turma | CORRIGIDO: escola normalizada e turma vinculada | OK |
| `/api/laboratorios/*` | varios | `laboratorios.py` | professor/coordenador/diretor e leitura escolar | `normalizar_escola_id_usuario`; professor por disciplina/turma | OK |
| `/api/reunioes/*` | varios | `reunioes.py` | responsavel/professor/coordenador/diretor | escola do responsavel ou staff; professor proprio | OK |
| `/api/saude/chamados` | GET/POST | `saude.py` | aluno/responsavel/coordenador/diretor | solicitante proprio ou escola | OK |
| `/api/suporte/tickets` | GET/POST | `suporte.py` | autenticado | admin global; escola normalizada; demais proprio | OK |

Vulnerabilidades corrigidas:

| severidade | item | risco | correcao |
|---|---|---|---|
| ALTO | `GET /api/tarefas` para aluno sem turma | Dependendo do estado do perfil, a query podia retornar tarefas sem filtro de turma. | Agora retorna 403 se aluno nao tem turma e filtra por `Tarefa.escola_id` e turma do aluno. |
| ALTO | `GET /api/tarefas` para responsavel sem vinculo/turma | Fluxo retornava lista vazia, mas nao falhava fechado para modulo interno. | Agora retorna 403 e so consulta escola/turma do aluno vinculado. |
| MEDIO | `GET /api/tarefas` de professor | Filtro dependia apenas das disciplinas associadas. | Agora tambem filtra `Tarefa.escola_id` pela escola do professor. |
| MEDIO | `GET /api/mural` para responsavel vinculado | Usava `current_user.escola_id` direto, bloqueando fluxo legitimo e mantendo regra inconsistente. | Agora usa `normalizar_escola_id_usuario()` e bloqueia sem aluno/turma. |
| MEDIO | Chat HTTP/WS para responsavel vinculado | Validacao de escola dependia de `user.escola_id`, nao da escola do aluno vinculado. | Agora usa `normalizar_escola_id_usuario(user)` e continua validando turma. |

Comportamento esperado por perfil:

- Admin: continua apenas em rotas globais/admin; nao foi transformado em diretor.
- Diretor/coordenador: continuam escopados por `escola_id` em rotas escolares.
- Professor: em tarefas/chat/mural so acessa escola vinculada e, quando aplicavel, disciplinas/turmas vinculadas.
- Aluno: em tarefas/mural precisa ter turma vinculada; nao usa `aluno_id` do frontend para ampliar acesso.
- Responsavel: em tarefas/mural/chat precisa ter aluno/turma vinculados; nao usa `aluno_id` do frontend.

Vulnerabilidades pendentes:

| severidade | item | motivo |
|---|---|---|
| MEDIO | Cobertura dinamica de autorizacao | Os testes atuais sao majoritariamente estaticos; faltam fixtures/API tests reais com duas escolas. |
| MEDIO | Helpers duplicados por router | Ha logica semelhante de escola/vinculo em varios routers; consolidar demais agora seria refatoracao maior. |
| MEDIO | Modo suporte | Continua fora do escopo da Fase 3. |
| BAIXO | Mensagens 403 variam por modulo | Nao afeta isolamento, mas pode ser padronizado em fase posterior. |

Validacoes desta fase:

| comando | resultado |
|---|---|
| `git status --short` | OK. Mostra alteracoes esperadas e `ATLAS_AUDIT_FULL_REPORT.md` untracked. |
| `git diff --stat` | OK. 11 arquivos rastreados alterados, 177 insercoes e 32 remocoes antes da atualizacao do relatorio; relatorio nao entra no stat por estar untracked. |
| `git diff --check` | OK. Sem erro de whitespace; apenas avisos LF/CRLF do Git no Windows. |
| `C:\Program Files\LibreOffice\program\python.exe -m compileall backend` | OK. Compilou `backend/routers/chat.py`, `backend/routers/mural.py` e `backend/routers/tarefas.py`; varreu backend sem erro. |
| `C:\Program Files\LibreOffice\program\python.exe -m unittest tests.security.test_phase4_security` | OK. 10 testes executados em 0.121s; resultado `OK`. |

Testes que nao puderam rodar:

- Nenhum teste solicitado ficou sem rodar nesta fase usando o Python do LibreOffice.

## 17. Atualizacao apos Fase 3.1  Varredura complementar de permissoes

Data da atualizacao: 2026-07-02

Routers auditados:

| router | classificacao | observacao |
|---|---|---|
| `admin.py` | OK | Rotas escolares derivam `escola_id` do diretor/coordenador e filtram alunos, turmas, usuarios e auditoria. |
| `admin_global.py` | OK | Rotas globais exigem `admin_only`; resets continuam protegidos por flag de seguranca. |
| `atlas_ai.py` | Corrigido | Configuracao bloqueada por escola agora usa escola normalizada do usuario/aluno/responsavel. |
| `auth.py` | OK | Fluxos de vinculo aluno/responsavel usam usuario atual e codigo; sessao admin da Fase 2 preservada. |
| `biblioteca.py` | Corrigido | Responsavel sem aluno/escola vinculada agora recebe 403 em emprestimos. |
| `calendario.py` | OK | Eventos filtram escola/turma; criacao/edicao valida turmas permitidas. |
| `chat.py` | OK | Corrigido na Fase 3; usa escola normalizada e valida turma. |
| `comunicados.py` | OK | Escola normalizada, segmentos/turma filtrados e upload/delete validam escola/autor. |
| `conquistas.py` | OK | `aluno_id` e recalculo validam aluno proprio, responsavel vinculado, professor/turma ou escola. |
| `contracts.py` | OK | Leads publicos sao entrada comercial; listagem/status exigem admin. |
| `coordenador.py` | OK | Rotas de coordenacao usam `_require_user_school()` e `_ensure_school_access()`. |
| `cronograma.py` | Corrigido | Escola agora vem de `normalizar_escola_id_usuario`; aluno/responsavel sao forçados para propria turma e sem turma recebem 403. |
| `diario.py` | Corrigido | Professor nao pode mais editar entrada de diario de disciplina de outro professor. |
| `documentos.py` | Corrigido | Aluno/responsavel sem vinculo escolar agora recebem 403 em listagem/solicitacao. |
| `frequencia.py` | OK | Frequencia/justificativas validam proprio aluno, responsavel vinculado, disciplina professor ou escola. |
| `laboratorios.py` | OK | Reservas filtram escola normalizada; turma/laboratorio/professor validados. |
| `mural.py` | OK | Corrigido na Fase 3; escola normalizada e aluno/responsavel sem turma recebem 403. |
| `notas.py` | OK | Notas/boletim validam proprio aluno, responsavel vinculado, professor/turma ou escola. |
| `push_notifications.py` | OK | Assinaturas vinculadas ao usuario autenticado; chave publica nao e dado escolar sensivel. |
| `ranking.py` | OK | Ranking valida turma por aluno, responsavel, professor ou escola. |
| `reunioes.py` | OK | Responsavel usa escola do aluno; staff usa escola propria; cancelamento valida dono/professor/escola. |
| `risco.py` | OK | Coordenador/diretor/professor usam escola propria; professor limitado a suas turmas. |
| `saude.py` | OK | Chamados de aluno/responsavel ficam no solicitante; gestores filtram por escola. |
| `suporte.py` | OK | Admin ve global; gestores veem escola; demais veem proprio ticket. |
| `tarefas.py` | OK | Corrigido na Fase 3; escola normalizada, aluno/responsavel por turma propria, professor por escola/disciplina. |
| `__init__.py` | Nao aplicavel | Sem endpoints. |

Routers corrigidos nesta fase:

| arquivo | vulnerabilidade corrigida |
|---|---|
| `backend/routers/diario.py` | Professor autenticado conseguia editar entrada de diario da mesma escola mesmo sem vinculo com a disciplina. |
| `backend/routers/cronograma.py` | Aluno/responsavel dependiam de `current_user.escola_id`; responsavel vinculado podia ficar fora da regra e aluno/responsavel sem turma nao falhavam fechado. |
| `backend/routers/documentos.py` | Aluno/responsavel sem vinculo recebiam lista vazia em vez de 403; solicitacao podia seguir para aluno sem escola. |
| `backend/routers/biblioteca.py` | Responsavel sem aluno/escola vinculada recebia lista vazia em emprestimos em vez de 403. |
| `backend/routers/atlas_ai.py` | Bloqueio por escola do ATLAS AI nao considerava escola derivada do aluno vinculado ao responsavel. |

Riscos restantes:

| severidade | item | motivo |
|---|---|---|
| MEDIO | Testes dinamicos multi-escola | Ainda faltam testes com banco/fixtures reais de duas escolas para exercitar 403/200 ponta a ponta. |
| MEDIO | Helpers duplicados | Varios routers implementam escopo de escola localmente; consolidar exigiria refatoracao fora do escopo. |
| MEDIO | Regras de produto finas por professor | Alguns modulos permitem coordenador/diretor por escola e professor por turma/disciplina; regras mais granulares devem ser validadas com produto. |
| BAIXO | Catalogos/publicos | `conquistas/catalogo`, `contracts/public` e `push/vapid-public-key` ficam publicos por desenho aparente; verificar manualmente se o produto quiser restringir. |

Testes executados:

| comando | resultado |
|---|---|
| `git status --short` | OK. Mostra alteracoes esperadas e `ATLAS_AUDIT_FULL_REPORT.md` untracked. |
| `git diff --stat` | OK. 16 arquivos rastreados alterados, 248 insercoes e 47 remocoes antes da atualizacao deste relatorio; relatorio nao entra no stat por estar untracked. |
| `git diff --check` | OK. Sem erro de whitespace; apenas avisos LF/CRLF do Git no Windows. |
| `C:\Program Files\LibreOffice\program\python.exe -m compileall backend` | OK. Compilou `atlas_ai.py`, `biblioteca.py`, `cronograma.py`, `diario.py` e `documentos.py`; varreu backend sem erro. |
| `C:\Program Files\LibreOffice\program\python.exe -m unittest tests.security.test_phase4_security` | OK. 11 testes executados em 0.162s; resultado `OK`. |

## 18. Atualizacao apos Fase 3.2  Testes dinamicos de autorizacao

Data da atualizacao: 2026-07-02

Arquivo de teste criado:

| arquivo | objetivo |
|---|---|
| `tests/security/test_phase32_authorization_dynamic.py` | Monta app FastAPI minimo com SQLite temporario, cria duas escolas e valida autorizacao real com `TestClient` quando as dependencias do backend estao instaladas. |

Fixtures criadas no teste dinamico:

- Escola A e Escola B.
- `admin_global`.
- `diretor_a`, `diretor_b`, `coordenador_a`.
- `professor_a`, `professor_b`.
- `aluno_a`, `aluno_b`, `aluno_sem_turma`.
- `responsavel_a`, `responsavel_b`, `responsavel_sem_vinculo`.
- Turmas, disciplinas, notas, tarefas, mural, documento, biblioteca, cronograma, diario e chat minimos.

Cenarios cobertos pelo teste dinamico:

| perfil/modulo | cenario 200 | cenario 403/isolamento |
|---|---|---|
| Admin | `admin` acessa `/api/admin-global/planos`. | `diretor_a` recebe 403 no mesmo endpoint global. |
| Diretor | `diretor_a` lista alunos da Escola A. | Lista nao contem `aluno_b` da Escola B. |
| Coordenador | `coordenador_a` lista alunos da Escola A. | Lista nao contem `aluno_b` da Escola B. |
| Professor/tarefas | `professor_a` lista tarefa da Escola A. | Lista nao contem tarefa da Escola B. |
| Professor/diario | N/A. | `professor_a` recebe 403 ao editar diario de `professor_b`. |
| Aluno/notas | `aluno_a` acessa boletim proprio. | `aluno_a` recebe 403 no boletim de `aluno_b`. |
| Aluno/tarefas | N/A. | `aluno_sem_turma` recebe 403 em `/api/tarefas`. |
| Responsavel/notas | `responsavel_a` acessa boletim de `aluno_a`. | `responsavel_a` recebe 403 no boletim de `aluno_b`. |
| Responsavel/aluno_id manual | `responsavel_a` chama `/api/notas?aluno_id=aluno_b`. | Resposta nao vaza `aluno_b`; fica limitada ao aluno vinculado. |
| Responsavel sem vinculo | N/A. | Recebe 403 em mural, documentos e biblioteca. |
| Chat | `aluno_a` acessa historico da propria turma. | `aluno_a` recebe 403 no historico da turma B. |
| Cronograma | `aluno_a` acessa cronograma da propria turma. | `aluno_a` recebe 403 na turma B. |
| Atlas AI | `responsavel_a` acessa endpoint simples autenticado. | Bloqueio por escola fica exercitado pela escola normalizada quando houver config. |

Modulos ainda sem teste dinamico dedicado:

- `comunicados`, `frequencia`, `justificativas`, `laboratorios`, `reunioes`, `risco`, `saude`, `suporte`, `contracts` e fluxos MFA/logout profundos.
- Eles seguem cobertos por auditoria estatica/compile, mas ainda precisam de fixtures dinamicas especificas se a fase de testes for ampliada.

Resultado local dos testes:

| comando | resultado |
|---|---|
| `C:\Program Files\LibreOffice\program\python.exe -m unittest tests.security.test_phase32_authorization_dynamic` | OK, mas `skipped=6`: o Python do LibreOffice nao tem `fastapi`/`sqlalchemy`. O teste esta pronto para rodar em ambiente com `backend/requirements.txt` instalado. |
| `C:\Program Files\LibreOffice\program\python.exe -m unittest tests.security.test_phase4_security` | OK. 11 testes executados em 0.158s. |
| `C:\Program Files\LibreOffice\program\python.exe -m compileall backend` | OK. |
| `git diff --check` | OK. Sem erro de whitespace; apenas avisos LF/CRLF do Git no Windows. |

Riscos restantes:

| severidade | item | motivo |
|---|---|---|
| MEDIO | Teste dinamico nao executou de fato neste interpretador | Falta instalar dependencias do backend (`fastapi`, `sqlalchemy`, etc.) no Python usado pelos testes. |
| MEDIO | Cobertura dinamica parcial | O teste cobre os modulos mais criticos, mas nao todos os routers escolares. |
| BAIXO | `git diff --stat` nao inclui arquivos untracked | `ATLAS_AUDIT_FULL_REPORT.md` e o novo teste aparecem em `git status`, mas nao entram no stat enquanto nao forem rastreados. |

Proximo passo:

- Rodar `tests.security.test_phase32_authorization_dynamic` em um Python com `backend/requirements.txt` instalado, ou criar uma `.venv` funcional para o repo.

## 19. Atualizacao apos Fase 3.2.1  Validacao real dos testes dinamicos

Data da atualizacao: 2026-07-02

Ambiente validado:

| item | resultado |
|---|---|
| Python usado | `C:\Program Files\LibreOffice\program\python.exe` |
| Versao | Python 3.12.13 |
| Pip | Disponivel: `pip 25.0.1` |
| `where python` | Nao encontrado no PATH. |
| `where py` | `C:\Windows\py.exe`. |
| `where pip` | Nao encontrado no PATH. |
| `.venv` | Existe, mas `fastapi` estava como namespace incompleto e diretorios em `site-packages` retornaram acesso negado no sandbox. |

Dependencias:

- As dependencias ja existentes em `.venv\Lib\site-packages` nao puderam ser usadas de forma confiavel: `fastapi` carregava sem `__init__.py` acessivel e sem `FastAPI`.
- O comando local sem permissao externa falhou por rede bloqueada: `WinError 10013`.
- Foi usado alvo local separado, sem instalacao global: `.test-deps\site-packages`.
- Comando usado para instalar: `C:\Program Files\LibreOffice\program\python.exe -m pip install -r backend\requirements.txt --target .test-deps\site-packages`.
- Imports reais confirmados com `PYTHONPATH="$PWD;$PWD\.test-deps\site-packages;$PWD\backend"`:
  - `fastapi` carregou de `.test-deps\site-packages\fastapi\__init__.py`, versao 0.139.0.
  - `sqlalchemy` carregou versao 2.0.51.

Teste dinamico:

| comando | resultado |
|---|---|
| `C:\Program Files\LibreOffice\program\python.exe -m unittest tests.security.test_phase32_authorization_dynamic` com `PYTHONPATH` apontando para `.test-deps\site-packages` | OK. 6 testes executados, 0 skips. |

Falhas encontradas antes do OK:

| tipo | arquivo | problema | correcao aplicada |
|---|---|---|---|
| Teste/fixture | `tests/security/test_phase32_authorization_dynamic.py` | `create_access_token` foi armazenado como atributo de classe e virou metodo bound, causando `got multiple values for argument expires_delta`. | Convertido para `staticmethod(create_access_token)`. |
| Teste/fixture | `tests/security/test_phase32_authorization_dynamic.py` | App de teste nao incluia `coordenador.router`, entao `/api/coordenador/alunos` retornava 404. | Incluido `coordenador.router` com prefixo `/api/coordenador`. |
| Teste/fixture | `tests/security/test_phase32_authorization_dynamic.py` | SQLite temporario podia ficar aberto no cleanup. | `TestClient` e engine sao fechados antes de limpar o diretorio temporario. |
| Backend real | `backend/models/models.py` | `GET /api/chat/historico/{turma_id}` acessava `m.usuario`, mas `ChatMensagem` nao tinha relacionamento `usuario`, causando 500. | Adicionado relacionamento ORM `usuario = relationship("Usuario")`, sem alteracao de schema. |

Validacoes executadas:

| comando | resultado |
|---|---|
| `C:\Program Files\LibreOffice\program\python.exe -m unittest tests.security.test_phase32_authorization_dynamic` | OK. 6 testes reais executados, sem skip. |
| `C:\Program Files\LibreOffice\program\python.exe -m unittest tests.security.test_phase4_security` | OK. 11 testes executados. |
| `C:\Program Files\LibreOffice\program\python.exe -m compileall backend` | OK. Backend compilado sem erro. |
| `git status --short` | OK. Mostra alteracoes esperadas e `.test-deps/` untracked. |
| `git diff --stat` | OK. Mostra alteracoes rastreadas; arquivos untracked nao entram no stat. |
| `git diff --check` | OK. Sem erro de whitespace; apenas avisos LF/CRLF do Git no Windows. |

Conclusao:

- Teste dinamico rodou de verdade? SIM.
- `fastapi` e `sqlalchemy` foram importados de verdade? SIM.
- Skips por falta de dependencia? NAO.
- Isolamento multi-escola tem teste dinamico real? SIM, cobrindo duas escolas, perfis principais e cenarios 200/403 em admin, diretor, coordenador, professor, aluno, responsavel, tarefas, notas, chat, cronograma, documentos, biblioteca e ATLAS AI.

Riscos restantes:

| severidade | item | motivo |
|---|---|---|
| MEDIO | `.test-deps/` untracked | Dependencias locais de teste foram instaladas dentro do repo para validar a suite; devem ficar fora do commit. |
| MEDIO | Cobertura dinamica parcial | Ainda faltam testes dinamicos dedicados para comunicados, frequencia, justificativas, laboratorios, reunioes, risco, saude, suporte e contratos. |
| BAIXO | Avisos de compatibilidade | FastAPI/Starlette e Pydantic exibem avisos de deprecacao, mas nao bloquearam os testes. |

Proximo passo recomendado:

- Adicionar `.test-deps/` a um ignore local ou limpar a pasta depois de validar o ambiente, sem commitar dependencias geradas.
