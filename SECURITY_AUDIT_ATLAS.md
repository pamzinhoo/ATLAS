# SECURITY_AUDIT_ATLAS

## Resumo executivo

- Estado geral da seguranca: o backend tem varios controles defensivos importantes ja implementados, incluindo bcrypt, JWT com tipo de token, refresh token com hash e rotacao, cookies HttpOnly, filtros de escola em boa parte das rotas, validacao de uploads privados e protecao de headers/CSRF. Ainda existem riscos relevantes em configuracao de ambiente, exposicao de codigos de vinculacao, revogacao incompleta de sessoes e validacoes inconsistentes.
- 5 maiores riscos encontrados:
  1. `DEV_MODE=True` como padrao e endpoint destrutivo condicionado a DEV_MODE podem expor docs/debug/reset se producao rodar com configuracao errada.
  2. Codigos de responsavel retornam em `/api/auth/me`, login/refresh/cadastro e ficam em `localStorage` quando "lembrar" e usado.
  3. Reset administrativo de senha, troca de escola e toggle de usuario nao revogam sessoes/refresh tokens existentes.
  4. Cadastro/vinculo de responsavel depende do codigo do aluno e marca `email_verificado=True`, com verificacao de email comentada.
  5. Validacao Pydantic e de payloads e irregular: varias rotas usam `dict`, `List[dict]` ou modelos sem `extra="forbid"`/limites.
- Areas mais frageis: configuracao de producao, ciclo de vida de sessao apos acoes administrativas, fluxo de responsavel/aluno, validacao de entrada em schemas antigos, logs/auditoria com dados pessoais ou payloads educacionais.

## Tabela de achados

| ID | Severidade | Area | Arquivo/Endpoint | Problema | Impacto | Prioridade |
|---|---|---|---|---|---|---|
| SEC-001 | Critica | Ambiente/Admin | `backend/config.py`, `/api/admin-global/sistema/reset-all-data` | Corrigido na Fase 1: docs/debug/reset destrutivo agora dependem de runtime local explicito | Reduz exposicao de superficie interna e risco de perda total de dados por config errada | P0 |
| SEC-002 | Alta | Auth/Responsavel | `/api/auth/me`, `/api/auth/login`, `/api/auth/refresh`, `frontend/assets/js/auth.js` | Corrigido na Fase 1: codigo so retorna para aluno pendente e nao e persistido no storage | Reduz vazamento por storage local, maquina compartilhada ou XSS futuro | P0 |
| SEC-003 | Alta | Sessoes | `/api/admin-global/usuarios/{id}/senha`, `/toggle`, `/escola` | Corrigido na Fase 1: `session_version` e revogacao de refresh em acoes criticas | Tokens antigos deixam de ser aceitos apos mudanca sensivel | P0 |
| SEC-004 | Alta | Responsavel | `/api/auth/cadastro`, `/responsavel/vincular` | Corrigido na Fase 1: responsavel novo nasce com `email_verificado=false` sem bloquear login basico | Sistema deixa de fingir verificacao de email; vinculo por codigo permanece | P0 |
| SEC-005 | Media | Debug/Auth | `/api/auth/debug-token` | Endpoint sem auth em `DEV_MODE` retorna claims e status de decode | Ajuda enumeracao/diagnostico indevido se DEV_MODE vazar | P1 |
| SEC-006 | Media | Banco/Concorrencia | `Responsavel.aluno_id`, cadastro/vinculo responsavel | Fase 3 adicionou auditoria segura de duplicados legados antes do indice unico | Deploy consegue detectar duplicados sem apagar dados; saneamento manual ainda e operacional | P1 |
| SEC-007 | Media | Validacao | `schemas.py`, `admin_global.py`, `push_notifications.py` | Fase 3 tipou `FrequenciaBatch.registros`; schemas sensiveis priorizados rejeitam extras | Reduz mass assignment e payloads malformados no batch de frequencia | P1 |
| SEC-008 | Media | Reservas | `/api/laboratorios/reservas` | Corrigido na Fase 2: `turma_id` e validado contra a escola e professor precisa vinculo com a turma | Bloqueia referencia cruzada entre escolas em reservas | P1 |
| SEC-009 | Media | MFA | `/api/auth/mfa/setup` | Fase 3 adicionou expiracao/limpeza do segredo pendente e senha obrigatoria no setup autenticado | Reduz janela de abuso do segredo pendente; segredo ainda aparece uma vez para provisionamento | P2 |
| SEC-010 | Media | Refresh Token | `/api/auth/refresh` | Fase 3 documentou contrato web/mobile: producao web cookie-only; mobile precisa fluxo dedicado | Evita body generico inseguro fora de dev local | P2 |
| SEC-011 | Baixa | Logs/Auditoria | `utils/security.py`, `notas.py`, `auth.py` | Fase 4 adicionou mascaramento para auditorias novas de auth/MFA/vinculo e eventos sensiveis | Reduz risco de tokens/codigos/segredos em auditoria; payloads academicos antigos seguem para fase futura | P3 |
| SEC-012 | Baixa | Push | `/api/push/subscribe` | Corrigido na Fase 3: limite por usuario, endpoint HTTPS, chaves limitadas, dedupe e unsubscribe proprio | Reduz abuso de armazenamento e payloads malformados | P3 |
| SEC-013 | Informativa | Uploads | `/uploads/fotos/*` | Fotos sao publicas por design | Confirmar se nunca armazenam arquivo privado ou documento | P3 |

## Achados detalhados

### SEC-001  DEV_MODE e reset destrutivo dependem de configuracao correta

