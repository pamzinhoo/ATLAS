import { api } from './api.js';
import { auth } from './auth.js';

// "YYYY-MM-DD" lido como data LOCAL (new Date(str) le como UTC e, no Brasil,
// mostra o dia anterior).
function parseLocalDate(value) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value || '').slice(0, 10));
  if (m && String(value).length <= 10) return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return new Date(value);
}

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
}

function renderPlanLinks(area) {
  const pacote = auth.getSocialLinks?.() || null;
  if (!pacote || !Array.isArray(pacote.posicoes_links) || !pacote.posicoes_links.includes(area)) return '';
  const links = pacote.links_sociais || {};
  const custom = pacote.link_personalizado || {};
  const items = [
    ['Instagram', links.instagram], ['TikTok', links.tiktok], ['Facebook', links.facebook], ['WhatsApp', links.whatsapp],
    [custom.titulo || 'Link personalizado', custom.url, custom.icone],
  ].filter(x => x[1]);
  if (!items.length) return '';
  return `<section class="pd-card pd-links"><header class="pd-card-head"><h3>Links do plano ${pacote.plano ? '(' + esc(pacote.plano) + ')' : ''}</h3></header><div class="pd-link-row">${items.map(([label, url, icon]) => `<a class="pd-chip" href="${esc(url)}" target="_blank" rel="noopener">${icon ? `<img src="${esc(icon)}" alt="">` : ''}${esc(label)}</a>`).join('')}</div></section>`;
}

export async function renderDashboard() {
  const perfil = auth.getPerfil();
  const nome = auth.getNome();

  if (perfil === 'admin') return renderAdminDash();
  if (perfil === 'professor') return renderProfDash(nome);
  if (perfil === 'coordenador' || perfil === 'diretor') return renderCoordDash(nome);
  if (perfil === 'responsavel') return renderRespDash(nome);
  return renderAlunoDash(nome);
}

// "tipo" (good/warn/danger) vira uma faixa colorida discreta no card.
function pill(text, type = '') {
  const t = ['good', 'warn', 'danger'].includes(type) ? type : 'neutral';
  return `<span class="pd-pill is-${t}">${esc(text)}</span>`;
}

function metric(icon, label, value, hint, route, type = '') {
  const t = ['good', 'warn', 'danger'].includes(type) ? type : 'neutral';
  const tag = route ? 'button' : 'article';
  const nav = route ? ` type="button" onclick="window.atlasNav('${route}')"` : '';
  return `
    <${tag} class="pd-card pd-metric is-${t}${route ? ' is-clickable' : ''}"${nav}>
      <span class="pd-metric-top">
        <span class="pd-label">${esc(label)}</span>
        <span class="pd-chip-icon"><i class="ph ph-${icon}"></i></span>
      </span>
      <strong class="pd-value">${esc(value)}</strong>
      <span class="pd-metric-foot">
        <small>${esc(hint)}</small>
        ${route ? '<span class="pd-go" aria-hidden="true"><i class="ph ph-arrow-right"></i></span>' : ''}
      </span>
    </${tag}>`;
}

const SEARCH_ITEMS = [
  ['dashboard', 'Dashboard', 'Painel inicial indicadores resumo'],
  ['avisos', 'Avisos', 'Notificações comunicados rápidos'],
  ['caixa-entrada', 'Caixa de Entrada', 'Mensagens notificações'],
  ['frequencia', 'Frequência', 'Presença faltas chamadas justificativas'],
  ['notas', 'Notas', 'Boletim médias bimestre desempenho'],
  ['tarefas', 'Tarefas', 'Atividades entregas correções'],
  ['turmas', 'Turmas', 'Alunos salas disciplinas'],
  ['mural', 'Mural', 'Recados turma publicações'],
  ['diario', 'Diário', 'Classe conteúdo registros'],
  ['comunicados', 'Comunicados', 'Avisos escola comunicação'],
  ['calendario', 'Calendário', 'Eventos datas cronograma'],
  ['cronograma', 'Cronograma', 'Horários aulas'],
  ['ranking', 'Ranking', 'Conquistas colocação desempenho'],
  ['biblioteca', 'Biblioteca', 'Livros empréstimos acervo'],
  ['cantina', 'Cantina', 'Tickets cardápio comprovantes'],
  ['documentos', 'Documentos', 'Declaração solicitações assinatura'],
  ['reunioes', 'Reuniões', 'Agenda responsável professor'],
  ['laboratorios', 'Laboratórios', 'Reservas equipamentos'],
  ['saude', 'Saúde', 'Chamados acompanhamento'],
  ['suporte', 'Suporte', 'Tickets atendimento ajuda'],
  ['alunos', 'Alunos', 'Gestão pedagógica estudantes'],
  ['central-pedagogica', 'Central Pedagógica', 'Risco alertas acompanhamento'],
  ['risco', 'Risco de Reprovação', 'Analytics desempenho frequência'],
  ['diretor-profissionais', 'Gestão de Pessoas', 'Professores coordenadores profissionais'],
  ['escola-config', 'Configurações da Escola', 'Código escolar escola'],
  ['sa-escolas', 'Gestão de Escolas', 'Admin escolas multi escola'],
  ['sa-usuarios', 'Gestão de Usuários', 'Admin usuários perfis acessos'],
  ['sa-auditoria', 'Auditoria', 'Segurança logs eventos'],
  ['sa-sistema', 'Sistema', 'Monitoramento técnico status'],
  ['sa-analytics', 'Analytics Educacional', 'Relatórios indicadores'],
  ['sa-backups', 'Backups', 'Banco dados cópias'],
];

// Busca ignora acentos: "frequencia" encontra "Frequência".
const semAcento = (t) => String(t).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

