window.atlasReactShellReady = new Promise((resolve) => {
  const rootEl = document.getElementById('atlas-react-root');
  const template = document.getElementById('atlas-shell-template');

  if (!rootEl || !template) {
    resolve();
    return;
  }

  const html = template.innerHTML;

  // Antes o React era baixado do esm.sh (8 requisicoes, ~64 KB, CDN externo)
  // so para injetar este HTML estatico via dangerouslySetInnerHTML; o login
  // inteiro esperava esse download. O resultado no DOM e o mesmo.
  rootEl.innerHTML = `<div id="atlas-react-shell">${html}</div>`;

  template.remove();
  bindLoginThemeToggle();
  resolve();
});

await window.atlasReactShellReady;

function bindLoginThemeToggle() {
  const themeBtn = document.getElementById('login-theme-toggle');
  if (!themeBtn || themeBtn.dataset.atlasThemeBound === '1') return;

  const syncThemeButton = () => {
    const dark = document.body.classList.contains('dark-mode');
    themeBtn.innerHTML = dark
      ? '<i class="ph ph-sun" aria-hidden="true"></i><span>Modo claro</span>'
      : '<i class="ph ph-moon-stars" aria-hidden="true"></i><span>Modo escuro</span>';
    themeBtn.setAttribute('aria-label', dark ? 'Ativar modo claro' : 'Ativar modo escuro');
  };

  themeBtn.dataset.atlasThemeBound = '1';
  syncThemeButton();
  themeBtn.addEventListener('click', () => {
    let a11y = {};
    try { a11y = JSON.parse(localStorage.getItem('atlas_a11y') || '{}'); } catch {}
    a11y.darkMode = !document.body.classList.contains('dark-mode');
    // localStorage pode lançar em modo privado (iOS) ou com cota cheia:
    // o tema deve alternar mesmo sem conseguir persistir.
    try { localStorage.setItem('atlas_a11y', JSON.stringify(a11y)); } catch {}
    document.body.classList.toggle('dark-mode', !!a11y.darkMode);
    syncThemeButton();
  });
}
