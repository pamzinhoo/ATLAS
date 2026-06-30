# SECURITY FIX PHASE 2

## Resumo

A Fase 2 endureceu autorizacao por perfil e isolamento multi-escola em rotas escolares fora da Fase 1.

As correcoes principais foram:

- remover `admin` global de rotas escolares comuns;
- exigir escola vinculada em consultas escolares;
- validar `turma_id`, `aluno_id`, `disciplina_id`, `professor_id`, `documento_id`, `livro_id`, `emprestimo_id` e registros relacionados contra a escola ou vinculo do usuario;
- limitar professor a turmas/disciplinas vinculadas quando a rota acessa dados pedagogicos;
- limitar aluno aos proprios dados;
- limitar responsavel ao aluno vinculado;
- reduzir respostas sensiveis em saude para perfis escolares.

Nao houve alteracao de frontend nem criacao de arquitetura nova de permissoes.

## Arquivos alterados

- `backend/routers/documentos.py`
- `backend/routers/comunicados.py`
- `backend/routers/mural.py`
- `backend/routers/saude.py`
- `backend/routers/suporte.py`
- `backend/routers/cronograma.py`
- `backend/routers/calendario.py`
- `backend/routers/frequencia.py`
- `backend/routers/notas.py`
- `backend/routers/tarefas.py`
- `backend/routers/biblioteca.py`
- `backend/routers/risco.py`
- `SECURITY_FIX_PHASE_2.md`

## Rotas corrigidas

