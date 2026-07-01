# PERFORMANCE AUDIT ATLAS

## Resumo executivo

A causa mais provável da lentidão ao trocar abas/módulos é uma combinação de:

1. o roteador frontend reexecuta o handler do módulo e refaz chamadas API mesmo quando já existe HTML em cache;
2. vários módulos carregam listas inteiras sem cache em memória e sem paginação;
3. alguns módulos fazem chamadas sequenciais ou N+1;
4. algumas rotas backend usadas por navegação executam consultas pesadas, agregações em Python ou queries dentro de loops.

O gargalo parece mais forte no fluxo frontend + API do que em CSS/layout. A troca de sidebar dispara renderização completa por `innerHTML` e chamadas de rede por módulo. Se a API estiver em Render/free tier ou com latência alta, duas ou três chamadas sequenciais facilmente viram 3 segundos.

## Gargalos encontrados

### CRÍTICO

- Arquivo: `frontend/assets/js/router.js`
- Função/rota: `router.navigate(route)`
- Causa: `routeCache` injeta HTML cacheado, mas o handler é sempre executado em seguida. Isso refaz chamadas API e re-renderiza a tela mesmo em módulos visitados antes.
- Impacto: a navegação não evita rede; apenas mostra conteúdo antigo enquanto espera a nova execução. Em módulos lentos, a troca continua custando o tempo total das APIs.
- Como corrigir: separar cache visual de refresh de dados. Para rotas cacheáveis, retornar imediatamente e atualizar em background, ou invalidar cache apenas após mutações.

- Arquivo: `frontend/assets/js/dashboard.js`
- Função/rota: `renderProfDash`
- Causa: carrega `/tarefas/` e `/notas/`, depois faz `Promise.all(tarefas.map(t => api.get(/tarefas/{id}/entregas)))`.
- Impacto: N+1 no dashboard do professor. Com 20 tarefas, são 22 chamadas só para abrir o dashboard.
- Como corrigir: criar endpoint resumido de pendências ou retornar contagem de entregas pendentes em `/tarefas/`.

- Arquivo: `frontend/assets/js/calendario.js`
- Função/rota: `syncSeedAndRender`
- Causa: ao abrir o calendário, chama `renderMonth()` e depois chama `api.calendario.syncSeed()` automaticamente para perfis permitidos; se importar eventos, chama `renderMonth()` de novo.
- Impacto: entrar no calendário pode disparar GET de eventos + POST de seed + outro GET. Além disso, `sync-seed` faz escrita no backend durante navegação.
- Como corrigir: remover sync automático da entrada do módulo; deixar seed manual ou rodar uma vez em job/boot controlado.

### ALTO

- Arquivo: `frontend/assets/js/biblioteca.js`
- Função/rota: `renderBiblioteca`
- Causa: chama `api.biblioteca.livros()` e depois `api.biblioteca.emprestimos()` em sequência.
- Impacto: latências somam. Duas chamadas de 1,5s viram 3s antes de renderizar.
- Como corrigir: usar `Promise.all` e cachear listas enquanto não houver mutação.

- Arquivo: `frontend/assets/js/app.js`
- Função/rota: `showApp`, `refreshUserContext`, `loadNotifications`
- Causa: `/auth/me` é chamado no login, no `showApp` quando não recebe `preloadedMe`, em fluxos de PDF e em alguns dashboards; notificações são carregadas ao abrir app e a cada 60s.
- Impacto: contexto do usuário é recarregado mais do que o necessário. Em navegação normal isso não ocorre em todo clique, mas impacta dashboard, login e fluxos específicos.
- Como corrigir: usar o `auth.user` já atualizado como cache de sessão e chamar `/auth/me` só em reload, mudança de vínculo, modo suporte ou erro 401.

- Arquivo: `frontend/assets/js/notas.js`, `frontend/assets/js/frequencia.js`, `frontend/assets/js/tarefas.js`
- Função/rota: `renderLancarNotas`, `renderRegistrarFrequência`, `renderGerenciarTarefas`
- Causa: módulos buscam `/admin/turmas`, `/admin/alunos`, `/admin/disciplinas` repetidamente; várias listas são carregadas inteiras e depois filtradas no frontend.
- Impacto: repetição de dados comuns em cada entrada ou ação. Escolas maiores pagam alto custo de rede e renderização.
- Como corrigir: cache simples por sessão para turmas/disciplinas/alunos e endpoints filtrados por turma quando o frontend só precisa de uma turma.

