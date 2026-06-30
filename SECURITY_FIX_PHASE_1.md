# SECURITY FIX PHASE 1

## Escopo

Implementacao limitada aos riscos CRITICOS e ALTOS apontados em `SECURITY_AUDIT_ATLAS.md`, com foco em backend:

- separacao entre admin global e rotas escolares;
- autorizacao em diario, ranking, conquistas, reunioes e reservas de laboratorio;
- isolamento multi-escola nas rotas alteradas;
- reducao de vazamentos obvios em respostas de rotas afetadas.

Nao foram feitas alteracoes de frontend, refatoracao ampla ou mudanca de arquitetura.

## Riscos corrigidos

### CRITICO - admin global misturado com rotas escolares

Arquivos:

- `backend/utils/security.py`
- `backend/routers/admin.py`
- `backend/routers/diario.py`
- `backend/routers/reunioes.py`
- `backend/routers/laboratorios.py`

Correcoes:

- `require_same_school` nao permite mais bypass por perfil `admin`.
- `can_access_coord_features` e `can_access_director_features` deixaram de aceitar `admin`.
- Rotas escolares criticas deixaram de aceitar `admin` nas dependencias de perfil.
- `_eid` em `admin.py` agora exige `escola_id`; nao retorna mais `None` como acesso global.
- `_require_school_id` ignora `escola_id` vindo do cliente e usa apenas a escola do usuario autenticado.

Impacto:

- Admin global nao e mais tratado como diretor/coordenador escolar nas rotas corrigidas.
- Diretor/coordenador continuam restritos a escola vinculada.

### ALTO - diario com token manual e acesso escolar amplo

Arquivo:

- `backend/routers/diario.py`

Rotas afetadas:

- `GET /api/diario`
- `POST /api/diario`
- `PUT /api/diario/{entrada_id}`
- `DELETE /api/diario/{entrada_id}`
- `GET /api/diario/pdf`
- `GET /api/diario/relatorio-cumprimento`

Correcoes:

- Removido fluxo manual de token em query string no PDF.
- PDF passa a usar a dependencia padrao de autenticacao/perfil.
- Rotas do diario exigem perfil escolar autorizado.
- `aluno` e `responsavel` nao acessam mais o diario escolar.
- Todas as consultas alteradas exigem `current_user.escola_id`.
- Criacao, edicao e exclusao validam a escola da turma/entrada.

### ALTO - ranking acessivel por turma indevida

Arquivo:

- `backend/routers/ranking.py`

Rotas afetadas:

- `GET /api/ranking/{turma_id}`
- `POST /api/ranking/recalcular/{turma_id}`

Correcoes:

- Aluno so acessa ranking da propria turma.
- Responsavel so acessa ranking da turma do aluno vinculado.
- Professor so acessa turma onde possui disciplina ativa.
- Coordenador/diretor so acessam turma da propria escola.
- Recalculo foi restrito a professor, coordenador e diretor.

### ALTO - conquistas acessiveis por aluno indevido

Arquivo:

- `backend/routers/conquistas.py`

Rotas afetadas:

- `GET /api/conquistas`
- `POST /api/conquistas/verificar/{aluno_id}`

Correcoes:

- Aluno so consulta as proprias conquistas.
- Responsavel so consulta conquistas do aluno vinculado.
- Professor so acessa aluno de turma onde possui disciplina ativa.
- Coordenador/diretor so acessam aluno da propria escola.
- Verificacao/concessao foi restrita a professor, coordenador e diretor.

### ALTO - reunioes vazando agendamentos e permitindo vinculo fraco

Arquivo:

- `backend/routers/reunioes.py`

Rotas afetadas:

- `GET /api/reunioes/slots`
- `POST /api/reunioes/slots`
- `DELETE /api/reunioes/slots/{slot_id}`
- `POST /api/reunioes/agendar/{slot_id}`
- `DELETE /api/reunioes/agendamentos/{agendamento_id}`

Correcoes:

- Responsavel sem aluno/escola vinculada recebe `403`.
- Responsavel lista apenas slots da escola do aluno vinculado.
- Responsavel nao recebe dados de agendamento de outros responsaveis.
- Agendamento valida que o slot pertence a escola do aluno vinculado.
- Professor cria slot apenas na propria escola.
- Professor so apaga proprio slot.
- Coordenador/diretor so apagam/cancelam dentro da propria escola.
- `admin` deixou de ser perfil permitido nas rotas escolares corrigidas.

