// Sistema central de feedback visual do Atlas.
//
// Substitui os dialogs nativos do navegador (window.alert / window.confirm),
// que aparecem como caixas pretas/cinzas sem nenhuma identidade visual, por:
//   - toast(): notificacao no canto superior direito, com icone por tipo
//     (sucesso = check verde, erro = triangulo vermelho, aviso/validacao =
//     exclamacao amarela).
//   - confirmDialog(): um modal central pequeno, no estilo dos modais que já
//     existem no app (.modal-overlay/.modal), para substituir confirm().
//
// window.alert é sobrescrito globalmente para virar um toast (classificado
// automaticamente como erro ou aviso de validação pelo texto da mensagem),
// então todo o app passa a usar o novo visual sem precisar editar cada
// chamada de alert() uma por uma.

const ICONS = {
  success: '<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><circle cx="12" cy="12" r="10" fill="currentColor" fill-opacity=".15"/><path d="M7.5 12.5l3 3 6-6.5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  error: '<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M12 3.2 22 20.4H2L12 3.2Z" fill="currentColor" fill-opacity=".15" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M12 9.6v4.6" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"/><circle cx="12" cy="17.1" r="1.15" fill="currentColor"/></svg>',
  warning: '<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><circle cx="12" cy="12" r="10" fill="currentColor" fill-opacity=".15"/><path d="M12 7v6" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="16.3" r="1.15" fill="currentColor"/></svg>',
  info: '<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><circle cx="12" cy="12" r="10" fill="currentColor" fill-opacity=".15"/><path d="M12 11v5.2" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="7.6" r="1.15" fill="currentColor"/></svg>',
};

let containerEl = null;

function ensureContainer() {
  if (containerEl && document.body.contains(containerEl)) return containerEl;
  containerEl = document.createElement('div');
  containerEl.id = 'atlas-toast-container';
  containerEl.setAttribute('aria-live', 'polite');
  containerEl.setAttribute('aria-atomic', 'false');
  document.body.appendChild(containerEl);
  return containerEl;
}

/**
 * Mostra uma notificacao no canto superior direito.
 * @param {string} message
 * @param {{type?: 'success'|'error'|'warning'|'info', duration?: number}} [opts]
 * @returns {() => void} funcao para fechar o toast manualmente
 */
function toast(message, opts = {}) {
  const type = ['success', 'error', 'warning', 'info'].includes(opts.type) ? opts.type : 'info';
  const duration = opts.duration ?? (type === 'error' ? 7000 : 4500);

  const root = ensureContainer();
  const el = document.createElement('div');
  el.className = `atlas-toast atlas-toast-${type}`;
  el.setAttribute('role', type === 'error' ? 'alert' : 'status');

  const icon = document.createElement('span');
  icon.className = 'atlas-toast-icon';
  icon.innerHTML = ICONS[type];

  const msg = document.createElement('span');
  msg.className = 'atlas-toast-msg';
  msg.textContent = String(message ?? '');

  const closeBtn = document.createElement('button');
  closeBtn.type = 'button';
  closeBtn.className = 'atlas-toast-close';
  closeBtn.setAttribute('aria-label', 'Fechar aviso');
  closeBtn.innerHTML = '&times;';

  el.appendChild(icon);
  el.appendChild(msg);
  el.appendChild(closeBtn);

  let timer = null;
  const close = () => {
    if (timer) clearTimeout(timer);
    el.classList.remove('atlas-toast-in');
    el.classList.add('atlas-toast-out');
    setTimeout(() => el.remove(), 200);
  };

  closeBtn.addEventListener('click', close);
  el.addEventListener('mouseenter', () => { if (timer) clearTimeout(timer); });
  el.addEventListener('mouseleave', () => {
    if (duration > 0) timer = setTimeout(close, 1500);
  });

  root.appendChild(el);
  requestAnimationFrame(() => el.classList.add('atlas-toast-in'));
  if (duration > 0) timer = setTimeout(close, duration);

  return close;
}

