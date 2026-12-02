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
  return `<section class="md-card md-links"><header class="md-card-head"><h3>Links do plano ${pacote.plano ? '(' + esc(pacote.plano) + ')' : ''}</h3></header><div class="md-link-row">${items.map(([label, url, icon]) => `<a class="md-chip" href="${esc(url)}" target="_blank" rel="noopener">${icon ? `<img src="${esc(icon)}" alt="">` : ''}${esc(label)}</a>`).join('')}</div></section>`;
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

// Paleta monocromatica: o "tipo" (good/warn/danger) vira peso visual, nao cor.
// warn/danger = selo preenchido (pede atencao); good/neutro = discreto.
function pill(text, type = '') {
  const strong = type === 'warn' || type === 'danger';
  return `<span class="md-pill${strong ? ' is-strong' : ''}">${esc(text)}</span>`;
}

function metric(icon, label, value, hint, route, type = '') {
  const alert = type === 'warn' || type === 'danger';
  const tag = route ? 'button' : 'article';
  const nav = route ? ` type="button" onclick="window.atlasNav('${route}')"` : '';
  return `
    <${tag} class="md-card md-metric${alert ? ' is-alert' : ''}${route ? ' is-clickable' : ''}"${nav}>
      <span class="md-metric-top">
        <span class="md-metric-icon"><i class="ph ph-${icon}"></i></span>
        <span class="md-metric-label">${esc(label)}</span>
        ${route ? '<span class="md-metric-go" aria-hidden="true"><i class="ph ph-arrow-right"></i></span>' : ''}
      </span>
      <strong class="md-metric-value">${esc(value)}</strong>
      <small class="md-metric-hint">${esc(hint)}</small>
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

function bindDashboardSearch() {
  const input = document.getElementById('atlas-dash-search-input');
  const results = document.getElementById('atlas-dash-search-results');
  if (!input || !results) return;

  const render = () => {
    const term = input.value.trim().toLowerCase();
    if (!term) {
      results.innerHTML = '';
      results.hidden = true;
      return;
    }

    const matches = SEARCH_ITEMS
      .filter(([, label, keywords]) => `${label} ${keywords}`.toLowerCase().includes(term))
      .filter(([route]) => window.atlasCanAccessRoute?.(route) !== false)
      .slice(0, 6);

    results.innerHTML = matches.length
      ? matches.map(([route, label, keywords]) => `
          <button type="button" data-route="${esc(route)}">
            <strong>${esc(label)}</strong>
            <span>${esc(keywords.split(' ').slice(0, 4).join(' '))}</span>
          </button>`).join('')
      : '<div class="md-search-empty">Nenhum resultado encontrado.</div>';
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
    <button class="md-orbit-chip" type="button" onclick="window.atlasNav('${route}')" title="${esc(subtitle)}">
      <span class="md-orbit-dot"><i class="ph ph-${icon}"></i></span>
      <b>${esc(title)}</b>
    </button>`;
}