### ALTO - reservas de laboratorio expostas por escola/perfil

Arquivo:

- `backend/routers/laboratorios.py`

Rotas afetadas:

- `GET /api/laboratorios`
- `POST /api/laboratorios`
- `GET /api/laboratorios/reservas`
- `POST /api/laboratorios/reservas`
- `DELETE /api/laboratorios/reservas/{reserva_id}`

Correcoes:

- `admin`, `aluno` e `responsavel` nao acessam listagem de reservas.
- Professor lista apenas as proprias reservas.
- Coordenador/diretor listam apenas reservas da propria escola.
- Criacao e cancelamento exigem escola vinculada.
- Conflito de reserva e cancelamento foram filtrados pela escola do usuario autenticado.

### ALTO - escola_id/turma_id/professor_id enviados livremente

Arquivo:

- `backend/routers/admin.py`

Rotas afetadas:

- `POST /api/admin/alunos`
- `PUT /api/admin/alunos/{aluno_id}`
- `POST /api/admin/disciplinas`

Correcoes:

- Criacao/edicao de aluno valida se `turma_id` pertence a escola do usuario.
- Criacao de disciplina valida se `professor_id` pertence a escola do usuario.
- `escola_id` efetivo vem do usuario autenticado, nao do frontend.

## Arquivos alterados

- `backend/utils/security.py`
- `backend/routers/admin.py`
- `backend/routers/diario.py`
- `backend/routers/ranking.py`
- `backend/routers/conquistas.py`
- `backend/routers/reunioes.py`
- `backend/routers/laboratorios.py`
- `SECURITY_FIX_PHASE_1.md`

## Validacoes adicionadas

- Perfil permitido por rota sensivel.
- Escola vinculada obrigatoria em rotas escolares.
- Escola da turma, aluno, professor, slot, reserva e laboratorio.
- Vinculo responsavel -> aluno para ranking, conquistas e reunioes.
- Vinculo professor -> disciplina/turma para ranking e conquistas.
- Bloqueio de `admin` global em rotas escolares corrigidas.
- Bloqueio de dados de agendamento de outro responsavel.

## Riscos pendentes

- Ainda e necessario revisar todas as rotas fora do escopo da Fase 1 para garantir separacao completa entre admin global e perfis escolares.
- Itens MEDIOS/BAIXOS do relatorio original nao foram corrigidos nesta fase por regra de escopo.
- Frontend pode continuar exibindo menus/botoes inadequados ate a Fase 4; a seguranca aplicada aqui esta no backend.
- Vazamentos em rotas nao alteradas nesta fase continuam pendentes de auditoria/correcao.
- Testes automatizados de seguranca ainda precisam ser criados.

## Testes e verificacoes executadas

- `git diff --check`
  - Resultado: sem erro de whitespace.
  - Observacao: Git avisou que arquivos LF podem virar CRLF no proximo toque, comportamento esperado neste ambiente Windows.

- `rg` para usos residuais de `_resolve_current_user`, token manual e comparacoes diretas com `admin`.
  - Resultado: nao ha `_resolve_current_user` nas rotas revisadas.
  - Resultado: token manual em `diario.py` foi removido.
  - Resultado: `admin` permanece apenas como dependencia declarada `dev_admin = require_perfil("admin")` em `admin.py` e no `oauth2_scheme` padrao de `utils/security.py`.

- `py -m compileall backend`
  - Resultado: falhou antes de compilar.
  - Erro: `No installed Python found!`
  - Limitacao: o ambiente tem `py.exe`, mas nao possui Python instalado/disponivel.

- Inspecao de testes existentes em `tests/`
  - Resultado: existem testes Playwright/frontend (`config-api-base.test.js`, `example.spec.ts`, `login.spec.ts`), nao testes unitarios backend diretamente relacionados a estas rotas.
  - Nao executado porque a tarefa exige verificacao backend e a aplicacao/test runner backend nao esta disponivel sem Python.

## Limitacoes da correcao

- A Fase 1 reduziu risco real nas rotas criticas/altas apontadas, mas nao substitui uma politica centralizada completa de autorizacao.
- Algumas rotas escolares fora de diario, ranking, conquistas, reunioes, laboratorio e trechos criticos de admin ainda podem precisar de endurecimento.
- Sem Python instalado, nao foi possivel validar importacao/compilacao do backend neste ambiente.
- Nao foram removidos campos sensiveis de APIs fora das rotas tocadas nesta fase.