- Severidade: Critica
- Area: Ambiente, Admin, Banco
- Arquivo(s): `backend/config.py`, `backend/main.py`, `backend/routers/admin_global.py`, `backend/.env.example`
- Endpoint(s): `/docs`, `/openapi.json`, `/api/auth/debug-token`, `/api/admin-global/sistema/reset-all-data`
- Trecho/funcao relacionada: `Settings.DEV_MODE=True` em `backend/config.py:36`; docs condicionais em `backend/main.py:202-204`; reset em `backend/routers/admin_global.py:1477-1481`; `.env.example` com `DEV_MODE=True`, `COOKIE_SECURE=False` em `backend/.env.example:26-38`.
- Problema: o projeto tenta falhar fechado em Render/producao, mas a configuracao padrao ainda e de desenvolvimento. Se uma implantacao fora dos sinais `RENDER*` subir com `DEV_MODE=True`, docs, debug e acoes destrutivas ficam mais perto da superficie de producao.
- Impacto: exposicao de schema interno, debug de token e, para admin autenticado, limpeza total do banco.
- Quem poderia abusar: atacante com credencial admin; usuario interno; atacante que consiga operar em ambiente exposto com DEV_MODE ativo.
- Como confirmar de forma segura: em ambiente local, verificar `GET /docs` e `GET /api/auth/debug-token`; confirmar variaveis efetivas em deploy sem chamar o reset.
- Correcao recomendada: padrao seguro (`DEV_MODE=False`) para ambientes nao locais, exigir variavel explicita separada para endpoints destrutivos, remover `reset-all-data` de builds de producao ou proteger com allowlist operacional e confirmacao out-of-band.
- Status Fase 1: Corrigido na Fase 1.
- Status antes/depois: antes, `DEV_MODE=True` bastava para docs/debug e reset destrutivo; depois, docs/debug exigem runtime local e reset destrutivo exige runtime local + `ENABLE_DANGEROUS_ADMIN_ACTIONS=true`.
- Arquivos alterados: `backend/config.py`, `backend/main.py`, `backend/middleware/security.py`, `backend/routers/admin_global.py`, `backend/seed.py`, `backend/.env.example`.
- Como validar: em configuracao local (`BACKEND_URL`/`FRONTEND_URL` localhost), docs/debug aparecem; em URL nao local ou deploy, `/docs`, `/openapi.json` e `/api/auth/debug-token` nao ficam expostos. Tentar reset sem `ENABLE_DANGEROUS_ADMIN_ACTIONS=true` deve retornar 403.
- Risco residual: `DEV_MODE` continua `True` por padrao para preservar desenvolvimento local; a protecao efetiva agora depende da deteccao de runtime local e das validacoes de segredo/URL em ambiente nao local.
- Risco de quebrar funcionalidade ao corrigir: medio; pode afetar fluxo de desenvolvimento se nao houver `.env` local claro.

### SEC-002  Codigo de responsavel e exposto e persistido no frontend

- Severidade: Alta
- Area: Autenticacao, Responsavel, Frontend
- Arquivo(s): `backend/routers/auth.py`, `backend/utils/security.py`, `frontend/assets/js/auth.js`, `frontend/assets/js/app.js`
- Endpoint(s): `/api/auth/login`, `/api/auth/refresh`, `/api/auth/me`, `/api/auth/cadastro`
- Trecho/funcao relacionada: retornos `codigo_responsavel`/`access_token_responsavel` em `backend/routers/auth.py:921-928`, `1187-1193`, `1221-1231`; status com token em `backend/utils/security.py:439`; persistencia em `frontend/assets/js/auth.js:36`, `46`, `54`, `136`, `146`, `156`; copia no gate em `frontend/assets/js/app.js:2301`.
- Problema: o codigo que autoriza o vinculo de responsavel ao aluno volta em respostas autenticadas e pode ficar em `localStorage` se o usuario marcou lembrar.
- Impacto: quem obtiver esse valor pode tentar criar/vincular uma conta de responsavel ao aluno, expondo notas, frequencia, tarefas, documentos e comunicados do aluno.
- Quem poderia abusar: usuario com acesso ao navegador do aluno, extensao maliciosa, XSS futuro ou pessoa com acesso fisico ao dispositivo.
- Como confirmar de forma segura: logar como aluno em ambiente local, chamar `/api/auth/me` e inspecionar `localStorage.atlas_user`; nao usar o codigo para vincular uma conta real.
- Correcao recomendada: tratar codigo de responsavel como segredo de uso pontual; nao persistir em `localStorage`; retornar apenas quando a tela de gate precisa exibir; considerar rotacao/revogacao do codigo apos vinculo e expiracao/escopo.
- Status Fase 1: Corrigido na Fase 1.
- Status antes/depois: antes, login/me/refresh retornavam `codigo_responsavel` para qualquer aluno e o frontend persistia em `atlas_user`; depois, o backend retorna o codigo apenas para aluno com `access_status=pending_responsible`, e o frontend remove `codigo_responsavel`/`access_token_responsavel` antes de gravar storage.
- Arquivos alterados: `backend/routers/auth.py`, `frontend/assets/js/auth.js`, `frontend/assets/js/app.js`.
- Como validar: logar como aluno sem responsavel e confirmar que a tela de gate ainda mostra o codigo; inspecionar `localStorage.atlas_user` e `sessionStorage.atlas_user` e confirmar ausencia de `codigo_responsavel`/`access_token_responsavel`; logar como aluno ja vinculado e confirmar que `/api/auth/me` retorna esses campos como `null`.
- Risco residual: o codigo ainda precisa ser exibido ao aluno pendente para manter a funcionalidade de vinculo; rotacao/expiracao do codigo apos exibicao ou vinculo fica para fase posterior.
- Risco de quebrar funcionalidade ao corrigir: medio; o gate de aluno pendente usa esse valor.

### SEC-003  Acoes administrativas sensiveis nao revogam sessoes

