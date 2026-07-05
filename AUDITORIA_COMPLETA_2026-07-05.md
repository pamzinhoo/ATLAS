# Auditoria ATLAS — 2026-07-05

Escopo real desta rodada (ajustado após reconhecimento inicial — ver nota de escopo abaixo): auditoria de segurança completa do backend, testes funcionais de fluxos de vínculo em banco isolado, varredura de segredos no histórico do git, e implementação da funcionalidade de transferência de aluno entre escolas.

## Nota de escopo

O prompt original também mencionava o **PAM-CORE** (runtime de agentes/Skill Packages) e um **teto de custo por escola para o Atlas AI**. Nenhum dos dois se aplica a este estado do repositório:

- Não existe PAM-CORE neste projeto. O ATLAS é um sistema de gestão escolar (FastAPI + frontend estático), não um runtime de agentes de IA. Toda a seção de riscos de "Skill Package"/sandboxing/prompt injection entre agentes do prompt original não tem alvo aqui.
- O chatbot Atlas AI foi removido do sistema (commit `17c0aaa remove chatbot Atlas AI do sistema`), então `backend/routers/atlas_ai.py` não existe mais. O item de teto de custo por escola foi pulado por não ter mais funcionalidade para proteger.

Essas duas fases foram confirmadas com o usuário antes de prosseguir e ficaram fora do escopo desta auditoria.

---

## 1. Segurança — achados corrigidos

| # | Severidade | Arquivo:linha | Problema | Correção |
|---|---|---|---|---|
| 1 | Médio | `backend/routers/admin_global.py:908` (`finalizar_suporte_redirect`) | Open redirect: o parâmetro `redirect_to` era passado direto para `RedirectResponse` sem validação de origem. Um link malicioso (`.../suporte/finalizar-redirect?redirect_to=https://evil.example`) redirecionaria o navegador de um admin em sessão de suporte para um domínio arbitrário, logo após uma ação legítima do backend (finalizar suporte + restaurar cookies de admin) — vetor clássico de phishing. | Adicionado `_safe_redirect_target()`, que valida o esquema+host do destino contra `settings.cors_origins()` e cai para `settings.FRONTEND_URL` caso não seja uma origem conhecida. |
| 2 | Médio | `backend/routers/laboratorios.py:140` (`create_reserva`) | Race condition (overbooking): a checagem de conflito de horário e a criação da reserva eram um clássico check-then-write sem trava, ao contrário de `AgendamentoReuniao` (que já usa índice único parcial). Duas requisições concorrentes para o mesmo laboratório/horário podiam ambas passar pela checagem antes do commit da primeira. | Corrigido pelo agente que continuou a varredura: aplicado `.with_for_update()` na consulta do `Laboratorio` antes da checagem de conflito, serializando transações concorrentes (efetivo em Postgres/produção). |

## 2. Segurança — suspeitas não confirmadas (não corrigidas)

| # | Arquivo | Descrição | Por que não foi corrigido agora |
|---|---|---|---|
| 1 | `backend/routers/biblioteca.py:170-202` | `quantidade_disponivel` do livro é incrementada/decrementada em padrão read-then-write sem `with_for_update()` nem `CHECK` no banco. Teoricamente permite emprestar mais exemplares que o estoque sob alta concorrência. | Não é IDOR/quebra de autorização, apenas inconsistência de contagem; volume de uso simultâneo desse fluxo é baixo na prática (ação administrativa). Recomendado aplicar o mesmo padrão de `with_for_update()` se isso virar prioridade. |
| 2 | `backend/routers/notas.py`, `backend/routers/diario.py` (geração de PDF) | Texto livre do usuário (observações, conteúdo ministrado) é interpolado direto em `reportlab.platypus.Paragraph`, que interpreta um mini-XML próprio. Conteúdo com `<`/`&` não escapado pode quebrar a geração do PDF ou alterar formatação — não há execução de código, e o dado nunca cruza fronteira de escola/autorização. | Não foi possível confirmar um PoC de quebra real com os dados atualmente aceitos pelos schemas; fica como suspeita para verificação futura, não como vulnerabilidade confirmada. |