function bindDashboardSearch() {
  const input = document.getElementById('atlas-dash-search-input');
  const results = document.getElementById('atlas-dash-search-results');
  if (!input || !results) return;

  const render = () => {
    const term = semAcento(input.value.trim());
    if (!term) {
      results.innerHTML = '';
      results.hidden = true;
      return;
    }

    const matches = SEARCH_ITEMS
      .filter(([, label, keywords]) => semAcento(`${label} ${keywords}`).includes(term))
      .filter(([route]) => window.atlasCanAccessRoute?.(route) !== false)
      .slice(0, 6);

    results.innerHTML = matches.length
      ? matches.map(([route, label, keywords]) => `
          <button type="button" data-route="${esc(route)}">
            <strong>${esc(label)}</strong>
            <span>${esc(keywords.split(' ').slice(0, 4).join(' '))}</span>
          </button>`).join('')
      : '<div class="pd-search-empty">Nenhum resultado encontrado.</div>';
    results.hidden = false;
  };

  // O router guarda esta tela em cache: limpa a busca antes de navegar para
  // ela nao reaparecer aberta ao voltar ao dashboard.
  const go = (route) => {
    input.value = '';
    render();
    window.atlasNav(route);
  };
  input.addEventListener('input', render);
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      const route = results.querySelector('[data-route]')?.dataset.route;
      if (route) go(route);
    }
    if (event.key === 'Escape') {
      input.value = '';
      render();
    }
    if (event.key === 'ArrowDown') {
      const first = results.querySelector('[data-route]');
      if (first) { event.preventDefault(); first.focus(); }
    }
  });
  results.addEventListener('keydown', (event) => {
    const items = [...results.querySelectorAll('[data-route]')];
    const i = items.indexOf(document.activeElement);
    if (event.key === 'ArrowDown' && i > -1) { event.preventDefault(); (items[i + 1] || items[i]).focus(); }
    if (event.key === 'ArrowUp' && i > -1) { event.preventDefault(); (i ? items[i - 1] : input).focus(); }
    if (event.key === 'Escape') { input.value = ''; render(); input.focus(); }
  });
  results.addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target : event.target?.parentElement;
    const btn = target?.closest('[data-route]');
    if (btn) go(btn.dataset.route);
  });
  // Clique fora fecha a lista. O listener se remove quando a tela sai do DOM.
  const fora = (event) => {
    if (!input.isConnected) { document.removeEventListener('click', fora, true); return; }
    if (results.hidden) return;
    const alvo = event.target;
    if (alvo instanceof Node && (results.contains(alvo) || input.contains(alvo) || alvo === input)) return;
    results.hidden = true;
  };
  document.addEventListener('click', fora, true);
  input.addEventListener('focus', () => { if (input.value.trim()) render(); });
}

function quick(icon, title, subtitle, route) {
  if (window.atlasCanAccessRoute?.(route) === false) return '';
  return `
    <button class="pd-action" type="button" onclick="window.atlasNav('${route}')">
      <span class="pd-action-icon"><i class="ph ph-${icon}"></i></span>
      <span class="pd-action-text"><b>${esc(title)}</b><small>${esc(subtitle)}</small></span>
      <span class="pd-go" aria-hidden="true"><i class="ph ph-arrow-right"></i></span>
    </button>`;
}

function item(title, subtitle, status, type = '', route = '') {
  const tag = route ? 'button' : 'div';
  const nav = route ? ` type="button" onclick="window.atlasNav('${route}')"` : '';
  return `
    <${tag} class="pd-row${route ? ' is-clickable' : ''}"${nav}>
      <span class="pd-row-text"><strong>${esc(title)}</strong><span>${esc(subtitle)}</span></span>
      ${pill(status, type)}
    </${tag}>`;
}

function formatChartValue(value) {
  if (value == null || value === '') return '-';
  if (typeof value === 'number' && Number.isFinite(value)) return Number.isInteger(value) ? String(value) : value.toFixed(1);
  return String(value);
}

// Normaliza barras. Valor null = periodo sem dado (barra vazia, sem altura falsa).
// percent=true: valor ja esta em 0-100; senao a escala e relativa ao maior valor.
function normalizeChartData(values, labels = [], percent = false) {
  const raw = Array.isArray(values) ? values : [];
  const data = raw.map((entry, i) => {
    const obj = entry && typeof entry === 'object' && !Array.isArray(entry) ? entry : { value: entry };
    const empty = obj.value == null || !Number.isFinite(Number(obj.value));
    const value = empty ? 0 : Number(obj.value);
    return {
      label: obj.label ?? labels[i] ?? '',
      value,
      empty,
      display: obj.display ?? (empty ? 'sem dados' : formatChartValue(value)),
      hint: obj.hint ?? '',
    };
  });
  const max = Math.max(...data.map(d => d.value), 0);
  return data.map(d => {
    const pct = percent ? Math.min(100, d.value) : (max ? (d.value / max) * 100 : 0);
    return { ...d, height: d.empty || d.value <= 0 ? 0 : Math.max(4, pct) };
  });
}

function hasChartData(values) {
  return Array.isArray(values) && values.some(v => {
    const value = v && typeof v === 'object' ? v.value : v;
    return value != null && Number(value) > 0;
  });
}

// Sem dado real nao desenha barras: mostra estado vazio com mensagem.
function chart(values, labels = [], { percent = false, empty = 'Ainda não há dados para este gráfico.' } = {}) {
  if (!hasChartData(values)) return `<div class="pd-empty">${esc(empty)}</div>`;
  const data = normalizeChartData(values, labels, percent);
  return `<div class="pd-chart" role="img" aria-label="${esc(data.map(d => `${d.label}: ${d.display}${d.hint ? ` (${d.hint})` : ''}`).join(', '))}">${data.map(d => `
    <div class="pd-bar${d.height ? '' : ' is-empty'}"${d.hint ? ` title="${esc(d.hint)}"` : ''}>
      <span class="pd-bar-value">${d.empty ? '' : esc(d.display)}</span>
      <span class="pd-bar-track"><span class="pd-bar-fill" style="height:${d.height}%"></span></span>
      <small>${esc(d.label)}</small>
    </div>`).join('')}</div>`;
}

// Media de cada bimestre (0-10) em barras de 0-100; bimestre sem nota = null.
function bimestreMedias(notas) {
  return [1, 2, 3, 4].map(b => {
    const g = notas.filter(n => Number(n.bimestre) === b && n.media != null).map(n => Number(n.media));
    if (!g.length) return { value: null, label: `${b}B`, display: 'sem notas' };
    const media = g.reduce((a, c) => a + c, 0) / g.length;
    return { value: media * 10, label: `${b}B`, display: media.toFixed(1), hint: `média ${media.toFixed(1)} · ${g.length} nota(s)` };
  });
}

function monthLabels() {
  return ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
}

function currentMonthAbsences(frequencias) {
  const now = new Date();
  const weeks = [0, 0, 0, 0, 0];
  frequencias.forEach(f => {
    const data = parseLocalDate(f.data);
    if (Number.isNaN(data.getTime()) || data.getMonth() !== now.getMonth() || data.getFullYear() !== now.getFullYear() || f.presente) return;
    const week = Math.min(4, Math.floor((data.getDate() - 1) / 7));
    weeks[week] += 1;
  });
  return weeks.map((v, i) => ({ value: v, label: `S${i + 1}`, display: String(v), hint: `${v} falta(s)` }));
}