- Severidade: Alta
- Area: Auth, Admin Global, Sessoes
- Arquivo(s): `backend/routers/admin_global.py`, `backend/routers/auth.py`
- Endpoint(s): `/api/admin-global/usuarios/{user_id}/senha`, `/api/admin-global/usuarios/{user_id}/toggle`, `/api/admin-global/usuarios/{user_id}/escola`
- Trecho/funcao relacionada: `reset_senha` em `backend/routers/admin_global.py:1026`; `toggle_usuario` em `backend/routers/admin_global.py:1013`; `atribuir_escola` em `backend/routers/admin_global.py:1044`; contraste positivo: password reset self-service revoga refresh em `backend/routers/auth.py:1827`.
- Problema: reset de senha administrativo altera `senha_hash`, mas nao revoga refresh tokens ativos. Toggle/desativacao bloqueia refresh futuro por `user.ativo`, mas access tokens ja emitidos seguem validos ate expirar. Troca de escola tambem deixa access/refresh tokens antigos carregando claims antigas.
- Impacto: usuario comprometido pode manter acesso temporario; apos reset de senha, dispositivos antigos podem renovar sessao se refresh token ainda estiver valido.
- Quem poderia abusar: usuario cujo dispositivo/token ja estava comprometido antes da acao administrativa.
- Como confirmar de forma segura: em staging, logar como usuario comum, manter sessao, resetar senha via admin e tentar `/api/auth/refresh`; observar se renova.
- Correcao recomendada: revogar todos os `RefreshToken` do usuario em reset, toggle, troca de escola/perfil e outras mudancas de autorizacao; opcionalmente usar `token_version`/`session_version` para invalidar access tokens antes do `exp`.
- Status Fase 1: Corrigido na Fase 1.
- Status antes/depois: antes, acoes administrativas alteravam senha/ativo/escola sem invalidar sessoes existentes; depois, `session_version` entra no JWT e e incrementado junto com revogacao dos refresh tokens em reset de senha, toggle/desativacao e mudanca de escola.
- Arquivos alterados: `backend/models/models.py`, `backend/main.py`, `backend/utils/security.py`, `backend/routers/auth.py`, `backend/routers/admin_global.py`, `backend/routers/admin.py`.
- Como validar: logar como usuario, salvar access/refresh, executar reset de senha ou desativacao pelo admin/diretor e tentar `/api/auth/me` e `/api/auth/refresh` com tokens antigos; ambos devem falhar. Repetir com troca de escola pelo admin global.
- Risco residual: a coluna `session_version` e adicionada por migracao aditiva automatica; ambientes que nao executem `backend/main.py` antes de usar rotas precisam aplicar a mesma coluna.
- Risco de quebrar funcionalidade ao corrigir: baixo a medio; usuarios afetados terao que logar novamente.

### SEC-004  Verificacao de email do responsavel esta desativada

- Severidade: Alta
- Area: Responsavel, Cadastro, LGPD
- Arquivo(s): `backend/routers/auth.py`, `backend/utils/security.py`
- Endpoint(s): `/api/auth/cadastro`, `/api/auth/responsavel/vincular`
- Trecho/funcao relacionada: bloco de verificacao comentado e `user.email_verificado = True` em `backend/routers/auth.py:873-888`; exigencia em `vincular_responsavel` em `backend/routers/auth.py:1331`; check comentado em `backend/utils/security.py:446`.
- Problema: o endpoint exige `email_verificado`, mas o cadastro marca responsavel como verificado sem prova efetiva de posse do email.
- Impacto: se o codigo do aluno vazar, uma conta de responsavel pode ser criada com email nao comprovado e acessar dados do aluno.
- Quem poderia abusar: qualquer pessoa com o codigo de responsavel do aluno.
- Como confirmar de forma segura: cadastrar responsavel em ambiente local com codigo de teste e email controlado; verificar que a conta nasce com `email_verificado=True` sem clicar em email.
- Correcao recomendada: reativar fluxo de token por email para responsavel antes do vinculo, ou exigir aprovacao da escola/secretaria para vinculo; manter resposta generica para evitar enumeracao.
- Status Fase 1: Corrigido na Fase 1.
- Status antes/depois: antes, cadastro de responsavel setava `email_verificado=True` sem envio/confirmacao; depois, responsavel criado por cadastro nasce com `email_verificado=false`. Como o sistema ainda nao exige verificacao para login basico, o vinculo por codigo continua funcionando sem simular verificacao.
- Arquivos alterados: `backend/routers/auth.py`.
- Como validar: cadastrar responsavel com codigo de aluno em ambiente local e consultar `/api/auth/me`; `email_verificado` deve ser `false`, login basico deve funcionar e o responsavel deve continuar vinculado ao aluno informado.
- Risco residual: ainda nao ha fluxo obrigatorio de confirmacao de email antes do vinculo; a mitigacao desta fase remove a falsa verificacao, mas aprovacao/confirmacao real fica pendente.
- Risco de quebrar funcionalidade ao corrigir: medio; depende de SMTP/configuracao e fluxo operacional das escolas.

### SEC-005  Endpoint de debug de token exposto em DEV_MODE

- Severidade: Media
- Area: Autenticacao, Diagnostico
- Arquivo(s): `backend/routers/auth.py`
- Endpoint(s): `/api/auth/debug-token`
- Trecho/funcao relacionada: `debug_token` em `backend/routers/auth.py:1240-1276`.
- Problema: sem autenticacao, quando `DEV_MODE` esta ativo, retorna presenca de cookie/header, algoritmo, tipo, `sub`, expiracao, resultado de decode e existencia de usuario.
- Impacto: facilita diagnostico indevido e confirmacao de validade de tokens/usuarios em ambiente exposto.
- Quem poderia abusar: qualquer visitante se uma instancia com DEV_MODE ativo estiver acessivel.
- Como confirmar de forma segura: chamar o endpoint localmente sem token e com um token de teste; validar que os campos sao retornados.
- Correcao recomendada: remover da build, exigir admin autenticado ou permitir apenas localhost; nunca habilitar em ambiente compartilhado.
- Risco de quebrar funcionalidade ao corrigir: baixo; e recurso de diagnostico.

### SEC-006  Unicidade de responsavel por aluno nao e garantida no banco

