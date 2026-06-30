# STABILIZATION FIX REPORT

## Resumo

O repositório já estava com alterações locais em routers de autorização das Fases 1 e 2, além de `SECURITY_FIX_PHASE_2.md` e `docs/security-audit.md` não rastreados. A revisão confirmou que o backend não pôde ser compilado neste ambiente porque não há Python disponível no PATH.

Foram corrigidos bugs pequenos e confirmados no fluxo de MFA e na consistência de `documentos.escola_id`. Não houve alteração de frontend, CSS, arquitetura geral ou criação de funcionalidade nova.

## Bugs corrigidos

- `backend/routers/auth.py`
  - Causa: `POST /api/auth/mfa/setup` gerava e persistia um novo secret TOTP em toda chamada enquanto o MFA ainda não estava ativo.
  - Correção feita: o setup agora reutiliza o `mfa_secret_enc` pendente quando já existe, e só gera um novo secret quando ainda não há secret salvo.
  - Risco reduzido: evita que QR/link já escaneado fique inválido se o frontend chamar setup novamente antes da confirmação.

- `backend/utils/security.py`
  - Causa: códigos TOTP eram normalizados apenas com `strip()`.
  - Correção feita: a validação remove todos os espaços internos antes de chamar `pyotp.TOTP(secret).verify(..., valid_window=1)`.
  - Risco reduzido: evita rejeição de código correto colado/digitado com espaços.

- `backend/models/models.py`, `backend/main.py`, `backend/routers/documentos.py`
  - Causa: `main.py` tentava criar o índice `ix_documentos_escola_created` em `documentos(escola_id, created_at)`, mas o model/tabela não tinham `escola_id`.
  - Correção feita: adicionado `Documento.escola_id`, migração leve para adicionar a coluna, backfill por `alunos -> usuarios`, e preenchimento em novas solicitações.
  - Risco reduzido: remove o aviso de migração e cria base para isolamento/indexação por escola sem mudar a autorização atual, que continua baseada no aluno.

## 2FA/MFA

Causa do problema: o secret usado no QR/link podia ser sobrescrito por nova chamada ao endpoint de setup antes de `POST /api/auth/mfa/confirm`. Assim, o app autenticador mostrava um código correto para o secret anterior, mas o backend validava contra o secret recém-salvo.

Arquivos alterados:

- `backend/routers/auth.py`
- `backend/utils/security.py`

Endpoints afetados:

- `POST /api/auth/mfa/setup`
- `POST /api/auth/mfa/confirm`
- `POST /api/auth/mfa/verify`
- `POST /api/auth/mfa/disable`
- `POST /api/auth/mfa/backup-codes/regenerate`

Como testar manualmente:

1. Fazer login com usuário `admin`, `diretor` ou `coordenador` sem MFA ativo.
2. Abrir o setup de MFA e escanear a chave/URI.
3. Chamar `POST /api/auth/mfa/setup` novamente antes de confirmar.
4. Digitar o código atual do app autenticador em `POST /api/auth/mfa/confirm`.
5. Resultado esperado: o código deve ser aceito, MFA ativado, cookie pendente limpo e sessão completa emitida.
6. Fazer logout/login novamente e validar o código em `POST /api/auth/mfa/verify`.

Limitações restantes:

- Não foi possível rodar `compileall` por ausência de Python neste ambiente.
- O secret pendente continua salvo em `usuarios.mfa_secret_enc`, como já era o desenho existente. Não foi criado campo novo para secret pendente porque isso exigiria mudança estrutural maior.

## Documentos e escola_id

`Documento` não tinha `escola_id` no model antes desta estabilização. A migração em `main.py` já tentava criar índice usando essa coluna e gerava o aviso:

`[migrations] Pulando indice ix_documentos_escola_created: coluna(s) ausente(s) em documentos: escola_id`

Agora:

- `Documento` possui `escola_id`;
- `main.py` adiciona a coluna em bancos existentes;
- documentos antigos são preenchidos por join com `alunos` e `usuarios`;
- novas solicitações salvam `escola_id`;
- o índice `ix_documentos_escola_created` pode ser criado quando a tabela tiver a coluna.

