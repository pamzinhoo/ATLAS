// Para producao, defina ATLAS_API_URL antes deste script ou sobrescreva aqui:
// window.ATLAS_API_URL = 'https://atlas-api.onrender.com/api';

const ATLAS_DEFAULT_API_URL = (() => {
  const host = window.location.hostname || 'localhost';

  if (host === 'localhost' || host === '127.0.0.1') {
    return `${window.location.protocol}//${host}:8000/api`;
  }

  return 'http://localhost:8000/api';
})();

window.ATLAS_CONFIG = {
  apiUrl: window.ATLAS_API_URL || ATLAS_DEFAULT_API_URL,
};