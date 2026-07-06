const ATLAS_DEFAULT_API_URL = (() => {
  const host = window.location.hostname || 'localhost';

  if (host === 'localhost' || host === '127.0.0.1') {
    return `${window.location.protocol}//${host}:8000/api`;
  }

  const configured =
    window.ATLAS_API_URL ||
    window.ATLAS_BACKEND_URL ||
    localStorage.getItem('ATLAS_API_URL') ||
    document.querySelector('meta[name="atlas-api-url"]')?.content;

  if (configured) {
    return configured.replace(/\/$/, '');
  }

  // Producao: caminho relativo, proxiado pelo _redirects do Netlify ate o
  // backend no Render. Mantem o cookie de sessao como "primeira parte" do
  // ponto de vista do navegador, evitando bloqueio de cookie de terceiros em
  // modo anonimo/Safari/Firefox. Para apontar direto para outro backend,
  // defina window.ATLAS_API_URL antes de carregar este arquivo.
  return '/api';
})();

// URL absoluta do backend (sem proxy). O _redirects do Netlify so encaminha
// HTTP normal, entao o WebSocket do chat precisa da origem real do backend.
const ATLAS_ABSOLUTE_API_URL = (() => {
  const host = window.location.hostname || 'localhost';

  if (host === 'localhost' || host === '127.0.0.1') {
    return `${window.location.protocol}//${host}:8000/api`;
  }

  const configured =
    window.ATLAS_API_URL ||
    window.ATLAS_BACKEND_URL ||
    localStorage.getItem('ATLAS_API_URL') ||
    document.querySelector('meta[name="atlas-api-url"]')?.content;

  if (configured && /^https?:\/\//i.test(configured)) {
    return configured.replace(/\/$/, '');
  }

  return 'https://atlas-api-dixg.onrender.com/api';
})();

window.ATLAS_CONFIG = {
  apiUrl: ATLAS_DEFAULT_API_URL,
  wsApiUrl: ATLAS_ABSOLUTE_API_URL,
};
