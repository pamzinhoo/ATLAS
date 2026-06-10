// Para producao: defina window.ATLAS_API_URL no HTML do deploy antes deste script.
// Exemplo: <script>window.ATLAS_API_URL = 'https://atlas-api.onrender.com/api';</script>

const ATLAS_DEFAULT_API_URL = (() => {
  const host = window.location.hostname || 'localhost';

  if (host === 'localhost' || host === '127.0.0.1') {
    return `${window.location.protocol}//${host}:8000/api`;
  }

  // P0: em producao usa a mesma origem (API e frontend no mesmo dominio)
  // ou a variavel ATLAS_API_URL definida antes deste script.
  return `${window.location.origin}/api`;
})();

window.ATLAS_CONFIG = {
  apiUrl: window.ATLAS_API_URL || ATLAS_DEFAULT_API_URL,
};