// Presenca (%) por mes do ano atual, so meses com registro.
function monthlyPresence(frequencias) {
  const ano = new Date().getFullYear();
  return monthLabels().map((label, i) => {
    const mes = frequencias.filter(f => {
      const d = parseLocalDate(f.data);
      return !Number.isNaN(d.getTime()) && d.getFullYear() === ano && d.getMonth() === i;
    });
    if (!mes.length) return null;
    const pct = (mes.filter(f => f.presente).length / mes.length) * 100;
    return { value: pct, label, display: `${Math.round(pct)}%`, hint: `${Math.round(pct)}% de presença · ${mes.length} registro(s)` };
  }).filter(Boolean);
}

// Frequencia sem aulas registradas nao vira "100%".
function freqInfo(freq) {
  const total = Number(freq?.total || 0);
  const pct = Number(freq?.percentual || 0);
  if (!total) return { value: '—', hint: 'sem aulas registradas', type: '' };
  return { value: `${pct}%`, hint: null, type: pct >= 75 ? 'good' : 'danger' };
}

function firstName(nome, fallback) {
  return String(nome || '').trim().split(/\s+/)[0] || fallback;
}

// Acao principal do perfil no topo do painel.
function heroActions(actions) {
  if (!Array.isArray(actions) || !actions.length) return '';
  return `<div class="pd-actions-top">${actions.map(([route, label], i) =>
    `<button class="pd-btn ${i === 0 ? 'pd-btn--dark' : 'pd-btn--light'}" type="button" onclick="window.atlasNav('${esc(route)}')">${esc(label)} <i class="ph ph-arrow-right" aria-hidden="true"></i></button>`
  ).join('')}</div>`;
}

const PAINEL_LABEL = {
  aluno: 'Painel do aluno', professor: 'Painel do professor', coordenador: 'Painel da coordenação',
  diretor: 'Painel da direção', responsavel: 'Painel do responsável', admin: 'Painel administrativo',
};

function todayLabel() {
  try {
    const t = new Date().toLocaleDateString('pt-BR', { weekday: 'long', day: '2-digit', month: 'long' });
    return t.charAt(0).toUpperCase() + t.slice(1);
  } catch { return ''; }
}

function shell(cfg) {
  setTimeout(bindDashboardSearch, 0);
  const quicks = cfg.quicks.filter(Boolean).slice(0, 4);
  const hasRight = !!cfg.rightTitle;
  const ano = new Date().getFullYear();
  const painel = PAINEL_LABEL[auth.getPerfil()] || 'Painel';
  const metricCount = Math.min(4, Math.max(1, cfg.metrics.length));
  const left = cfg.leftItems.filter(Boolean);
  // Linhas informativas (ex.: Responsavel) nao entram na contagem de registros.
  const leftCount = left.length - (cfg.leftExtra || 0);
  return `
    <section class="pd" aria-label="Painel inicial">
      <header class="pd-head">
        <div class="pd-head-main">
          <div class="pd-eyebrow">${esc(painel)}<span class="pd-sep" aria-hidden="true"></span>Ano letivo ${ano}</div>
          <h2 class="pd-title">${esc(cfg.title)}</h2>
          <p class="pd-desc">${esc(cfg.description)}</p>
          ${heroActions(cfg.heroActions)}
        </div>
        <div class="pd-head-side">
          <div class="pd-search">
            <i class="ph ph-magnifying-glass" aria-hidden="true"></i>
            <input id="atlas-dash-search-input" type="search" placeholder="Buscar no ATLAS" aria-label="Buscar no ATLAS" autocomplete="off">
            <div id="atlas-dash-search-results" class="pd-search-results" hidden></div>
          </div>
          <div class="pd-date">
            <i class="ph ph-calendar" aria-hidden="true"></i>
            <span><b>${esc(todayLabel())}</b><small>Dados do ano letivo ${ano}</small></span>
          </div>
        </div>
      </header>

      <div class="pd-metrics" style="--pd-cols:${metricCount}">${cfg.metrics.join('')}</div>
      ${cfg.planLinks || ''}

      <div class="pd-grid${hasRight ? '' : ' is-single'}">
        <div class="pd-col">
          ${quicks.length ? `<section class="pd-card pd-panel">
            <header class="pd-card-head"><h3>Ações rápidas</h3><span class="pd-meta">Acesso direto</span></header>
            <div class="pd-actions">${quicks.join('')}</div>
          </section>` : ''}
          <section class="pd-card pd-panel">
            <header class="pd-card-head"><h3>${esc(cfg.leftTitle)}</h3><span class="pd-meta">${leftCount} ${leftCount === 1 ? 'registro' : 'registros'}</span></header>
            <div class="pd-rows">
              ${left.join('') || `<div class="pd-empty">${esc(cfg.leftEmpty || 'Nada crítico para exibir agora.')}</div>`}
            </div>
          </section>
        </div>
        ${hasRight ? `<div class="pd-col">
          <section class="pd-card pd-panel">
            <header class="pd-card-head"><h3>${esc(cfg.rightTitle)}</h3></header>
            <div class="pd-chart-body">${chart(cfg.chartValues, cfg.chartLabels, cfg.chartOptions)}</div>
            ${cfg.footerItem || ''}
          </section>
        </div>` : ''}
      </div>
    </section>`;
}

function notaItems(notas) {
  // Mais recentes primeiro (a API devolve por id crescente).
  return notas.filter(n => n.media != null)
    .sort((a, b) => (Number(b.bimestre) || 0) - (Number(a.bimestre) || 0) || (b.id || 0) - (a.id || 0))
    .slice(0, 4)
    .map(n => item(n.disciplina_nome || `Disciplina ${n.disciplina_id}`, `${n.bimestre}º bimestre`, Number(n.media).toFixed(1), Number(n.media) >= 6 ? 'good' : 'warn', 'notas'));
}