- Severidade: Media
- Area: Banco, Responsavel, Integridade
- Arquivo(s): `backend/models/models.py`, `backend/routers/auth.py`
- Endpoint(s): `/api/auth/cadastro`, `/api/auth/responsavel/vincular`
- Trecho/funcao relacionada: `Responsavel.aluno_id` sem unique em `backend/models/models.py:196-200`; checks por query em `backend/routers/auth.py:864` e `1339`.
- Problema: a regra "um responsavel por aluno" e aplicada em nivel de aplicacao, sem constraint transacional. Requisicoes concorrentes podem passar no check antes do commit.
- Impacto: multiplos responsaveis podem acessar os dados do mesmo aluno contra a regra implementada.
- Quem poderia abusar: usuarios que tenham o mesmo codigo e tentem vincular em paralelo; tambem pode ocorrer por falha operacional.
- Como confirmar de forma segura: em banco de teste, simular duas transacoes concorrentes com o mesmo `codigo_responsavel` e observar se ambas conseguem inserir/atualizar antes de uma constraint bloquear.
- Correcao recomendada: adicionar constraint unica parcial/estrategia equivalente para `responsaveis.aluno_id` quando nao nulo, ou formalizar suporte a multiplos responsaveis e ajustar regras.
- Status Fase 2: Corrigido para a regra atual de 1 responsavel por aluno.
- Status antes/depois: antes, cadastro e `/responsavel/vincular` faziam apenas consulta antes do commit; depois, ambos usam busca com lock, helper unico de vinculo, rodam `flush()` antes do commit, convertem `IntegrityError` em `409`, limpam `aluno.codigo_responsavel` apos o uso e o modelo/migracao criam `uq_responsaveis_aluno_id` quando nao ha duplicados legados.
- Arquivos alterados: `backend/models/models.py`, `backend/main.py`, `backend/routers/auth.py`.
- Status Fase 3: Mitigacao operacional adicionada.
- Status antes/depois Fase 3: antes, a migracao pulava o indice unico se houvesse duplicados, mas nao havia ferramenta dedicada para listar os registros; depois, `tools/audit_responsavel_duplicates.py` lista `aluno_id`, responsaveis e e-mails duplicados sem alterar dados e retorna exit code 1 quando encontra conflito.
- Arquivos alterados na Fase 3: `tools/audit_responsavel_duplicates.py`.
- Como corrigir manualmente: rodar o script em staging/producao com a `DATABASE_URL` correta, revisar cada aluno duplicado com a escola, decidir qual responsavel permanece vinculado, desvincular/regularizar os demais por processo administrativo e so entao aplicar/confirmar o indice unico.
- Como validar: tentar cadastrar/vincular dois responsaveis com o mesmo codigo; o segundo deve receber `409`. Conferir que aluno ja vinculado nao recebe novo codigo em login e que o banco possui indice unico quando nao ha duplicados.
- Risco residual: se o banco existente ja tiver alunos com mais de um responsavel, a migracao ainda pula o indice unico para nao derrubar deploy; esses registros precisam ser saneados manualmente antes da constraint.
- Risco de quebrar funcionalidade ao corrigir: medio; bancos existentes podem ter duplicados que precisam ser reconciliados.

### SEC-007  Validacao de entrada inconsistente em schemas e rotas antigas

- Severidade: Media
- Area: Validacao, Mass assignment, Robustez
- Arquivo(s): `backend/schemas/schemas.py`, `backend/routers/admin_global.py`, `backend/routers/push_notifications.py`
- Endpoint(s): varios, incluindo `/api/admin-global/*`, `/api/frequencia/batch`, `/api/push/subscribe`
- Trecho/funcao relacionada: modelos sem `extra="forbid"` como `LoginRequest` e `CadastroRequest` em `backend/schemas/schemas.py:8-20`; modelos escolares sem limites em `AlunoCreate`, `NotaBase`, `FrequenciaBatch`, `ComunicadoCreate`, `LivroCreate`, `ReservaCreate`, `EventoCreate`, `JustificativaCreate`, `CronogramaAulaItem` em `backend/schemas/schemas.py:251-556`; varios modelos novos ja usam `ConfigDict(extra="forbid")` em `backend/schemas/schemas.py:118-205`; `SubscriptionBody` simples em `backend/routers/push_notifications.py:11-13`; rotas admin com `body: dict` em `admin_global.py`.
- Problema: algumas fronteiras aceitam campos extras, strings sem limite, listas de dict sem schema interno ou dict livre. Ha validacoes manuais em varias rotas, mas nao uniformes.
- Impacto: payloads inesperados podem gerar comportamento inconsistente, consumo de recurso, dados malformados ou bypass de validacoes futuras.
- Quem poderia abusar: qualquer perfil autenticado nos endpoints correspondentes; publico nos endpoints publicos de contrato ja esta melhor protegido.
- Como confirmar de forma segura: enviar em staging campos extras inocuos e strings grandes dentro dos limites do servidor, verificando se sao aceitos ou descartados silenciosamente.
- Correcao recomendada: migrar schemas de borda para `ConfigDict(extra="forbid")`, `Field(min_length/max_length)`, enums para status/perfil/tipo, modelos tipados para batch e substituir `body: dict` por schemas.
- Status Fase 1: Parcialmente corrigido na Fase 1 para o recorte sensivel de autorizacao/mass assignment.
- Status antes/depois: antes, auth aceitava campos extras e `/admin-global/usuarios/{id}/escola` usava `body: dict`; depois, `LoginRequest`, `CadastroRequest`, `RefreshRequest`, `UsuarioUpdate` e `AtribuirEscolaRequest` usam `extra="forbid"`, e atribuicao de escola usa schema tipado. Criacao admin de aluno agora valida que `turma_id` pertence a `escola_id` informada.
- Arquivos alterados: `backend/schemas/schemas.py`, `backend/routers/admin_global.py`, `backend/routers/admin.py`.
- Status Fase 2: Parcialmente ampliado para MFA, reset/magic link, suporte, aluno, notas, frequencia, laboratorios/reservas e push subscriptions.
- Status antes/depois Fase 2: antes, esses modelos aceitavam campos extras ou strings sem limite; depois, usam `ConfigDict(extra="forbid")` e limites basicos com `Field(...)` nos payloads de entrada priorizados.
- Arquivos alterados na Fase 2: `backend/schemas/schemas.py`, `backend/routers/push_notifications.py`.
- Status Fase 3: Ampliado para batch de frequencia.
- Status antes/depois Fase 3: antes, `FrequenciaBatch.registros` era `List[dict]` e a rota acessava `reg["aluno_id"]`/`reg.get(...)`; depois, `FrequenciaBatchRegistro` tipa `aluno_id`, `presente`, `justificado` e `observacao`, rejeita extras e limita tamanho/lista.
- Arquivos alterados na Fase 3: `backend/schemas/schemas.py`, `backend/routers/frequencia.py`.
- Como validar: enviar campos extras como `perfil`, `escola_id`, `ativo`, `email_verificado` em login/cadastro/refresh e confirmar 422; enviar campo extra na atribuicao de escola e confirmar 422; criar aluno admin com `turma_id` de outra escola e confirmar 403.
- Risco residual: ainda faltam enums/validacoes mais estritas em outros schemas antigos fora do recorte de frequencia/push/auth.
- Risco de quebrar funcionalidade ao corrigir: medio; frontend pode estar enviando campos extras que hoje sao ignorados.

