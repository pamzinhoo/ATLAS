const routes = {};
const routeCache = new Map();
const ROUTE_CACHE_TTL_MS = 45 * 1000;
// Rotas com dados vivos (contagens de tarefas, notas, avisos...): sempre renderizam de novo.
const NO_CACHE_ROUTES = new Set(['dashboard']);
let navigationId = 0;
let activeRoute = null;

function now() {
  return Date.now();
}

function getUserCacheKey() {
  if (typeof window.atlasCacheUserKey === 'function') {
    return window.atlasCacheUserKey();
  }
  return 'anonymous';
}

function isCacheEntryValid(entry, userKey) {
  return entry
    && entry.userKey === userKey
    && now() - entry.createdAt <= ROUTE_CACHE_TTL_MS
    && Array.isArray(entry.nodes)
    && entry.nodes.length > 0;
}

function saveActiveRoute(container) {
  if (!activeRoute || !container?.childNodes?.length) return;
  if (NO_CACHE_ROUTES.has(activeRoute)) return;
  // Mantem a hora da renderizacao: sair da rota nao renova o prazo do cache.
  const prev = routeCache.get(activeRoute);
  routeCache.set(activeRoute, {
    nodes: Array.from(container.childNodes),
    createdAt: prev?.createdAt ?? now(),
    userKey: getUserCacheKey(),
  });
}

function logPerf(route, start, source) {
  if (!window.ATLAS_PERF_DEBUG) return;
  console.debug(`[atlas:router] ${route} ${source} ${Math.round(performance.now() - start)}ms`);
}

export function clearRouteCache() {
  routeCache.clear();
  activeRoute = null;
}

export const router = {
  register(name, handler) {
    routes[name] = handler;
  },

  clearCache() {
    clearRouteCache();
  },

  invalidate(route) {
    routeCache.delete(route);
  },

  async navigate(route, options = {}) {
    const start = performance.now();
    const forceRefresh = options === true || !!options.forceRefresh;
    const fromHistory = options !== true && !!options?.fromHistory;
    if (typeof window.atlasCanAccessRoute === 'function' && !window.atlasCanAccessRoute(route)) {
      window.atlasCurrentRoute = route;
      if (typeof window.atlasHandleBlockedRoute === 'function') {
        window.atlasHandleBlockedRoute(route);
      }
      return;
    }
    window.atlasCurrentRoute = route;
    const handler = routes[route] || routes['dashboard'];
    if (!handler) return;
    // Historico do navegador: o "voltar" do celular volta para a tela anterior
    // em vez de fechar o app.
    if (!fromHistory) {
      try {
        if (!window.history.state?.atlasRoute) window.history.replaceState({ atlasRoute: route }, '');
        else if (window.history.state.atlasRoute !== route) window.history.pushState({ atlasRoute: route }, '');
      } catch {}
    }

    // Update active state
    document.querySelectorAll('.nav-item, .nav-subitem, .quick-btn, .nav-submenu').forEach(el => {
      el.classList.remove('active');
      if (el.classList.contains('nav-item')) el.classList.remove('open');
      if (el.classList.contains('nav-submenu')) el.classList.remove('open');
      if (el.dataset.route === route) el.classList.add('active');
    });
    const activeSub = document.querySelector(`.nav-subitem[data-route="${route}"]`);
    const parentMenu = activeSub?.parentElement;
    const parentItem = parentMenu?.previousElementSibling;
    if (parentMenu?.classList.contains('nav-submenu') && parentItem?.classList.contains('nav-item')) {
      parentItem.classList.add('active', 'open');
      parentMenu.classList.add('open');
    }

    const container = document.getElementById('page-content');
    if (!container) return;

    const currentNavigation = ++navigationId;
    const userKey = getUserCacheKey();
    const cachedRoute = routeCache.get(route);
    const canUseCache = !forceRefresh && route !== activeRoute && isCacheEntryValid(cachedRoute, userKey);
    let loadingTimer = null;

    if (canUseCache) {
      saveActiveRoute(container);
      container.replaceChildren(...cachedRoute.nodes);
      activeRoute = route;
      document.getElementById('content-area')?.scrollTo(0, 0);
      window.scrollTo(0, 0);
      logPerf(route, start, 'cache-hit');
      return;
    }

    saveActiveRoute(container);
    // Renderizacao nova: descarta a entrada antiga para o prazo contar a partir de agora.
    routeCache.delete(route);

    loadingTimer = setTimeout(() => {
      if (currentNavigation === navigationId) {
        container.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando...</div>';
      }
    }, 120);

    try {
      const html = await handler();
      if (currentNavigation !== navigationId) return;
      if (loadingTimer) clearTimeout(loadingTimer);
      container.innerHTML = html || '';
      activeRoute = route;
      if (!NO_CACHE_ROUTES.has(route)) {
        routeCache.set(route, {
          nodes: Array.from(container.childNodes),
          createdAt: now(),
          userKey,
        });
      }
      // Scroll to top
      document.getElementById('content-area')?.scrollTo(0, 0);
      window.scrollTo(0, 0);
      // Fire init event
      window.dispatchEvent(new CustomEvent('atlas:page-loaded', { detail: { route } }));
      logPerf(route, start, 'handler');
    } catch (e) {
      if (currentNavigation !== navigationId) return;
      if (loadingTimer) clearTimeout(loadingTimer);
      container.innerHTML = `<div class="card"><h2>Não foi possível carregar esta área</h2><p style="color:var(--text-light);line-height:1.6;margin:0">${e.message || 'Tente novamente em alguns instantes.'}</p></div>`;
      logPerf(route, start, 'error');
    }
  },
};

// Botao "voltar" (navegador, Android, PWA): reabre a rota anterior do app.
window.addEventListener('popstate', (event) => {
  const route = event.state?.atlasRoute;
  const app = document.getElementById('app');
  if (!route || !app || app.style.display === 'none') return;
  // "Voltar" do celular fecha a janela aberta junto com a troca de tela.
  document.querySelectorAll('.modal-overlay.open').forEach(m => m.classList.remove('open'));
  router.navigate(route, { fromHistory: true });
});