async function renderAlunoDash(nome) {
  let freq = { percentual: 0, total: 0, faltas: 0 };
  let notas = [];
  let conquistas = [];
  let tarefas = [];
  const alunoId = auth.user?.aluno_id;
  try {
    [freq, notas, conquistas, tarefas] = await Promise.all([
      alunoId ? api.frequencia.percentual(alunoId) : Promise.resolve(freq),
      api.notas.list({ ano_letivo: new Date().getFullYear() }),
      api.get('/conquistas/'),
      api.get('/tarefas/'),
    ]);
  } catch {}

  const medias = notas.filter(n => n.media != null).map(n => Number(n.media));
  const mediaGeral = medias.length ? (medias.reduce((a, b) => a + b, 0) / medias.length).toFixed(1) : '—';
  const tarefasPendentes = tarefas.filter(t => !t.entrega).length;
  const responsavelNome = auth.user?.aluno_responsavel_nome;
  const fq = freqInfo(freq);

  return shell({
    title: `Olá, ${firstName(nome, 'aluno')}`,
    description: 'Sua situação escolar no ano letivo atual.',
    heroActions: [['tarefas', 'Ver tarefas'], ['notas', 'Ver notas']],
    metrics: [
      metric('chart-line-up', 'Média geral', mediaGeral, medias.length ? 'ano letivo atual' : 'sem notas lançadas', 'notas'),
      metric('check-circle', 'Frequência', fq.value, fq.hint ?? `${freq.faltas || 0} falta(s)`, 'frequencia', fq.type),
      metric('clipboard-text', 'Tarefas', tarefasPendentes, 'pendentes', 'tarefas', tarefasPendentes ? 'warn' : 'good'),
      metric('trophy', 'Conquistas', conquistas.length, 'registradas', 'ranking'),
    ],
    quicks: [
      quick('megaphone', 'Avisos', 'Comunicados da escola', 'avisos'),
      quick('file-text', 'Documentos', 'Solicitações', 'documentos'),
      quick('clock', 'Cronograma', 'Horário das aulas', 'cronograma'),
      quick('calendar', 'Calendário', 'Eventos e datas', 'calendario'),
    ],
    leftTitle: 'Resumo acadêmico',
    leftExtra: 1,
    leftItems: [
      ...notaItems(notas),
      item('Responsável', responsavelNome || 'Nenhum responsável vinculado', responsavelNome ? 'vinculado' : 'pendente', responsavelNome ? 'good' : 'warn'),
    ],
    rightTitle: 'Desempenho por bimestre',
    chartValues: bimestreMedias(notas),
    chartOptions: { percent: true, empty: 'Ainda não há notas lançadas neste ano.' },
    planLinks: renderPlanLinks('dashboard_aluno'),
  });
}

async function renderProfDash(nome) {
  let tarefas = [];
  let pendentesPorTarefa = [];
  let notasLancadas = 0;
  let turmaNotas = [];
  try {
    const [lista, notas] = await Promise.all([
      api.get('/tarefas/'),
      api.notas.list({ ano_letivo: new Date().getFullYear() }).catch(() => []),
    ]);
    tarefas = Array.isArray(lista) ? lista : [];
    const entregas = await Promise.all(tarefas.map(t => api.get(`/tarefas/${t.id}/entregas`).catch(() => [])));
    pendentesPorTarefa = tarefas
      .map((t, i) => ({ tarefa: t, total: (entregas[i] || []).filter(e => !e.corrigido).length }))
      .filter(x => x.total > 0);
    const mapa = new Map();
    notas.forEach(n => {
      if (n.media == null) return;
      notasLancadas += 1;
      // A API de notas nao traz a turma; agrupa pela disciplina (dado real).
      const key = n.disciplina_nome || `Disciplina ${n.disciplina_id}`;
      mapa.set(key, (mapa.get(key) || 0) + 1);
    });
    turmaNotas = [...mapa.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6);
  } catch {}
  const tarefasPendentes = pendentesPorTarefa.reduce((a, x) => a + x.total, 0);

  return shell({
    title: `Olá, ${firstName(nome, 'professor')}`,
    description: 'Chamadas, notas e correções do seu dia.',
    heroActions: [['frequencia', 'Registrar chamada'], ['notas', 'Lançar notas']],
    metrics: [
      metric('clipboard-text', 'Correções', tarefasPendentes, 'entregas pendentes', 'tarefas', tarefasPendentes ? 'warn' : 'good'),
      metric('list-bullets', 'Tarefas', tarefas.length, 'publicadas', 'tarefas'),
      metric('exam', 'Notas lançadas', notasLancadas, 'no ano letivo', 'notas'),
    ],
    quicks: [
      quick('book-open-text', 'Diário', 'Registro de classe', 'diario'),
      quick('push-pin', 'Mural', 'Recados da turma', 'mural'),
      quick('megaphone', 'Comunicados', 'Avisos da escola', 'comunicados'),
      quick('calendar-check', 'Reuniões', 'Agenda escolar', 'reunioes'),
    ],
    leftTitle: 'Pendências do professor',
    leftEmpty: 'Nenhuma entrega aguardando correção.',
    leftItems: pendentesPorTarefa.slice(0, 5).map(x => item(x.tarefa.titulo || `Tarefa ${x.tarefa.id}`, `${x.total} entrega(s) aguardando correção.`, 'corrigir', 'warn', 'tarefas')),
    rightTitle: 'Notas lançadas por disciplina',
    chartValues: turmaNotas.map(([turma, total]) => ({ label: turma, value: total, display: String(total), hint: `${turma}: ${total} nota(s)` })),
    chartOptions: { empty: 'Ainda não há notas lançadas neste ano.' },
    planLinks: renderPlanLinks('dashboard_professor'),
  });
}