### SEC-008  Reserva aceita `turma_id` sem validar pertencimento

- Severidade: Media
- Area: Multi-escola, Reservas
- Arquivo(s): `backend/routers/laboratorios.py`, `backend/schemas/schemas.py`
- Endpoint(s): `/api/laboratorios/reservas`
- Trecho/funcao relacionada: `ReservaCreate.turma_id` em `backend/schemas/schemas.py:501`; `create_reserva` grava `Reserva(**body.model_dump())` em `backend/routers/laboratorios.py:124-153`.
- Problema: a rota valida laboratorio/escola e conflito, mas nao valida se `body.turma_id` pertence a escola do usuario.
- Impacto: reserva pode ficar associada a turma de outra escola, criando referencia cruzada e relatorios incorretos.
- Quem poderia abusar: professor, coordenador ou diretor autenticado que envie `turma_id` manualmente.
- Como confirmar de forma segura: em staging com duas escolas, criar reserva usando laboratorio permitido e `turma_id` de outra escola; verificar se grava.
- Correcao recomendada: quando `turma_id` vier no body, buscar `Turma` ativa e exigir `Turma.escola_id == escola_id`; para professor, opcionalmente exigir vinculo com a turma.
- Status Fase 2: Corrigido.
- Status antes/depois: antes, `Reserva(**body.model_dump())` gravava qualquer `turma_id`; depois, a rota busca `Turma` ativa, exige `Turma.escola_id == escola_id` e, para professor, exige disciplina ativa vinculada a mesma turma.
- Arquivos alterados: `backend/routers/laboratorios.py`, `backend/schemas/schemas.py`.
- Como validar: criar reserva com laboratorio da escola correta e `turma_id` de outra escola deve retornar `403`; professor sem disciplina na turma tambem deve receber `403`.
- Risco de quebrar funcionalidade ao corrigir: baixo; apenas bloqueia referencias invalidas.

### SEC-009  Setup MFA retorna segredo TOTP bruto

- Severidade: Media
- Area: MFA, Segredos
- Arquivo(s): `backend/routers/auth.py`, `frontend/assets/js/app.js`
- Endpoint(s): `/api/auth/mfa/setup`
- Trecho/funcao relacionada: retorno `"secret": secret` em `backend/routers/auth.py:1527-1541`; exibicao no frontend em `frontend/assets/js/app.js:818-837`.
- Problema: durante setup, o segredo TOTP bruto e retornado e exibido. Isso e comum para provisionamento, mas aumenta impacto se a sessao estiver aberta em maquina compartilhada ou se houver XSS.
- Impacto: atacante com acesso ao segredo pode configurar o mesmo segundo fator antes da confirmacao.
- Quem poderia abusar: pessoa com acesso ao navegador durante setup ou codigo malicioso no frontend.
- Como confirmar de forma segura: iniciar setup MFA em conta de teste e verificar que a chave aparece no campo `mfa-setup-secret`.
- Correcao recomendada: retornar QR/secret apenas uma vez, limpar segredo pendente apos timeout, exigir senha para setup quando ja autenticado e registrar auditoria com IP; nunca armazenar no frontend.
- Status Fase 2: Corrigido parcialmente.
- Status antes/depois: antes, o segredo ficava em `usuarios.mfa_secret_enc` ainda com `mfa_enabled=false`; depois, setup grava em `mfa_pending_secret_enc`, confirmacao valida TOTP antes de mover para `mfa_secret_enc`, falhas entram no rate limit de MFA e ativacao/desativacao invalida sessoes antigas emitindo novos cookies para a sessao atual.
- Arquivos alterados: `backend/models/models.py`, `backend/main.py`, `backend/routers/auth.py`, `backend/schemas/schemas.py`.
- Status Fase 3: Endurecido.
- Status antes/depois Fase 3: antes, o segredo pendente nao tinha timestamp, podia ficar salvo indefinidamente e setup autenticado nao exigia senha; depois, `mfa_pending_created_at` registra criacao, setup/confirm limpam segredo expirado em 15 minutos, setup autenticado exige senha atual e `/mfa/setup/cancel` permite limpar pendencia.
- Arquivos alterados na Fase 3: `backend/models/models.py`, `backend/main.py`, `backend/routers/auth.py`, `backend/schemas/schemas.py`, `frontend/assets/js/api.js`.
- Como validar: iniciar setup e enviar TOTP invalido deve manter `mfa_enabled=false`; enviar TOTP valido deve ativar MFA, limpar `mfa_pending_secret_enc` e retornar backup codes; desativar MFA deve exigir senha + TOTP.
- Risco residual: o segredo TOTP ainda e retornado uma vez em texto para provisionamento do app autenticador; reduzir para QR-only ou exibicao one-time mais controlada fica para fase futura.
- Risco de quebrar funcionalidade ao corrigir: baixo a medio; usuarios ainda precisam conseguir configurar app autenticador.

### SEC-010  Refresh token tambem pode ser enviado no body