| metodo | caminho | arquivo | problema encontrado | correcao feita | perfis permitidos depois | filtro escola/vinculo |
|---|---|---|---|---|---|---|
| GET | `/api/documentos` | `documentos.py` | aceitava `admin` e tinha bypass escolar | removido `admin`; aluno/responsavel ficam no proprio vinculo; coord/diretor por escola | aluno, responsavel, coordenador, diretor | `Documento.aluno_id`, `Responsavel.aluno_id`, `Usuario.escola_id` |
| POST | `/api/documentos/{id}/assinar` | `documentos.py` | aceitava `admin` em rota escolar | removido `admin`; assina somente documento da escola | coordenador, diretor | escola do aluno do documento |
| GET | `/api/documentos/{id}/pdf` | `documentos.py` | helper permitia `admin` global | removido bypass; professor segue bloqueado para documento oficial | aluno, responsavel, coordenador, diretor | dono, responsavel vinculado ou escola |
| GET | `/api/comunicados` | `comunicados.py` | `admin` sem escola listava global | `admin` recebe 403; escola obrigatoria | perfis escolares autenticados | `normalizar_escola_id_usuario` + segmento/turma |
| POST | `/api/comunicados` | `comunicados.py` | aceitava `admin`; professor podia mirar turma sem vinculo | removido `admin`; turma validada por escola e professor por disciplina ativa | professor, coordenador, diretor | escola e turma vinculada |
| POST | `/api/comunicados/{id}/upload` | `comunicados.py` | aceitava `admin` | removido `admin`; upload exige escola/autor quando professor | professor, coordenador, diretor | escola do comunicado |
| DELETE | `/api/comunicados/{id}` | `comunicados.py` | aceitava `admin` | removido `admin` | coordenador, diretor | escola do comunicado |
| GET | `/api/mural` | `mural.py` | `admin` podia listar global | `admin` recebe 403; escola obrigatoria | perfis escolares autenticados | escola e turma do aluno/responsavel |
| POST | `/api/mural` | `mural.py` | aceitava `admin` | removido `admin`; turma validada por escola e professor por vinculo | professor, coordenador, diretor | escola/turma |
| PUT | `/api/mural/{id}/fixar` | `mural.py` | aceitava `admin` | removido `admin`; professor so gerencia proprio post | professor, coordenador, diretor | escola e autor quando professor |
| DELETE | `/api/mural/{id}` | `mural.py` | aceitava `admin` | removido `admin`; professor so gerencia proprio post | professor, coordenador, diretor | escola e autor quando professor |
| POST | `/api/saude/chamados` | `saude.py` | podia criar chamado sem escola resolvida | exige escola via aluno/responsavel | aluno, responsavel | escola do aluno/responsavel |
| GET | `/api/saude/chamados` | `saude.py` | `admin` via rota escolar via dados sensiveis globais | removido acesso `admin`; coord/diretor por escola; aluno/responsavel proprio chamado | aluno, responsavel, coordenador, diretor | solicitante ou escola |
| POST | `/api/suporte/tickets` | `suporte.py` | usuario escolar sem escola poderia criar ticket escolar sem escopo | exige escola para perfis nao admin | autenticados | criador e escola resolvida |
| GET | `/api/suporte/tickets` | `suporte.py` | diretor sem escola poderia cair em escopo inconsistente | diretor exige escola; usuarios comuns so veem proprios tickets | admin global, diretor, proprio usuario | escola do diretor ou criador |
| GET | `/api/cronograma` | `cronograma.py` | qualquer usuario autenticado podia consultar com escola ausente; professor/aluno/responsavel podiam tentar turma indevida | escola obrigatoria; turma validada; aluno/responsavel/professor presos aos vinculos | perfis escolares autenticados | escola, turma propria ou turma de disciplina do professor |
| PUT | `/api/cronograma` | `cronograma.py` | aceitava `admin`; escola/turma/professor com validacao condicional | removido `admin`; turma e professor validados pela escola | coordenador, diretor | escola, turma e professor |
| GET | `/api/calendario` | `calendario.py` | `admin` podia consultar evento escolar/global pela rota comum | `admin` recebe 403; escola obrigatoria | perfis escolares autenticados | escola e turmas visiveis |
| POST | `/api/calendario` | `calendario.py` | aceitava `admin` | removido `admin`; professor continua restrito a turmas vinculadas | professor, coordenador, diretor | escola e turma |
| GET | `/api/calendario/turmas-disponiveis` | `calendario.py` | aceitava `admin` | removido `admin` | professor, coordenador, diretor | escola/turmas do professor |
| POST | `/api/calendario/sync-seed` | `calendario.py` | aluno/responsavel/admin podiam disparar escrita de seed | limitado a gestao escolar | diretor, coordenador | escola do usuario |
| PUT | `/api/calendario/{id}` | `calendario.py` | aceitava `admin` | removido `admin`; professor preso a turmas vinculadas | professor, coordenador, diretor | escola/turma |
| DELETE | `/api/calendario/{id}` | `calendario.py` | aceitava `admin` | removido `admin` | coordenador, diretor | escola |
| GET | `/api/frequencia` | `frequencia.py` | profissionais podiam cair em escopo amplo; admin era bypass | `admin` bloqueado; professor limitado a disciplinas; coord/diretor por escola | aluno, responsavel, professor, coordenador, diretor | aluno proprio, aluno vinculado, disciplina do professor ou escola |
| POST | `/api/frequencia/batch` | `frequencia.py` | aceitava `admin`; nao validava disciplina contra turma/aluno de forma suficiente | removido `admin`; disciplina, turma e aluno validados | professor, coordenador, diretor | disciplina/turma/escola |
| POST | `/api/frequencia/justificativas` | `frequencia.py` | aceitava `admin` | removido `admin`; aluno validado | responsavel, professor, coordenador, diretor | aluno vinculado/escola |
| PUT | `/api/frequencia/justificativas/{id}` | `frequencia.py` | aceitava `admin` | removido `admin`; justificativa por escola | coordenador, diretor | aluno/escola |
| GET | `/api/notas` | `notas.py` | admin podia cair em listagem global; profissional sem escola nao falhava fechado | `admin` bloqueado; coord/diretor exigem escola; professor por disciplina | aluno, responsavel, professor, coordenador, diretor | aluno proprio/vinculado, disciplina do professor ou escola |
| POST | `/api/notas` | `notas.py` | aceitava `admin` | removido `admin`; aluno/disciplina validados | professor, coordenador, diretor | escola, aluno, turma/disciplina |
| PUT | `/api/notas/{id}` | `notas.py` | aceitava `admin` | removido `admin`; aluno/disciplina validados | professor, coordenador, diretor | escola, aluno, turma/disciplina |
| GET | `/api/notas/boletim/{aluno_id}` | `notas.py` | helper permitia `admin` | removido bypass | aluno, responsavel, professor, coordenador, diretor | aluno proprio/vinculado, disciplina do professor ou escola |
| GET | `/api/notas/boletim/{aluno_id}/pdf` | `notas.py` | helper permitia `admin` | removido bypass | aluno, responsavel, professor, coordenador, diretor | aluno proprio/vinculado, disciplina do professor ou escola |
| GET | `/api/tarefas` | `tarefas.py` | admin podia cair em escopo escolar; aluno podia entregar tarefa sem validar escola em caso sem turma | `admin` bloqueado; entrega valida escola | aluno, responsavel, professor, coordenador, diretor | turma/aluno, disciplina do professor ou escola |
| POST | `/api/tarefas` | `tarefas.py` | aceitava `admin`; helper tinha bypass | removido `admin`; disciplina/turma por escola | professor, coordenador, diretor | escola, turma, disciplina |
| DELETE | `/api/tarefas/{id}` | `tarefas.py` | aceitava `admin`; helper tinha bypass | removido `admin` | professor, coordenador, diretor | escola e autor/disciplina quando professor |
| GET | `/api/tarefas/{id}/entregas` | `tarefas.py` | aceitava `admin` | removido `admin` | professor, coordenador, diretor | escola e autor/disciplina quando professor |
| PUT | `/api/tarefas/{id}/entregas/{entrega_id}/corrigir` | `tarefas.py` | aceitava `admin` | removido `admin` | professor, coordenador, diretor | escola e autor/disciplina quando professor |
| GET | `/api/biblioteca/livros` | `biblioteca.py` | admin podia listar global; responsavel podia falhar por nao ter `Usuario.escola_id` | `admin` bloqueado; escola resolvida por vinculo | perfis escolares autenticados | escola via `normalizar_escola_id_usuario` |
| POST/PUT/DELETE | `/api/biblioteca/livros*` | `biblioteca.py` | aceitava `admin`; delete era so admin | removido `admin`; gestao escolar por escola | coordenador, diretor | escola do livro |
| GET | `/api/biblioteca/emprestimos` | `biblioteca.py` | professor podia cair em listagem escolar; responsavel nao via aluno vinculado | professor bloqueado; responsavel por aluno vinculado | aluno, responsavel, coordenador, diretor | aluno proprio/vinculado ou escola |
| POST | `/api/biblioteca/emprestimos` | `biblioteca.py` | aceitava `admin` | removido `admin`; aluno/livro por escola | aluno, coordenador, diretor | aluno proprio ou escola |
| PUT | `/api/biblioteca/emprestimos/{id}/devolver` | `biblioteca.py` | aceitava `admin` | removido `admin` | coordenador, diretor | aluno/escola |
| GET | `/api/analytics/risco-reprovacao` | `risco.py` | aceitava `admin`; aluno/responsavel ja eram bloqueados, mas admin era global | removido `admin`; turma inexistente agora 404 | professor, coordenador, diretor | escola e turmas do professor |
| GET | `/api/analytics/desempenho-turma/{turma_id}` | `risco.py` | aceitava `admin`; turma inexistente podia retornar dados inconsistentes | removido `admin`; turma obrigatoria e da escola | professor, coordenador, diretor | escola e turmas do professor |

