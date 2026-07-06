import { api, getWsApiBase } from './api.js';
import { auth } from './auth.js';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

let ws = null;
let currentTurmaId = null;

export async function renderChat() {
  let turmas = [];
  try { turmas = await api.admin.turmas(); } catch {}

  const perfil = auth.getPerfil();
  const defaultTurma = turmas[0];

  setTimeout(() => initChat(defaultTurma?.id), 100);

  window.addEventListener('atlas:page-loaded', function h(e) {
    if (e.detail.route === 'chat') {
      initChat(document.getElementById('chat-turma-sel')?.value || defaultTurma?.id);
    } else {
      closeWs();
      window.removeEventListener('atlas:page-loaded', h);
    }
  });

  return `
    <div class="section-title">CHAT DA TURMA</div>
    <div style="margin-bottom:12px;display:flex;align-items:center;gap:10px;flex-wrap:wrap">
      <div class="field" style="margin:0">
        <label style="font-size:12px">Turma</label>
        <select id="chat-turma-sel" style="padding:8px 12px;border:1.5px solid #e2e8f0;border-radius:8px;font-size:14px">
          ${turmas.map(t => `<option value="${esc(t.id)}">${esc(t.nome)}</option>`).join('')}
        </select>
      </div>
      <button class="btn btn-primary btn-sm" id="btn-trocar-turma">Entrar</button>
      <span id="chat-status" style="font-size:12px;color:var(--text-light)">Conectando...</span>
    </div>
    <div class="chat-wrap">
      <div class="chat-header" id="chat-header">Carregando...</div>
      <div class="chat-messages" id="chat-msgs"></div>
      <div class="chat-input-row">
        <input type="text" class="chat-input" id="chat-input" placeholder="Digite sua mensagem..." autocomplete="off">
        <button class="chat-send" id="chat-send-btn">Enviar</button>
      </div>
    </div>`;
}

function closeWs() {
  if (ws) { try { ws.close(); } catch {} ws = null; }
}

async function initChat(turmaId) {
  if (!turmaId) return;
  closeWs();
  currentTurmaId = turmaId;

  const msgsEl = document.getElementById('chat-msgs');
  const statusEl = document.getElementById('chat-status');
  const headerEl = document.getElementById('chat-header');
  if (!msgsEl) return;

  msgsEl.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
  if (statusEl) statusEl.textContent = 'Conectando...';

  // Load history via REST first
  try {
    const hist = await api.chat.historico(turmaId);
    msgsEl.innerHTML = '';
    hist.forEach(m => appendMsg(msgsEl, m));
    scrollToBottom(msgsEl);
  } catch {}

  // WebSocket: vai direto pra origem real do backend (o proxy do front so
  // encaminha HTTP normal) autenticado por um ticket de curta duracao, ja
  // que o cookie httpOnly da sessao normal fica escopado ao dominio do
  // proxy e nao acompanha esse handshake direto.
  let ticket = '';
  try {
    ticket = (await api.chat.wsTicket())?.token || '';
  } catch {
    if (statusEl) statusEl.innerHTML = '<i class="ph ph-plugs-connected" aria-hidden="true"></i> Sem conexão WebSocket (modo offline)';
    return;
  }
  const wsUrl = `${getWsApiBase().replace(/^http/i, 'ws')}/chat/ws/${encodeURIComponent(turmaId)}?token=${encodeURIComponent(ticket)}`;

  try {
    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      if (statusEl) statusEl.innerHTML = '<i class="ph ph-check-circle" aria-hidden="true"></i> Conectado';
      if (headerEl) headerEl.textContent = `Chat — Turma ${turmaId}`;
    };

    ws.onmessage = (e) => {
      const data = JSON.parse(e.data);
      appendMsg(msgsEl, data);
      scrollToBottom(msgsEl);
    };

    ws.onerror = () => {
      if (statusEl) statusEl.innerHTML = '<i class="ph ph-plugs-connected" aria-hidden="true"></i> Sem conexão WebSocket (modo offline)';
    };

    ws.onclose = () => {
      if (statusEl && statusEl.textContent.includes('Conectado')) {
        statusEl.innerHTML = '<i class="ph ph-warning-circle" aria-hidden="true"></i> Desconectado';
      }
    };
  } catch {
    if (statusEl) statusEl.innerHTML = '<i class="ph ph-plugs-connected" aria-hidden="true"></i> WebSocket indisponível';
  }

  // Send button
  const sendBtn = document.getElementById('chat-send-btn');
  const input = document.getElementById('chat-input');
  const doSend = () => {
    const msg = input?.value.trim();
    if (!msg) return;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ conteudo: msg, tipo: 'texto' }));
    } else {
      // Offline: show locally
      appendMsg(msgsEl, {
        usuario_id: auth.getId(),
        nome: auth.getNome(),
        conteudo: msg,
        tipo: 'texto',
        created_at: new Date().toISOString(),
      });
      scrollToBottom(msgsEl);
    }
    if (input) input.value = '';
  };

  sendBtn?.addEventListener('click', doSend);
  input?.addEventListener('keydown', e => { if (e.key === 'Enter') doSend(); });

  document.getElementById('btn-trocar-turma')?.addEventListener('click', () => {
    const sel = document.getElementById('chat-turma-sel')?.value;
    if (sel) initChat(parseInt(sel));
  });
}

function appendMsg(container, m) {
  const isMine = m.usuario_id === auth.getId();
  const time = m.created_at ? new Date(m.created_at).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : '';
  const div = document.createElement('div');
  div.className = `chat-msg ${isMine ? 'mine' : 'other'}`;
  const bubble = document.createElement('div');
  bubble.className = 'chat-bubble';
  bubble.textContent = m.conteudo ?? '';
  const meta = document.createElement('div');
  meta.className = 'chat-meta';
  if (!isMine) {
    const name = document.createElement('strong');
    name.textContent = m.nome ?? '';
    meta.append(name, document.createTextNode(' · '));
  }
  meta.append(document.createTextNode(time));
  div.append(bubble, meta);
  container.appendChild(div);
}

function scrollToBottom(el) {
  setTimeout(() => { el.scrollTop = el.scrollHeight; }, 50);
}