## 3. Áreas revisadas sem achados exploráveis

Cobertura completa (arquivo por arquivo) de: `config.py`, `utils/security.py`, `main.py` (incluindo todas as rotas de download de upload — path traversal bloqueado, checagem de posse por recurso), `middleware/security.py` (CORS restrito por allowlist, CSRF por origem/referer, rate limit por IP), `routers/auth.py` completo (login com defesa timing/enumeração, lockout progressivo, MFA obrigatório para admin nunca contornável via OAuth/magic link, rotação de refresh token com *reuse detection*, Google OIDC com validação de nonce/iss/email_verified, password reset e magic link com token hasheado/expiração curta/uso único), `admin.py`, `admin_global.py`, `coordenador.py`, `documentos.py`, `mural.py`, `notas.py`, `frequencia.py`, `chat.py`, `reunioes.py` (proteção de corrida já existente confirmada sólida), `risco.py`, `saude.py`, `biblioteca.py`, `contracts.py`, `push_notifications.py`, `ranking.py`, `calendario.py`, `cronograma.py`, `conquistas.py`, `laboratorios.py`, `diario.py`, `tarefas.py`, `comunicados.py`, `suporte.py`, `models/models.py`.

Nenhuma injeção SQL (todo acesso a banco via ORM parametrizado; os únicos `text(f"...")` ficam nas migrações de `main.py`, com nomes de tabela/coluna fixos no código, sem entrada de usuário), nenhum SSRF (nenhuma chamada HTTP outbound com URL controlada por atacante), nenhuma deserialização insegura, nenhum segredo hardcoded no código.

## 4. Segredos no histórico do git (investigação apenas — nenhuma ação automática tomada)

- `.env` **nunca foi commitado** em nenhum branch (`git log --all --full-history -- .env` vazio).
- Buscas por `SECRET_KEY`, `OPENAI_API_KEY`, `GOOGLE_CLIENT_SECRET`, `SMTP_PASS` no histórico completo (`git log -p --all -S...`) só retornaram referências a nomes de variável, campos de config e placeholders de documentação (`SECRET_KEY=troque-por-uma-chave-grande-e-secreta`, `postgresql://postgres:SENHA@db.xxxxx...`) — nenhum valor real.
- `detect-secrets scan --all-files` (instalado nesta sessão, já que `gitleaks` não estava disponível e não há Go/winget para instalá-lo — reportado ao usuário antes de prosseguir) não encontrou segredos reais na árvore atual; os hits foram todos falsos positivos (`.env` local não rastreado, placeholder de documentação, strings de placeholder OAuth em `auth.py`).
- Grep por formatos conhecidos de chave (`sk-`, `AIza`, `ghp_`, `AKIA`, `BEGIN ... PRIVATE KEY`) no histórico completo encontrou apenas: (a) chaves de teste públicas conhecidas da biblioteca `ecdsa`, vindas de um commit que acidentalmente versionou `.test-deps/site-packages` (dependências vendorizadas, não segredos reais), e (b) uma coincidência de prefixo `AKIA` dentro de dados binários base64 de uma fonte, não uma chave AWS real.

**Conclusão: nenhum segredo real encontrado no histórico do git.** Nenhuma rotação de credencial é necessária com base nesta varredura.

**Achado de higiene (não é segredo, mas vale registrar):** `.test-deps/site-packages/` está rastreado no repositório (~2342 arquivos, dependências vendorizadas de teste) e não está no `.gitignore`. Isso é bloat, não vazamento — recomendo adicionar ao `.gitignore` e remover do controle de versão numa limpeza futura, mas não fiz essa remoção agora por não fazer parte do escopo pedido (evitar reescrever histórico/mexer em arquivos de teste sem necessidade direta).

## 5. Testes funcionais (banco de teste isolado)

Todo teste foi feito contra `backend/atlas_test.db`, uma cópia do `atlas.db` real, com o backend apontado para ela via `DATABASE_URL` de ambiente (nunca alterando o `.env`). Hash MD5 do `atlas.db` real conferido idêntico antes e depois de toda a sessão — nenhuma escrita acidental no banco real. O arquivo de teste foi removido ao final.

