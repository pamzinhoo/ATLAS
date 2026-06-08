import { api } from './api.js';
import { auth } from './auth.js';

const historico = [];

export function renderAtlasAi() {
  setTimeout(initAI, 100);
  return `
    <div class="section-title">🤖 ATLAS AI — Assistente Virtual</div>
    <p style="font-size:13px;color:var(--text-light);margin-bottom:14px">
      Pergunte sobre notas, frequência, horários, calendário ou tire dúvidas das matérias.
    </p>
    <div class="ai-wrap">
      <div class="ai-messages" id="ai-msgs">
        <div class="ai-msg bot">
          <div class="ai-avatar">🤖</div>
          <div class="ai-bubble">
            Olá, <strong>${auth.getNome().split(' ')[0]}</strong>! Sou o <strong>ATLAS AI</strong>.<br>
            Posso ajudar com notas, frequência, calendário escolar e dúvidas das matérias.<br><br>
            Como posso ajudar você hoje?
          </div>
        </div>
      </div>
      <div class="ai-input-row">
        <input type="text" class="ai-input" id="ai-input" placeholder="Digite sua pergunta..." autocomplete="off">
        <button class="ai-send" id="ai-send-btn">Enviar</button>
      </div>
    </div>
    <div style="margin-top:12px">
      <p style="font-size:12px;color:var(--text-light);margin-bottom:8px">💡 Perguntas frequentes:</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px">
        ${[
          'Como ver minhas notas?',
          'Qual minha frequência?',
          'Como conectar ao Wi-Fi?',
          'O que é média mínima?',
          'Como justificar uma falta?',
        ].map(q => `<button class="btn btn-secondary btn-sm ai-sugestao" style="border-radius:20px">${q}</button>`).join('')}
      </div>
    </div>`;
}

function initAI() {
  const input = document.getElementById('ai-input');
  const sendBtn = document.getElementById('ai-send-btn');
  const msgs = document.getElementById('ai-msgs');
  if (!input || !sendBtn || !msgs) return;

  const doSend = async (text) => {
    const msg = text || input.value.trim();
    if (!msg) return;
    input.value = '';

    appendMsg(msgs, msg, 'user');
    historico.push({ role: 'user', content: msg });

    const typingId = 'typing-' + Date.now();
    msgs.insertAdjacentHTML('beforeend', `<p class="ai-typing" id="${typingId}">ATLAS AI está digitando...</p>`);
    msgs.scrollTop = msgs.scrollHeight;

    try {
      const res = await api.atlasAi.chat(msg, historico.slice(-6));
      document.getElementById(typingId)?.remove();
      appendMsg(msgs, res.resposta, 'bot');
      historico.push({ role: 'assistant', content: res.resposta });
    } catch {
      document.getElementById(typingId)?.remove();
      appendMsg(msgs, 'Desculpe, não consegui processar sua pergunta. Tente novamente.', 'bot');
    }
    msgs.scrollTop = msgs.scrollHeight;
  };

  sendBtn.addEventListener('click', () => doSend());
  input.addEventListener('keydown', e => { if (e.key === 'Enter') doSend(); });

  document.querySelectorAll('.ai-sugestao').forEach(btn => {
    btn.addEventListener('click', () => doSend(btn.textContent));
  });
}

function appendMsg(container, text, role) {
  const isBot = role === 'bot';
  const div = document.createElement('div');
  div.className = `ai-msg ${isBot ? 'bot' : 'user'}`;
  div.innerHTML = `
    <div class="ai-avatar">${isBot ? '🤖' : auth.getNome()[0]?.toUpperCase() || '👤'}</div>
    <div class="ai-bubble">${text.replace(/\n/g, '<br>')}</div>`;
  container.appendChild(div);
}