- Severidade: Media
- Area: JWT, Cookies
- Arquivo(s): `backend/routers/auth.py`, `backend/schemas/schemas.py`, `frontend/assets/js/api.js`
- Endpoint(s): `/api/auth/refresh`
- Trecho/funcao relacionada: `RefreshRequest.refresh_token` em `backend/schemas/schemas.py:36`; leitura de body ou cookie em `backend/routers/auth.py:1076-1083`; frontend usa cookie em `frontend/assets/js/api.js:91-113`.
- Problema: o backend aceita refresh token em JSON alem do cookie HttpOnly. O frontend atual nao precisa disso, mas a API permite um padrao menos seguro.
- Impacto: clientes podem armazenar refresh token em JS/local storage por conveniencia, aumentando impacto de XSS.
- Quem poderia abusar: atacante que consiga induzir implementacao cliente insegura ou explorar XSS em cliente que guardou refresh fora do cookie.
- Como confirmar de forma segura: em ambiente local, chamar refresh com cookie e depois com body usando token de teste; confirmar ambos aceitos.
- Correcao recomendada: aceitar refresh somente pelo cookie HttpOnly para o frontend web; se houver cliente nativo, separar endpoint/fluxo com armazenamento seguro e escopo explicito.
- Status Fase 2: Corrigido com compatibilidade local.
- Status antes/depois: antes, `/api/auth/refresh` aceitava token no body em qualquer ambiente; depois, body e rejeitado fora de `settings.local_dev_runtime()`, e o fallback local gera auditoria `refresh_body_dev_fallback`.
- Arquivos alterados: `backend/routers/auth.py`, `backend/schemas/schemas.py`.
- Status Fase 3: Decisao documentada.
- Status antes/depois Fase 3: antes, o relatorio principal citava risco mobile mas nao havia contrato documentado fora dele; depois, `docs/security-audit.md` define web producao cookie-only, body apenas em dev local e mobile/Capacitor como fluxo dedicado futuro, sem aceitar body generico.
- Arquivos alterados na Fase 3: `docs/security-audit.md`.
- Como validar: em producao/staging nao local, refresh com body e sem cookie deve retornar `401`; refresh via cookie continua funcionando.
- Risco residual: se o app Capacitor depender de body em producao, precisa de fluxo proprio com armazenamento seguro antes de remover o fallback local.
- Risco de quebrar funcionalidade ao corrigir: medio se houver cliente mobile usando body em ambiente nao local.

### SEC-011  Logs e auditoria podem carregar dados pessoais/academicos

- Severidade: Baixa
- Area: Logs, Auditoria, LGPD
- Arquivo(s): `backend/utils/security.py`, `backend/routers/notas.py`, `backend/routers/auth.py`, `backend/routers/laboratorios.py`, `backend/routers/push_notifications.py`
- Endpoint(s): Auth e notas
- Trecho/funcao relacionada: logs de refresh/decode com metadados em `backend/utils/security.py:242` e `252`; auditoria de notas com `dados_novos=body.model_dump()` em `backend/routers/notas.py:165` e `193`.
- Problema: nao ha tokens brutos nos logs, mas ha hash curto/claims nao verificadas e payloads academicos completos em auditoria.
- Impacto: operadores de log/banco podem acessar dados educacionais; logs podem facilitar correlacao de sessoes.
- Quem poderia abusar: pessoa com acesso a logs, banco de auditoria ou observabilidade.
- Como confirmar de forma segura: gerar login/refresh e lancamento de nota em ambiente local; revisar logs e tabela `auditoria` sem imprimir dados reais de producao.
- Correcao recomendada: reduzir logs JWT para evento + hash curto somente em debug controlado; classificar campos de auditoria, mascarar/minimizar dados pessoais e definir retencao.
- Status Fase 4: Parcialmente corrigido no recorte de eventos sensiveis novos.
- Status antes/depois Fase 4: antes, `_audit` gravava `dados_novos` sem filtro comum; depois, `_safe_audit_payload()` mascara tokens, segredos, codigos, senhas, chaves push e e-mails em auditorias novas. Foram adicionados eventos para login falho, refresh rejeitado por body/inativo/session_version, setup MFA iniciado/expirado/falho, falha de vinculo responsavel e rejeicoes cross-school em reservas.
- Arquivos alterados na Fase 4: `backend/routers/auth.py`, `backend/routers/laboratorios.py`, `backend/routers/push_notifications.py`, `backend/middleware/security.py`.
- Como validar: revisar os eventos em auditoria e confirmar ausencia de senha, refresh/access token, segredo MFA, codigo completo de responsavel e chaves push completas.
- Risco residual: auditorias antigas de notas e outros payloads academicos ainda podem conter dados completos; precisa politica de minimizacao/retencao mais ampla.
- Risco de quebrar funcionalidade ao corrigir: baixo; pode reduzir diagnostico se nao houver logs alternativos.

### SEC-012  Push subscription sem limites de tamanho/formato

- Severidade: Baixa
- Area: Validacao, Push
- Arquivo(s): `backend/routers/push_notifications.py`
- Endpoint(s): `/api/push/subscribe`, `/api/push/unsubscribe`
- Trecho/funcao relacionada: `SubscriptionBody` em `backend/routers/push_notifications.py:11-13`; grava direta em `backend/routers/push_notifications.py:16-37`.
- Problema: `endpoint`, `p256dh` e `auth_key` sao strings sem tamanho maximo, formato ou esquema permitido.
- Impacto: armazenamento de dados malformados/grandes e possivel falha futura no envio de push.
- Quem poderia abusar: qualquer usuario autenticado.
- Como confirmar de forma segura: enviar valores longos em staging e verificar que sao persistidos.
- Correcao recomendada: adicionar `Field(max_length=...)`, validar endpoint `https://`, limitar quantidade de subscriptions por usuario e remover entradas antigas.
- Status Fase 2: Corrigido parcialmente com `extra="forbid"` e limites basicos.
- Status Fase 3: Corrigido no recorte atual.
- Status antes/depois Fase 3: antes, usuario autenticado podia criar muitas subscriptions e endpoint nao era validado como URL HTTPS; depois, a rota limita a 5 subscriptions por usuario, atualiza endpoint existente, valida `https://`, limita tamanhos, audita criacao/atualizacao/remocao e unsubscribe remove apenas subscription do proprio usuario.
- Arquivos alterados: `backend/routers/push_notifications.py`.
- Como validar: enviar endpoint `http://...` deve retornar 400; enviar sexta subscription para o mesmo usuario deve retornar 409; unsubscribe de endpoint inexistente/proprio retorna `deleted=false` sem afetar outros usuarios.
- Risco residual: nao ha validacao criptografica das chaves Web Push; formato base64url mais estrito pode ser adicionado em fase futura.
- Risco de quebrar funcionalidade ao corrigir: baixo.

### SEC-013  Uploads de fotos sao publicos

