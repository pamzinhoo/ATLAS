const routes = {};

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

    container.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando...</div>';
    try {
      const html = await handler();
      container.innerHTML = html || '';
      // Scroll to top
      document.getElementById('content-area')?.scrollTo(0, 0);
      // Fire init event
      window.dispatchEvent(new CustomEvent('atlas:page-loaded', { detail: { route } }));
    } catch (e) {
      container.innerHTML = `<div style="color:#dc2626;padding:20px">Erro ao carregar: ${e.message}</div>`;
    }
  },
};
