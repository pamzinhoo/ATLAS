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
| SEC-006 | Media | Banco/Concorrencia | `Responsavel.aluno_id`, cadastro/vinculo responsavel | Unicidade de aluno-responsavel e aplicada so por codigo Python, nao por constraint | Corrida pode criar mais de um responsavel para mesmo aluno | P1 |
| SEC-007 | Media | Validacao | `schemas.py`, `admin_global.py`, `push_notifications.py` | Parcialmente corrigido na Fase 1: schemas auth/admin sensiveis e atribuicao de escola foram endurecidos | Reduz mass assignment em perfil/escola/status no recorte critico; validacoes antigas seguem para Fase 2/3 | P1 |
| SEC-008 | Media | Reservas | `/api/laboratorios/reservas` | `turma_id` da reserva nao e validado contra a escola | Inconsistencia multi-escola e possivel referencia cruzada | P1 |
| SEC-009 | Media | MFA | `/api/auth/mfa/setup` | Endpoint retorna segredo TOTP bruto enquanto setup nao e concluido | Exposicao do seed MFA em tela/local se sessao estiver comprometida | P2 |
| SEC-010 | Media | Refresh Token | `/api/auth/refresh` | Refresh token tambem e aceito no body, alem do cookie HttpOnly | Encoraja fluxo menos seguro e aumenta chance de token fora do cookie | P2 |
| SEC-011 | Baixa | Logs/Auditoria | `utils/security.py`, `notas.py` | Logs registram metadados de JWT e auditoria guarda payload de notas | Vazamento operacional de dados pessoais/academicos em logs | P2 |
| SEC-012 | Baixa | Push | `/api/push/subscribe` | Campos de subscription nao tem limite/formato | Abuso de armazenamento e dados malformados | P3 |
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
- Como validar: enviar campos extras como `perfil`, `escola_id`, `ativo`, `email_verificado` em login/cadastro/refresh e confirmar 422; enviar campo extra na atribuicao de escola e confirmar 422; criar aluno admin com `turma_id` de outra escola e confirmar 403.
- Risco residual: schemas antigos fora do recorte de Fase 1, como batches, push subscriptions e modelos escolares amplos, ainda precisam endurecimento nas Fases 2/3.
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
- Risco de quebrar funcionalidade ao corrigir: medio se houver app mobile/Capacitor usando body.

### SEC-011  Logs e auditoria podem carregar dados pessoais/academicos

- Severidade: Baixa
- Area: Logs, Auditoria, LGPD
- Arquivo(s): `backend/utils/security.py`, `backend/routers/notas.py`
- Endpoint(s): Auth e notas
- Trecho/funcao relacionada: logs de refresh/decode com metadados em `backend/utils/security.py:242` e `252`; auditoria de notas com `dados_novos=body.model_dump()` em `backend/routers/notas.py:165` e `193`.
- Problema: nao ha tokens brutos nos logs, mas ha hash curto/claims nao verificadas e payloads academicos completos em auditoria.
- Impacto: operadores de log/banco podem acessar dados educacionais; logs podem facilitar correlacao de sessoes.
- Quem poderia abusar: pessoa com acesso a logs, banco de auditoria ou observabilidade.
- Como confirmar de forma segura: gerar login/refresh e lancamento de nota em ambiente local; revisar logs e tabela `auditoria` sem imprimir dados reais de producao.
- Correcao recomendada: reduzir logs JWT para evento + hash curto somente em debug controlado; classificar campos de auditoria, mascarar/minimizar dados pessoais e definir retencao.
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

## Validacao da Fase 4

- Status: testes automatizados adicionados e executados com sucesso usando `C:\Program Files\LibreOffice\program\python.exe`.
- Arquivos adicionados: `tests/security/__init__.py`, `tests/security/test_phase4_security.py`.
- Cobertura adicionada: diretor bloqueado em admin global; responsavel sem vinculo bloqueado; aluno sem responsavel/escola bloqueado; usuario desativado rejeitado; `/api/auth/me` sem tokens/senha hash; lista escolar filtrada por escola; reset destrutivo bloqueado sem flag explicita; codigo de responsavel nao exposto para diretor; refresh sem registro rejeitado; reset admin revoga access antigo e refresh ativo.
- Comandos executados em 2026-07-02: `python -m compileall backend` equivalente com Python absoluto passou; `python -m unittest tests.security.test_phase4_security` equivalente com Python absoluto passou com 10 testes; `git diff --check` passou.
- Risco residual: `/api/auth/refresh` ainda aceita refresh token no body alem do cookie HttpOnly; manter apenas cookie deve ser avaliado separadamente para nao quebrar clientes mobile/Capacitor.

## Plano de correcao recomendado

- Fase 1: riscos criticos e altos
  - Concluido: docs/debug/CORS relaxado e reset destrutivo agora dependem de runtime local; reset tambem exige `ENABLE_DANGEROUS_ADMIN_ACTIONS=true`.
  - Concluido: `/api/auth/debug-token` fica disponivel apenas em runtime local.
  - Concluido: reset administrativo de senha, toggle/desativacao e troca de escola invalidam access tokens antigos por `session_version` e revogam refresh tokens.
  - Concluido parcialmente: responsavel nao e mais marcado como `email_verificado=True` sem confirmacao; fluxo real obrigatorio de verificacao/aprovacao ainda e pendencia de produto.
  - Concluido: `codigo_responsavel` nao e persistido no storage e so retorna para aluno pendente de responsavel.
  - Concluido parcialmente: schemas sensiveis de auth/admin foram endurecidos; schemas antigos amplos seguem nas fases seguintes.

- Fase 2: riscos medios
  - Adicionar constraint/estrategia transacional para vinculo de responsavel.
  - Validar `turma_id` em reservas de laboratorio.
  - Restringir refresh token ao cookie HttpOnly ou separar fluxo mobile.
  - Endurecer setup MFA com senha/one-time display/expiracao.

- Fase 3: endurecimento geral
  - Migrar schemas antigos para `extra="forbid"`, `Field(...)`, enums e modelos tipados para batches.
  - Definir politica de dados em auditoria e mascaramento/minimizacao.
  - Limitar e validar push subscriptions.
  - Documentar prefixos publicos/privados de upload e impedir uso indevido de `uploads/fotos`.

- Fase 4: testes automatizados de seguranca
  - Testes de permissao por perfil para rotas criticas.
  - Testes de isolamento multi-escola trocando IDs.
  - Testes de refresh token apos reset/desativacao/troca de escola.
  - Testes de validacao de uploads e schemas.
  - Testes de regressao para responsavel acessar somente aluno vinculado.