async function renderCoordDash(nome) {
  let risco = [];
  let frequencias = [];
  try {
    [risco, frequencias] = await Promise.all([
      api.get('/analytics/risco-reprovacao'),
      api.frequencia.list({ data_inicio: auth.getPerfil() === 'diretor' ? `${new Date().getFullYear()}-${String(new Date().getMonth() + 1).padStart(2, '0')}-01` : `${new Date().getFullYear()}-01-01` }).catch(() => []),
    ]);
  } catch {}

  const emRisco = risco.filter(a => a.nivel_risco !== 'ok');
  const alto = risco.filter(a => a.nivel_risco === 'alto');
  const medio = risco.filter(a => a.nivel_risco === 'medio');
  const diretor = auth.getPerfil() === 'diretor';
  // Coordenador nao tem a rota "risco"; usa a Central Pedagogica nesse caso.
  const riscoRoute = window.atlasCanAccessRoute?.('risco') === false ? 'central-pedagogica' : 'risco';

  return shell({
    title: `Olá, ${firstName(nome, diretor ? 'diretor' : 'coordenador')}`,
    description: diretor ? 'Visão executiva da escola: risco acadêmico e frequência.' : 'Acompanhamento pedagógico: risco acadêmico e frequência.',
    heroActions: [['central-pedagogica', 'Ver alunos em risco'], ['alunos', 'Alunos']],
    metrics: [
      metric('warning-circle', 'Risco alto', alto.length, 'alunos', riscoRoute, alto.length ? 'danger' : 'good'),
      metric('trend-up', 'Risco médio', medio.length, 'alunos', riscoRoute, medio.length ? 'warn' : 'good'),
      metric('student', 'Monitorados', risco.length, 'alunos com analytics', 'central-pedagogica'),
    ],
    quicks: [
      quick('users-three', 'Turmas', 'Organização escolar', 'turmas'),
      quick('book-open-text', 'Diário', 'Relatório de classe', 'diario'),
      quick('file-text', 'Documentos', 'Solicitações', 'documentos'),
      quick('megaphone', 'Comunicados', 'Comunicação escolar', 'comunicados'),
    ],
    leftTitle: 'Alunos em atenção',
    leftEmpty: 'Nenhum aluno em risco detectado.',
    leftItems: emRisco.slice(0, 5).map(a => item(a.aluno_nome, `${a.turma || 'Sem turma'} | Média ${a.media_geral ?? '-'} | ${a.frequencia_percentual != null ? `Frequência ${a.frequencia_percentual}%` : 'Sem chamadas'}`, a.nivel_risco === 'alto' ? 'alto' : 'medio', a.nivel_risco === 'alto' ? 'danger' : 'warn', riscoRoute)),
    rightTitle: diretor ? 'Faltas no mês' : 'Presença por mês',
    chartValues: diretor ? currentMonthAbsences(frequencias) : monthlyPresence(frequencias),
    chartOptions: diretor
      ? { empty: 'Nenhuma falta registrada neste mês.' }
      : { percent: true, empty: 'Ainda não há frequência registrada neste ano.' },
    planLinks: renderPlanLinks(diretor ? 'dashboard_diretor' : 'dashboard_coordenador'),
  });
}

// ---------------------------------------------------------------------------
// Painel do responsavel: linguagem simples, letra grande e uma coluna.
// Responde primeiro "o aluno esta bem?" e "preciso fazer alguma coisa?".
// ---------------------------------------------------------------------------
const brNum = (n, casas = 1) => Number(n).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
const diaMes = (v) => {
  const d = parseLocalDate(v);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' });
};
function hojeLocal() {
  const d = new Date();
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}

// Media atual de cada materia = media do bimestre mais recente com nota.
function mediasPorMateria(notas) {
  const porMateria = new Map();
  for (const n of notas) {
    if (n.media == null) continue;
    const nomeMat = n.disciplina_nome || `Matéria ${n.disciplina_id}`;
    const atual = porMateria.get(nomeMat);
    if (!atual || Number(n.bimestre) > Number(atual.bimestre)) porMateria.set(nomeMat, { nome: nomeMat, media: Number(n.media), bimestre: n.bimestre });
  }
  return [...porMateria.values()];
}

function prAviso(icon, tipo, titulo, detalhe, botao, route, faltaId = null) {
  const antes = Number.isInteger(faltaId) ? `window.__atlasJustificarFalta=${faltaId};` : '';
  return `
    <li class="pr-todo is-${tipo}">
      <span class="pr-todo-icon" aria-hidden="true"><i class="ph ph-${icon}"></i></span>
      <span class="pr-todo-text"><strong>${esc(titulo)}</strong><span>${esc(detalhe)}</span></span>
      <button class="pr-btn" type="button" aria-label="${esc(botao)}: ${esc(titulo)}" onclick="${antes}window.atlasNav('${route}'${antes ? ', { forceRefresh: true }' : ''})">${esc(botao)}</button>
    </li>`;
}

// Painel com cabecalho no padrao dos outros perfis e link no rodape.
function prPainel(titulo, meta, corpo, link = null) {
  return `
    <section class="pd-card pd-panel pr-panel">
      <header class="pd-card-head"><h2 class="pr-panel-title">${esc(titulo)}</h2>${meta ? `<span class="pd-meta">${esc(meta)}</span>` : ''}</header>
      <div class="pr-panel-body">${corpo}</div>
      ${link ? `<button class="pr-link" type="button" onclick="window.atlasNav('${link[1]}')">${esc(link[0])} <i class="ph ph-arrow-right" aria-hidden="true"></i></button>` : ''}
    </section>`;
}

// Regua 0-10 com a linha da media (6,0): mostra de relance quem passou.
function prNotasBarras(materias, fmt) {
  const linhas = materias.slice().sort((a, b) => a.media - b.media).slice(0, 6).map(m => {
    const tipo = m.media >= 6 ? 'good' : (m.media >= 4 ? 'warn' : 'danger');
    const largura = Math.max(2, Math.min(100, m.media * 10));
    return `
      <li class="pr-nota is-${tipo}">
        <span class="pr-nota-top"><span class="pr-nota-nome">${esc(m.nome)}</span><b>${esc(fmt(m.media))}</b></span>
        <span class="pr-regua" role="img" aria-label="${esc(m.nome)}: nota ${esc(fmt(m.media))} de 10, ${m.media >= 6 ? 'dentro' : 'abaixo'} da média 6"><span class="pr-regua-fill" style="width:${largura}%"></span><span class="pr-regua-linha" aria-hidden="true"></span></span>
      </li>`;
  }).join('');
  return `<ul class="pr-notas">${linhas}</ul>
    <p class="pr-legenda"><span class="pr-legenda-linha" aria-hidden="true"></span>A linha marca a média 6,0 para passar.</p>`;
}

// Medidor de presenca com a marca do minimo de 75%.
function prPresencaMedidor(pct, pctTxt, faltas, totalAulas) {
  const tipo = pct >= 75 ? 'good' : 'danger';
  return `
    <div class="pr-pres is-${tipo}">
      <div class="pr-pres-num"><b>${esc(pctTxt)}%</b><span>${faltas ? `${faltas} ${faltas === 1 ? 'falta' : 'faltas'} em ${totalAulas} ${totalAulas === 1 ? 'aula' : 'aulas'}` : `${totalAulas} ${totalAulas === 1 ? 'aula' : 'aulas'}, nenhuma falta`}</span></div>
      <span class="pr-medidor" role="img" aria-label="Presença de ${esc(pctTxt)}%. O mínimo é 75%."><span class="pr-medidor-fill" style="width:${Math.max(2, Math.min(100, pct))}%"></span><span class="pr-medidor-min" aria-hidden="true"></span></span>
      <span class="pr-medidor-escala" aria-hidden="true"><span class="pr-medidor-75">mínimo 75%</span></span>
      <p class="pr-pres-txt">${pct >= 75 ? 'Está dentro do mínimo exigido.' : 'Abaixo de 75% o aluno pode reprovar por falta.'}</p>
    </div>`;
}

