# PERFORMANCE FIX PHASE 1

## Resumo

Implementada a Fase 1 de otimizacao de navegacao da sidebar no frontend. O foco foi reduzir refetch e reexecucao de handlers quando o usuario alterna entre modulos ja abertos recentemente.

A principal mudanca foi no router: o cache agora guarda os nos DOM reais da tela por um TTL curto de 45 segundos, em vez de apenas reaproveitar a string HTML e reexecutar o handler. Isso preserva listeners ja associados aos elementos e evita chamadas API desnecessarias ao voltar para um modulo recente.

## Arquivos alterados

- `frontend/assets/js/router.js`
- `frontend/assets/js/app.js`
- `frontend/assets/js/biblioteca.js`
- `frontend/assets/js/calendario.js`
- `frontend/assets/js/dashboard.js`
- `PERFORMANCE_FIX_PHASE_1.md`

## Modulos afetados

- Navegacao geral da sidebar.
- Biblioteca.
- Calendario.
- Dashboard de responsavel.
- Dashboards/modulos em geral que voltam pelo cache do router dentro do TTL.

## Otimizacoes aplicadas

### Router

- Cache simples em memoria por rota com TTL de 45 segundos.
- Reanexacao dos nos DOM reais no cache hit, preservando listeners ja registrados.
- Evita reexecutar o handler pesado quando a rota ja esta cacheada e valida.
- Suporte a refresh forcado com `router.navigate(route, { forceRefresh: true })`.
- Limpeza do cache no logout e quando o usuario/perfil/escola muda.
- Navegacao para a mesma rota continua recarregando, para preservar fluxos que salvam dados e chamam a propria rota.
- Instrumentacao leve via `window.ATLAS_PERF_DEBUG`; quando habilitado, registra tempo por rota e origem (`cache-hit`, `handler`, `error`).

### Biblioteca

- `livros` e `emprestimos` agora carregam em paralelo com `Promise.all`.
- Busca de livros ganhou debounce de 300ms para evitar chamada a cada tecla.
- Resultados antigos de busca/filtro sao ignorados por sequenciador simples.
- Operacoes de mutacao (`criarLivro`, `emprestar`, `devolver`) forcam refresh da rota para evitar mostrar dados obsoletos.

### Calendario

- Removida execucao automatica de `api.calendario.syncSeed()` ao abrir a tela.
- O calendario agora renderiza o mes diretamente na abertura.
- A chamada manual de `syncSeed` foi preservada no handler existente de `btn-sync-seed`.

### Dashboard

- Dashboard de responsavel deixou de chamar `api.auth.me()` dentro do render quando o contexto do usuario ja esta em `auth.user`.
- A remocao evita uma chamada redundante ao entrar no dashboard de responsavel.

## Chamadas API evitadas

- Trocas entre modulos ja carregados recentemente deixam de refazer todas as APIs do handler da rota dentro do TTL.
- Biblioteca evita carregar `livros` e `emprestimos` em sequencia; agora o tempo total tende ao endpoint mais lento.
- Biblioteca reduz chamadas repetidas de busca enquanto o usuario digita.
- Calendario nao dispara mais `POST/acao` de `syncSeed` automaticamente a cada abertura.
- Dashboard de responsavel evita uma chamada redundante a `/auth/me`.

## Cache implementado

- Tipo: cache em memoria no frontend.
- Escopo: por rota.
- TTL: 45 segundos.
- Invalida em logout.
- Invalida quando muda a chave de usuario (`id/perfil/escola_id`).
- Pode ser ignorado com `{ forceRefresh: true }`.
- Nao persiste em `localStorage`, `sessionStorage` ou Service Worker.

## Riscos e limitacoes

- O cache e curto e em memoria; ao recarregar a pagina, tudo e perdido.
- Rotas com dados alterados por outro usuario podem mostrar dados de ate 45 segundos atras ao voltar pelo cache.
- A correcao de N+1 do dashboard professor continua pendente porque exigiria ajuste de backend ou endpoint agregado, fora do escopo desta fase.
- A chamada manual de `syncSeed` do calendario depende do botao existir no HTML; esta fase apenas removeu a execucao automatica pesada.
- Nao foram feitas mudancas em backend, seguranca, autorizacao, CSS ou layout.

## Como testar manualmente

1. Abrir o app autenticado.
2. Abrir DevTools > Network.
3. Entrar em `Biblioteca` e confirmar chamadas para livros/emprestimos.
4. Ir para outro modulo e voltar para `Biblioteca` em menos de 45 segundos.
5. Confirmar que a tela reaparece sem repetir as chamadas principais.
6. Criar livro, registrar emprestimo ou devolver livro e confirmar que a rota recarrega com dados atualizados.
7. Entrar em `Calendario` e confirmar que `syncSeed` nao roda automaticamente ao abrir.
8. Habilitar `window.ATLAS_PERF_DEBUG = true` no console e navegar entre modulos para ver tempos de `cache-hit` e `handler`.
9. Fazer logout e login com outro usuario; confirmar que o cache anterior nao e reaproveitado.

## Comandos executados

- `git status --short`
  - Resultado: havia `PERFORMANCE_AUDIT_ATLAS.md` e `docs/` untracked antes das alteracoes; arquivos da fase ficaram modificados.
- `rg` em `app.js`, `calendario.js`, `biblioteca.js`, `dashboard.js` e `router.js`
  - Resultado: localizados pontos de navegacao, `syncSeed`, listeners e chamadas redundantes.
- `git diff --check`
  - Resultado: sem erros; apenas avisos de CRLF do Git no Windows.
- `rg -n "addEventListener\(" ...`
  - Resultado: listeners locais continuam existindo, mas cache hit do router evita reexecutar handlers e registrar novamente ao voltar para rota cacheada.
- `node --check frontend/assets/js/*.js`
  - Resultado: falhou porque Node tratou os arquivos como CommonJS.
- `Get-Content -Raw ... | node --input-type=module --check`
  - Resultado: passou para `router.js`, `biblioteca.js` e `dashboard.js`; `calendario.js` falhou por corrupcao de encoding no pipe do PowerShell sobre identificador acentuado preexistente.
- Copia temporaria para `.codex_tmp_jscheck/*.mjs` e `node --check`
  - Resultado: passou para `router`, `biblioteca`, `calendario` e `dashboard`.
- `Remove-Item -LiteralPath .codex_tmp_jscheck -Recurse -Force`
  - Resultado: temporarios removidos.

## Pendencias

- Medir no navegador real o tempo antes/depois com DevTools Performance e Network.
- Avaliar endpoint agregado para dashboard professor para eliminar N+1 de entregas.
- Avaliar cache de contexto global do usuario em uma fase posterior, sem mexer em seguranca nesta fase.
- Revisar modulos mais pesados restantes depois de confirmar ganhos da Fase 1.

## Conclusao

Aprovada com ressalvas. A Fase 1 reduziu refetch e reexecucao de handlers nas trocas recentes pela sidebar, sem alterar backend, seguranca, layout ou arquitetura. Permanecem gargalos que dependem de medicao em navegador e possiveis ajustes de backend em fases futuras.