- Severidade: Informativa
- Area: Arquivos, Privacidade
- Arquivo(s): `backend/main.py`
- Endpoint(s): `/uploads/fotos/{file_path:path}`
- Trecho/funcao relacionada: `PUBLIC_UPLOAD_DIRS = {"fotos"}` em `backend/main.py:222`; `public_foto_upload` em `backend/main.py:382-383`.
- Problema: fotos sao servidas sem autenticacao. Pode ser aceitavel para avatar/logo, mas deve ser decisao explicita.
- Impacto: se arquivo sensivel for salvo em `uploads/fotos`, ficara publico.
- Quem poderia abusar: qualquer visitante com URL do arquivo.
- Como confirmar de forma segura: acessar uma foto de teste sem cookie; nao usar arquivos reais.
- Correcao recomendada: manter `fotos` apenas para avatar/logo publico, separar fotos privadas em outro prefixo com autorizacao e documentar regra de armazenamento.
- Risco de quebrar funcionalidade ao corrigir: baixo se mantido contrato atual.

## Checklist revisado

- Autenticacao: revisado. Pontos fortes: bcrypt, JWT tipado, refresh com hash/rotacao, MFA obrigatorio para admin. Fase 1 corrigiu debug local-only e invalidacao por `session_version`; risco residual: body refresh e setup MFA seguem para fases posteriores.
- Autorizacao: revisado. Rotas principais validam perfil no backend. Admin global separado de diretor/coordenador. Riscos pontuais em ciclo de sessao e integridade de `turma_id` em reserva.
- Multi-escola: revisado. Notas, frequencia, documentos, biblioteca, tarefas, mural, diario, cronograma, ranking, risco e comunicados tem filtros relevantes por escola/turma. Risco confirmado em `laboratorios.reservas.turma_id`.
- IDOR: revisado. Muitos endpoints validam ID contra escola/dono. Riscos residuais: `turma_id` em reserva e fluxo de responsavel por codigo.
- Validacao: revisado. Fase 1 endureceu schemas sensiveis de auth/admin e atribuicao de escola; schemas antigos de batches/push/modulos escolares ainda frouxos.
- Uploads: revisado. Comunicados, tarefas, mural e documentos validam extensao/MIME/tamanho/magic bytes. Fotos publicas exigem classificacao clara.
- Cookies: revisado. Auth cookies usam HttpOnly, Secure/SameSite derivados de settings. `.env.example` local usa `COOKIE_SECURE=False`; producao depende de config correta.
- CORS: revisado. `allow_credentials=True`; origens de desenvolvimento agora dependem de runtime local, nao apenas `DEV_MODE`.
- Logs: revisado. Auditoria existe para login, refresh, logout, reset, suporte e acoes escolares, mas pode minimizar melhor dados.
- Dados sensiveis: revisado. Senha hash nao aparece em responses observadas. Codigo de responsavel e dados educacionais em auditoria merecem reducao.
- Frontend guards: revisado. Guards sao visuais, mas backend cobre rotas principais. Fase 1 removeu persistencia do codigo de responsavel no storage.
- Banco de dados: revisado. ORM majoritario; SQL cru concentrado em migracoes internas. Falta constraint para regra de responsavel unico.

## Validacao da Fase 1

- Testes executados: `node test_login_flow.js` passou.
- Testes tentados e nao concluidos: `python -m py_compile ...` e `py -m py_compile ...` nao rodaram porque nao ha Python instalado/disponivel no PATH/launcher neste ambiente; `node --test tests/config-api-base.test.js` falhou por `ReferenceError: localStorage is not defined` no harness Node existente, antes de exercitar as mudancas desta fase; `node --check frontend/assets/js/auth.js` e `node --check frontend/assets/js/app.js` falharam porque os arquivos sao ES modules e o projeto nao declara `type=module` para o check direto do Node.
- Checagem manual por leitura: usuario desativado e tokens com `session_version` antigo sao rejeitados em `get_current_user` e `/auth/refresh`; reset de senha self-service/admin e desativacoes admin/diretor chamam `invalidate_user_sessions`; responsavel novo nasce com `email_verificado=false`; codigo de responsavel so retorna para aluno pendente e nao e persistido no storage; reset destrutivo exige runtime local + `ENABLE_DANGEROUS_ADMIN_ACTIONS=true`; schemas sensiveis de auth/admin rejeitam campos extras.
- Validacao manual recomendada em staging: executar os cenarios listados em cada achado corrigido antes de publicar em producao, especialmente reset/desativacao com tokens antigos e cadastro/vinculo de responsavel.

## Validacao da Fase 2

- Testes executados: `& 'C:\Users\pichau\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m py_compile backend\main.py backend\models\models.py backend\routers\auth.py backend\routers\laboratorios.py backend\routers\push_notifications.py backend\schemas\schemas.py` passou.
- Git hygiene: `git diff --check` passou sem erros; exibiu apenas avisos de conversao LF/CRLF do Windows. `git status --short` mostrou somente os arquivos alterados nesta fase.
- Testes tentados e nao concluidos: `python -m py_compile backend\main.py backend\models\models.py backend\routers\auth.py backend\routers\laboratorios.py backend\routers\push_notifications.py backend\schemas\schemas.py` nao rodou porque `python` nao esta no PATH.
- Checagem manual por leitura: refresh por body agora falha fora de `local_dev_runtime()`; vinculo de responsavel usa lock, limpa `codigo_responsavel` e depende de indice unico quando aplicavel; setup MFA usa segredo pendente separado e so ativa apos TOTP valido; reserva valida turma contra escola e vinculo do professor; schemas priorizados rejeitam payload extra.
- Validacao manual recomendada em staging: testar reuso de codigo de responsavel, refresh via cookie versus body em ambiente nao local, setup/confirmacao/desativacao de MFA, e reserva com `turma_id` de outra escola.

## Validacao da Fase 3