- Arquivo: `backend/routers/risco.py`
- Função/rota: `GET /api/analytics/risco-reprovacao`, `GET /api/analytics/desempenho-turma/{turma_id}`
- Causa: para cada aluno, busca notas e faz `count()` de frequência; em `desempenho-turma`, busca notas por aluno duas vezes.
- Impacto: N+1 backend. Em turmas/escolas grandes, esse endpoint pode dominar a navegação do dashboard de coordenador/diretor e do módulo risco.
- Como corrigir: agregar notas/frequência por aluno em queries agrupadas, evitando loop com consultas por aluno.

### MÉDIO

- Arquivo: `backend/routers/admin.py`
- Função/rota: `GET /api/admin/metricas`
- Causa: carrega todos os registros de frequência com `q_freq.all()` e calcula percentual em Python.
- Impacto: dashboard/admin fica proporcional ao total histórico de frequência.
- Como corrigir: calcular `total` e `presentes` com `COUNT`/`SUM` no banco.

- Arquivo: `backend/routers/admin.py`, `backend/routers/biblioteca.py`, `backend/routers/notas.py`, `backend/routers/frequencia.py`, `backend/routers/documentos.py`
- Função/rota: listagens principais
- Causa: múltiplos endpoints usam `.all()` sem `limit`, `offset` ou paginação.
- Impacto: quanto maior a escola, maior o payload e o tempo de serialização/renderização.
- Como corrigir: paginação em listas administrativas e filtros por turma/status/data quando aplicável.

- Arquivo: `frontend/assets/js/*.js`
- Função/rota: diversos renders de módulo
- Causa: telas são recriadas via `innerHTML` completo; listeners são reanexados após cada render.
- Impacto: custo de DOM cresce com tabelas grandes. O padrão é aceitável para telas pequenas, mas caro em listas grandes.
- Como corrigir: render parcial para tabelas grandes, event delegation e paginação/virtualização antes de montar centenas de linhas.

- Arquivo: `frontend/assets/js/biblioteca.js`
- Função/rota: busca de livros
- Causa: `input` de busca chama API a cada tecla, sem debounce.
- Impacto: digitação rápida dispara múltiplas chamadas concorrentes e pode travar a UI/rede.
- Como corrigir: debounce de 250-400ms e cancelamento/ignorar respostas antigas.

- Arquivo: `frontend/assets/js/comunicados.js`
- Função/rota: mudança de segmento/turma
- Causa: ao selecionar segmento `turma`, carrega turmas via `api.coordenador.turmas()` dentro do evento.
- Impacto: chamada extra sob interação; poderia usar cache de turmas já disponível.
- Como corrigir: pré-carregar ou cachear turmas por sessão.

### BAIXO

- Arquivo: `frontend/assets/js/app.js`, `frontend/sw.js`
- Função/rota: registro de Service Worker
- Causa: no carregamento, o app chama `navigator.serviceWorker.getRegistrations().then(regs => regs.forEach(r => r.unregister()))` e depois registra `sw.js` em produção.
- Impacto: não explica cada clique da sidebar, mas enfraquece cache estático e pode piorar reload/primeira navegação.
- Como corrigir: não desregistrar SW em produção a cada load; controlar atualização por versão.

- Arquivo: `frontend/assets/css/main.css`, `frontend/assets/js/app.js`
- Função/rota: arquivos estáticos globais
- Causa: `main.css` tem cerca de 219 KB e `app.js` cerca de 110 KB; todos os módulos principais são importados pelo grafo de `app.js`.
- Impacto: carga inicial maior. Depois de carregado, não é a causa principal dos 3s por clique.
- Como corrigir: manter como baixa prioridade; dividir bundle/módulos só se medição mostrar custo inicial relevante.

## Chamadas API por módulo