## Vazamentos corrigidos

- `GET /api/saude/chamados`: removida resposta global de admin com nome/e-mail/perfil de solicitantes em rota escolar.
- `GET /api/biblioteca/emprestimos`: professor deixa de ver emprestimos de toda a escola.
- `GET /api/documentos` e `GET /api/documentos/{id}/pdf`: admin global deixa de acessar documentos privados pela rota escolar comum.
- `GET /api/notas*`, `GET /api/frequencia*`, `GET /api/analytics/*`: admin global deixa de acessar dados pedagogicos pela rota escolar comum.
- `GET /api/comunicados`, `GET /api/mural`, `GET /api/calendario`, `GET /api/cronograma`: consultas agora exigem escola/vinculo em vez de cair em escopo global.

## Riscos pendentes

- `backend/routers/suporte.py` ainda possui rotas explicitamente globais para `admin`. Isso foi mantido por parecer fluxo de suporte/admin global, nao rota escolar comum.
- `GET /api/conquistas/catalogo` publico e itens de auth/codigo de responsavel continuam pendentes fora desta fase.
- Uploads ainda dependem de MIME declarado pelo cliente, embora continuem com allowlist e assinatura magica basica. Sanitizacao profunda de PDF/imagem ficou fora do escopo.
- Nao foram criados testes automatizados de autorizacao multi-escola.
- Frontend pode ainda mostrar botoes/menus indevidos; a protecao aplicada nesta fase esta no backend.

## Verificacoes executadas

- `git diff --check`
  - Resultado: passou sem erros.
  - Observacao: apenas avisos LF/CRLF esperados no Windows.

- `rg` para `admin`, `require_perfil(...admin...)`, filtros com `escola_id == None` e retornos `None`.
  - Resultado: `admin` remanescente no escopo aparece como bloqueio explicito em rotas escolares ou nas rotas globais de suporte.
  - Resultado: `escola_id == None` remanescente no calendario ficou em branches defensivos agora inacessiveis para usuario sem escola, porque `_current_school_id` falha fechado.

- `py -m compileall backend`
  - Resultado nesta sessao: falhou antes de compilar com `No installed Python found!`.

- `python -m compileall backend`
  - Resultado nesta sessao: falhou porque `python` nao esta no PATH.

## Conclusao

Fase 2: **aprovada com ressalvas**.

As rotas escolares corrigidas agora aplicam autorizacao por perfil e isolamento por escola/vinculo no backend. A ressalva e que a compilacao Python nao pode ser repetida nesta sessao por indisponibilidade do interpretador, e ainda falta uma bateria automatizada de testes de permissao multi-escola.