async function renderRespDash(nome) {
  const user = auth.user || {};
  const alunoId = user.responsavel_aluno_id;
  const alunoNomeCompleto = user.responsavel_aluno_nome || '';
  const aluno = firstName(alunoNomeCompleto, 'o aluno');
  const turma = user.responsavel_aluno_turma_nome || '';
  const ano = new Date().getFullYear();

  if (!alunoId) {
    return `
      <section class="pd pr" aria-labelledby="pr-titulo">
        ${prCabecalho(nome, '', '')}
        <section class="pd-card pr-sit is-neutral">
          <span class="pr-sit-icon" aria-hidden="true"><i class="ph ph-student"></i></span>
          <div class="pr-sit-text">
            <span class="pd-label">Situação</span>
            <h2>Nenhum aluno ligado à sua conta</h2>
            <p>Peça à secretaria da escola para vincular o seu cadastro ao do aluno.</p>
          </div>
        </section>
      </section>`;
  }

  // Cada busca: no maximo 4s; erro ou demora vira {ok:false} (nunca "vazio"
  // silencioso, para o painel nao dizer "tudo bem" sem saber).
  const pegar = (p) => Promise.race([
    p,
    new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), 4000)),
  ]).then(v => ({ ok: true, v: Array.isArray(v) ? v : [] }), () => ({ ok: false, v: [] }));
  const [rNotas, rTarefas, rChamadas, rJust, rRecados, rReunioes] = await Promise.all([
    pegar(api.notas.list({ ano_letivo: ano })),
    pegar(api.get('/tarefas/')),
    pegar(api.frequencia.list({ data_inicio: `${ano}-01-01` })),
    pegar(api.frequencia.justificativas({})),
    pegar(api.get('/comunicados/')),
    pegar(api.get('/reunioes/meus-agendamentos')),
  ]);
  const notas = rNotas.v;
  const tarefas = rTarefas.v;
  const chamadas = rChamadas.v.filter(f => String(f.data || '').startsWith(String(ano)));
  const justificativas = rJust.v;
  const recados = rRecados.v;
  const reunioes = rReunioes.v;
  const faltouCarregar = !rNotas.ok || !rChamadas.ok;

  const hoje = hojeLocal();
  const agora = new Date();

  // Tarefas do ano letivo atual sem entrega (atrasadas primeiro)
  const pendentes = tarefas
    .filter(t => !t.entrega && (!t.ano_letivo || Number(t.ano_letivo) === ano))
    .map(t => {
      const prazo = t.prazo ? parseLocalDate(t.prazo) : null;
      return { ...t, prazoData: prazo, atrasada: !!(prazo && prazo < hoje) };
    })
    .sort((a, b) => (b.atrasada - a.atrasada) || ((a.prazoData || Infinity) - (b.prazoData || Infinity)));
  const atrasadas = pendentes.filter(t => t.atrasada);

  // Faltas sem justificativa. Justificativa rejeitada nao conta. As antigas,
  // sem frequencia_id, sao reconhecidas pela data escrita na descricao.
  const validas = justificativas.filter(j => j.status !== 'rejeitada');
  const justIds = new Set(validas.map(j => j.frequencia_id).filter(Boolean));
  const justDatas = new Set(validas.filter(j => !j.frequencia_id).map(j => {
    const m = /Data da falta:\s*(\d{2})\/(\d{2})\/(\d{4})/.exec(j.descricao || '');
    return m ? `${m[3]}-${m[2]}-${m[1]}` : null;
  }).filter(Boolean));
  const faltasSemJust = chamadas
    .filter(f => f.presente === false && !justIds.has(f.id) && !justDatas.has(String(f.data).slice(0, 10)))
    .sort((a, b) => String(b.data).localeCompare(String(a.data)));

  // Reunioes ainda por acontecer (hoje: so se o horario nao passou)
  const proxReunioes = reunioes.filter(r => {
    if (r.status === 'cancelado' || !r.data) return false;
    const d = parseLocalDate(r.data);
    if (d > hoje) return true;
    if (d < hoje) return false;
    const [h, m] = String(r.horario || '23:59').split(':').map(Number);
    return (h * 60 + (m || 0)) >= agora.getHours() * 60 + agora.getMinutes();
  });

  // Presenca do ano atual calculada das chamadas do ano (o percentual geral
  // da API soma anos anteriores).
  const totalAulas = chamadas.length;
  const faltas = chamadas.filter(f => f.presente === false).length;
  const pct = totalAulas ? ((totalAulas - faltas) / totalAulas) * 100 : 0;
  // Trunca (nunca arredonda para cima): 74,9% nao pode aparecer como 75%.
  const corta = (n) => Math.floor(n * 10 + 1e-9) / 10;
  const pctTxt = (() => { const t = corta(pct); return Number.isInteger(t) ? String(t) : brNum(t); })();
  const notaTxt = (n) => brNum(corta(n));

  const materias = mediasPorMateria(notas);
  const baixas = materias.filter(m => m.media < 6);
  const melhor = materias.slice().sort((a, b) => b.media - a.media)[0];
  const temDados = materias.length || totalAulas;

  // Situacao geral em uma frase
  let status = 'good';
  const motivos = [];
  if (totalAulas && pct < 75) { status = 'danger'; motivos.push(`a presença está em ${pctTxt}% (o mínimo é 75%)`); }
  if (baixas.length >= 2) { status = 'danger'; motivos.push(`${baixas.length} matérias estão abaixo da média`); }
  else if (baixas.length === 1) { if (status === 'good') status = 'warn'; motivos.push(`a nota de ${baixas[0].nome} está abaixo da média`); }
  if (atrasadas.length) { if (status === 'good') status = 'warn'; motivos.push(atrasadas.length === 1 ? 'tem 1 tarefa atrasada' : `tem ${atrasadas.length} tarefas atrasadas`); }
  if (!temDados && status === 'good') status = 'neutral';
  if (faltouCarregar && (status === 'good' || status === 'neutral')) status = 'erro';

  const textoBem = [
    materias.length ? 'As notas estão na média' : 'Ainda não há notas lançadas',
    totalAulas ? 'a presença está em dia' : 'ainda não há chamadas',
  ].join(' e ') + '.';
  const STATUS = {
    good: { css: 'good', icon: 'check-circle', titulo: `${aluno} está indo bem`, texto: textoBem },
    warn: { css: 'warn', icon: 'warning-circle', titulo: `${aluno} precisa de atenção`, texto: '' },
    danger: { css: 'danger', icon: 'warning-circle', titulo: `${aluno} precisa de atenção`, texto: '' },
    neutral: { css: 'neutral', icon: 'student', titulo: `Acompanhando ${aluno}`, texto: 'A escola ainda não lançou notas nem chamadas este ano.' },
    erro: { css: 'neutral', icon: 'warning-circle', titulo: 'Não conseguimos carregar tudo agora', texto: 'Algumas informações não chegaram. Tente abrir de novo em alguns minutos.' },
  }[status];
  if (motivos.length) {
    const frase = motivos.length > 1 ? `${motivos.slice(0, -1).join(', ')} e ${motivos[motivos.length - 1]}` : motivos[0];
    STATUS.texto = frase.replace(/^./, c => c.toUpperCase()) + '.';
    if (faltouCarregar) STATUS.texto += ' Algumas informações não carregaram.';
  }

  // "Precisa da sua atencao": so o que o responsavel pode resolver
  const avisos = [
    ...pendentes.slice(0, 3).map(t => prAviso('clipboard-text', t.atrasada ? 'danger' : 'warn',
      t.atrasada ? `Tarefa atrasada: ${t.titulo}` : `Tarefa para entregar: ${t.titulo}`,
      [t.disciplina, t.prazoData ? (t.atrasada ? `o prazo era ${diaMes(t.prazo)}` : `entregar até ${diaMes(t.prazo)}`) : 'sem data de entrega'].filter(Boolean).join(' · '),
      'Ver tarefa', 'tarefas')),
    ...faltasSemJust.slice(0, 2).map(f => prAviso('x-circle', 'warn',
      'Falta sem justificativa',
      [`dia ${diaMes(f.data)}`, f.disciplina_nome].filter(Boolean).join(' · '),
      'Justificar', 'justificativas', Number(f.id))),
    ...proxReunioes.slice(0, 2).map(r => prAviso('calendar-check', 'info',
      'Reunião marcada',
      [`dia ${diaMes(r.data)}`, r.horario ? `às ${String(r.horario).slice(0, 5)}` : '', r.professor_nome ? `com ${r.professor_nome}` : ''].filter(Boolean).join(' '),
      'Ver reunião', 'reunioes')),
  ];
  const sobra = Math.max(0, pendentes.length - 3) + Math.max(0, faltasSemJust.length - 2) + Math.max(0, proxReunioes.length - 2);
  const pendenciasIncompletas = !rTarefas.ok || !rChamadas.ok || !rJust.ok || !rReunioes.ok;

  // Indicadores (mesmas informacoes, no formato de cartao dos outros perfis)
  const lerData = (v) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(String(v)) ? v : `${v}Z`); // sem fuso = UTC
  const umaSemana = 7 * 24 * 60 * 60 * 1000;
  const ehNovo = (c) => c.created_at && (Date.now() - lerData(c.created_at).getTime()) < umaSemana;
  const novos = recados.filter(ehNovo).length;
  const naMedia = materias.length - baixas.length;
  const cards = [
    !rNotas.ok ? metric('chart-line-up', 'Notas', '—', 'não carregou agora', 'notas')
      : !materias.length ? metric('chart-line-up', 'Notas', '—', 'nenhuma nota ainda', 'notas')
        : metric('chart-line-up', 'Notas', `${naMedia} de ${materias.length}`, materias.length === 1 ? 'matéria na média' : 'matérias na média', 'notas',
          !baixas.length ? 'good' : (baixas.length >= 2 ? 'danger' : 'warn')),
    !rChamadas.ok ? metric('check-circle', 'Presença', '—', 'não carregou agora', 'frequencia')
      : !totalAulas ? metric('check-circle', 'Presença', '—', 'nenhuma chamada ainda', 'frequencia')
        : metric('check-circle', 'Presença', `${pctTxt}%`, faltas ? `${faltas} ${faltas === 1 ? 'falta' : 'faltas'} no ano` : 'nenhuma falta', 'frequencia', pct < 75 ? 'danger' : 'good'),
    !rTarefas.ok ? metric('clipboard-text', 'Tarefas', '—', 'não carregou agora', 'tarefas')
      : metric('clipboard-text', 'Tarefas', pendentes.length,
        atrasadas.length ? `${atrasadas.length} ${atrasadas.length === 1 ? 'atrasada' : 'atrasadas'}` : (pendentes.length ? 'para entregar' : 'tudo entregue'),
        'tarefas', atrasadas.length ? 'danger' : (pendentes.length ? 'warn' : 'good')),
    !rRecados.ok ? metric('megaphone', 'Recados', '—', 'não carregou agora', 'comunicados')
      : metric('megaphone', 'Recados', novos, novos === 1 ? 'novo esta semana' : 'novos esta semana', 'comunicados'),
  ];

  // Notas por materia e presenca
  const corpoNotas = !rNotas.ok
    ? '<p class="pr-vazio">Não foi possível carregar as notas agora.</p>'
    : !materias.length
      ? '<p class="pr-vazio">Ainda não há notas lançadas este ano.</p>'
      : prNotasBarras(materias, notaTxt);
  const metaNotas = baixas.length ? (baixas.length === 1 ? '1 abaixo da média' : `${baixas.length} abaixo da média`) : (materias.length ? 'todas na média' : '');
  const corpoPresenca = !rChamadas.ok
    ? '<p class="pr-vazio">Não foi possível carregar as faltas agora.</p>'
    : !totalAulas
      ? '<p class="pr-vazio">Ainda não há chamadas registradas este ano.</p>'
      : prPresencaMedidor(pct, pctTxt, faltas, totalAulas);

  const recadosHtml = recados.slice(0, 2).map(c => `
    <li><strong>${esc(c.titulo)}${ehNovo(c) ? ' <span class="pr-new">novo</span>' : ''}</strong><span>${esc(String(c.conteudo || '').slice(0, 140))}</span></li>`).join('');

  const corpoAtencao = avisos.length
    ? `<ul class="pr-todos">${avisos.join('')}</ul>${sobra ? `<p class="pr-more">E mais ${sobra} ${sobra === 1 ? 'item' : 'itens'}.</p>` : ''}${pendenciasIncompletas ? '<p class="pr-more">Algumas pendências não puderam ser verificadas agora.</p>' : ''}`
    : pendenciasIncompletas
      ? '<p class="pr-vazio">Não conseguimos verificar as pendências agora. Tente de novo em alguns minutos.</p>'
      : '<p class="pr-ok"><i class="ph ph-check-circle" aria-hidden="true"></i> Nada pendente. Tudo em dia.</p>';

  return `
    <section class="pd pr" aria-labelledby="pr-titulo">
      ${prCabecalho(nome, alunoNomeCompleto, turma)}

      <section class="pd-card pr-sit is-${STATUS.css}">
        <span class="pr-sit-icon" aria-hidden="true"><i class="ph ph-${STATUS.icon}"></i></span>
        <div class="pr-sit-text">
          <span class="pd-label">Situação de ${esc(aluno)}</span>
          <h2>${esc(STATUS.titulo)}</h2>
          <p>${esc(STATUS.texto)}</p>
        </div>
      </section>

      <div class="pd-metrics" style="--pd-cols:4">${cards.join('')}</div>

      <div class="pd-grid">
        <div class="pd-col">
          ${prPainel('Precisa da sua atenção', avisos.length ? `${avisos.length + sobra} ${avisos.length + sobra === 1 ? 'item' : 'itens'}` : 'em dia', corpoAtencao)}
          ${prPainel('Recados da escola', novos ? `${novos} ${novos === 1 ? 'novo' : 'novos'}` : '',
            recadosHtml ? `<ul class="pr-recados">${recadosHtml}</ul>` : `<p class="pr-vazio">${rRecados.ok ? 'Nenhum recado da escola no momento.' : 'Não foi possível carregar os recados agora.'}</p>`,
            ['Ver todos os recados', 'comunicados'])}
        </div>
        <div class="pd-col">
          ${prPainel('Notas por matéria', metaNotas, corpoNotas, ['Ver notas', 'notas'])}
          ${prPainel('Presença no ano', 'mínimo 75%', corpoPresenca, ['Ver faltas', 'frequencia'])}
        </div>
      </div>
    </section>`;
}