| Fluxo | Resultado |
|---|---|
| Cadastro de aluno + código de responsável gerado | OK |
| Cadastro de responsável vinculando via código | OK — aparece corretamente do lado do responsável (`responsavel_vinculado`, `responsavel_aluno_id`) |
| Vínculo aluno→responsável do lado do aluno | **Gap encontrado (não é bug, é ausência de campo):** o endpoint `/api/auth/me` não expõe, para uma conta de perfil `aluno`, quem é o responsável vinculado a ela — os campos `responsavel_*` só são preenchidos quando `current_user.perfil == responsavel`. O backend rastreia corretamente o vínculo internamente (`aluno.responsaveis`, usado por `get_user_access_status`), e escolas/coordenadores/diretores conseguem ver o responsável via outras rotas — só a própria conta do aluno não tem essa visão. Não corrigido (mudança de contrato de API/frontend, fora do escopo de "testar e corrigir bug", ficou registrado para decisão do usuário). |
| Tentativa de vincular o mesmo código de responsável duas vezes | Bloqueado corretamente (404 "Código inválido" — código já indisponível após uso) |
| Código de responsável inválido/malformado | Bloqueado corretamente (404) |
| "Lembrar deste dispositivo" no cadastro/login | **Funciona de verdade, não é só visual.** `lembrar=false` → cookie de refresh vira session cookie (sem `max-age`, expira ao fechar o navegador). `lembrar=true` → cookie de refresh persistente com `max-age` completo. Confirmado inspecionando os `Set-Cookie` reais nas duas variações. |
| Vínculo aluno↔escola via código do diretor (caminho feliz) | OK — aluno some do "pending_school", passa a pertencer à escola correta |
| Vínculo escola: aluno já vinculado tenta vincular de novo | Bloqueado corretamente (409) |
| Vínculo escola: código inválido | Bloqueado corretamente (404) |
| Vínculo escola: aluno sem responsável tenta pular a etapa | Bloqueado corretamente (403 "Conclua primeiro a vinculação com o responsável") — confirma que o gate de responsável se aplica também ao vínculo de escola |
| Vínculo escola: código de uma escola vincula à escola certa (não cruza) | Confirmado — aluno ficou na escola do diretor dono do código, não em outra |

Não encontrei um conceito de "código expirado" no vínculo aluno↔escola (o código do diretor é permanente, reutilizável para múltiplos alunos, ao contrário do código de responsável que é de uso único) — isso é decisão de design existente, não um bug.

## 6. Funcionalidade nova: Transferência de aluno entre escolas (Fase 9)

Implementada do zero, seguindo os mesmos padrões de autorização já usados no vínculo aluno↔escola e em `coordenador.py` (`require_director_features`, `_require_user_school`/`_ensure_school_access`).

### Arquivos

- `backend/models/models.py` — nova tabela `TransferenciaAluno` (`transferencias_aluno`), com índice único parcial `uq_transferencias_aluno_pendente` em `aluno_id` **onde `status = 'pendente'`** (mesmo padrão de `AgendamentoReuniao`/`uq_agendamentos_reuniao_slot_ativo`) — impede duas transferências pendentes simultâneas para o mesmo aluno, inclusive sob concorrência real (testado).
- `backend/schemas/schemas.py` — `TransferenciaAlunoCreate`, `TransferenciaAlunoDecisao`.
- `backend/routers/transferencias.py` (novo) — registrado em `main.py` com prefixo `/api/transferencias`.
- `backend/main.py` — migração idempotente que cria a tabela se não existir (mesmo padrão das outras tabelas novas do projeto).

### Endpoints

