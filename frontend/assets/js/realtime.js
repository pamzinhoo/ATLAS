import { api, getWsApiBase } from './api.js';
import { notify } from './notify.js';
import { router } from './router.js';

let ws = null;
let reconnectTimer = null;
let reconnectDelay = 1000;
const MAX_RECONNECT_DELAY = 30000;
let manuallyClosed = false;

function scheduleReconnect() {
  if (manuallyClosed || reconnectTimer) return;
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    connectRealtime();
  }, reconnectDelay);
  reconnectDelay = Math.min(reconnectDelay * 2, MAX_RECONNECT_DELAY);
}

function refreshRouteIfOpen(rota) {
  if (!rota) return;
  router.invalidate(rota);
  if (window.atlasCurrentRoute === rota) {
    router.navigate(rota, { forceRefresh: true });
  }
}

function handleMessage(payload) {
  if (payload?.type === 'notificacao_nova') {
    if (payload.titulo) notify.info(payload.titulo);
    window.dispatchEvent(new CustomEvent('atlas:notificacoes-atualizadas'));
    // Avisos (comunicados) chegam via notificacao_nova, um por destinatario -
    // sem isso a lista so atualiza quando o usuario sai e volta pra pagina.
    if (payload.tipo === 'comunicado' || payload.tipo === 'comunicado_global') {
      refreshRouteIfOpen('avisos');
    }
  }
  if (payload?.type === 'conteudo_novo' || payload?.type === 'conteudo_removido') {
    refreshRouteIfOpen(payload.rota);
  }
}

export async function connectRealtime() {
  manuallyClosed = false;
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;

  let ticket = '';
  try {
    ticket = (await api.realtime.wsTicket())?.token || '';
  } catch {
    scheduleReconnect();
    return;
  }

  const wsUrl = `${getWsApiBase().replace(/^http/i, 'ws')}/realtime/ws?token=${encodeURIComponent(ticket)}`;

  try {
    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      reconnectDelay = 1000;
    };

    ws.onmessage = (e) => {
      try {
        handleMessage(JSON.parse(e.data));
      } catch {}
    };

    ws.onclose = () => {
      ws = null;
      scheduleReconnect();
    };

    ws.onerror = () => {
      ws?.close();
    };
  } catch {
    scheduleReconnect();
  }
}

export function disconnectRealtime() {
  manuallyClosed = true;
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  reconnectDelay = 1000;
  if (ws) {
    ws.onclose = null;
    ws.close();
    ws = null;
  }
}

document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible' && !manuallyClosed) {
    if (!ws || ws.readyState === WebSocket.CLOSED) connectRealtime();
  }
});