// Cabecalho no mesmo formato dos outros paineis, com as acoes do responsavel.
function prCabecalho(nome, alunoNomeCompleto, turma) {
  const ano = new Date().getFullYear();
  return `
    <header class="pd-head">
      <div class="pd-head-main">
        <div class="pd-eyebrow">Painel do responsável<span class="pd-sep" aria-hidden="true"></span>Ano letivo ${ano}</div>
        <h1 id="pr-titulo" class="pd-title">Olá, ${esc(firstName(nome, 'responsável'))}</h1>
        <p class="pd-desc">${alunoNomeCompleto ? `Acompanhando <b>${esc(alunoNomeCompleto)}</b>${turma ? ` · ${esc(turma)}` : ''}` : 'Acompanhe a vida escolar do seu filho.'}</p>
        <div class="pd-actions-top">
          <button class="pd-btn pd-btn--dark" type="button" onclick="window.atlasNav('suporte')"><i class="ph ph-headset" aria-hidden="true"></i> Falar com a escola</button>
          <button class="pd-btn pd-btn--light" type="button" onclick="window.atlasNav('reunioes')"><i class="ph ph-calendar-check" aria-hidden="true"></i> Marcar reunião</button>
        </div>
      </div>
      <div class="pd-head-side">
        <div class="pd-date">
          <i class="ph ph-calendar" aria-hidden="true"></i>
          <span><b>${esc(todayLabel())}</b><small>Dados do ano letivo ${ano}</small></span>
        </div>
      </div>
    </header>`;
}

