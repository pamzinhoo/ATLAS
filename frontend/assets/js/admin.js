import { api, getApiBase } from './api.js';
import { auth } from './auth.js';
import { notify } from './notify.js';
import { renderPrompt3AdminAtualizacoes, renderPrompt3AdminSuporte } from './prompt3.js';

const ADMIN_CACHE_TTL_MS = 45 * 1000;
const adminCache = new Map();
const adminInflight = new Map();

function adminCacheKey(name, params = null) {
  return `${name}:${params ? JSON.stringify(params) : ''}`;
}

async function cachedAdmin(name, loader, params = null) {
  const key = adminCacheKey(name, params);
  const cached = adminCache.get(key);
  if (cached && Date.now() - cached.createdAt <= ADMIN_CACHE_TTL_MS) {
    logAdminPerf(name, 'cache-hit');
    return cached.data;
  }
  if (adminInflight.has(key)) {
    logAdminPerf(name, 'in-flight');
    return adminInflight.get(key);
  }

  const start = performance.now();
  const promise = loader()
    .then((data) => {
      adminCache.set(key, { data, createdAt: Date.now() });
      logAdminPerf(name, `network ${Math.round(performance.now() - start)}ms`);
      return data;
    })
    .finally(() => adminInflight.delete(key));
  adminInflight.set(key, promise);
  return promise;
}

function invalidateAdminCache(...names) {
  if (!names.length) {
    adminCache.clear();
    adminInflight.clear();
    return;
  }
  for (const key of [...adminCache.keys()]) {
    if (names.some(name => key.startsWith(`${name}:`))) adminCache.delete(key);
  }
  for (const key of [...adminInflight.keys()]) {
    if (names.some(name => key.startsWith(`${name}:`))) adminInflight.delete(key);
  }
}

function logAdminPerf(resource, detail) {
  if (!window.ATLAS_PERF_DEBUG) return;
  console.debug(`[atlas:admin] ${resource} ${detail}`);
}

const loadAdminDashboard = () => cachedAdmin('dashboard', () => api.adminPlatform.dashboard());
const loadAdminEscolas = () => cachedAdmin('escolas', () => api.adminPlatform.escolas());
const loadAdminPlanos = () => cachedAdmin('planos', () => api.adminPlatform.planos());
const loadAdminUsuarios = (params = {}) => cachedAdmin('usuarios', () => api.adminPlatform.usuarios(params), params);
const loadAdminEscola = (id) => cachedAdmin('escola', () => api.adminPlatform.escola(id), { id: String(id) });

export async function renderAdminEntrada() {
  let escolas = [];
  try { escolas = await loadAdminEscolas(); } catch {}

  setTimeout(() => {
    document.getElementById('btn-admin-escola')?.addEventListener('click', async () => {
      const escolaId = document.getElementById('admin-escola-select')?.value;
      if (!escolaId) {
        alert('Escolha uma escola.');
        return;
      }
      reRender('<div class="loading"><div class="spinner"></div> Carregando escola...</div>');
      reRender(await renderSaEscolaDetalhe(escolaId));
      bindEscolaDetalhe();
    });
  }, 100);

  return `
    <div class="page-header"><h2>Escolher escola</h2></div>
    <div class="card" style="max-width:760px">
      <div class="section-title" style="margin-bottom:12px">ESCOLHER UMA ESCOLA</div>
      <p style="color:var(--text-light);line-height:1.6;margin-bottom:16px">
        Acesse uma escola existente para ver e gerenciar diretores, coordenadores, professores, alunos e responsáveis.
      </p>
      <div class="field">
        <label>Escola</label>
        <select id="admin-escola-select">
          <option value="">Selecione...</option>
          ${escolas.map(e => `<option value="${e.id}">${esc(e.nome)}</option>`).join('')}
        </select>
      </div>
      <button class="btn btn-primary" id="btn-admin-escola" style="width:100%;margin-top:10px">Entrar na escola</button>
    </div>`;
}

export async function renderAdmin(section = 'sa-dashboard') {
  switch (section) {
    case 'sa-escolas': return renderSaEscolas();
    case 'sa-usuarios': return renderSaUsuários();
    case 'sa-auditoria': return renderSaAuditoria();
    case 'sa-sistema': return renderSaSistema();
    case 'sa-financeiro': return renderSaFinanceiro();
    case 'sa-contratos': return renderSaContratos();
    case 'sa-planos': return renderSaPlanos();
    case 'sa-suporte': return renderPrompt3AdminSuporte();
    case 'sa-comunicacao': return renderSaComunicacao();
    case 'sa-analytics': return renderSaAnalytics();
    case 'sa-modulos': return renderSaModulos();
    case 'sa-flags': return renderSaFlags();
    case 'sa-backups': return renderSaBackups();
    case 'sa-mfa-diretores': return renderSaMfaDiretores();
    case 'sa-cantina-pix': return renderSaCantinaPix();
    case 'sa-atualizacoes': return renderPrompt3AdminAtualizacoes();
    case 'sa-modo-suporte': return renderSaModoSuporte();
    default: return renderSaDashboard();
  }
}

const PERFIL_LABEL = {
  diretor: 'Diretor',
  coordenador: 'Coordenador',
  professor: 'Professor',
  aluno: 'Aluno',
  responsavel: 'Responsável',
};

const PLANO_BADGE = { basico: 'badge-blue', premium: 'badge-yellow', enterprise: 'badge-green' };
const PACOTE_REDES_SOCIAIS = 'redes_sociais';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