- Testes executados: `& 'C:\Users\pichau\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m py_compile backend\main.py backend\models\models.py backend\routers\auth.py backend\routers\frequencia.py backend\routers\push_notifications.py backend\schemas\schemas.py tools\audit_responsavel_duplicates.py` passou.
- Testes executados: validacao ES module de `frontend\assets\js\api.js` passou com `node --input-type=module --check`.
- Git hygiene: `git diff --check` passou sem erros; exibiu apenas avisos de conversao LF/CRLF do Windows. `git status --short` mostrou somente arquivos alterados nas Fases 2/3 e o novo `tools/audit_responsavel_duplicates.py`.
- Testes tentados e nao concluidos: `python -m py_compile backend\main.py backend\models\models.py backend\routers\auth.py backend\routers\frequencia.py backend\routers\push_notifications.py backend\schemas\schemas.py tools\audit_responsavel_duplicates.py` nao rodou porque `python` nao esta no PATH.
- Checagem manual por leitura: o app nao aplica indice unico se houver duplicados legados; `tools/audit_responsavel_duplicates.py` gera relatorio sem destruicao; setup MFA autenticado exige senha e pending expira em 15 minutos; push limita quantidade por usuario e valida endpoint HTTPS; refresh mobile ficou documentado como fluxo dedicado futuro; `FrequenciaBatch.registros` deixou de ser `List[dict]`.
- Validacao manual recomendada em staging: rodar o utilitario de duplicados com `DATABASE_URL` real antes do deploy, testar setup MFA expirado, testar sexta subscription de push e payload extra no batch de frequencia.

## Validacao da Fase 4

- Testes criados: `tests/security/test_phase4_security.py` com 8 testes estaticos para rate limit, auditoria mascarada, MFA/frequencia/push, reservas cross-school e utilitario de duplicados.
- Testes executados: `& 'C:\Users\pichau\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest tests.security.test_phase4_security` passou com 8 testes.
- Testes executados: `& 'C:\Users\pichau\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m py_compile backend\main.py backend\models\models.py backend\middleware\security.py backend\routers\auth.py backend\routers\frequencia.py backend\routers\laboratorios.py backend\routers\push_notifications.py backend\schemas\schemas.py tools\audit_responsavel_duplicates.py tests\security\test_phase4_security.py` passou.
- Testes executados: `node --input-type=module --check` em `frontend\assets\js\api.js` passou.
- Testes tentados e nao concluidos: `python -m unittest tests.security.test_phase4_security` nao rodou porque `python` nao esta no PATH. Os `venv` locais existem, mas falharam com `Acesso negado`; por isso os testes foram mantidos estaticos e executaveis no runtime empacotado, sem dependencia de FastAPI/SQLAlchemy.
- Rate limit: ampliado no middleware existente para `/api/auth/mfa/setup`, `/api/auth/mfa/confirm`, `/api/auth/responsavel/vincular` e `/api/push/subscribe`; pode ser desativado em teste com `ATLAS_DISABLE_RATE_LIMIT=true`.
- Auditoria: eventos sensiveis novos usam mascaramento via `_safe_audit_payload`; nao armazenam senha, token, segredo MFA, codigo completo de responsavel ou chaves push completas.

## Plano de correcao recomendado

- Fase 1: riscos criticos e altos
  - Concluido: docs/debug/CORS relaxado e reset destrutivo agora dependem de runtime local; reset tambem exige `ENABLE_DANGEROUS_ADMIN_ACTIONS=true`.
  - Concluido: `/api/auth/debug-token` fica disponivel apenas em runtime local.
  - Concluido: reset administrativo de senha, toggle/desativacao e troca de escola invalidam access tokens antigos por `session_version` e revogam refresh tokens.
  - Concluido parcialmente: responsavel nao e mais marcado como `email_verificado=True` sem confirmacao; fluxo real obrigatorio de verificacao/aprovacao ainda e pendencia de produto.
  - Concluido: `codigo_responsavel` nao e persistido no storage e so retorna para aluno pendente de responsavel.
  - Concluido parcialmente: schemas sensiveis de auth/admin foram endurecidos; schemas antigos amplos seguem nas fases seguintes.

- Fase 2: riscos medios
  - Concluido: constraint/estrategia transacional para vinculo de responsavel, com pendencia de saneamento se houver duplicados legados.
  - Concluido: validacao de `turma_id` em reservas de laboratorio.
  - Concluido: refresh token restrito ao cookie HttpOnly fora de dev local.
  - Concluido parcialmente: setup MFA com segredo pendente separado, confirmacao obrigatoria e invalidacao de sessoes; expiracao automatica/senha antes do setup fica para Fase 3.

- Fase 3: endurecimento geral
  - Concluido: `FrequenciaBatch.registros` tipado e com rejeicao de extras.
  - Concluido operacionalmente: utilitario seguro para detectar bancos com mais de um responsavel por aluno antes de exigir indice unico.
  - Documentado: mobile/Capacitor precisa de fluxo dedicado; body generico segue rejeitado fora de dev local.
  - Concluido: expiracao/limpeza de `mfa_pending_secret_enc` e senha antes de iniciar novo setup MFA em sessoes ja autenticadas.
  - Concluido: limite e validacao basica de push subscriptions.

- Fase 4: hardening remanescente
  - Concluido parcialmente: camada minima de testes automatizados de seguranca criada e executada.
  - Concluido parcialmente: rate limit ampliado para endpoints criticos de MFA, responsavel e push.
  - Concluido parcialmente: auditoria de eventos sensiveis novos com mascaramento/minimizacao.
  - Pendente: definir politica de dados em auditoria e mascaramento/minimizacao para payloads academicos antigos.
  - Criar fluxo mobile/Capacitor explicito se houver app nativo real usando refresh fora de cookie.
  - Validar chaves Web Push com formato base64url e retencao/limpeza de subscriptions antigas.
  - Reduzir exposicao do segredo MFA para QR-only/one-time display mais controlado.
  - Documentar prefixos publicos/privados de upload e impedir uso indevido de `uploads/fotos`.

- Fase 5: integracao e cobertura ampliada
  - Evoluir testes estaticos para testes de integracao FastAPI/TestClient quando dependencias backend estiverem executaveis no ambiente.
  - Testes de permissao por perfil para rotas criticas.
  - Testes de isolamento multi-escola trocando IDs.
  - Testes de refresh token apos reset/desativacao/troca de escola.
  - Testes de validacao de uploads e schemas.
  - Testes de regressao para responsavel acessar somente aluno vinculado.