| módulo | chamadas feitas ao entrar | paralelas ou sequenciais | repetidas/desnecessárias | sugestão |
|---|---|---|---|---|
| Dashboard aluno | `/frequencia/percentual/{aluno_id}`, `/notas`, `/conquistas`, `/tarefas` | paralelas | repete dados usados nos módulos Notas/Frequência/Tarefas | cache curto por rota ou endpoint resumo |
| Dashboard professor | `/tarefas`, `/notas`, depois `/tarefas/{id}/entregas` para cada tarefa | parcialmente paralelo, com N+1 depois | muito caro conforme número de tarefas | endpoint de resumo de pendências |
| Dashboard coordenador/diretor | `/analytics/risco-reprovacao`, `/frequencia` | paralelas | `/frequencia` pode retornar histórico grande | endpoint agregado mensal/resumo |
| Dashboard responsável | `/auth/me`, `/frequencia/percentual/{aluno_id}`, `/notas`, `/conquistas`, `/tarefas` | paralelas | `/auth/me` duplica contexto já em `auth.user` | usar cache de usuário |
| Dashboard admin | `/admin/metricas`, `/admin-global/dashboard`, `/contracts/admin` | paralelas | métricas podem ser pesadas no backend | otimizar agregados e cache curto |
| Notas aluno/responsável | `/notas?ano_letivo=...` | única | sem cache entre dashboard e módulo | cache por ano/aluno |
| Lançar notas | entrada: `/admin/turmas`; ao carregar: `/admin/alunos`, `/admin/disciplinas?turma_id`, `/notas` | entrada única; carregamento paralelo | `/admin/alunos` traz escola inteira e filtra no frontend | endpoint alunos por turma |
| Frequência aluno/responsável | `/frequencia/percentual/{aluno_id}` e `/frequencia` | sequenciais | histórico completo para mostrar só 20 linhas | `Promise.all` e endpoint limitado |
| Registrar frequência | entrada: `/admin/turmas`; ao carregar: `/admin/alunos`, `/admin/disciplinas?turma_id` | carregamento paralelo | `/admin/alunos` escola inteira | endpoint alunos por turma |
| Tarefas aluno | `/tarefas` | única | sem cache entre dashboard e módulo | cache até mutação/entrega |
| Tarefas professor/gestão | `/tarefas`, `/admin/turmas` | paralelas | dados recarregados sempre | cache turmas e tarefas por sessão |
| Entregas de tarefa | `/tarefas/{id}/entregas` | sob clique | ok isolado, mas dashboard professor faz N+1 | mover contagem para `/tarefas` |
| Biblioteca | `/biblioteca/livros`, depois `/biblioteca/emprestimos` | sequenciais | deve ser paralelo; busca sem debounce | `Promise.all` e debounce |
| Calendário | `/calendario/turmas-disponiveis`, `/calendario?mes=...`, `/calendario/sync-seed`, talvez novo `/calendario?mes=...` | sequencial/assíncrono via timeout | sync automático é desnecessário e faz escrita | remover sync automático |
| Comunicados | `/comunicados`; se segmento turma: `/coordenador/turmas` | entrada única; evento sob demanda | turmas podem ser cacheadas | cache de turmas |
| Caixa de entrada | `/comunicados/notificacoes` | única | também chamada por badge a cada 60s | ok, mas evitar backfill pesado a cada chamada |
| Mural | `/mural` | única | retorna até 50 posts | ok médio; cache curto |
| Reuniões professor/admin | `/reunioes/slots` | única | sem paginação/data padrão | filtro por período |
| Reuniões responsável | `/reunioes/meus-agendamentos`, `/reunioes/slots?apenas_disponiveis=true` | paralelas | ok | manter |
| Laboratórios | entrada: `/laboratorios`; ao escolher lab/data: `/laboratorios/reservas` | sob demanda | ok | manter, talvez cache por dia |
| Documentos | `/documentos` | única | sem paginação | paginar se crescer |
| Risco | `/admin/turmas`, `/analytics/risco-reprovacao` | paralelas | backend pesado | otimizar queries |
| Chat | `/admin/turmas`; ao abrir turma: `/chat/historico/{turma_id}` + websocket | sequencial por escolha | ok, histórico limitado | manter |

## Problemas no frontend

- `router.navigate` usa cache de HTML, mas sempre reexecuta o handler e refaz chamadas.
- Muitos módulos recriam tela inteira com `container.innerHTML = html`.
- Vários handlers são registrados após `setTimeout`, o que atrasa inicialização e dificulta saber quando a tela está pronta.
- Listeners são reanexados a cada render; em geral o DOM antigo é substituído, então não há vazamento óbvio, mas o custo de setup se repete.
- Busca da biblioteca não tem debounce.
- Listas comuns (`turmas`, `alunos`, `disciplinas`) são chamadas repetidamente por módulos diferentes.
- O dashboard do professor faz N+1 de entregas.
- O calendário faz trabalho de escrita/sincronização ao abrir a tela.
- O dashboard do responsável chama `/auth/me` mesmo já havendo contexto em `auth.user`.
- PDFs em Notas/Documentos chamam `/auth/me` como tentativa de refresh antes de refazer `fetch`, mas isso é pontual e não explica sidebar.