function item(title, subtitle, status, type = '', route = '') {
  const tag = route ? 'button' : 'div';
  const nav = route ? ` type="button" onclick="window.atlasNav('${route}')"` : '';
  return `
    <${tag} class="md-row${route ? ' is-clickable' : ''}"${nav}>
      <span class="md-row-text"><strong>${esc(title)}</strong><span>${esc(subtitle)}</span></span>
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
  if (!hasChartData(values)) return `<div class="md-empty"><i class="ph ph-chart-bar" aria-hidden="true"></i><span>${esc(empty)}</span></div>`;
  const data = normalizeChartData(values, labels, percent);
  return `<div class="md-chart" role="img" aria-label="${esc(data.map(d => `${d.label}: ${d.display}${d.hint ? ` (${d.hint})` : ''}`).join(', '))}">${data.map(d => `
    <div class="md-bar${d.height ? '' : ' is-empty'}"${d.hint ? ` title="${esc(d.hint)}"` : ''}>
      <span class="md-bar-value">${d.empty ? '' : esc(d.display)}</span>
      <span class="md-bar-track"><span class="md-bar-fill" style="height:${d.height}%"></span></span>
      <small>${esc(d.label)}</small>
    </div>`).join('')}</div>`;
}

// Media de cada bimestre (0-10) em barras de 0-100; bimestre sem nota = null.
function bimestreMedias(notas) {
  return [1, 2, 3, 4].map(b => {
    const g = notas.filter(n => Number(n.bimestre) === b && n.media != null).map(n => Number(n.media));
    if (!g.length) return { value: null, label: `${b}B`, display: 'sem notas' };
    const media = g.reduce((a, c) => a + c, 0) / g.length;
    return { value: media * 10, label: `${b}B`, display: `média ${media.toFixed(1)}`, hint: `${g.length} nota(s)` };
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
  return weeks.map((v, i) => ({ value: v, label: `S${i + 1}`, display: `${v} falta(s)` }));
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
    return { value: pct, label, display: `${Math.round(pct)}% de presença`, hint: `${mes.length} registro(s)` };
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

// Acao principal do perfil no card inicial. Caixa de entrada e calendario ja
// ficam no cabecalho/menu, entao aqui entra so o que o perfil mais faz no dia.
function heroActions(actions) {
  if (!Array.isArray(actions) || !actions.length) return '';
  return `<div class="md-hero-actions">${actions.map(([route, label], i) =>
    `<button class="md-btn ${i === 0 ? 'md-btn--solid' : 'md-btn--ghost'}" type="button" onclick="window.atlasNav('${esc(route)}')">${esc(label)}</button>`
  ).join('')}</div>`;
}

const PERFIL_LABEL = {
  aluno: 'Aluno', professor: 'Professor', coordenador: 'Coordenação',
  diretor: 'Direção', responsavel: 'Responsável', admin: 'Admin global',
};

// "Olá, Ana" -> "Olá," + nome em italico (destaque tipografico do hero).
function heroTitle(title) {
  const text = String(title || '');
  const i = text.indexOf(', ');
  if (i < 0) return esc(text);
  return `${esc(text.slice(0, i + 1))} <em>${esc(text.slice(i + 2))}</em>`;
}

function todayLabel() {
  try {
    const t = new Date().toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' });
    return t.charAt(0).toUpperCase() + t.slice(1);
  } catch { return ''; }
}

function shell(cfg) {
  setTimeout(bindDashboardSearch, 0);
  const quicks = cfg.quicks.filter(Boolean).slice(0, 4);
  const hasRight = !!cfg.rightTitle;
  const perfil = PERFIL_LABEL[auth.getPerfil()] || 'ATLAS';
  const metricCount = Math.min(4, Math.max(1, cfg.metrics.length));
  return `
    <section class="md" aria-label="Painel inicial">
      <div class="md-hero">
        <div class="md-hero-glow" aria-hidden="true"></div>
        <div class="md-hero-content">
          <div class="md-hero-badge">
            <span class="md-hero-mark" aria-hidden="true">A</span>
            <span>ATLAS · ${esc(perfil)}</span>
            <span class="md-hero-sep" aria-hidden="true"></span>
            <span>${esc(todayLabel())}</span>
          </div>
          <h2 class="md-hero-title">${heroTitle(cfg.title)}</h2>
          <p class="md-hero-desc">${esc(cfg.description)}</p>
          ${heroActions(cfg.heroActions)}
          <div class="md-search">
            <i class="ph ph-magnifying-glass" aria-hidden="true"></i>
            <input id="atlas-dash-search-input" type="search" placeholder="Buscar no ATLAS" aria-label="Buscar no ATLAS" autocomplete="off">
            <div id="atlas-dash-search-results" class="md-search-results" hidden></div>
          </div>
        </div>
      </div>

      ${quicks.length ? `<section class="md-card md-orbit" aria-label="Acesso rápido">
        <div class="md-orbit-rings" aria-hidden="true"><span></span><span></span><span></span></div>
        <header class="md-card-head"><h3>Acesso rápido</h3></header>
        <div class="md-orbit-chips md-orbit-chips--${quicks.length}">${quicks.join('')}</div>
      </section>` : ''}

      <div class="md-metrics" style="--md-cols:${metricCount}">${cfg.metrics.join('')}</div>
      ${cfg.planLinks || ''}

      <section class="md-card md-list${hasRight ? '' : ' is-wide'}">
        <header class="md-card-head"><h3>${esc(cfg.leftTitle)}</h3></header>
        <div class="md-rows">
          ${cfg.leftItems.join('') || `<div class="md-empty"><i class="ph ph-check-circle" aria-hidden="true"></i><span>${esc(cfg.leftEmpty || 'Nada crítico para exibir agora.')}</span></div>`}
        </div>
      </section>
      ${hasRight ? `<section class="md-card md-chart-card">
        <header class="md-card-head"><h3>${esc(cfg.rightTitle)}</h3></header>
        ${chart(cfg.chartValues, cfg.chartLabels, cfg.chartOptions)}
        ${cfg.footerItem || ''}
      </section>` : ''}
    </section>`;
}

function notaItems(notas) {
  return notas.filter(n => n.media != null).slice(0, 4).map(n => item(n.disciplina_nome || `Disciplina ${n.disciplina_id}`, `${n.bimestre}º bimestre`, n.media, Number(n.media) >= 6 ? 'good' : 'warn', 'notas'));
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
    chartValues: turmaNotas.map(([turma, total]) => ({ label: turma, value: total, display: `${total} nota(s)` })),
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
      api.frequencia.list({}).catch(() => []),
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
    leftItems: emRisco.slice(0, 5).map(a => item(a.aluno_nome, `${a.turma || 'Turma'} | Média ${a.media_geral ?? '-'} | Frequência ${a.frequencia_percentual ?? '-'}%`, a.nivel_risco === 'alto' ? 'alto' : 'medio', a.nivel_risco === 'alto' ? 'danger' : 'warn', riscoRoute)),
    rightTitle: diretor ? 'Faltas no mês' : 'Presença por mês',
    chartValues: diretor ? currentMonthAbsences(frequencias) : monthlyPresence(frequencias),
    chartOptions: diretor
      ? { empty: 'Nenhuma falta registrada neste mês.' }
      : { percent: true, empty: 'Ainda não há frequência registrada neste ano.' },
    planLinks: renderPlanLinks(diretor ? 'dashboard_diretor' : 'dashboard_coordenador'),
  });
}

async function renderRespDash(nome) {
  let me = null;
  let freq = { percentual: 0, faltas: 0, presentes: 0, total: 0 };
  let notas = [];
  let conquistas = [];
  let tarefas = [];
  const alunoId = auth.user?.responsavel_aluno_id;

  try {
    [me, freq, notas, conquistas, tarefas] = await Promise.all([
      Promise.resolve(auth.user || {}),
      alunoId ? api.frequencia.percentual(alunoId) : Promise.resolve(freq),
      api.notas.list({ ano_letivo: new Date().getFullYear() }),
      api.get('/conquistas/'),
      api.get('/tarefas/'),
    ]);
  } catch {}

  const medias = notas.filter(n => n.media != null).map(n => Number(n.media));
  const mediaGeral = medias.length ? (medias.reduce((a, b) => a + b, 0) / medias.length).toFixed(1) : '—';
  const alunoNome = me?.responsavel_aluno_nome || me?.aluno_nome || '';
  const tarefasPendentes = tarefas.filter(t => !t.entrega).length;
  const fq = freqInfo(freq);

  return shell({
    title: `Olá, ${firstName(nome, 'responsável')}`,
    description: alunoNome ? `Acompanhamento de ${alunoNome}: notas, frequência e tarefas.` : 'Nenhum aluno vinculado a esta conta.',
    heroActions: [['notas', 'Ver notas'], ['justificativas', 'Justificar falta']],
    metrics: [
      metric('chart-line-up', 'Média geral', mediaGeral, medias.length ? 'ano letivo atual' : 'sem notas lançadas', 'notas'),
      metric('check-circle', 'Frequência', fq.value, fq.hint ?? `${freq.faltas || 0} falta(s) em ${freq.total} aulas`, 'frequencia', fq.type),
      metric('clipboard-text', 'Tarefas', tarefasPendentes, 'pendentes', 'tarefas', tarefasPendentes ? 'warn' : 'good'),
      metric('trophy', 'Conquistas', conquistas.length, 'registradas', 'ranking'),
    ],
    quicks: [
      quick('file-text', 'Documentos', 'Solicitar declaração', 'documentos'),
      quick('megaphone', 'Comunicados', 'Avisos da escola', 'comunicados'),
      quick('calendar-check', 'Reuniões', 'Agenda com a escola', 'reunioes'),
      quick('calendar', 'Calendário', 'Eventos e datas', 'calendario'),
    ],
    leftTitle: 'Notas recentes',
    leftEmpty: 'Ainda não há notas lançadas neste ano.',
    leftItems: notaItems(notas),
    rightTitle: 'Desempenho por bimestre',
    chartValues: bimestreMedias(notas),
    chartOptions: { percent: true, empty: 'Ainda não há notas lançadas neste ano.' },
  });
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