function fmtDate(d) {
  if (!d) return '-';
  return new Date(d).toLocaleString('pt-BR', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

function reRender(html) {
  const el = document.getElementById('page-content');
  if (el) el.innerHTML = html;
}

function filterInput(id) {
  return `<input type="text" id="${id}" placeholder="Filtrar por nome, email ou id:12"
    style="flex:1;min-width:180px;max-width:340px;padding:9px 14px;
    border:1.5px solid var(--border);border-radius:20px;font-size:1em;
    background:var(--bg);color:var(--text)">`;
}

function selStyle() {
  return 'padding:9px 12px;border:1.5px solid var(--border);border-radius:8px;background:var(--bg);color:var(--text);font-size:1em';
}

const CARD_ICONS = {
  'NOV': 'note-pencil', 'ANA': 'magnifying-glass', 'CON': 'handshake', 'FEC': 'check-circle',
  'TCK': 'headset', 'ABR': 'envelope-open', 'OK': 'check-circle',
  'ESC': 'buildings', 'MED': 'chart-line-up', 'FRQ': 'calendar-check',
  'ON': 'plugs-connected', 'LOG': 'list-bullets', 'NEW': 'user-circle-check', 'TOT': 'users',
  'PLN': 'stack', 'R$': 'currency-dollar', 'ANO': 'calendar', 'ATR': 'warning-circle',
  'USR': 'users', 'ALU': 'student', 'PROF': 'chalkboard-teacher', 'DIR': 'identification-badge',
  'COORD': 'user-gear', 'API': 'cpu',
};

function cardIcon(icon) {
  const raw = String(icon ?? '');
  if (raw.includes('<')) return raw;
  const nome = CARD_ICONS[raw] || 'squares-four';
  return `<i class="ph ph-${nome}" aria-hidden="true"></i>`;
}

function card(icon, val, label) {
  return `
    <div class="dash-card" style="cursor:default">
      <div class="dc-icon">${cardIcon(icon)}</div>
      <div class="dc-value">${esc(val ?? '-')}</div>
      <div class="dc-label">${esc(label)}</div>
    </div>`;
}

function renderSaModule(title, items) {
  return `
    <div class="page-header"><h2>${esc(title)}</h2></div>
    <div class="card" style="max-width:900px">
      <div class="section-title" style="margin-bottom:14px">Módulo Admin</div>
      <div style="display:grid;gap:10px">
        ${items.map(item => `<div style="padding:12px 14px;border:1px solid var(--border);border-radius:10px;background:var(--bg)">${esc(item)}</div>`).join('')}
      </div>
      <p style="margin-top:14px;color:var(--text-light);line-height:1.6">
        Área reservada ao admin da plataforma. Ações críticas devem permanecer protegidas no backend e registradas em auditoria antes da integração operacional.
      </p>
    </div>`;
}


function adminStore(key, fallback) {
  try {
    const raw = localStorage.getItem(`atlas_admin_${key}`);
    return raw ? JSON.parse(raw) : fallback;
  } catch { return fallback; }
}

function saveAdminStore(key, value) {
  localStorage.setItem(`atlas_admin_${key}`, JSON.stringify(value));
}

function nextAdminId(items) {
  return (items.reduce((m, i) => Math.max(m, Number(i.id || 0)), 0) + 1);
}

function statusBadge(status) {
  const map = { aberto: 'badge-yellow', andamento: 'badge-blue', resolvido: 'badge-green', fechado: 'badge-red', ativo: 'badge-green', inativo: 'badge-red', publicado: 'badge-green', rascunho: 'badge-yellow', agendado: 'badge-blue', sucesso: 'badge-green', falha: 'badge-red', beta: 'badge-yellow', novo: 'badge-yellow', 'em análise': 'badge-blue', contatado: 'badge-green', recusado: 'badge-red' };
  return `<span class="badge ${map[status] || 'badge-blue'}">${esc(status)}</span>`;
}

async function renderSaContratos() {
  let contratos = [];
  try { contratos = await api.adminPlatform.contratos(); } catch {}
  const statusOptions = ['novo', 'em análise', 'contatado', 'fechado', 'recusado'];
  const counters = {
    novo: contratos.filter(item => item.status === 'novo').length,
    'em análise': contratos.filter(item => item.status === 'em análise').length,
    contatado: contratos.filter(item => item.status === 'contatado').length,
    fechado: contratos.filter(item => item.status === 'fechado').length,
  };

  setTimeout(() => {
    const filtro = document.getElementById('sa-ct-filtro');
    const status = document.getElementById('sa-ct-status');
    const renderRows = () => {
      const term = (filtro?.value || '').trim().toLowerCase();
      const statusValue = status?.value || '';
      document.querySelectorAll('#sa-ct-tbody tr[data-contract-row]').forEach((row) => {
        const matchTerm = !term || (row.dataset.search || '').includes(term);
        const matchStatus = !statusValue || row.dataset.status === statusValue;
        row.style.display = matchTerm && matchStatus ? '' : 'none';
      });
    };

    filtro?.addEventListener('input', renderRows);
    status?.addEventListener('change', renderRows);

    document.querySelectorAll('[data-contract-status]').forEach((select) => {
      select.addEventListener('change', async () => {
        const previous = select.dataset.current || 'novo';
        try {
          await api.adminPlatform.atualizarContratoStatus(select.dataset.contractStatus, select.value);
          select.dataset.current = select.value;
          const row = select.closest('tr');
          if (row) row.dataset.status = select.value;
          const badgeWrap = document.getElementById(`contract-badge-${select.dataset.contractStatus}`);
          if (badgeWrap) badgeWrap.innerHTML = statusBadge(select.value);
        } catch (e) {
          select.value = previous;
          alert(e.message);
        }
      });
    });
    document.querySelectorAll('.btn-sa-excluir-contrato').forEach(btn => btn.addEventListener('click', async () => {
      if (!(await notify.confirm(`Excluir a solicitação de "${btn.dataset.nome}"?`, { title: 'Excluir contrato' }))) return;
      try {
        await api.adminPlatform.excluirContrato(btn.dataset.id);
        btn.closest('tr')?.remove();
      } catch (e) { alert(e.message); }
    }));
  }, 100);

  return `
    <div class="page-header"><h2>Contratos (${contratos.length})</h2></div>
    <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr));margin-bottom:18px">
      ${card('NOV', counters.novo, 'Novo')}
      ${card('ANA', counters['em análise'], 'Em análise')}
      ${card('CON', counters.contatado, 'Contatado')}
      ${card('FEC', counters.fechado, 'Fechado')}
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:14px">
      ${filterInput('sa-ct-filtro')}
      <select id="sa-ct-status" style="${selStyle()}">
        <option value="">Todos os status</option>
        ${statusOptions.map(item => `<option value="${esc(item)}">${esc(item)}</option>`).join('')}
      </select>
    </div>
    <div class="card">
      <div class="table-wrap"><table>
        <thead>
          <tr>
            <th>Escola</th>
            <th>Contato</th>
            <th>Plano</th>
            <th>Qtd. alunos</th>
            <th>Mensagem</th>
            <th>Status</th>
            <th>Data</th>
            <th>Ações</th>
          </tr>
        </thead>
        <tbody id="sa-ct-tbody">
          ${contratos.map(item => `
            <tr
              data-contract-row="1"
              data-status="${esc(item.status || 'novo')}"
              data-search="${esc(`${item.escola} ${item.nome} ${item.email} ${item.telefone} ${item.cargo}`.toLowerCase())}"
            >
              <td><strong>${esc(item.escola)}</strong><br><small>${esc(item.tipo_escola || '-')}</small></td>
              <td><strong>${esc(item.nome)}</strong><br><small>${esc(item.cargo || '-')}</small><br><small>${esc(item.email)}</small><br><small>${esc(item.telefone)}</small></td>
              <td>${esc(item.plano_interesse || '-')}</td>
              <td>${item.quantidade_alunos ?? '-'}</td>
              <td>${esc(item.mensagem || '-')}</td>
              <td>
                <div id="contract-badge-${item.id}" style="margin-bottom:8px">${statusBadge(item.status || 'novo')}</div>
                <select data-contract-status="${item.id}" data-current="${esc(item.status || 'novo')}" style="${selStyle()};min-width:140px">
                  ${statusOptions.map(statusItem => `<option value="${esc(statusItem)}" ${item.status === statusItem ? 'selected' : ''}>${esc(statusItem)}</option>`).join('')}
                </select>
              </td>
              <td>${fmtDate(item.created_at)}</td>
              <td><button class="btn btn-danger btn-sm btn-sa-excluir-contrato" data-id="${item.id}" data-nome="${esc(item.escola)}">Excluir</button></td>
            </tr>
          `).join('') || '<tr><td colspan="8" style="text-align:center;color:var(--text-light);padding:24px">Nenhuma solicitação recebida.</td></tr>'}
        </tbody>
      </table></div>
    </div>`;
}

async function renderSaSuporte() {
  let escolas = [];
  try { escolas = await loadAdminEscolas(); } catch {}
  let tickets = adminStore('tickets', []);
  const escolaPadrao = escolas[0]?.nome || 'Escola vinculada';
  setTimeout(() => {
    document.getElementById('btn-ticket-add')?.addEventListener('click', () => {
      document.getElementById('ticket-modal')?.classList.add('open');
    });
    document.getElementById('ticket-modal-close')?.addEventListener('click', () => document.getElementById('ticket-modal')?.classList.remove('open'));
    document.getElementById('btn-ticket-save')?.addEventListener('click', () => {
      const titulo = document.getElementById('ticket-titulo')?.value?.trim();
      const categoria = document.getElementById('ticket-categoria')?.value?.trim();
      const mensagem = document.getElementById('ticket-desc')?.value?.trim();
      const prioridade = document.getElementById('ticket-prioridade')?.value || 'Média';
      const escola = document.getElementById('ticket-escola-modal')?.value || document.getElementById('ticket-escola')?.value || escolaPadrao;
      if (!titulo || !categoria || !mensagem) { alert('Preencha título, categoria e descrição.'); return; }
      tickets.push({ id: nextAdminId(tickets), escola, titulo, categoria, prioridade, status: 'aberto', responsavel: 'Admin', criador: 'Admin', mensagem, data: new Date().toISOString() });
      saveAdminStore('tickets', tickets);
      document.getElementById('ticket-modal')?.classList.remove('open');
      renderSaSuporte().then(reRender);
    });
    document.querySelectorAll('[data-ticket-status]').forEach(btn => btn.addEventListener('click', () => {
      const item = tickets.find(t => String(t.id) === btn.dataset.id); if (!item) return;
      item.status = btn.dataset.ticketStatus; item.updated_at = new Date().toISOString(); saveAdminStore('tickets', tickets); renderSaSuporte().then(reRender);
    }));
    document.querySelectorAll('[data-ticket-delete]').forEach(btn => btn.addEventListener('click', async () => {
      if (!(await notify.confirm('Excluir este ticket? Ele será removido do painel Admin e da escola.', { title: 'Excluir ticket', danger: true, confirmText: 'Excluir' }))) return;
      tickets = tickets.filter(t => String(t.id) !== String(btn.dataset.ticketDelete));
      saveAdminStore('tickets', tickets);
      renderSaSuporte().then(reRender);
    }));
  }, 100);
  const bySchool = document.getElementById('ticket-escola')?.value || '';
  return `<div class="page-header"><h2>Suporte</h2></div>
    <div style="display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap"><select id="ticket-escola" style="${selStyle()}"><option value="">Todas as escolas</option>${escolas.map(e=>`<option>${esc(e.nome)}</option>`).join('')}</select><button class="btn btn-primary" id="btn-ticket-add">+ Novo Ticket</button></div>
    <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr));margin-bottom:18px">${card('TCK', tickets.length, 'Tickets')} ${card('ABR', tickets.filter(t=>t.status==='aberto').length, 'Abertos')} ${card('OK', tickets.filter(t=>t.status==='resolvido').length, 'Resolvidos')}</div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>ID</th><th>Escola</th><th>Título / Descrição</th><th>Categoria</th><th>Prioridade</th><th>Status</th><th>Responsável</th><th>Ações</th></tr></thead><tbody>${tickets.map(t=>`<tr><td>#${t.id}</td><td>${esc(t.escola)}</td><td><strong>${esc(t.titulo || t.categoria)}</strong><br><small>${esc(t.mensagem)}</small><br><small style="color:var(--text-light)">Criado por: ${esc(t.criador || '-')} • ${fmtDate(t.data)}</small></td><td>${esc(t.categoria)}</td><td>${esc(t.prioridade)}</td><td>${statusBadge(t.status)}</td><td>${esc(t.responsavel)}</td><td><button class="btn btn-secondary btn-sm" data-ticket-status="andamento" data-id="${t.id}">Andamento</button> <button class="btn btn-success btn-sm" data-ticket-status="resolvido" data-id="${t.id}">Resolver</button> <button class="btn btn-danger btn-sm" data-ticket-status="fechado" data-id="${t.id}">Fechar</button> <button class="btn btn-danger btn-sm" data-ticket-delete="${t.id}">Excluir</button></td></tr>`).join('')}</tbody></table></div></div>
    <div class="modal-overlay" id="ticket-modal"><div class="modal" style="max-width:640px"><div class="modal-header"><h3>Novo ticket de suporte</h3><button class="modal-close" id="ticket-modal-close">x</button></div><div class="form-row"><div class="field"><label>Escola</label><select id="ticket-escola-modal">${escolas.map(e=>`<option>${esc(e.nome)}</option>`).join('') || `<option>${esc(escolaPadrao)}</option>`}</select></div><div class="field"><label>Prioridade</label><select id="ticket-prioridade"><option>Baixa</option><option selected>Média</option><option>Alta</option><option>Crítica</option></select></div><div class="field"><label>Categoria</label><input id="ticket-categoria" placeholder="Login, Cantina, Comunicação..."></div><div class="field"><label>Título</label><input id="ticket-titulo" placeholder="Resumo do problema"></div><div class="field" style="grid-column:1/-1"><label>Descrição</label><textarea id="ticket-desc" rows="5" placeholder="Explique o problema com detalhes"></textarea></div></div><button class="btn btn-primary" id="btn-ticket-save" style="width:100%;margin-top:12px">Criar ticket</button></div></div>`;
}

export function renderDiretorSuporte() {
  const escola = auth.getEscolaNome?.() || 'Escola vinculada';
  let tickets = adminStore('tickets', []);
  const meus = tickets.filter(t => t.escola === escola || t.criador === 'Diretor');
  setTimeout(() => {
    document.getElementById('btn-dir-ticket-add')?.addEventListener('click', () => document.getElementById('dir-ticket-modal')?.classList.add('open'));
    document.getElementById('dir-ticket-modal-close')?.addEventListener('click', () => document.getElementById('dir-ticket-modal')?.classList.remove('open'));
    document.getElementById('btn-dir-ticket-save')?.addEventListener('click', () => {
      const titulo = document.getElementById('dir-ticket-titulo')?.value?.trim();
      const categoria = document.getElementById('dir-ticket-categoria')?.value?.trim();
      const mensagem = document.getElementById('dir-ticket-desc')?.value?.trim();
      const prioridade = document.getElementById('dir-ticket-prioridade')?.value || 'Média';
      if (!titulo || !categoria || !mensagem) { alert('Preencha título, categoria e descrição.'); return; }
      tickets.push({ id: nextAdminId(tickets), escola, titulo, categoria, prioridade, status: 'aberto', responsavel: 'Admin', criador: 'Diretor', mensagem, data: new Date().toISOString() });
      saveAdminStore('tickets', tickets);
      document.getElementById('dir-ticket-modal')?.classList.remove('open');
      reRender(renderDiretorSuporte());
    });
  }, 100);
  return `<div class="page-header"><h2>Suporte</h2></div><div style="display:flex;justify-content:flex-end;margin-bottom:12px"><button class="btn btn-primary" id="btn-dir-ticket-add">+ Abrir Ticket</button></div><div class="card"><div class="table-wrap"><table><thead><tr><th>ID</th><th>Título</th><th>Categoria</th><th>Prioridade</th><th>Status</th><th>Descrição</th></tr></thead><tbody>${meus.map(t=>`<tr><td>#${t.id}</td><td><strong>${esc(t.titulo || '-')}</strong><br><small>${fmtDate(t.data)}</small></td><td>${esc(t.categoria)}</td><td>${esc(t.prioridade)}</td><td>${statusBadge(t.status)}</td><td>${esc(t.mensagem)}</td></tr>`).join('') || '<tr><td colspan="6" style="text-align:center;color:var(--text-light);padding:24px">Nenhum ticket aberto.</td></tr>'}</tbody></table></div></div><div class="modal-overlay" id="dir-ticket-modal"><div class="modal" style="max-width:640px"><div class="modal-header"><h3>Abrir ticket para o Admin</h3><button class="modal-close" id="dir-ticket-modal-close">x</button></div><div class="form-row"><div class="field"><label>Prioridade</label><select id="dir-ticket-prioridade"><option>Baixa</option><option selected>Média</option><option>Alta</option><option>Crítica</option></select></div><div class="field"><label>Categoria</label><input id="dir-ticket-categoria" placeholder="Login, Cantina, Comunicação..."></div><div class="field" style="grid-column:1/-1"><label>Título</label><input id="dir-ticket-titulo" placeholder="Resumo do problema"></div><div class="field" style="grid-column:1/-1"><label>Descrição</label><textarea id="dir-ticket-desc" rows="5" placeholder="Explique o problema com detalhes"></textarea></div></div><button class="btn btn-primary" id="btn-dir-ticket-save" style="width:100%;margin-top:12px">Enviar ticket</button></div></div>`;
}

async function renderSaComunicacao() {
  let escolas = [];
  try { escolas = await loadAdminEscolas(); } catch {}
  let msgs = adminStore('comunicados_globais', []);
  setTimeout(() => {
    document.getElementById('btn-com-enviar')?.addEventListener('click', async () => {
      const titulo = document.getElementById('com-titulo')?.value?.trim();
      const conteudo = document.getElementById('com-conteudo')?.value?.trim();
      const destino = document.getElementById('com-destino')?.value || 'Todas as escolas';
      const canal = document.getElementById('com-canal')?.value || 'Interno';
      if (!titulo || !conteudo) { alert('Informe título e mensagem.'); return; }
      const registro = { id: nextAdminId(msgs), titulo, conteudo, destino, canal, status: 'publicado', data: new Date().toISOString() };
      try {
        await api.adminPlatform.enviarComunicado({ titulo, conteudo, destino, canal });
        registro.backend = true;
      } catch (e) {
        registro.status = 'publicado_local';
        registro.erro = e.message;
      }
      msgs.push(registro);
      saveAdminStore('comunicados_globais', msgs);
      renderSaComunicacao().then(reRender);
    });
  }, 100);
  return `<div class="page-header"><h2>Comunicação Global</h2></div>
  <div class="card" style="margin-bottom:16px"><div class="form-row"><div class="field"><label>Título</label><input id="com-titulo" placeholder="Comunicado para escolas"></div><div class="field"><label>Destino</label><select id="com-destino"><option>Todas as escolas</option>${escolas.map(e=>`<option value="${esc(e.id)}">${esc(e.nome)}</option>`).join('')}</select></div><div class="field"><label>Canal</label><select id="com-canal"><option>Interno</option><option>E-mail</option><option>Push</option></select></div><div class="field" style="grid-column:1/-1"><label>Mensagem</label><textarea id="com-conteudo" rows="5" placeholder="Digite o comunicado"></textarea></div></div><button class="btn btn-primary" id="btn-com-enviar">Enviar comunicado</button><p style="color:var(--text-light);font-size:0.88em;margin-top:8px">Canal Interno cria comunicado e notificação para usuários da escola selecionada. E-mail e Push ficam registrados no histórico abaixo.</p></div>
  <div class="card"><div class="table-wrap"><table><thead><tr><th>Título</th><th>Destino</th><th>Canal</th><th>Status</th><th>Data</th></tr></thead><tbody>${msgs.map(m=>`<tr><td><strong>${esc(m.titulo)}</strong><br><small>${esc(m.conteudo || '')}</small></td><td>${esc(m.destino)}</td><td>${esc(m.canal)}</td><td>${statusBadge(m.status)}</td><td>${fmtDate(m.data)}</td></tr>`).join('')}</tbody></table></div></div>`;
}

async function renderSaAnalytics() {
  let escolas = [];
  try { escolas = await loadAdminEscolas(); } catch {}
  // Sem indicadores reais de notas/frequência por escola na API: exibe "—" em vez de valores estimados.
  const num = v => (v === null || v === undefined || v === '' || Number.isNaN(Number(v))) ? null : Number(v);
  const fmtMedia = v => num(v) === null ? '—' : num(v).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const fmtPct = v => num(v) === null ? '—' : `${num(v).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`;
  const rows = escolas.map(e => ({ nome: e.nome, notas: num(e.media_notas), freq: num(e.frequencia_media), modulos: num(e.modulos_ativos), risco: e.risco || null }));
  const avg = list => { const v = list.filter(x => x !== null); return v.length ? v.reduce((a, x) => a + x, 0) / v.length : null; };
  const mediaGeral = avg(rows.map(r => r.notas));
  const freqMedia = avg(rows.map(r => r.freq));
  const semIndicadores = mediaGeral === null && freqMedia === null;
  return `<div class="page-header"><h2>Analytics Educacional</h2></div>
  <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr));margin-bottom:18px">${card('ESC', escolas.length, 'Escolas')} ${card('MED', fmtMedia(mediaGeral), 'Média geral')} ${card('FRQ', fmtPct(freqMedia), 'Frequência média')}</div>
  ${escolas.length && semIndicadores ? '<p style="color:var(--text-light);font-size:0.9em;margin:-6px 0 14px">Os indicadores de notas e frequência aparecem aqui quando houver dados lançados pelas escolas.</p>' : ''}
  <div class="card"><div class="table-wrap"><table><thead><tr><th>Escola</th><th>Média de notas</th><th>Frequência</th><th>Módulos ativos</th><th>Risco</th></tr></thead><tbody>${rows.map(r=>`<tr><td><strong>${esc(r.nome)}</strong></td><td>${fmtMedia(r.notas)}</td><td>${fmtPct(r.freq)}</td><td>${r.modulos ?? '—'}</td><td>${esc(r.risco || '—')}</td></tr>`).join('') || '<tr><td colspan="5" style="text-align:center;padding:24px;color:var(--text-light)">Cadastre escolas para visualizar indicadores.</td></tr>'}</tbody></table></div></div>`;
}

async function renderSaModulos() {
  let escolas = [];
  try { escolas = await loadAdminEscolas(); } catch {}
  const mods = ['Biblioteca','Cantina','Patrimônio','Saúde','Reservas','Laboratórios','Documentos','Ranking'];
  let cfg = adminStore('modulos', {});
  setTimeout(() => {
    document.querySelectorAll('[data-modulo]').forEach(ch => ch.addEventListener('change', () => {
      const escola = document.getElementById('mod-escola')?.value || 'global';
      cfg[escola] = cfg[escola] || {};
      cfg[escola][ch.dataset.modulo] = ch.checked;
      saveAdminStore('modulos', cfg);
    }));
    document.getElementById('mod-escola')?.addEventListener('change', async () => reRender(await renderSaModulos()));
  }, 100);
  const escolaAtual = escolas[0]?.nome || 'global';
  return `<div class="page-header"><h2>Gestão de Módulos</h2></div><div class="card"><div class="field" style="max-width:360px"><label>Escola</label><select id="mod-escola">${escolas.map(e=>`<option>${esc(e.nome)}</option>`).join('') || '<option>global</option>'}</select></div><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-top:16px">${mods.map(m=>`<label style="display:flex;justify-content:space-between;align-items:center;padding:14px;border:1px solid var(--border);border-radius:12px;background:var(--bg)"><strong>${esc(m)}</strong><input type="checkbox" data-modulo="${esc(m)}" ${(cfg[escolaAtual]?.[m] ?? true) ? 'checked' : ''}></label>`).join('')}</div></div>`;
}

async function renderSaFlags() {
  let flags = adminStore('flags', [{ id:1, nome:'novo-dashboard', alvo:'Escola piloto', status:'beta' }]);
  setTimeout(()=>{ document.getElementById('btn-flag-add')?.addEventListener('click',()=>{ const nome=prompt('Nome da feature flag:'); if(!nome)return; flags.push({id:nextAdminId(flags), nome, alvo:'Manual', status:'ativo'}); saveAdminStore('flags',flags); renderSaFlags().then(reRender); }); document.querySelectorAll('[data-flag-toggle]').forEach(b=>b.addEventListener('click',()=>{ const f=flags.find(x=>String(x.id)===b.dataset.flagToggle); if(f){f.status=f.status==='ativo'?'inativo':'ativo'; saveAdminStore('flags',flags); renderSaFlags().then(reRender);}})); },100);
  return `<div class="page-header"><h2>Feature Flags</h2></div><div style="display:flex;justify-content:flex-end;margin-bottom:12px"><button class="btn btn-primary" id="btn-flag-add">+ Nova Flag</button></div><div class="card"><div class="table-wrap"><table><thead><tr><th>Flag</th><th>Alvo</th><th>Status</th><th>Ação</th></tr></thead><tbody>${flags.map(f=>`<tr><td><strong>${esc(f.nome)}</strong></td><td>${esc(f.alvo)}</td><td>${statusBadge(f.status)}</td><td><button class="btn btn-secondary btn-sm" data-flag-toggle="${f.id}">Ativar/Desativar</button></td></tr>`).join('')}</tbody></table></div></div>`;
}

async function renderSaBackups() {
  let data = {items: []};
  try { data = await api.adminPlatform.listarBackups(); } catch {}
  setTimeout(()=>{
    document.getElementById('btn-backup-manual')?.addEventListener('click', async()=>{
      const btn = document.getElementById('btn-backup-manual');
      btn.disabled = true;
      btn.textContent = 'Gerando...';
      try {
        const b = await api.adminPlatform.gerarBackup();
        const driveMsg = b.drive
          ? `\nEnviado ao Google Drive: ${b.drive.name}`
          : b.drive_erro
            ? `\nFalha ao enviar ao Google Drive: ${b.drive_erro}`
            : '';
        alert(`Backup gerado: ${b.filename}${driveMsg}`);
        reRender(await renderSaBackups());
      }
      catch(e){ alert(e.message); }
      finally { btn.disabled = false; btn.textContent = 'Salvar backup manual'; }
    });
  },100);
  return `<div class="page-header"><h2>Backups</h2></div>
    <div class="card" style="margin-bottom:16px">
      <button class="btn btn-primary" id="btn-backup-manual">Salvar backup manual</button>
      <div style="margin-top:12px;font-size:0.86em;color:var(--text-light)">
        <span class="badge ${data.drive_configurado ? 'badge-green' : 'badge-yellow'}">
          ${data.drive_configurado ? 'Google Drive conectado' : 'Google Drive não configurado'}
        </span>
        <div style="margin-top:6px">${data.drive_configurado ? 'Backup no Google Drive configurado.' : 'Backup no Google Drive não configurado.'}</div>
        ${data.automatico ? `<details style="margin-top:8px"><summary style="cursor:pointer">Detalhes técnicos</summary><div style="margin-top:6px;word-break:break-word">${esc(data.automatico)}</div></details>` : ''}
      </div>
    </div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Arquivo</th><th>Tamanho</th><th>Criado em</th><th>Download</th></tr></thead><tbody>${(data.items||[]).map(b=>`<tr><td>${esc(b.filename)}</td><td>${storageLabel((b.size_bytes || 0) / 1024 / 1024)}</td><td>${fmtDate(b.created_at)}</td><td><a class="btn btn-secondary btn-sm" href="${getApiBase()}/admin-global/backups/download/${encodeURIComponent(b.filename)}" target="_blank" rel="noopener noreferrer">Baixar</a></td></tr>`).join('') || '<tr><td colspan="4" style="text-align:center;color:var(--text-light);padding:24px">Nenhum backup gerado.</td></tr>'}</tbody></table></div></div>`;
}

async function renderSaMfaDiretores() {
  let diretores = [];
  try { diretores = await api.adminPlatform.listarDiretoresMfa(); } catch {}
  setTimeout(() => {
    document.querySelectorAll('[data-mfa-reset]').forEach(btn => btn.addEventListener('click', async () => {
      const id = btn.dataset.mfaReset;
      if (!(await notify.confirm('Isso revoga o MFA atual do diretor. Ele vai precisar recadastrar o autenticador no próximo login. Continuar?', { title: 'Resetar MFA', danger: true, confirmText: 'Resetar' }))) return;
      btn.disabled = true;
      try {
        await api.adminPlatform.resetMfaDiretor(id);
        reRender(await renderSaMfaDiretores());
      } catch (e) { alert(e.message); btn.disabled = false; }
    }));
  }, 100);
  return `<div class="page-header"><h2>MFA dos Diretores</h2></div>
    <div class="card" style="margin-bottom:16px">
      <p style="color:var(--text-light);line-height:1.6">
        MFA é obrigatório para diretores. O cadastro do autenticador (QR/código) é feito pelo próprio diretor
        na tela dele — o admin não tem acesso ao segredo, só ao status. Use "Resetar" apenas se o diretor
        perdeu o dispositivo autenticador; isso força um novo cadastro no próximo login.
      </p>
    </div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Diretor</th><th>E-mail</th><th>Escola</th><th>Status MFA</th><th>Ações</th></tr></thead><tbody>${
      diretores.map(d => `<tr>
        <td><strong>${esc(d.nome)}</strong></td>
        <td>${esc(d.email)}</td>
        <td>${esc(d.escola_nome || '-')}</td>
        <td><span class="badge ${d.mfa_enabled ? 'badge-green' : 'badge-yellow'}">${d.mfa_enabled ? 'Ativo' : 'Pendente'}</span></td>
        <td>${d.mfa_enabled ? `<button class="btn btn-danger btn-sm" data-mfa-reset="${d.id}">Resetar MFA</button>` : '-'}</td>
      </tr>`).join('') || '<tr><td colspan="5" style="text-align:center;color:var(--text-light);padding:24px">Nenhum diretor cadastrado.</td></tr>'
    }</tbody></table></div></div>`;
}

const PIX_TYPE_LABELS_ADMIN = { cpf: 'CPF', cnpj: 'CNPJ', email: 'E-mail', telefone: 'Telefone', aleatoria: 'Chave aleatória' };

async function renderSaCantinaPix() {
  let escolas = [];
  try { escolas = await loadAdminEscolas(); } catch {}

  setTimeout(() => {
    const selecionar = async (escolaId) => {
      const painel = document.getElementById('cp-painel');
      if (!painel || !escolaId) return;
      painel.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando...</div>';
      let atual = null;
      try { atual = await api.adminPlatform.cantinaPixKey(escolaId); } catch (e) { painel.innerHTML = `<p style="color:var(--danger,#c0392b)">${esc(e.message)}</p>`; return; }
      painel.innerHTML = `
        <div class="card">
          <div class="section-title" style="margin-bottom:10px">CHAVE ATUAL</div>
          <p>${atual?.pix_key ? `${esc(PIX_TYPE_LABELS_ADMIN[atual.pix_key_type] || atual.pix_key_type)}: <strong>${esc(atual.pix_key)}</strong>` : 'Nenhuma chave cadastrada para esta escola.'}</p>
          <div class="section-title" style="margin:16px 0 10px">ALTERAR CHAVE PIX</div>
          <p style="color:var(--text-light);margin-bottom:12px">
            Alterar a chave Pix de uma cantina é uma ação financeira sensível. Confirme sua senha atual para prosseguir.
          </p>
          <div class="form-row">
            <div class="field">
              <label>Tipo de chave</label>
              <select id="cp-tipo">
                <option value="cpf">CPF</option>
                <option value="cnpj">CNPJ</option>
                <option value="email">E-mail</option>
                <option value="telefone">Telefone</option>
                <option value="aleatoria">Chave aleatória</option>
              </select>
            </div>
            <div class="field">
              <label>Chave Pix</label>
              <input id="cp-chave" placeholder="Nova chave Pix">
            </div>
            <div class="field" style="grid-column:1/-1">
              <label>Confirme sua senha de admin</label>
              <input id="cp-senha" type="password" placeholder="Senha atual">
            </div>
          </div>
          <div id="cp-erro" class="login-error"></div>
          <button class="btn btn-primary" id="cp-salvar">Salvar nova chave Pix</button>
        </div>`;

      document.getElementById('cp-salvar')?.addEventListener('click', async () => {
        const btn = document.getElementById('cp-salvar');
        const erro = document.getElementById('cp-erro');
        const pix_key = document.getElementById('cp-chave')?.value?.trim();
        const pix_key_type = document.getElementById('cp-tipo')?.value;
        const senha = document.getElementById('cp-senha')?.value;
        erro.classList.remove('visible');
        if (!pix_key || !senha) { erro.textContent = 'Preencha a chave Pix e a senha.'; erro.classList.add('visible'); return; }
        btn.disabled = true;
        btn.textContent = 'Salvando...';
        try {
          await api.adminPlatform.atualizarCantinaPixKey(escolaId, pix_key, pix_key_type, senha);
          await selecionar(escolaId);
        } catch (e) {
          erro.textContent = e.message || 'Não foi possível salvar.';
          erro.classList.add('visible');
          btn.disabled = false;
          btn.textContent = 'Salvar nova chave Pix';
        }
      });
    };
    document.getElementById('cp-escola')?.addEventListener('change', (e) => selecionar(e.target.value));
    if (escolas.length === 1) selecionar(String(escolas[0].id));
  }, 100);

  return `<div class="page-header"><h2>Pix das Cantinas</h2></div>
    <div class="card" style="margin-bottom:16px;max-width:520px">
      <div class="field">
        <label>Escola</label>
        <select id="cp-escola">
          <option value="">Selecione...</option>
          ${escolas.map(e => `<option value="${esc(e.id)}" ${escolas.length === 1 ? 'selected' : ''}>${esc(e.nome)}</option>`).join('')}
        </select>
      </div>
    </div>
    <div id="cp-painel"></div>`;
}

async function renderSaAtualizacoes() {
  let updates = [];
  try { updates = (await api.adminPlatform.listarAtualizacoes()).items || []; } catch { updates = adminStore('updates', []); }
  setTimeout(()=>{
    document.getElementById('btn-update-add')?.addEventListener('click', async ()=>{
      const titulo = document.getElementById('upd-titulo')?.value?.trim();
      const versao = document.getElementById('upd-versao')?.value?.trim();
      const descricao = document.getElementById('upd-desc')?.value?.trim();
      if(!titulo || !descricao){ alert('Informe título e descrição.'); return; }
      try { await api.adminPlatform.publicarAtualizacao({titulo, versao, descricao}); }
      catch(e){ const local=adminStore('updates', []); local.unshift({id:nextAdminId(local), versao:versao||`2.0.${local.length+1}`, titulo, descricao, status:'publicado_local', data:new Date().toISOString()}); saveAdminStore('updates', local); }
      reRender(await renderSaAtualizacoes());
    });
    document.querySelectorAll('[data-update-delete]').forEach(btn => btn.addEventListener('click', async () => {
      if (!(await notify.confirm('Excluir este changelog?', { title: 'Excluir changelog', danger: true, confirmText: 'Excluir' }))) return;
      try { await api.adminPlatform.excluirAtualizacao(btn.dataset.updateDelete); }
      catch { const local = adminStore('updates', []).filter(u => String(u.id) !== String(btn.dataset.updateDelete)); saveAdminStore('updates', local); }
      reRender(await renderSaAtualizacoes());
    }));
  },100);
  return `<div class="page-header"><h2>Central de Atualizações</h2></div>
    <div class="card" style="margin-bottom:16px"><div class="form-row"><div class="field"><label>Versão</label><input id="upd-versao" placeholder="Ex: 2.1.0"></div><div class="field"><label>Título</label><input id="upd-titulo" placeholder="Nova atualização"></div><div class="field" style="grid-column:1/-1"><label>Descrição</label><textarea id="upd-desc" rows="4" placeholder="O que mudou nessa versão"></textarea></div></div><button class="btn btn-primary" id="btn-update-add">Publicar changelog</button><p style="color:var(--text-light);margin-top:8px">O changelog publicado aparece para Diretores na aba Atualizações e gera notificação.</p></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Versão</th><th>Título</th><th>Descrição</th><th>Status</th><th>Data</th><th>Ações</th></tr></thead><tbody>${updates.map(u=>`<tr><td><strong>${esc(u.versao)}</strong></td><td>${esc(u.titulo)}</td><td>${esc(u.descricao || '')}</td><td>${statusBadge(u.status)}</td><td>${fmtDate(u.data)}</td><td><button class="btn btn-danger btn-sm" data-update-delete="${u.id}">Excluir</button></td></tr>`).join('') || '<tr><td colspan="6" style="text-align:center;color:var(--text-light);padding:24px">Nenhum changelog publicado.</td></tr>'}</tbody></table></div></div>`;
}

async function renderSaModoSuporte() {
  let escolas = [];
  try { escolas = await loadAdminEscolas(); } catch {}
  const escolaOpts = escolas.map(e => `<option value="${e.id}">${esc(e.nome)}</option>`).join('');

  setTimeout(() => {
    const carregar = async () => {
      const tbody = document.getElementById('ms-users-body');
      if (!tbody) return;
      tbody.innerHTML = '<tr><td colspan="6" style="padding:24px;text-align:center;color:var(--text-light)">Carregando...</td></tr>';
      try {
        const params = {};
        const escolaId = document.getElementById('ms-escola')?.value || '';
        const perfil = document.getElementById('ms-perfil')?.value || '';
        const search = document.getElementById('ms-search')?.value?.trim() || '';
        if (escolaId) params.escola_id = escolaId;
        if (perfil) params.perfil = perfil;
        if (search) params.search = search;
        const usuarios = await api.adminPlatform.suporteUsuarios(params);
        tbody.innerHTML = usuarios.map(u => `
          <tr>
            <td><strong>${esc(u.nome)}</strong></td>
            <td>${esc(u.email)}</td>
            <td>${esc(PERFIL_LABEL[u.perfil] || u.perfil)}</td>
            <td>${esc(u.escola_nome || '-')}</td>
            <td>${esc(u.turma || u.matricula || '-')}</td>
            <td><button class="btn btn-primary btn-sm" data-suporte-entrar="${u.id}">Entrar como este usuário</button></td>
          </tr>`).join('') || '<tr><td colspan="6" style="padding:24px;text-align:center;color:var(--text-light)">Nenhum usuário encontrado.</td></tr>';
        tbody.querySelectorAll('[data-suporte-entrar]').forEach(btn => {
          btn.addEventListener('click', async () => {
            const motivo = document.getElementById('ms-motivo')?.value?.trim() || 'Suporte técnico';
            btn.disabled = true;
            try {
              await api.adminPlatform.entrarModoSuporte(btn.dataset.suporteEntrar, { motivo });
              auth.updateFromMe(await api.auth.me());
              window.location.reload();
            } catch (e) {
              alert(e.message);
              btn.disabled = false;
            }
          });
        });
      } catch (e) {
        tbody.innerHTML = `<tr><td colspan="6" style="padding:24px;text-align:center;color:var(--text-light)">${esc(e.message || 'Erro ao carregar usuários.')}</td></tr>`;
      }
    };

    ['ms-escola', 'ms-perfil'].forEach(id => document.getElementById(id)?.addEventListener('change', carregar));
    document.getElementById('btn-ms-buscar')?.addEventListener('click', carregar);
    document.getElementById('ms-search')?.addEventListener('input', () => {
      clearTimeout(window.__atlasSuporteTimer);
      window.__atlasSuporteTimer = setTimeout(carregar, 250);
    });
    carregar();
  }, 100);

  return `<div class="page-header"><h2>Modo Suporte</h2></div><div class="card" style="margin-bottom:16px"><div class="form-row"><div class="field"><label>Escola</label><select id="ms-escola"><option value="">Todas</option>${escolaOpts}</select></div><div class="field"><label>Perfil</label><select id="ms-perfil"><option value="">Todos</option><option value="diretor">Diretor</option><option value="coordenador">Coordenador</option><option value="professor">Professor</option><option value="aluno">Aluno</option></select></div><div class="field"><label>Busca</label><input id="ms-search" placeholder="Nome, e-mail, matrícula ou turma"></div><div class="field" style="grid-column:1/-1"><label>Motivo do acesso</label><textarea id="ms-motivo" rows="3" placeholder="Suporte técnico / validação pós-deploy"></textarea></div></div><button class="btn btn-primary" id="btn-ms-buscar">Buscar usuários</button><p style="color:var(--text-light);margin-top:8px">Sessão temporária com auditoria e bloqueio de ações sensíveis.</p></div><div class="card"><div class="table-wrap"><table><thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Escola</th><th>Turma / Matrícula</th><th>Ação</th></tr></thead><tbody id="ms-users-body"><tr><td colspan="6" style="padding:24px;text-align:center;color:var(--text-light)">Carregando...</td></tr></tbody></table></div></div>`;
}

function escolaFields(prefix, values = {}) {
  const pacotes = Array.isArray(values.pacotes) ? values.pacotes : [];
  const social = values.pacote_redes_sociais_links || {};
  return `
    <div class="field" style="grid-column:1/-1"><label>Nome da Escola *</label><input type="text" id="${prefix}-nome" value="${esc(values.nome)}" maxlength="200" placeholder="E.E. Exemplo"></div>
    <div class="field"><label>CNPJ</label><input type="text" id="${prefix}-cnpj" value="${esc(values.cnpj)}" maxlength="18" placeholder="00.000.000/0001-00"></div>
    <div class="field"><label>Cidade</label><input type="text" id="${prefix}-cidade" value="${esc(values.cidade)}" maxlength="100" placeholder="Cidade"></div>
    <div class="field"><label>UF</label><input type="text" id="${prefix}-estado" value="${esc(values.estado)}" maxlength="2" placeholder="PR"></div>
    <div class="field"><label>Telefone</label><input type="text" id="${prefix}-tel" value="${esc(values.telefone)}" maxlength="20" placeholder="(00) 00000-0000"></div>
    <div class="field" style="grid-column:1/-1"><label>E-mail de Contato</label><input type="email" id="${prefix}-email" value="${esc(values.email_contato)}" maxlength="200" placeholder="diretoria@escola.pr.gov.br"></div>
    <div class="field">
      <label>Plano</label>
      <select id="${prefix}-plano">
        ${(window.__ATLAS_PLANOS_ADMIN__ || [{nome:'Starter'},{nome:'Pro'},{nome:'Premium'}]).map(p => `<option value="${esc(p.nome)}" ${String(values.plano || '').toLowerCase() === String(p.nome).toLowerCase() ? 'selected' : ''}>${esc(p.nome)}</option>`).join('')}
      </select>
    </div>
    <div class="field"><label>Max. de Alunos</label><input type="number" id="${prefix}-max" value="${esc(values.max_alunos || 500)}" min="1"></div>
    <div class="field" style="grid-column:1/-1">
      <label style="display:flex;align-items:center;gap:10px">
        <input type="checkbox" id="${prefix}-pkg-redes-sociais" ${pacotes.includes(PACOTE_REDES_SOCIAIS) ? 'checked' : ''}>
        <span>Pacote Redes Sociais</span>
      </label>
      <small style="display:block;color:var(--text-light);margin-top:6px">Quando ativo, a escola ganha o botao REDES SOCIAIS ao lado do WI-FI.</small>
    </div>
    <div id="${prefix}-redes-sociais-box" style="grid-column:1/-1;display:${pacotes.includes(PACOTE_REDES_SOCIAIS) ? 'grid' : 'none'};grid-template-columns:1fr 1fr;gap:12px;padding:14px;border:1px solid var(--border);border-radius:14px;background:var(--bg)">
      <div class="field"><label>Instagram</label><input type="url" id="${prefix}-social-instagram" value="${esc(social.instagram)}" placeholder="https://instagram.com/..."></div>
      <div class="field"><label>Facebook</label><input type="url" id="${prefix}-social-facebook" value="${esc(social.facebook)}" placeholder="https://facebook.com/..."></div>
      <div class="field"><label>TikTok</label><input type="url" id="${prefix}-social-tiktok" value="${esc(social.tiktok)}" placeholder="https://tiktok.com/..."></div>
      <div class="field"><label>WhatsApp</label><input type="url" id="${prefix}-social-whatsapp" value="${esc(social.whatsapp)}" placeholder="https://chat.whatsapp.com/..."></div>
    </div>`;
}

function readEscolaPayload(prefix) {
  const g = id => document.getElementById(`${prefix}-${id}`)?.value?.trim() || '';
  const hasSocial = !!document.getElementById(`${prefix}-pkg-redes-sociais`)?.checked;
  const body = {
    nome: g('nome'),
    cnpj: g('cnpj'),
    cidade: g('cidade'),
    estado: g('estado'),
    telefone: g('tel'),
    email_contato: g('email'),
    plano: g('plano'),
    pacotes: hasSocial ? [PACOTE_REDES_SOCIAIS] : [],
    pacote_redes_sociais_links: hasSocial ? {
      instagram: g('social-instagram'),
      facebook: g('social-facebook'),
      tiktok: g('social-tiktok'),
      whatsapp: g('social-whatsapp'),
    } : null,
    max_alunos: parseInt(g('max'), 10) || 500,
  };
  return body;
}

function bindMasks(root = document) {
  root.querySelectorAll('[id$="-cnpj"]').forEach(input => {
    input.addEventListener('input', () => {
      const d = input.value.replace(/\D/g, '').slice(0, 14);
      input.value = d
        .replace(/^(\d{2})(\d)/, '$1.$2')
        .replace(/^(\d{2})\.(\d{3})(\d)/, '$1.$2.$3')
        .replace(/\.(\d{3})(\d)/, '.$1/$2')
        .replace(/(\d{4})(\d)/, '$1-$2');
    });
  });
  root.querySelectorAll('[id$="-tel"]').forEach(input => {
    input.addEventListener('input', () => {
      const d = input.value.replace(/\D/g, '').slice(0, 11);
      input.value = d.length > 10
        ? d.replace(/^(\d{2})(\d{5})(\d{0,4}).*/, '($1) $2-$3')
        : d.replace(/^(\d{2})(\d{4})(\d{0,4}).*/, '($1) $2-$3');
    });
  });
}

function bindPacoteFields(root = document) {
  root.querySelectorAll('[id$="-pkg-redes-sociais"]').forEach(input => {
    if (input.dataset.bound === '1') return;
    input.dataset.bound = '1';
    input.addEventListener('change', () => {
      const prefix = input.id.replace(/-pkg-redes-sociais$/, '');
      const box = document.getElementById(`${prefix}-redes-sociais-box`);
      if (box) box.style.display = input.checked ? 'grid' : 'none';
    });
  });
}

async function renderSaDashboard() {
  let m = {};
  try { m = await loadAdminDashboard(); } catch {}
  const escolas = m.escolas || [];

  setTimeout(async () => {
    let logs = [];
    try { logs = await api.adminPlatform.auditoria({ limit: 8 }); } catch {}
    const tbody = document.getElementById('sa-recent-tbody');
    if (!tbody) return;
    const badge = { login: 'badge-green', logout: 'badge-yellow', login_google: 'badge-green' };
    tbody.innerHTML = logs.map(l => `
      <tr>
        <td><strong>${esc(l.escola_nome || 'Sem escola vinculada')}</strong></td>
        <td>${esc(l.usuario_nome || '-')}</td>
        <td><span class="badge ${badge[l.acao] || 'badge-blue'}">${esc(l.acao)}</span></td>
        <td style="font-size:0.84em;white-space:nowrap">${fmtDate(l.created_at)}</td>
        <td style="font-size:0.82em;color:var(--text-light)">${esc(l.ip || '-')}</td>
      </tr>`).join('') ||
      '<tr><td colspan="5" style="text-align:center;color:var(--text-light);padding:20px">Nenhum acesso recente de diretor/coordenador</td></tr>';
  }, 100);

  return `
    <div class="page-header"><h2>ATLAS - Painel Admin</h2></div>
    <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(130px,1fr));margin-bottom:20px">
      ${card('ESC', m.total_escolas, 'Total Escolas')}
      ${card('ON', m.escolas_ativas, 'Escolas Ativas')}
      ${card('LOG', m.acoes_hoje ?? 0, 'Ações Hoje')}
      ${card('NEW', m.cadastros_24h ?? 0, 'Cadastros (24h)')}
      ${card('TOT', m.total_contas ?? 0, 'Total de Contas')}
    </div>

    <div class="card" style="margin-bottom:20px">
      <div class="section-title" style="margin-bottom:14px">Escolas</div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Escola</th><th>Diretor/Coordenador</th><th>Status</th><th>Último login</th><th>Último logout</th></tr></thead>
          <tbody>
            ${escolas.map(e => `
              <tr>
                <td><strong>${esc(e.nome)}</strong></td>
                <td>${e.diretor_nome ? esc(e.diretor_nome) : '<span style="color:var(--text-light)">Sem diretor vinculado</span>'}</td>
                <td><span class="badge ${e.ativo ? 'badge-green' : 'badge-red'}">${e.ativo ? 'Ativa' : 'Inativa'}</span></td>
                <td style="font-size:0.84em">${fmtDate(e.ultimo_login)}</td>
                <td style="font-size:0.84em">${fmtDate(e.ultimo_logout)}</td>
              </tr>`).join('') ||
              '<tr><td colspan="5" style="text-align:center;color:var(--text-light);padding:24px">Nenhuma escola cadastrada</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="section-title" style="margin-bottom:14px">Acessos Recentes de Diretores/Coordenadores</div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Escola</th><th>Diretor/Coordenador</th><th>Ação</th><th>Data/Hora</th><th>IP</th></tr></thead>
          <tbody id="sa-recent-tbody"><tr><td colspan="5" style="text-align:center;color:var(--text-light);padding:20px">Carregando...</td></tr></tbody>
        </table>
      </div>
    </div>`;
}


function money(value) {
  return Number(value || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
}

function storageLabel(mb) {
  const n = Number(mb || 0);
  if (n >= 1024) return `${(n / 1024).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} GB`;
  return `${n} MB`;
}

function readPlanoPayload(prefix) {
  const g = id => document.getElementById(`${prefix}-${id}`)?.value?.trim() || '';
  const recursoChecks = [...document.querySelectorAll(`[data-plano-prefix="${prefix}"][data-recurso]`)]
    .filter(x => x.checked)
    .map(x => x.dataset.recurso);
  const extras = g('recursos-extra').split(',').map(x => x.trim()).filter(Boolean);
  return {
    nome: g('nome'),
    descricao: g('descricao'),
    valor_mensal: Number(g('valor-mensal') || 0),
    valor_anual: Number(g('valor-anual') || 0),
    limite_alunos: Number(g('limite-alunos') || 0),
    limite_professores: Number(g('limite-professores') || 0),
    limite_responsaveis: Number(g('limite-responsaveis') || 0),
    limite_armazenamento_mb: Number(g('armazenamento') || 0),
    recursos: [...new Set([...recursoChecks, ...extras])],
    links_sociais: {
      instagram: g('link-instagram'),
      tiktok: g('link-tiktok'),
      facebook: g('link-facebook'),
      whatsapp: g('link-whatsapp'),
    },
    link_personalizado: {
      titulo: g('link-personalizado-titulo'),
      url: g('link-personalizado-url'),
      icone: g('link-personalizado-icone'),
    },
    posicoes_links: [...document.querySelectorAll(`[data-plano-prefix="${prefix}"][data-posicao]`)]
      .filter(x => x.checked).map(x => x.dataset.posicao),
  };
}

function planoForm(prefix, values = {}) {
  const recursosBase = ['Comunicados', 'Notas', 'Frequência', 'Documentos', 'Cantina', 'Reservas', 'Biblioteca', 'Laboratórios', 'Saúde', 'Ranking', 'Patrimônio'];
  const selected = new Set(values.recursos || []);
  return `
    <div class="form-row">
      <div class="field"><label>Nome do plano *</label><input id="${prefix}-nome" value="${esc(values.nome || '')}" placeholder="Ex: Pro"></div>
      <div class="field"><label>Descrição</label><input id="${prefix}-descricao" value="${esc(values.descricao || '')}" placeholder="Descrição curta"></div>
      <div class="field"><label>Preço mensal</label><input type="number" step="0.01" id="${prefix}-valor-mensal" value="${esc(values.valor_mensal ?? 0)}"></div>
      <div class="field"><label>Preço anual</label><input type="number" step="0.01" id="${prefix}-valor-anual" value="${esc(values.valor_anual ?? 0)}"></div>
      <div class="field"><label>Limite de alunos</label><input type="number" id="${prefix}-limite-alunos" value="${esc(values.limite_alunos ?? 0)}"></div>
      <div class="field"><label>Limite de professores</label><input type="number" id="${prefix}-limite-professores" value="${esc(values.limite_professores ?? 0)}"></div>
      <div class="field"><label>Limite de responsáveis</label><input type="number" id="${prefix}-limite-responsaveis" value="${esc(values.limite_responsaveis ?? 0)}"></div>
      <div class="field"><label>Armazenamento (MB)</label><input type="number" id="${prefix}-armazenamento" value="${esc(values.limite_armazenamento_mb ?? 0)}"></div>
      <div class="field" style="grid-column:1/-1"><label>Recursos</label>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;margin-top:8px">
          ${recursosBase.map(r => `<label style="display:flex;align-items:center;gap:8px;background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:9px 10px"><input type="checkbox" data-plano-prefix="${prefix}" data-recurso="${esc(r)}" ${selected.has(r) ? 'checked' : ''}>${esc(r)}</label>`).join('')}
        </div>
      </div>
      <div class="field" style="grid-column:1/-1"><label>Recursos extras separados por vírgula</label><input id="${prefix}-recursos-extra" placeholder="Ex: Relatórios avançados, Suporte prioritário"></div>
      <div class="field"><label>Instagram</label><input id="${prefix}-link-instagram" value="${esc(values.links_sociais?.instagram || '')}" placeholder="https://instagram.com/... "></div>
      <div class="field"><label>TikTok</label><input id="${prefix}-link-tiktok" value="${esc(values.links_sociais?.tiktok || '')}" placeholder="https://tiktok.com/@..."></div>
      <div class="field"><label>Facebook</label><input id="${prefix}-link-facebook" value="${esc(values.links_sociais?.facebook || '')}" placeholder="https://facebook.com/..."></div>
      <div class="field"><label>WhatsApp</label><input id="${prefix}-link-whatsapp" value="${esc(values.links_sociais?.whatsapp || '')}" placeholder="https://wa.me/55..."></div>
      <div class="field"><label>Nome do link personalizado</label><input id="${prefix}-link-personalizado-titulo" value="${esc(values.link_personalizado?.titulo || '')}" placeholder="Ex: Matrículas"></div>
      <div class="field"><label>URL personalizada</label><input id="${prefix}-link-personalizado-url" value="${esc(values.link_personalizado?.url || '')}" placeholder="https://..."></div>
      <div class="field" style="grid-column:1/-1"><label>PNG/JPEG do link personalizado</label><input type="file" id="${prefix}-link-personalizado-upload" accept="image/png,image/jpeg" onchange="window.atlasPlanoIconUpload && window.atlasPlanoIconUpload(event, '${prefix}')"><input type="hidden" id="${prefix}-link-personalizado-icone" value="${esc(values.link_personalizado?.icone || '')}"><small style="color:var(--text-light)">Aceita apenas .png, .jpg ou .jpeg.</small><div id="${prefix}-link-personalizado-preview" style="margin-top:8px">${values.link_personalizado?.icone ? `<img src="${esc(values.link_personalizado.icone)}" style="width:42px;height:42px;object-fit:cover;border-radius:8px">` : ''}</div></div>
      <div class="field" style="grid-column:1/-1"><label>Onde os links deste plano aparecem</label>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;margin-top:8px">
          ${[
            ['dashboard_aluno','Dashboard do aluno'],
            ['dashboard_diretor','Dashboard do diretor'],
            ['dashboard_coordenador','Dashboard do coordenador'],
            ['dashboard_responsavel','Dashboard do responsável'],
            ['atalhos','Área de atalhos'],
            ['banner','Banner superior'],
          ].map(([v,l]) => `<label style="display:flex;align-items:center;gap:8px;background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:9px 10px"><input type="checkbox" data-plano-prefix="${prefix}" data-posicao="${v}" ${(values.posicoes_links || []).includes(v) ? 'checked' : ''}>${l}</label>`).join('')}
        </div>
      </div>
    </div>`;
}

window.atlasPlanoIconUpload = function(event, prefix) {
  const file = event.target.files?.[0];
  const hidden = document.getElementById(`${prefix}-link-personalizado-icone`);
  const preview = document.getElementById(`${prefix}-link-personalizado-preview`);
  if (!file) return;
  const okTypes = ['image/png', 'image/jpeg'];
  const okName = /\.(png|jpe?g)$/i.test(file.name || '');
  if (!okTypes.includes(file.type) || !okName) {
    alert('Arquivo inválido. Envie apenas PNG, JPG ou JPEG.');
    event.target.value = '';
    if (hidden) hidden.value = '';
    if (preview) preview.innerHTML = '';
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    if (hidden) hidden.value = String(reader.result || '');
    if (preview) preview.innerHTML = `<img src="${reader.result}" style="width:42px;height:42px;object-fit:cover;border-radius:8px;border:1px solid var(--border)">`;
  };
  reader.readAsDataURL(file);
};

async function renderSaPlanos() {
  let planos = [];
  let erro = '';
  try { planos = await loadAdminPlanos(); } catch (e) { erro = e.message; }

  const totalReceita = planos.filter(p => p.ativo).reduce((acc, p) => acc + Number(p.valor_mensal || 0), 0);

  setTimeout(() => {
    const modal = document.getElementById('modal-sa-plano');
    const close = () => modal?.classList.remove('open');
    document.getElementById('btn-sa-novo-plano')?.addEventListener('click', () => {
      document.getElementById('sa-plano-modal-title').textContent = 'Novo Plano';
      document.getElementById('sa-plano-id').value = '';
      document.getElementById('sa-plano-form').innerHTML = planoForm('sa-p', { ativo: true });
      modal?.classList.add('open');
    });
    document.getElementById('modal-sa-plano-close')?.addEventListener('click', close);
    document.querySelectorAll('.btn-sa-editar-plano').forEach(btn => btn.addEventListener('click', () => {
      const plano = planos.find(p => String(p.id) === String(btn.dataset.id));
      if (!plano) return;
      document.getElementById('sa-plano-modal-title').textContent = `Editar ${plano.nome}`;
      document.getElementById('sa-plano-id').value = plano.id;
      document.getElementById('sa-plano-form').innerHTML = planoForm('sa-p', plano);
      modal?.classList.add('open');
    }));
    document.getElementById('btn-sa-salvar-plano')?.addEventListener('click', async () => {
      const id = document.getElementById('sa-plano-id')?.value;
      const body = readPlanoPayload('sa-p');
      if (!body.nome) { alert('Informe o nome do plano.'); return; }
      try {
        if (id) await api.adminPlatform.atualizarPlano(id, body);
        else await api.adminPlatform.criarPlano(body);
        invalidateAdminCache('planos', 'escolas', 'dashboard', 'escola');
        close();
        reRender(await renderSaPlanos());
      } catch (e) { alert(e.message); }
    });
    document.querySelectorAll('.btn-sa-duplicar-plano').forEach(btn => btn.addEventListener('click', async () => {
      try { await api.adminPlatform.duplicarPlano(btn.dataset.id); invalidateAdminCache('planos', 'escolas', 'dashboard', 'escola'); reRender(await renderSaPlanos()); }
      catch (e) { alert(e.message); }
    }));
    document.querySelectorAll('.btn-sa-toggle-plano').forEach(btn => btn.addEventListener('click', async () => {
      try { await api.adminPlatform.togglePlano(btn.dataset.id); invalidateAdminCache('planos', 'escolas', 'dashboard', 'escola'); reRender(await renderSaPlanos()); }
      catch (e) { alert(e.message); }
    }));
    document.querySelectorAll('.btn-sa-excluir-plano').forEach(btn => btn.addEventListener('click', async () => {
      if (!(await notify.confirm('Excluir este plano?', { title: 'Excluir plano', danger: true, confirmText: 'Excluir' }))) return;
      try { await api.adminPlatform.excluirPlano(btn.dataset.id); invalidateAdminCache('planos', 'escolas', 'dashboard', 'escola'); reRender(await renderSaPlanos()); }
      catch (e) { alert(e.message); }
    }));
  }, 100);

  return `
    <div class="page-header"><h2>Gestão de Planos</h2></div>
    ${erro ? `<div class="alert alert-error" style="margin-bottom:12px">${esc(erro)}</div>` : ''}
    <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr));margin-bottom:18px">
      ${card('PLN', planos.length, 'Planos cadastrados')}
      ${card('ON', planos.filter(p => p.ativo).length, 'Planos ativos')}
      ${card('R$', money(totalReceita), 'Soma mensal base')}
    </div>
    <div style="display:flex;justify-content:flex-end;margin-bottom:12px">
      <button class="btn btn-primary" id="btn-sa-novo-plano">+ Criar Plano</button>
    </div>
    <div class="card">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Plano</th><th>Valor</th><th>Limites</th><th>Armazenamento</th><th>Recursos</th><th>Status</th><th>Ações</th></tr></thead>
          <tbody>
            ${planos.map(p => `
              <tr>
                <td><strong>${esc(p.nome)}</strong><br><small style="color:var(--text-light)">${esc(p.descricao || '-')}</small></td>
                <td>${money(p.valor_mensal)}<br><small style="color:var(--text-light)">${money(p.valor_anual)} / ano</small></td>
                <td><small>${esc(p.limite_alunos)} alunos<br>${esc(p.limite_professores)} professores<br>${esc(p.limite_responsaveis)} responsáveis</small></td>
                <td>${storageLabel(p.limite_armazenamento_mb)}</td>
                <td style="max-width:280px">${(p.recursos || []).slice(0,6).map(r => `<span class="badge badge-blue" style="margin:2px">${esc(r)}</span>`).join('')}${(p.recursos || []).length > 6 ? `<span class="badge">+${(p.recursos || []).length - 6}</span>` : ''}</td>
                <td><span class="badge ${p.ativo ? 'badge-green' : 'badge-red'}">${p.ativo ? 'Ativo' : 'Inativo'}</span></td>
                <td><div style="display:flex;gap:6px;flex-wrap:wrap">
                  <button class="btn btn-primary btn-sm btn-sa-editar-plano" data-id="${p.id}">Editar</button>
                  <button class="btn btn-secondary btn-sm btn-sa-duplicar-plano" data-id="${p.id}">Duplicar</button>
                  <button class="btn btn-sm ${p.ativo ? 'btn-danger' : 'btn-success'} btn-sa-toggle-plano" data-id="${p.id}">${p.ativo ? 'Desativar' : 'Ativar'}</button>
                  <button class="btn btn-danger btn-sm btn-sa-excluir-plano" data-id="${p.id}">Excluir</button>
                </div></td>
              </tr>`).join('') || '<tr><td colspan="7" style="text-align:center;color:var(--text-light);padding:30px">Nenhum plano cadastrado.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
    <div class="modal-overlay" id="modal-sa-plano">
      <div class="modal" style="max-width:760px">
        <div class="modal-header"><h3 id="sa-plano-modal-title">Novo Plano</h3><button class="modal-close" id="modal-sa-plano-close">x</button></div>
        <input type="hidden" id="sa-plano-id">
        <div id="sa-plano-form">${planoForm('sa-p')}</div>
        <button class="btn btn-primary" id="btn-sa-salvar-plano" style="width:100%;margin-top:14px">Salvar Plano</button>
      </div>
    </div>`;
}

async function renderSaFinanceiro() {
  let escolas = [];
  let planos = [];
  try {
    [escolas, planos] = await Promise.all([
      loadAdminEscolas(),
      loadAdminPlanos()
    ]);
  } catch {}
  let fin = adminStore('financeiro_escolas', {});
  const planoValor = Object.fromEntries(planos.map(p => [String(p.nome).toLowerCase(), Number(p.valor_mensal || 0)]));
  const getStatus = (e) => fin[e.id]?.status || (e.ativo ? 'em_dia' : 'suspensa');
  const receitaMensal = escolas.filter(e => getStatus(e) === 'em_dia').reduce((acc, e) => acc + (planoValor[String(e.plano || '').toLowerCase()] || 0), 0);

  setTimeout(() => {
    document.querySelectorAll('[data-fin-status]').forEach(btn => btn.addEventListener('click', () => {
      const id = btn.dataset.id;
      fin[id] = fin[id] || {};
      fin[id].status = btn.dataset.finStatus;
      fin[id].updated_at = new Date().toISOString();
      saveAdminStore('financeiro_escolas', fin);
      renderSaFinanceiro().then(reRender);
    }));
    document.getElementById('btn-fin-auto')?.addEventListener('click', () => {
      escolas.forEach(e => {
        fin[e.id] = fin[e.id] || {};
        fin[e.id].status = e.ativo ? 'em_dia' : 'suspensa';
        fin[e.id].updated_at = new Date().toISOString();
      });
      saveAdminStore('financeiro_escolas', fin);
      renderSaFinanceiro().then(reRender);
    });
  }, 100);

  const label = { em_dia: 'Em dia', inadimplente: 'Inadimplente', teste: 'Teste', suspensa: 'Suspensa' };
  const cls = { em_dia: 'badge-green', inadimplente: 'badge-red', teste: 'badge-yellow', suspensa: 'badge-blue' };
  return `
    <div class="page-header"><h2>Financeiro</h2></div>
    <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr));margin-bottom:18px">
      ${card('R$', money(receitaMensal), 'Receita mensal estimada')}
      ${card('ANO', money(receitaMensal * 12), 'Receita anual estimada')}
      ${card('ESC', escolas.length, 'Escolas cadastradas')}
      ${card('ATR', escolas.filter(e => getStatus(e) === 'inadimplente').length, 'Inadimplentes')}
    </div>
    <div style="display:flex;justify-content:flex-end;margin-bottom:12px">
      <button class="btn btn-secondary" id="btn-fin-auto">Aplicar status automático</button>
    </div>
    <div class="card">
      <div class="section-title" style="margin-bottom:14px">Status financeiro por escola</div>
      <div class="table-wrap"><table>
        <thead><tr><th>Escola</th><th>Plano</th><th>Status financeiro</th><th>Valor mensal estimado</th><th>Atualizado</th><th>Ações manuais</th></tr></thead>
        <tbody>${escolas.map(e => {
          const val = planoValor[String(e.plano || '').toLowerCase()] || 0;
          const st = getStatus(e);
          return `<tr><td><strong>${esc(e.nome)}</strong></td><td>${esc(e.plano || '-')}</td><td><span class="badge ${cls[st] || 'badge-blue'}">${label[st] || st}</span></td><td>${money(st === 'em_dia' ? val : 0)}</td><td>${fmtDate(fin[e.id]?.updated_at)}</td><td><div style="display:flex;gap:6px;flex-wrap:wrap"><button class="btn btn-success btn-sm" data-id="${e.id}" data-fin-status="em_dia">Em dia</button><button class="btn btn-danger btn-sm" data-id="${e.id}" data-fin-status="inadimplente">Inadimplente</button><button class="btn btn-secondary btn-sm" data-id="${e.id}" data-fin-status="teste">Teste</button><button class="btn btn-secondary btn-sm" data-id="${e.id}" data-fin-status="suspensa">Suspensa</button></div></td></tr>`;
        }).join('') || '<tr><td colspan="6" style="text-align:center;color:var(--text-light);padding:30px">Nenhuma escola cadastrada.</td></tr>'}</tbody>
      </table></div>
    </div>`;
}

async function renderSaEscolas() {
  let escolas = [];
  try {
    const [e, p] = await Promise.all([
      loadAdminEscolas(),
      loadAdminPlanos()
    ]);
    escolas = e;
    window.__ATLAS_PLANOS_ADMIN__ = p.filter(pl => pl.ativo);
  } catch {
    window.__ATLAS_PLANOS_ADMIN__ = [];
  }

  setTimeout(() => {
    bindMasks();
    bindPacoteFields();
    document.getElementById('sa-esc-filtro')?.addEventListener('input', e => {
      const t = e.target.value.toLowerCase();
      document.querySelectorAll('#sa-esc-tbody tr').forEach(tr => {
        tr.style.display = tr.textContent.toLowerCase().includes(t) ? '' : 'none';
      });
    });
    document.getElementById('btn-sa-nova-escola')?.addEventListener('click', () => document.getElementById('modal-sa-escola')?.classList.add('open'));
    document.getElementById('modal-sa-escola-close')?.addEventListener('click', () => document.getElementById('modal-sa-escola')?.classList.remove('open'));
    document.getElementById('btn-sa-salvar-escola')?.addEventListener('click', async () => {
      const body = readEscolaPayload('sa-e');
      if (!body.nome) { alert('Nome da escola é obrigatório.'); return; }
      try {
        await api.adminPlatform.criarEscola(body);
        invalidateAdminCache('escolas', 'dashboard');
        reRender(await renderSaEscolas());
      } catch (e) { alert(e.message); }
    });
    document.querySelectorAll('.btn-sa-ver').forEach(btn => btn.addEventListener('click', async () => {
      reRender('<div class="loading"><div class="spinner"></div> Carregando escola...</div>');
      reRender(await renderSaEscolaDetalhe(btn.dataset.id));
      bindEscolaDetalhe();
    }));
    document.querySelectorAll('.btn-sa-tog-esc').forEach(btn => btn.addEventListener('click', async () => {
      if (!(await notify.confirm(`Alterar status de "${btn.dataset.nome}"?`, { title: 'Alterar status' }))) return;
      try { await api.adminPlatform.toggleEscola(btn.dataset.id); invalidateAdminCache('escolas', 'dashboard', 'escola'); reRender(await renderSaEscolas()); }
      catch (e) { alert(e.message); }
    }));
    document.querySelectorAll('.btn-sa-excluir-esc').forEach(btn => btn.addEventListener('click', async () => {
      if (!(await notify.confirm(`Excluir a escola "${btn.dataset.nome}" definitivamente? Essa ação não pode ser desfeita.`, { title: 'Excluir escola' }))) return;
      try { await api.adminPlatform.excluirEscola(btn.dataset.id); invalidateAdminCache('escolas', 'dashboard'); reRender(await renderSaEscolas()); }
      catch (e) { alert(e.message); }
    }));
  }, 100);

  return `
    <div class="page-header"><h2>Gestão de Escolas</h2></div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:16px">
      ${filterInput('sa-esc-filtro')}
      <button class="btn btn-primary" id="btn-sa-nova-escola" style="margin-left:auto">+ Nova Escola</button>
    </div>
    <div class="card">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Nome</th><th>Diretor</th><th>Contato</th><th>Plano</th><th>Pacotes</th><th>Usuários</th><th>Status</th><th>Ações</th></tr></thead>
          <tbody id="sa-esc-tbody">
            ${escolas.map(e => `
              <tr>
                <td><strong>${esc(e.nome)}</strong></td>
                <td>${e.diretor_nome ? esc(e.diretor_nome) : '<span style="color:var(--text-light)">Sem vinculo</span>'}</td>
                <td style="font-size:0.86em">${esc(e.email_contato || '-')}<br>${esc(e.telefone || '-')}</td>
                <td><span class="badge ${PLANO_BADGE[e.plano] || 'badge-blue'}">${esc(e.plano || 'basico')}</span></td>
                <td style="font-size:0.85em">${(e.pacotes || []).includes(PACOTE_REDES_SOCIAIS) ? '<span class="badge badge-blue">Redes Sociais</span>' : '-'}</td>
                <td style="text-align:center">${esc(e.total_usuarios)}</td>
                <td><span class="badge ${e.ativo ? 'badge-green' : 'badge-red'}">${e.ativo ? 'Ativa' : 'Inativa'}</span></td>
                <td><div style="display:flex;gap:6px;flex-wrap:wrap">
                  <button class="btn btn-primary btn-sm btn-sa-ver" data-id="${e.id}">Ver</button>
                  <button class="btn btn-sm ${e.ativo ? 'btn-danger' : 'btn-success'} btn-sa-tog-esc" data-id="${e.id}" data-nome="${esc(e.nome)}">${e.ativo ? 'Desativar' : 'Ativar'}</button>
                  ${!e.total_usuarios ? `<button class="btn btn-danger btn-sm btn-sa-excluir-esc" data-id="${e.id}" data-nome="${esc(e.nome)}">Excluir</button>` : ''}
                </div></td>
              </tr>`).join('') ||
              '<tr><td colspan="8" style="text-align:center;color:var(--text-light);padding:40px">Nenhuma escola cadastrada.</td></tr>'}
          </tbody>
        </table>
      </div>
      <div style="font-size:0.86em;color:var(--text-light);margin-top:10px;text-align:right">${escolas.length} escola(s)</div>
    </div>
    <div class="modal-overlay" id="modal-sa-escola">
      <div class="modal" style="max-width:580px">
        <div class="modal-header"><h3>Nova Escola</h3><button class="modal-close" id="modal-sa-escola-close">x</button></div>
        <div class="form-row">${escolaFields('sa-e', { plano: 'basico', max_alunos: 500 })}</div>
        <button class="btn btn-primary" id="btn-sa-salvar-escola" style="margin-top:14px;width:100%">Cadastrar Escola</button>
      </div>
    </div>`;
}

async function renderSaEscolaDetalhe(id) {
  let e = {};
  let todosPlanos = [];
  try { [e, todosPlanos] = await Promise.all([loadAdminEscola(id), loadAdminPlanos()]); } catch {}
  const m = e.metricas || {};
  const users = e.usuarios || [];
  const adicionais = e.planos_adicionais || [];
  const lim = e.limites_totais || {};
  const idsVinculados = new Set(adicionais.map(p => p.plano_id));
  const opcoesDisponiveis = todosPlanos.filter(p => p.ativo && p.nome !== e.plano && !idsVinculados.has(p.id));
  return `
    <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:20px">
      <button class="btn btn-secondary btn-sm" id="btn-voltar-escolas">Voltar</button>
      <h2 style="font-size:1.29em;font-weight:800;color:var(--text);margin:0">${esc(e.nome || '-')}</h2>
      <span class="badge ${e.ativo ? 'badge-green' : 'badge-red'}">${e.ativo ? 'Ativa' : 'Inativa'}</span>
      ${(e.pacotes || []).includes(PACOTE_REDES_SOCIAIS) ? '<span class="badge badge-blue">Pacote Redes Sociais</span>' : ''}
    </div>
    <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(120px,1fr));margin-bottom:20px">
      ${card('USR', m.total_usuarios, 'Usuários')}
      ${card('ALU', m.total_alunos, 'Alunos')}
      ${card('PROF', m.total_professores, 'Professores')}
      ${card('DIR', e.diretor_nome || '-', 'Diretor/Coord.')}
    </div>
    <div class="card" style="margin-bottom:20px">
      <div class="section-title" style="margin-bottom:14px">Planos Contratados (limites somados)</div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px">
        <span class="badge badge-blue">${esc(e.plano || 'Sem plano')} (principal)</span>
        ${adicionais.map(p => `<span class="badge badge-blue" style="display:inline-flex;align-items:center;gap:6px">${esc(p.nome)} (adicional)<button class="btn-det-rm-plano" data-vinculo="${p.vinculo_id}" title="Remover este plano adicional" style="border:none;background:none;color:inherit;cursor:pointer;font-weight:700;padding:0">×</button></span>`).join('')}
      </div>
      <div style="font-size:0.86em;color:var(--text-light);margin-bottom:14px">
        Limite total: <strong>${lim.alunos ?? 0}</strong> alunos, <strong>${lim.professores ?? 0}</strong> professores, <strong>${lim.responsaveis ?? 0}</strong> responsáveis
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap">
        <select id="det-plano-add" style="${selStyle()};flex:1;min-width:200px">
          ${opcoesDisponiveis.length ? opcoesDisponiveis.map(p => `<option value="${p.id}">${esc(p.nome)} (+${p.limite_alunos} alunos, +${p.limite_professores} prof., +${p.limite_responsaveis} resp.)</option>`).join('') : '<option value="">Nenhum plano disponível para adicionar</option>'}
        </select>
        <button class="btn btn-secondary btn-sm" id="btn-det-add-plano" data-escola="${e.id}" ${opcoesDisponiveis.length ? '' : 'disabled'}>+ Adicionar pacote/plano</button>
      </div>
    </div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px">
      <div class="card">
        <div class="section-title" style="margin-bottom:14px">Editar Dados</div>
        <div class="form-row" style="grid-template-columns:1fr 1fr">${escolaFields('det', e)}</div>
        <div style="display:flex;gap:10px;margin-top:12px">
          <button class="btn btn-primary" id="btn-det-salvar" data-id="${e.id}" style="flex:1">Salvar</button>
          <button class="btn ${e.ativo ? 'btn-danger' : 'btn-success'}" id="btn-det-toggle" data-id="${e.id}" style="flex:1">${e.ativo ? 'Desativar' : 'Ativar'} Escola</button>
        </div>
      </div>
      <div class="card">
        <div class="section-title" style="margin-bottom:14px">Novo usuário nesta escola</div>
        <div class="form-row" style="grid-template-columns:1fr">
          <div class="field"><label>Nome *</label><input type="text" id="det-u-nome" maxlength="200" placeholder="Nome completo"></div>
          <div class="field"><label>E-mail *</label><input type="email" id="det-u-email" maxlength="200" placeholder="email@escola.pr.gov.br"></div>
          <div class="field"><label>Senha *</label><input type="password" id="det-u-senha" placeholder="Minimo 6 caracteres"></div>
          <div class="field"><label>Perfil</label><select id="det-u-perfil">
            <option value="diretor">Diretor</option>
            <option value="coordenador">Coordenador</option>
            <option value="professor">Professor</option>
            <option value="aluno">Aluno</option>
            <option value="responsavel">Responsável</option>
          </select></div>
        </div>
        <button class="btn btn-success" id="btn-det-criar-user" data-escola="${e.id}" style="width:100%;margin-top:10px">Criar Diretor</button>
      </div>
    </div>
    <div class="card">
      <div class="section-title" style="margin-bottom:14px">Usuários desta Escola (${users.length})</div>
      <div class="table-wrap"><table>
        <thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Status</th><th>Criado em</th><th>Ações</th></tr></thead>
        <tbody>${users.map(u => userRow(u, false, {}, true, e.id)).join('') || '<tr><td colspan="6" style="text-align:center;color:var(--text-light);padding:24px">Nenhum usuário nesta escola</td></tr>'}</tbody>
      </table></div>
    </div>`;
}

function bindEscolaDetalhe() {
  setTimeout(() => {
    bindMasks();
    bindPacoteFields();
    document.getElementById('btn-voltar-escolas')?.addEventListener('click', async () => reRender(await renderSaEscolas()));
    document.getElementById('btn-det-salvar')?.addEventListener('click', async function () {
      try { await api.adminPlatform.atualizarEscola(this.dataset.id, readEscolaPayload('det', false)); invalidateAdminCache('escolas', 'dashboard', 'escola'); alert('Escola atualizada.'); }
      catch (e) { alert(e.message); }
    });
    document.getElementById('btn-det-toggle')?.addEventListener('click', async function () {
      if (!(await notify.confirm('Deseja alterar o status desta escola?', { title: 'Alterar status' }))) return;
      try { await api.adminPlatform.toggleEscola(this.dataset.id); invalidateAdminCache('escolas', 'dashboard', 'escola'); reRender(await renderSaEscolaDetalhe(this.dataset.id)); bindEscolaDetalhe(); }
      catch (e) { alert(e.message); }
    });
    document.getElementById('btn-det-criar-user')?.addEventListener('click', async function () {
      const escola_id = parseInt(this.dataset.escola, 10);
      const body = {
        nome: document.getElementById('det-u-nome')?.value?.trim(),
        email: document.getElementById('det-u-email')?.value?.trim(),
        senha: document.getElementById('det-u-senha')?.value,
        perfil: document.getElementById('det-u-perfil')?.value,
        escola_id,
      };
      if (!body.nome || !body.email || !body.senha) { alert('Preencha nome, e-mail e senha.'); return; }
      try { await api.adminPlatform.criarUsuario(body); invalidateAdminCache('usuarios', 'escolas', 'dashboard', 'escola'); reRender(await renderSaEscolaDetalhe(escola_id)); bindEscolaDetalhe(); }
      catch (e) { alert(e.message); }
    });
    document.getElementById('btn-det-add-plano')?.addEventListener('click', async function () {
      const escola_id = parseInt(this.dataset.escola, 10);
      const planoId = parseInt(document.getElementById('det-plano-add')?.value, 10);
      if (!planoId) { alert('Selecione um plano para adicionar.'); return; }
      try { await api.adminPlatform.vincularPlanoAdicional(escola_id, planoId); invalidateAdminCache('escolas', 'dashboard', 'escola'); reRender(await renderSaEscolaDetalhe(escola_id)); bindEscolaDetalhe(); }
      catch (e) { alert(e.message); }
    });
    document.querySelectorAll('.btn-det-rm-plano').forEach(btn => {
      btn.addEventListener('click', async function () {
        if (!(await notify.confirm('Remover este plano adicional? Os limites somados desta escola vão diminuir.', { title: 'Remover plano adicional', danger: true, confirmText: 'Remover' }))) return;
        const escola_id = document.getElementById('btn-det-add-plano')?.dataset.escola;
        try { await api.adminPlatform.desvincularPlanoAdicional(escola_id, this.dataset.vinculo); invalidateAdminCache('escolas', 'dashboard', 'escola'); reRender(await renderSaEscolaDetalhe(escola_id)); bindEscolaDetalhe(); }
        catch (e) { alert(e.message); }
      });
    });
    bindUserButtons(document);
  }, 100);
}

async function renderSaUsuários() {
  let escolas = [], usuarios = [];
  try {
    [escolas, usuarios] = await Promise.all([
      loadAdminEscolas(),
      loadAdminUsuarios({})
    ]);
  } catch {}
  const escolaOpts = escolas.map(e => `<option value="${e.id}">${esc(e.nome)}</option>`).join('');

  setTimeout(() => {
    const doFilter = async () => {
      const q = (document.getElementById('sa-u-busca')?.value || '').toLowerCase();
      const escola = document.getElementById('sa-u-escola')?.value || '';
      const perfil = document.getElementById('sa-u-perfil')?.value || '';
      try {
        let filtrados = usuarios;
        if (q) filtrados = filtrados.filter(u => `${u.nome} ${u.email} ${u.id}`.toLowerCase().includes(q));
        if (escola) filtrados = filtrados.filter(u => String(u.escola_id || '') === String(escola));
        if (perfil) filtrados = filtrados.filter(u => String(u.perfil) === perfil);
        renderUsersTable(filtrados, escolas);
      } catch {}
    };
    ['sa-u-busca', 'sa-u-escola', 'sa-u-perfil'].forEach(id => document.getElementById(id)?.addEventListener('input', doFilter));
    document.getElementById('sa-u-escola')?.addEventListener('change', doFilter);
    document.getElementById('sa-u-perfil')?.addEventListener('change', doFilter);
    document.getElementById('btn-sa-novo-user')?.addEventListener('click', () => document.getElementById('modal-sa-user')?.classList.add('open'));
    document.getElementById('modal-sa-user-close')?.addEventListener('click', () => document.getElementById('modal-sa-user')?.classList.remove('open'));
    document.getElementById('btn-sa-salvar-user')?.addEventListener('click', async () => {
      const perfil = document.getElementById('sa-u-perfil-new')?.value || 'diretor';
      const body = {
        nome: document.getElementById('sa-u-nome')?.value?.trim(),
        email: document.getElementById('sa-u-email')?.value?.trim(),
        senha: document.getElementById('sa-u-senha-new')?.value || '',
        perfil,
        escola_id: parseInt(document.getElementById('sa-u-escola-new')?.value, 10) || null,
      };
      if (!body.nome || !body.email || !body.senha) { alert('Preencha nome, e-mail e senha.'); return; }
      try {
        await api.adminPlatform.criarUsuario(body);
        invalidateAdminCache('usuarios', 'escolas', 'dashboard', 'escola');
        usuarios = await loadAdminUsuarios({});
        document.getElementById('modal-sa-user')?.classList.remove('open');
        doFilter();
      }
      catch (e) { alert(e.message); }
    });
    renderUsersTable(usuarios, escolas);
  }, 100);

  return `
    <div class="page-header"><h2>Gestão de Usuários</h2></div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:14px">
      ${filterInput('sa-u-busca')}
      <select id="sa-u-escola" style="${selStyle()}"><option value="">Todas as escolas</option>${escolaOpts}</select>
      <select id="sa-u-perfil" style="${selStyle()}"><option value="">Todos os perfis</option><option value="diretor">Diretor</option><option value="coordenador">Coordenador</option><option value="professor">Professor</option><option value="aluno">Aluno</option><option value="responsavel">Responsável</option></select>
      <button class="btn btn-primary" id="btn-sa-novo-user" style="margin-left:auto">+ Novo Usuário</button>
    </div>
    <div class="card" id="sa-users-wrap"><div class="loading"><div class="spinner"></div> Carregando...</div></div>
    <div class="modal-overlay" id="modal-sa-user">
      <div class="modal" style="max-width:500px">
        <div class="modal-header"><h3>Novo Usuário</h3><button class="modal-close" id="modal-sa-user-close">x</button></div>
        <div class="form-row">
          <div class="field" style="grid-column:1/-1"><label>Nome completo *</label><input type="text" id="sa-u-nome" maxlength="200"></div>
          <div class="field"><label>E-mail *</label><input type="email" id="sa-u-email" maxlength="200" placeholder="email@escola.pr.gov.br"></div>
          <div class="field"><label>Senha *</label><input type="password" id="sa-u-senha-new" placeholder="Minimo 6 caracteres"></div>
          <div class="field"><label>Perfil</label><select id="sa-u-perfil-new"><option value="diretor">Diretor</option><option value="coordenador">Coordenador</option><option value="professor">Professor</option><option value="aluno">Aluno</option><option value="responsavel">Responsável</option></select></div>
          <div class="field"><label>Escola</label><select id="sa-u-escola-new"><option value="">Sem escola vinculada</option>${escolaOpts}</select></div>
        </div>
        <button class="btn btn-primary" id="btn-sa-salvar-user" style="margin-top:14px;width:100%">Criar Usuário</button>
      </div>
    </div>`;
}

function userRow(u, includeSchool, escolaMap = {}, allowRemoveFromSchool = false, escolaId = null) {
  return `
    <tr>
      <td><strong>${esc(u.nome)}</strong></td>
      <td style="font-size:0.87em">${esc(u.email)}</td>
      <td>${esc(PERFIL_LABEL[u.perfil] || u.perfil)}</td>
      ${includeSchool ? `<td style="font-size:0.87em">${esc(escolaMap[u.escola_id] || '-')}</td>` : ''}
      <td><span class="badge ${u.ativo ? 'badge-green' : 'badge-red'} uu-s">${u.ativo ? 'Ativo' : 'Inativo'}</span></td>
      <td style="font-size:0.8em">${fmtDate(u.created_at)}</td>
      <td><div style="display:flex;gap:5px">
        <button class="btn btn-secondary btn-sm btn-uu-rs" data-id="${u.id}" data-nome="${esc(u.nome)}" title="Redefinir senha">Senha</button>
        ${allowRemoveFromSchool ? `<button class="btn btn-secondary btn-sm btn-uu-rm-school" data-id="${u.id}" data-escola="${escolaId}" data-nome="${esc(u.nome)}">Tirar da escola</button>` : ''}
        <button class="btn btn-sm ${u.ativo ? 'btn-danger' : 'btn-success'} btn-uu-tg" data-id="${u.id}">${u.ativo ? 'Desativar' : 'Ativar'}</button>
      </div></td>
    </tr>`;
}

function renderUsersTable(usuarios, escolas) {
  const wrap = document.getElementById('sa-users-wrap');
  if (!wrap) return;
  const escolaMap = Object.fromEntries(escolas.map(e => [e.id, e.nome]));
  wrap.innerHTML = `
    <div class="table-wrap"><table>
      <thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Escola</th><th>Status</th><th>Criado em</th><th>Ações</th></tr></thead>
      <tbody>${usuarios.map(u => userRow(u, true, escolaMap)).join('') || '<tr><td colspan="7" style="text-align:center;color:var(--text-light);padding:30px">Nenhum usuário encontrado</td></tr>'}</tbody>
    </table></div>
    <div style="font-size:0.86em;color:var(--text-light);margin-top:8px;text-align:right">${usuarios.length} usuario(s)</div>`;
  bindUserButtons(wrap);
}

function bindUserButtons(root) {
  root.querySelectorAll('.btn-uu-rs,.btn-rs').forEach(btn => {
    btn.addEventListener('click', async () => {
      const nova = prompt(`Nova senha para "${btn.dataset.nome}" (min. 6 caracteres):`);
      if (nova === null) return;
      if (nova.length < 6) { alert('Senha muito curta.'); return; }
      try { await api.adminPlatform.resetSenha(btn.dataset.id, nova); alert('Senha redefinida.'); }
      catch (e) { alert(e.message); }
    });
  });
  root.querySelectorAll('.btn-uu-tg,.btn-tu').forEach(btn => {
    btn.addEventListener('click', async () => {
      try { await api.adminPlatform.toggleUsuario(btn.dataset.id); invalidateAdminCache('usuarios', 'escolas', 'dashboard', 'escola'); reRender(await renderSaUsuários()); }
      catch (e) { alert(e.message); }
    });
  });
  root.querySelectorAll('.btn-uu-rm-school').forEach(btn => {
    btn.addEventListener('click', async () => {
      if (!(await notify.confirm(`Tirar "${btn.dataset.nome}" desta escola?`, { title: 'Remover da escola', danger: true, confirmText: 'Remover' }))) return;
      try {
        await api.adminPlatform.atribuirEscola(btn.dataset.id, null);
        invalidateAdminCache('usuarios', 'escolas', 'dashboard', 'escola');
        reRender(await renderSaEscolaDetalhe(btn.dataset.escola));
        bindEscolaDetalhe();
      } catch (e) { alert(e.message); }
    });
  });
}

let _auditNomeDebounce = null;

async function renderSaAuditoria() {
  let escolas = [], logs = [];
  try { [escolas, logs] = await Promise.all([loadAdminEscolas(), api.adminPlatform.auditoria({ limit: 100 })]); } catch {}
  setTimeout(() => {
    const doFilter = async () => {
      const p = { limit: document.getElementById('sa-aud-limit')?.value || 100 };
      const escola = document.getElementById('sa-aud-escola')?.value || '';
      const acao = document.getElementById('sa-aud-acao')?.value || '';
      const perfil = document.getElementById('sa-aud-perfil')?.value || '';
      const nome = document.getElementById('sa-aud-nome')?.value?.trim() || '';
      if (escola) p.escola_id = escola;
      if (acao) p.acao = acao;
      if (perfil) p.perfil = perfil;
      if (nome) p.nome = nome;
      try { renderAuditTable(await api.adminPlatform.auditoria(p)); } catch {}
    };
    ['sa-aud-escola', 'sa-aud-acao', 'sa-aud-perfil', 'sa-aud-limit'].forEach(id => document.getElementById(id)?.addEventListener('change', doFilter));
    document.getElementById('sa-aud-nome')?.addEventListener('input', () => {
      clearTimeout(_auditNomeDebounce);
      _auditNomeDebounce = setTimeout(doFilter, 350);
    });
    document.getElementById('btn-aud-refresh')?.addEventListener('click', doFilter);
    renderAuditTable(logs);
  }, 100);
  return `
    <div class="page-header"><h2>Auditoria de Usuários</h2></div>
    <p style="margin:-6px 0 14px;color:var(--text-light);font-size:0.9em">Mostra as ações de todos os perfis (admin, diretor, coordenador, professor, aluno, responsável).</p>
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:14px">
      <input id="sa-aud-nome" type="text" placeholder="Buscar por nome..." style="${selStyle()}min-width:200px">
      <select id="sa-aud-escola" style="${selStyle()}"><option value="">Todas as escolas</option>${escolas.map(e => `<option value="${e.id}">${esc(e.nome)}</option>`).join('')}</select>
      <select id="sa-aud-perfil" style="${selStyle()}">
        <option value="">Todos os perfis</option>
        <option value="admin">Admin</option>
        <option value="diretor">Diretor</option>
        <option value="coordenador">Coordenador</option>
        <option value="professor">Professor</option>
        <option value="aluno">Aluno</option>
        <option value="responsavel">Responsável</option>
      </select>
      <select id="sa-aud-acao" style="${selStyle()}">
        <option value="">Todas as ações</option>
        <option value="login">Login</option>
        <option value="logout">Logout</option>
        <option value="login_google">Login Google</option>
        <option value="login_falha">Falha de login</option>
        <option value="cadastro">Cadastro</option>
        <option value="create">Criação</option>
        <option value="update">Atualização</option>
        <option value="delete">Exclusão</option>
        <option value="publish">Publicação</option>
        <option value="lancar_nota">Nota lançada</option>
        <option value="editar_nota">Nota editada</option>
        <option value="chamado_saude_criado">Chamado de saúde criado</option>
        <option value="chamado_saude_atualizado">Chamado de saúde atualizado</option>
      </select>
      <select id="sa-aud-limit" style="${selStyle()}"><option value="50">50 registros</option><option value="100" selected>100 registros</option><option value="200">200 registros</option><option value="500">500 registros</option></select>
      <button class="btn btn-secondary btn-sm" id="btn-aud-refresh">Atualizar</button>
    </div>
    <div class="card" id="sa-audit-wrap"><div class="loading"><div class="spinner"></div> Carregando...</div></div>`;
}

function renderAuditTable(logs) {
  const wrap = document.getElementById('sa-audit-wrap');
  if (!wrap) return;
  const badge = { login: 'badge-green', logout: 'badge-yellow', login_google: 'badge-green' };
  wrap.innerHTML = `
    <div class="table-wrap"><table>
      <thead><tr><th>Data/Hora</th><th>Escola</th><th>Usuário</th><th>Perfil</th><th>Ação</th><th>IP</th></tr></thead>
      <tbody>${logs.map(l => `
        <tr>
          <td style="font-size:0.8em;white-space:nowrap">${fmtDate(l.created_at)}</td>
          <td>${esc(l.escola_nome || 'Sem escola vinculada')}</td>
          <td><strong>${esc(l.usuario_nome || '-')}</strong></td>
          <td><span class="badge badge-gray">${esc(l.usuario_perfil || '-')}</span></td>
          <td><span class="badge ${badge[l.acao] || 'badge-blue'}">${esc(l.acao)}</span></td>
          <td style="font-size:0.8em;color:var(--text-light)">${esc(l.ip || '-')}</td>
        </tr>`).join('') || '<tr><td colspan="6" style="text-align:center;color:var(--text-light);padding:30px">Nenhum registro encontrado</td></tr>'}</tbody>
    </table></div>
    <div style="font-size:0.86em;color:var(--text-light);margin-top:8px;text-align:right">${logs.length} registro(s)</div>`;
}

async function renderSaSistema() {
  let s = {};
  try { s = await api.adminPlatform.sistema(); } catch {}
  const tab = s.tabelas || {};
  const resumo = s.resumo || {};
  return `
    <div class="page-header"><h2>Monitoramento</h2></div>
    <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(130px,1fr));margin-bottom:20px">
      ${card('API', 'ONLINE', 'Status API')}
      ${card('ESC', resumo.escolas_cadastradas, 'Escolas')}
      ${card('DIR', resumo.diretores, 'Diretores')}
      ${card('COORD', resumo.coordenadores, 'Coordenadores')}
      ${card('ALU', resumo.alunos, 'Alunos')}
      ${card('PROF', resumo.professores, 'Professores')}
      ${card('USR', resumo.usuarios_visiveis, 'Usuários')}
    </div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:16px">
      <div class="card" style="min-width:0">
        <div class="section-title" style="margin-bottom:14px">Contagem por Tabela</div>
        <div class="table-wrap"><table style="min-width:0">
          <thead><tr><th>Tabela</th><th style="text-align:right">Registros</th></tr></thead>
          <tbody>${Object.entries(tab).map(([k, v]) => `<tr><td>${esc(k)}</td><td style="text-align:right;font-weight:700">${Number(v).toLocaleString('pt-BR')}</td></tr>`).join('')}</tbody>
        </table></div>
      </div>
      <div class="card">
        <div class="section-title" style="margin-bottom:14px">Informações do sistema</div>
        <div style="font-size:0.93em;line-height:2;color:var(--text)">
          <div>Timestamp UTC: <strong>${s.timestamp ? esc(s.timestamp.replace('T', ' ').slice(0, 19)) : '-'}</strong></div>
          <div>Versão: <strong>ATLAS ${esc(s.versao || '-')}</strong></div>
        </div>
        <div style="margin-top:16px;padding:14px;background:var(--bg);border-radius:10px;border:1px solid var(--border)">
          <div style="font-size:0.86em;font-weight:700;color:var(--text-light);margin-bottom:8px">Acesso Restrito</div>
          <div style="font-size:0.86em;color:var(--text-light);line-height:1.7">Painel exclusivo para a administração da plataforma. O perfil admin não aparece nas listagens de usuários.</div>
        </div>
      </div>
    </div>`;
}
export async function renderDiretorAtualizacoes() {
  let updates = [];
  try { updates = (await api.adminPlatform.listarAtualizacoes()).items || []; } catch { updates = adminStore('updates', []); }
  const installed = localStorage.getItem('atlas_installed_version') || '1.0.0';
  setTimeout(() => {
    document.querySelectorAll('[data-install-update]').forEach(btn => btn.addEventListener('click', () => {
      const version = btn.dataset.installUpdate || '';
      localStorage.setItem('atlas_installed_version', version);
      alert(`Atualização ${version} marcada como instalada nesta escola.`);
      reRender(renderDiretorAtualizacoes());
    }));
  }, 100);
  return `<div class="page-header"><h2>Atualizações do Sistema</h2></div>
    <div class="card"><p style="color:var(--text-light);margin-bottom:14px">Versão instalada: <strong>${esc(installed)}</strong>. Quando o Admin publicar uma versão nova, clique em Atualizar para marcar a instalação nesta escola.</p>
      <div class="table-wrap"><table><thead><tr><th>Versão</th><th>Título</th><th>Descrição</th><th>Data</th><th>Ação</th></tr></thead><tbody>${updates.map(u=>{ const isInstalled = String(u.versao || '') === installed; return `<tr><td><strong>${esc(u.versao || '-')}</strong></td><td>${esc(u.titulo)}</td><td>${esc(u.descricao || '')}</td><td>${fmtDate(u.data)}</td><td>${isInstalled ? '<span class="badge badge-green">Instalada</span>' : `<button class="btn btn-primary btn-sm" data-install-update="${esc(u.versao || '')}">Atualizar</button>`}</td></tr>`; }).join('') || '<tr><td colspan="5" style="text-align:center;color:var(--text-light);padding:24px">Nenhuma atualização publicada.</td></tr>'}</tbody></table></div>
    </div>`;
}