const success = (message, opts) => toast(message, { ...opts, type: 'success' });
const error = (message, opts) => toast(message, { ...opts, type: 'error' });
const warning = (message, opts) => toast(message, { ...opts, type: 'warning' });
const info = (message, opts) => toast(message, { ...opts, type: 'info' });

/**
 * Modal central de confirmacao, substitui window.confirm().
 * @param {string} message
 * @param {{title?: string, confirmText?: string, cancelText?: string, danger?: boolean}} [opts]
 * @returns {Promise<boolean>}
 */
function confirmDialog(message, opts = {}) {
  return new Promise((resolve) => {
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay atlas-confirm-overlay open';

    const modal = document.createElement('div');
    modal.className = 'modal atlas-confirm-modal';
    modal.setAttribute('role', 'alertdialog');
    modal.setAttribute('aria-modal', 'true');

    const header = document.createElement('div');
    header.className = 'modal-header';
    header.innerHTML = `<h3>${opts.title ? String(opts.title) : 'Confirmar ação'}</h3><button type="button" class="modal-close" data-atlas-act="cancel">&times;</button>`;

    const body = document.createElement('p');
    body.className = 'atlas-confirm-msg';
    body.textContent = String(message ?? '');

    const actions = document.createElement('div');
    actions.className = 'atlas-confirm-actions';
    actions.innerHTML = `
      <button type="button" class="btn btn-secondary" data-atlas-act="cancel">${opts.cancelText ? String(opts.cancelText) : 'Cancelar'}</button>
      <button type="button" class="btn ${opts.danger ? 'btn-danger' : 'btn-primary'}" data-atlas-act="ok">${opts.confirmText ? String(opts.confirmText) : 'Confirmar'}</button>
    `;

    modal.appendChild(header);
    modal.appendChild(body);
    modal.appendChild(actions);
    overlay.appendChild(modal);

    function finish(result) {
      document.removeEventListener('keydown', onKey);
      overlay.classList.add('atlas-toast-out');
      overlay.classList.remove('open');
      setTimeout(() => overlay.remove(), 160);
      resolve(result);
    }
    function onKey(e) {
      if (e.key === 'Escape') finish(false);
      if (e.key === 'Enter') finish(true);
    }
    overlay.addEventListener('click', (e) => {
      const act = e.target.closest?.('[data-atlas-act]')?.dataset.atlasAct;
      if (act === 'ok') return finish(true);
      if (act === 'cancel' || e.target === overlay) return finish(false);
    });

    document.addEventListener('keydown', onKey);
    document.body.appendChild(overlay);
    overlay.querySelector('[data-atlas-act="ok"]')?.focus();
  });
}

const _SUCCESS_HINTS = [
  'sucesso', 'sucedid', 'com êxito', 'realizada com', 'salvo', 'salva',
  'concluíd', 'concluid', 'atualizad', 'redefinid', 'gerad', 'designad',
  'enviad', 'instalad', 'redefinida',
];
const _VALIDATION_HINTS = [
  'preench', 'selecione', 'informe', 'escolha', 'obrigat', 'necess',
  'digite', 'insira', 'defina', 'campo', 'ao menos', 'pelo menos',
  'anexe', 'adicione',
];

function classifyMessage(message) {
  const msg = String(message || '').toLowerCase();
  if (_SUCCESS_HINTS.some(hint => msg.includes(hint))) return 'success';
  if (_VALIDATION_HINTS.some(hint => msg.includes(hint))) return 'warning';
  return 'error';
}

function installGlobalAlertOverride() {
  if (typeof window === 'undefined' || window.__atlasAlertOverridden) return;
  window.__atlasAlertOverridden = true;
  window.alert = (message) => {
    toast(String(message ?? ''), { type: classifyMessage(message) });
  };
}

installGlobalAlertOverride();

export const notify = { toast, success, error, warning, info, confirm: confirmDialog };
export default notify;