Risco atual: baixo/médio. As rotas ainda escopam documentos pelo vínculo com aluno/usuário, então não dependem exclusivamente da nova coluna. Documentos órfãos sem aluno continuam sem escola e devem ser tratados em uma auditoria de dados se existirem.

## Regressões das Fases 1 e 2

Problemas encontrados:

- O worktree já continha alterações em routers de autorização escolar antes desta fase.
- A revisão estática não encontrou import óbvio faltando nas mudanças verificadas.
- Usos residuais de `admin` em rotas escolares aparecem principalmente como bloqueio explícito ou em rotas globais de suporte/admin.

Problemas corrigidos:

- MFA setup regenerando secret.
- Normalização insuficiente de TOTP.
- Inconsistência `documentos.escola_id` entre migração/índice e model.

Problemas pendentes:

- Não há validação automatizada backend para a matriz de permissões multi-escola.
- `compileall` não pôde confirmar imports/sintaxe neste ambiente.
- Pendências já documentadas em `docs/security-audit.md`: modo suporte em mutações, exposição de `codigo_responsavel`, `/health/db` público e rota duplicada de calendário em `main.py`.

## Arquivos alterados

Arquivos alterados nesta estabilização:

- `backend/routers/auth.py`
- `backend/utils/security.py`
- `backend/models/models.py`
- `backend/main.py`
- `backend/routers/documentos.py`
- `STABILIZATION_FIX_REPORT.md`

Arquivos já modificados no worktree antes desta estabilização:

- `backend/routers/biblioteca.py`
- `backend/routers/calendario.py`
- `backend/routers/chat.py`
- `backend/routers/comunicados.py`
- `backend/routers/cronograma.py`
- `backend/routers/frequencia.py`
- `backend/routers/mural.py`
- `backend/routers/notas.py`
- `backend/routers/risco.py`
- `backend/routers/saude.py`
- `backend/routers/suporte.py`
- `backend/routers/tarefas.py`
- `SECURITY_FIX_PHASE_2.md`
- `docs/security-audit.md`

## Comandos executados

- `git status --short`
  - Resultado: worktree já tinha 13 routers modificados e arquivos não rastreados antes das correções.

- `git diff --stat`
  - Resultado inicial: 13 arquivos, 224 inserções e 138 remoções.
  - Resultado após correções: 17 arquivos, 251 inserções e 142 remoções.

- `git diff --check`
  - Resultado: passou sem erros de whitespace.
  - Observação: Git mostrou avisos LF/CRLF esperados no Windows.

- `python -m compileall backend`
  - Resultado: falhou porque `python` não está no PATH.

- `py -m compileall backend`
  - Resultado: falhou com `No installed Python found!`.

- `rg -n "mfa|MFA|totp|TOTP|two_factor|pyotp|backup|mfa_secret|totp_secret|two_factor_secret" ...`
  - Resultado: confirmou `pyotp` em `backend/requirements.txt`, `mfa_secret_enc` como campo real e `valid_window=1` já usado.

- `rg -n "class Documento|Documento\.|documentos|ix_documentos_escola_created|escola_id" ...`
  - Resultado: confirmou índice esperado em `main.py`, ausência de `escola_id` no model antes da correção e escopo atual por join com aluno.

- `rg -n "mfa/setup|mfa/confirm|totp_code|mfa_required|mfa_setup" ...`
  - Resultado: confirmou que o frontend chama `mfa.setup()` e `mfa.confirm(totp_code)` com o campo correto.

- `rg -n "\badmin\b|require_perfil..." ...`
  - Resultado: revisão estática de usos residuais de `admin` nas rotas escolares.

## Pendências

- Rodar `py -m compileall backend` em uma máquina com Python instalado.
- Subir o backend e testar manualmente login/MFA setup/confirm/verify.
- Criar testes backend mínimos para MFA e isolamento multi-escola.
- Revisar dados órfãos em `documentos` sem `aluno_id` ou sem escola resolvida.
- Tratar pendências altas já documentadas em `docs/security-audit.md`, principalmente modo suporte em mutações.

## Conclusão

Classificação: **aprovada com ressalvas**.

O bug confirmado de MFA foi corrigido de forma mínima e a inconsistência de `documentos.escola_id` foi alinhada. A ressalva principal é operacional: este ambiente não tem Python disponível para validar importação/compilação do backend.
