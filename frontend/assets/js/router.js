const routes = {};
const routeCache = new Map();
let navigationId = 0;

export const router = {
  register(name, handler) {
    routes[name] = handler;
  },

  async navigate(route) {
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

    // Update active state
    document.querySelectorAll('.nav-item, .nav-subitem, .quick-btn').forEach(el => {
      el.classList.remove('active');
      if (el.dataset.route === route) el.classList.add('active');
    });

    const container = document.getElementById('page-content');
    if (!container) return;

    const currentNavigation = ++navigationId;
    const cachedHtml = routeCache.get(route);
    let loadingTimer = null;

    if (cachedHtml) {
      container.innerHTML = cachedHtml;
      document.getElementById('content-area')?.scrollTo(0, 0);
      window.dispatchEvent(new CustomEvent('atlas:page-loaded', { detail: { route } }));
    } else {
      loadingTimer = setTimeout(() => {
        if (currentNavigation === navigationId) {
          container.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando...</div>';
        }
      }, 120);
    }

    try {
      const html = await handler();
      if (currentNavigation !== navigationId) return;
      if (loadingTimer) clearTimeout(loadingTimer);
      container.innerHTML = html || '';
      routeCache.set(route, html || '');
      // Scroll to top
      document.getElementById('content-area')?.scrollTo(0, 0);
      // Fire init event
      window.dispatchEvent(new CustomEvent('atlas:page-loaded', { detail: { route } }));
    } catch (e) {
      if (currentNavigation !== navigationId) return;
      if (loadingTimer) clearTimeout(loadingTimer);
      container.innerHTML = `<div style="color:#dc2626;padding:20px">Erro ao carregar: ${e.message}</div>`;
    }
  },
};