## Problemas no backend

- Rotas de listagem sem paginação: `/admin/alunos`, `/admin/usuarios`, `/biblioteca/livros`, `/biblioteca/emprestimos`, `/notas`, `/frequencia`, `/documentos`, `/comunicados`.
- `GET /api/admin/metricas` carrega todas as frequências e calcula percentual em Python.
- `GET /api/analytics/risco-reprovacao` faz consultas de notas/frequência por aluno.
- `GET /api/analytics/desempenho-turma/{turma_id}` busca notas por aluno em loops e repete trabalho.
- `GET /api/tarefas` consulta entrega por tarefa para aluno/responsável dentro do loop.
- `GET /api/comunicados/notificacoes` chama `_backfill_comunicado_notificacoes`, que consulta comunicados e pode inserir notificações durante leitura.
- `POST /api/calendario/sync-seed` apaga e recria eventos seed; hoje pode ser chamado ao abrir calendário.
- Alguns endpoints retornam payloads completos quando o frontend só precisa de resumo/contagem.

## Correções recomendadas

### Ganhos rápidos

- Corrigir `router.navigate` para não refazer handler quando usar cache válido.
- Remover `syncSeedAndRender` automático do calendário; deixar botão manual.
- Trocar chamadas sequenciais independentes por `Promise.all`, começando por Biblioteca e Frequência aluno.
- Cachear em memória `auth.user`, `turmas`, `disciplinas por turma`, `alunos por turma` e listas de módulo com TTL curto.
- Adicionar debounce na busca da Biblioteca.
- Evitar `/auth/me` em dashboard responsável quando `auth.user` já tem `responsavel_aluno_nome` e IDs.

### Correções médias

- Criar endpoint de resumo para dashboard do professor com contagem de entregas pendentes.
- Criar endpoint `alunos?turma_id=` ou usar endpoint existente filtrado no backend para Notas/Frequência.
- Limitar `/frequencia` para histórico recente por padrão quando usado em tela de aluno/responsável.
- Paginar documentos, comunicados, biblioteca e usuários administrativos.
- Mover agregados de `admin/metricas` para SQL.
- Otimizar `analytics/risco-reprovacao` com agregações em lote.

### Melhorias futuras

- Medir com `performance.mark` no `router.navigate` e logs de duração por endpoint.
- Criar cache por rota com política de invalidação após mutações.
- Usar render parcial/event delegation em tabelas grandes.
- Dividir carregamento de módulos pouco usados se o tempo inicial virar problema.
- Revisar Service Worker para atualização versionada sem unregister em todo load.

## Plano de otimização sugerido

1. Reduzir chamadas duplicadas
   - ajustar `routeCache` para evitar refetch automático;
   - remover sync automático do calendário;
   - evitar `/auth/me` quando já houver contexto válido.

2. Cachear contexto do usuário
   - usar `auth.user` como fonte primária durante navegação;
   - chamar `/auth/me` só em reload, login, mudança de vínculo, modo suporte, refresh manual ou 401.

3. Paralelizar chamadas independentes
   - Biblioteca: livros + empréstimos;
   - Frequência aluno: percentual + registros;
   - qualquer tela que faça awaits independentes em sequência.

4. Melhorar renderização
   - evitar render completo para tabelas grandes;
   - aplicar event delegation;
   - reduzir `setTimeout` para bind de eventos após render.

5. Paginar listas pesadas
   - `/admin/alunos`, `/admin/usuarios`, `/frequencia`, `/notas`, `/biblioteca/emprestimos`, `/documentos`, `/comunicados`;
   - adicionar filtros obrigatórios por turma/data onde a tela não precisa da escola inteira.

6. Otimizar queries backend
   - substituir loops por agregações em SQL;
   - eliminar N+1 em risco, desempenho, tarefas/entregas;
   - adicionar índices conforme filtros reais medidos.

## Observações de auditoria

- Não foram feitas alterações de código nesta etapa.
- A análise foi estática; não houve medição em navegador ou profiling real.
- Para confirmar a causa exata dos 3 segundos, o próximo passo deve ser medir `router.navigate` com tempos por handler e capturar waterfall de Network no DevTools.