async function renderAdminDash() {
  let global = { total_escolas: 0, escolas_ativas: 0, acoes_hoje: 0, escolas: [] };
  let contratos = [];

  try {
    // /admin/metricas e escopo de escola (diretor) e sempre negava o admin
    // global com 403; o total de contas vem do dashboard da plataforma.
    [global, contratos] = await Promise.all([
      api.adminPlatform.dashboard().catch(() => global),
      api.adminPlatform.contratos().catch(() => []),
    ]);
  } catch {}

  const totalUsuarios = Number(global.total_contas || 0);
  const contratosNovos = contratos.filter(c => c.status === 'novo').length;
  const contratosAtivos = contratos.filter(c => ['aprovado', 'ativo', 'contratado', 'fechado'].includes(String(c.status || '').toLowerCase())).length;
  const escolasAtivas = Number(global.escolas_ativas || 0);
  const totalEscolas = Number(global.total_escolas || 0);
  const inativas = Math.max(0, totalEscolas - escolasAtivas);

  return shell({
    title: `Olá, ${firstName(auth.getNome(), 'admin')}`,
    description: 'Operação multi-escola do ATLAS: escolas, usuários, contratos e auditoria.',
    heroActions: [['sa-escolas', 'Gestão de escolas'], ['sa-suporte', 'Suporte']],
    metrics: [
      metric('buildings', 'Escolas', totalEscolas, `${escolasAtivas} ativa(s)`, 'sa-escolas', totalEscolas ? 'good' : 'warn'),
      metric('users-three', 'Usuários', totalUsuarios, 'contas registradas', 'sa-usuarios'),
      metric('file-text', 'Contratos', contratos.length, `${contratosNovos} novo(s)`, 'sa-contratos', contratosNovos ? 'warn' : 'good'),
      metric('shield-check', 'Ações 24h', Number(global.acoes_hoje || 0), 'registradas na auditoria', 'sa-auditoria'),
    ],
    quicks: [
      quick('chart-bar', 'Analytics', 'Indicadores educacionais', 'sa-analytics'),
      quick('cpu', 'Sistema', 'Monitoramento técnico', 'sa-sistema'),
      quick('database', 'Backups', 'Banco de dados', 'sa-backups'),
      quick('currency-dollar', 'Financeiro', 'Cobranças e planos', 'sa-financeiro'),
    ],
    leftTitle: 'Operação recente',
    leftItems: [
      item('Escolas na plataforma', `${totalEscolas} cadastrada(s), ${escolasAtivas} ativa(s) e ${inativas} inativa(s).`, totalEscolas ? (inativas ? 'verificar' : 'ativo') : 'sem dados', totalEscolas ? (inativas ? 'warn' : 'good') : 'warn', 'sa-escolas'),
      item('Contratos comerciais', `${contratos.length} lead(s), ${contratosNovos} novo(s) e ${contratosAtivos} ativo(s).`, contratosNovos ? 'analisar' : 'ok', contratosNovos ? 'warn' : 'good', 'sa-contratos'),
    ],
  });
}