- `POST /api/transferencias/` — diretor da escola de origem inicia a transferência (`aluno_id`, `escola_destino_id`, `motivo` opcional). Cria registro `status="pendente"`. Aluno **não muda de escola** ainda.
- `GET /api/transferencias/pendentes` — lista transferências pendentes cujo `escola_destino_id` é a escola do diretor autenticado (admin vê todas).
- `POST /api/transferencias/{id}/aprovar` — só o diretor da escola de **destino** pode chamar; efetiva a mudança (`usuario.escola_id`, `escola_vinculada_em`) e **limpa `aluno.turma_id`** (a turma antiga pertence à escola de origem; a nova escola designa turma depois, via o endpoint já existente `designar_aluno_turma`).
- `POST /api/transferencias/{id}/recusar` — só o diretor da escola de destino; marca `status="recusada"`, aluno permanece como está.

### Decisões de design tomadas

- **Fluxo em duas etapas com confirmação do destino** (não é transferência unilateral) — conforme já decidido no prompt original.
- **Transferência para a mesma escola atual é rejeitada** com 400, não é no-op silencioso.
- **Aluno sem responsável vinculado NÃO bloqueia a transferência** — decisão: matrícula é ato administrativo independente do vínculo de responsável (diferente do vínculo aluno↔escola, que sim depende disso). Documentado aqui para o usuário revisar se preferir o contrário.
- **Dados históricos (notas, frequência, documentos, mural) não são tocados.** Eles já referenciam `aluno_id` (que nunca muda) e, nas tabelas que têm `escola_id` próprio (ex.: `Documento`), esse campo é um snapshot gravado no momento da criação — não é recalculado a partir do `escola_id` atual do aluno. Não foi necessária nenhuma tabela de histórico de matrícula adicional: o próprio registro `TransferenciaAluno` (nunca apagado, só muda de `status`) já serve como histórico de matrícula.
- **Auditoria**: toda ação (iniciar/aprovar/recusar) grava em `Auditoria`, mesmo padrão usado no modo suporte.

### Casos de borda testados (contra banco de teste isolado, ponta a ponta via HTTP)

| Caso | Resultado |
|---|---|
| Diretor de outra escola tenta iniciar transferência de aluno que não é dela | 403 |
| Transferir para a mesma escola atual | 400 |
| Segunda transferência pendente para o mesmo aluno antes da primeira ser decidida | 409 |
| Duas requisições de transferência quase simultâneas para o mesmo aluno | Uma sucede, outra recebe 409 (testado com requisições paralelas reais, confirma que o índice único parcial resolve a corrida) |
| Diretor de origem tenta aprovar a própria transferência | 403 ("Apenas o diretor da escola de destino pode decidir") |
| Diretor de destino aprova | Aluno muda de escola, `turma_id` zerado, `Auditoria` gravada |
| Diretor de destino recusa | Aluno permanece na escola de origem, nada muda |
| Tentar aprovar/recusar uma transferência já decidida | 409 |
| Diretor vê apenas as transferências pendentes destinadas à sua escola (não vê as que ele mesmo iniciou como origem) | Confirmado |

---

## Itens que exigem decisão humana

1. **Gap de visibilidade do responsável para o próprio aluno** (seção 5) — decidir se vale a pena expor esse dado em `/me` e ajustar o frontend, ou se é aceitável como está (escola já vê via painel).
2. **`.test-deps/site-packages` rastreado no git** — decidir se remove do controle de versão (recomendado) numa limpeza separada.
3. **Suspeitas não confirmadas da seção 2** (contagem de empréstimos de biblioteca sob concorrência; escaping de texto livre em geração de PDF) — decidir se merecem correção preventiva mesmo sem PoC de exploração confirmado.
4. **Regra de negócio da transferência**: revisar se "aluno sem responsável vinculado" deveria bloquear a transferência (hoje não bloqueia, por decisão documentada acima).

## Riscos residuais conhecidos

- Rate limiting e rastreamento de sessão de suporte continuam em memória de processo único (já documentado nos relatórios anteriores do projeto) — não é um problema novo, só não foi re-resolvido nesta rodada por já estar fora do escopo pedido.
- Nenhuma rotação de credencial é necessária (nenhum segredo real vazado), mas isso só cobre o que está no histórico do git — não audita se as credenciais atuais em uso em produção (Render/Supabase/SMTP) estão corretas ou foram usadas de forma insegura em outro lugar.
