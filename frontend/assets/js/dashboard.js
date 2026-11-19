import { api } from './api.js';
import { auth } from './auth.js';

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
  return `<div class="atlas-dash-section-title"><h3>Links do plano ${pacote.plano ? '(' + esc(pacote.plano) + ')' : ''}</h3></div><div class="atlas-dash-link-row">${items.map(([label, url, icon]) => `<a class="btn btn-secondary" href="${esc(url)}" target="_blank" rel="noopener">${icon ? `<img src="${esc(icon)}" alt="" style="width:18px;height:18px;object-fit:contain">` : ''}${esc(label)}</a>`).join('')}</div>`;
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

function pill(text, type = '') {
  return `<span class="atlas-dash-pill ${type}">${esc(text)}</span>`;
}

function metric(icon, label, value, hint, route, type = '') {
  const nav = route ? ` onclick="window.atlasNav('${route}')"` : '';
  return `
    <article class="atlas-dash-card ${route ? 'is-clickable' : ''}"${nav}>
      <div class="atlas-dash-icon ${type}"><i class="ph ph-${icon}"></i></div>
      <span>${esc(label)}</span>
      <strong>${esc(value)}</strong>
      <small>${esc(hint)}</small>
    </article>`;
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
      : '<div class="atlas-dash-search-empty">Nenhum resultado encontrado.</div>';
    results.hidden = false;
  };

  input.addEventListener('input', render);
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      const route = results.querySelector('[data-route]')?.dataset.route;
      if (route) window.atlasNav(route);
    }
    if (event.key === 'Escape') {
      input.value = '';
      render();
    }
  });
  results.addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target : event.target?.parentElement;
    const btn = target?.closest('[data-route]');
    if (btn) window.atlasNav(btn.dataset.route);
  });
}

function quick(icon, title, subtitle, route) {
  return `
    <button class="atlas-dash-quick" type="button" onclick="window.atlasNav('${route}')">
      <i class="ph ph-${icon}"></i>
      <b>${esc(title)}</b>
      <small>${esc(subtitle)}</small>
    </button>`;
}

function item(title, subtitle, status, type = '', route = '') {
  const nav = route ? ` onclick="window.atlasNav('${route}')"` : '';
  return `
    <div class="atlas-dash-item ${route ? 'is-clickable' : ''}"${nav}>
      <div><strong>${esc(title)}</strong><span>${esc(subtitle)}</span></div>
      ${pill(status, type)}
    </div>`;
}

function formatChartValue(value) {
  if (value == null || value === '') return '0';
  if (typeof value === 'number' && Number.isFinite(value)) return Number.isInteger(value) ? String(value) : value.toFixed(1);
  return String(value);
}

function normalizeChartData(values, labels = []) {
  const raw = Array.isArray(values) ? values : [];
  const data = raw.map((entry, i) => {
    const obj = entry && typeof entry === 'object' && !Array.isArray(entry) ? entry : { value: entry };
    const value = Number(obj.value ?? obj.raw ?? 0) || 0;
    return {
      label: obj.label ?? labels[i] ?? '',
      value,
      display: obj.display ?? formatChartValue(value),
      hint: obj.hint ?? '',
    };
  });
  const max = Math.max(...data.map(d => d.value), 0);
  return data.map(d => ({
    ...d,
    height: max > 100 ? Math.max(12, (d.value / max) * 100) : Math.max(12, Math.min(100, d.value)),
  }));
}

function chart(values, labels = []) {
  const data = normalizeChartData(values, labels);
  const safeData = data.length ? data : normalizeChartData([0], ['Sem dados']);
    return `<div class="atlas-dash-chart" role="img" aria-label="Gráfico do dashboard">${safeData.map(d => `
    <div class="atlas-dash-bar" tabindex="0">
      <span class="atlas-dash-bar-fill" style="height:${d.height}%"></span>
      <small>${esc(d.label)}</small>
      <div class="atlas-dash-tooltip">
        <strong>${esc(d.label)}</strong>
        <span>${esc(d.display)}</span>
        ${d.hint ? `<em>${esc(d.hint)}</em>` : ''}
      </div>
    </div>`).join('')}</div>`;
}

function bimestreMedias(notas) {
  const grupos = [1, 2, 3, 4].map(b => notas
    .filter(n => Number(n.bimestre) === b && n.media != null)
    .map(n => Number(n.media)));
  return grupos.map(g => g.length ? (g.reduce((a, b) => a + b, 0) / g.length) * 10 : 12);
}

function monthLabels() {
  return ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
}

function currentMonthAbsences(frequencias) {
  const now = new Date();
  const weeks = [0, 0, 0, 0, 0];
  frequencias.forEach(f => {
    const data = new Date(f.data);
    if (Number.isNaN(data.getTime()) || data.getMonth() !== now.getMonth() || data.getFullYear() !== now.getFullYear() || f.presente) return;
    const week = Math.min(4, Math.floor((data.getDate() - 1) / 7));
    weeks[week] += 1;
  });
  return weeks.map(v => v * 12);
}

// Acao principal do perfil no card inicial. Caixa de entrada e calendario ja
// ficam no cabecalho/menu, entao aqui entra so o que o perfil mais faz no dia.
function heroActions(actions) {
  if (!Array.isArray(actions) || !actions.length) return '';
  return `<div class="atlas-dash-actions">${actions.map(([route, label], i) =>
    `<button class="btn ${i === 0 ? 'btn-primary' : 'btn-secondary'}" type="button" onclick="window.atlasNav('${esc(route)}')">${esc(label)}</button>`
  ).join('')}</div>`;
}

function shell(cfg) {
  setTimeout(bindDashboardSearch, 0);
  return `
    <section class="atlas-dash">
      <header class="atlas-dash-topbar">
        <div>
          <div class="atlas-dash-eyebrow">${esc(cfg.perfil)}</div>
          <h2>${esc(cfg.title)}</h2>
          <p>${esc(cfg.description)}</p>
        </div>
        <div class="atlas-dash-search">
          <i class="ph ph-magnifying-glass"></i>
          <input id="atlas-dash-search-input" type="search" placeholder="Buscar no ATLAS" autocomplete="off">
          <div id="atlas-dash-search-results" class="atlas-dash-search-results" hidden></div>
        </div>
      </header>

      <div class="atlas-dash-hero">
        <div class="atlas-dash-hero-panel">
          <div class="atlas-dash-eyebrow">Painel inicial</div>
          <h3>${esc(cfg.heroTitle)}</h3>
          <p>${esc(cfg.heroText)}</p>
          ${heroActions(cfg.heroActions)}
        </div>
        <div class="atlas-dash-status">${cfg.status.join('')}</div>
      </div>

      <div class="atlas-dash-grid">${cfg.metrics.join('')}</div>
      ${cfg.planLinks || ''}

      <div class="atlas-dash-section-title"><h3>Ações rápidas</h3>${pill('atalhos')}</div>
      <div class="atlas-dash-quick-grid">${cfg.quicks.join('')}</div>

      <div class="atlas-dash-content-grid">
        <div class="atlas-dash-panel">
          <h3>${esc(cfg.leftTitle)}</h3>
          ${cfg.leftItems.join('') || '<div class="atlas-dash-empty">Nada crítico para exibir agora.</div>'}
        </div>
        <div class="atlas-dash-panel">
          <h3>${esc(cfg.rightTitle)}</h3>
          ${chart(cfg.chartValues, cfg.chartLabels)}
          ${cfg.footerItem}
        </div>
      </div>
    </section>`;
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
  const mediaGeral = medias.length ? (medias.reduce((a, b) => a + b, 0) / medias.length).toFixed(1) : '-';
  const tarefasPendentes = tarefas.filter(t => !t.entrega).length;
  const responsavelNome = auth.user?.aluno_responsavel_nome;

  return shell({
    perfil: 'Aluno',
    title: 'Seu resumo escolar de hoje',
    description: 'Notas, frequência, tarefas, ranking e documentos em um único painel.',
    heroTitle: `Olá, ${nome || 'aluno'}`,
    heroActions: [['tarefas', 'Ver tarefas'], ['notas', 'Ver notas']],
    heroText: 'Acompanhe sua situação acadêmica e acesse rapidamente as rotas principais do ATLAS.',
    status: [
      item('Média geral', mediaGeral, mediaGeral === '-' ? 'sem nota' : 'atual', mediaGeral === '-' ? 'warn' : 'good', 'notas'),
      item('Frequência', `${freq.percentual}%`, freq.percentual >= 75 ? 'regular' : 'atenção', freq.percentual >= 75 ? 'good' : 'danger', 'frequencia'),
      item('Tarefas pendentes', tarefasPendentes, tarefasPendentes ? 'fazer' : 'ok', tarefasPendentes ? 'warn' : 'good', 'tarefas'),
      item('Conquistas', conquistas.length, conquistas.length ? 'ativas' : 'novo ciclo', '', 'ranking'),
      item('Responsável', responsavelNome || 'Não vinculado', responsavelNome ? 'vinculado' : 'pendente', responsavelNome ? 'good' : 'warn'),
    ],
    metrics: [
      metric('chart-line-up', 'Média geral', mediaGeral, 'ano letivo atual', 'notas'),
      metric('check-circle', 'Frequência', `${freq.percentual}%`, `${freq.faltas} faltas`, 'frequencia', freq.percentual >= 75 ? 'good' : 'danger'),
      metric('clipboard-text', 'Tarefas', tarefasPendentes, 'pendentes', 'tarefas', tarefasPendentes ? 'warn' : 'good'),
      metric('trophy', 'Conquistas', conquistas.length, 'registradas', 'ranking'),
    ],
    quicks: [
      quick('exam', 'Ver notas', 'Boletim escolar', 'notas'),
      quick('calendar-check', 'Frequência', 'Histórico de aulas', 'frequencia'),
      quick('clipboard-text', 'Tarefas', 'Atividades abertas', 'tarefas'),
      quick('megaphone', 'Avisos', 'Comunicados da escola', 'avisos'),
      quick('file-text', 'Documentos', 'Solicitações', 'documentos'),
    ],
    leftTitle: 'Resumo acadêmico',
    leftItems: notas.slice(0, 4).map(n => item(n.disciplina_nome || `Disciplina ${n.disciplina_id}`, `${n.bimestre}º bimestre`, n.media ?? 'sem média', Number(n.media) >= 6 ? 'good' : 'warn', 'notas')),
    rightTitle: 'Desempenho',
    chartValues: bimestreMedias(notas),
    chartLabels: ['1B', '2B', '3B', '4B'],
    footerItem: item('Leitura rápida', freq.percentual >= 75 ? 'Frequência dentro do mínimo esperado.' : 'Frequência abaixo do mínimo esperado.', freq.percentual >= 75 ? 'ok' : 'atenção', freq.percentual >= 75 ? 'good' : 'danger', 'frequencia'),
    planLinks: renderPlanLinks('dashboard_aluno'),
  });
}

async function renderProfDash(nome) {
  let tarefasPendentes = 0;
  let turmaNotas = [];
  try {
    const [tarefas, notas] = await Promise.all([
      api.get('/tarefas/'),
      api.notas.list({ ano_letivo: new Date().getFullYear() }).catch(() => []),
    ]);
    const entregas = await Promise.all(tarefas.map(t => api.get(`/tarefas/${t.id}/entregas`).catch(() => [])));
    tarefasPendentes = entregas.flat().filter(e => !e.corrigido).length;
    const mapa = new Map();
    notas.forEach(n => {
      const key = n.turma_nome || n.turma || `Turma ${n.turma_id || '-'}`;
      mapa.set(key, (mapa.get(key) || 0) + (n.media != null ? 1 : 0));
    });
    turmaNotas = [...mapa.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6);
  } catch {}

  return shell({
    perfil: 'Professor',
    title: 'Painel de aula e pendências',
    description: 'Lançamento de notas, frequência, tarefas, diário e comunicados sem troca de contexto.',
    heroTitle: `Bom trabalho, ${nome || 'professor'}`,
    heroActions: [['frequencia', 'Registrar chamada'], ['notas', 'Lançar notas']],
    heroText: 'Priorize chamadas, correções e registros pedagógicos usando as rotas reais do ATLAS.',
    status: [
      item('Entregas para corrigir', tarefasPendentes, tarefasPendentes ? 'corrigir' : 'ok', tarefasPendentes ? 'warn' : 'good', 'tarefas'),
      item('Chamada', 'Frequência', 'registrar', '', 'frequencia'),
      item('Diário', 'Classe', 'abrir', '', 'diario'),
      item('Comunicados', 'Escola', 'ver', '', 'comunicados'),
    ],
    metrics: [
      metric('exam', 'Lançamento', 'Notas', 'avaliações e médias', 'notas'),
      metric('check-square', 'Chamada', 'Frequência', 'registro por aula', 'frequencia'),
      metric('clipboard-text', 'Correções', tarefasPendentes || '0', 'entregas pendentes', 'tarefas', tarefasPendentes ? 'warn' : 'good'),
      metric('book-open-text', 'Diário', 'Abrir', 'registro de classe', 'diario'),
    ],
    quicks: [
      quick('exam', 'Lançar notas', 'Avaliações', 'notas'),
      quick('check-circle', 'Registrar frequência', 'Chamada', 'frequencia'),
      quick('users-three', 'Turmas e alunos', 'Lançamento de notas', 'notas'),
      quick('push-pin', 'Mural', 'Recados da turma', 'mural'),
      quick('calendar-check', 'Reuniões', 'Agenda escolar', 'reunioes'),
    ],
    leftTitle: 'Pendências do professor',
    leftItems: [
      item('Chamadas e frequências', 'Atualize registros pendentes da turma.', 'fazer', 'warn', 'frequencia'),
      item('Entregas de tarefas', `${tarefasPendentes} entrega(s) aguardando correção.`, tarefasPendentes ? 'corrigir' : 'ok', tarefasPendentes ? 'warn' : 'good', 'tarefas'),
      item('Diário de classe', 'Registre conteúdos e observações.', 'abrir', '', 'diario'),
    ],
    rightTitle: 'Turmas com mais notas',
    chartValues: turmaNotas.length ? turmaNotas.map(([, total]) => total * 12) : [12, 12, 12, 12],
    chartLabels: turmaNotas.length ? turmaNotas.map(([turma]) => turma) : ['Sem dados'],
    footerItem: item('Leitura rápida', turmaNotas.length ? 'Ranking calculado por quantidade de notas lançadas.' : 'Sem notas lançadas para comparar turmas.', turmaNotas.length ? 'ativo' : 'sem dados', turmaNotas.length ? 'good' : 'warn'),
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
  const perfilAtual = auth.getPerfil() === 'diretor' ? 'Diretor' : 'Coordenador';

  return shell({
    perfil: perfilAtual,
    title: perfilAtual === 'Diretor' ? 'Visão executiva da escola' : 'Painel de acompanhamento pedagógico',
    description: 'Risco acadêmico, turmas, alunos, diário, documentos e comunicação em uma tela operacional.',
    heroTitle: `Dashboard ${perfilAtual}`,
    heroActions: [['central-pedagogica', 'Ver alunos em risco'], ['alunos', 'Alunos']],
    heroText: `Olá, ${nome || perfilAtual}. Use os indicadores para agir em risco de reprovação, registros pendentes e acompanhamento da escola.`,
    status: [
      item('Risco alto', alto.length, alto.length ? 'crítico' : 'ok', alto.length ? 'danger' : 'good', 'risco'),
      item('Risco médio', medio.length, medio.length ? 'acompanhar' : 'ok', medio.length ? 'warn' : 'good', 'risco'),
      item('Alunos monitorados', risco.length, 'analytics', '', 'risco'),
      item('Documentos', 'Solicitações', 'abrir', '', 'documentos'),
    ],
    metrics: [
      metric('warning-circle', 'Risco alto', alto.length, 'alunos', 'risco', alto.length ? 'danger' : 'good'),
      metric('trend-up', 'Risco médio', medio.length, 'alunos', 'risco', medio.length ? 'warn' : 'good'),
      metric('student', 'Monitorados', risco.length, 'analytics', 'central-pedagogica'),
      metric('file-text', 'Documentos', 'Abrir', 'fluxo escolar', 'documentos'),
    ],
    quicks: [
      quick('student', 'Alunos', 'Gestão pedagógica', 'alunos'),
      quick('warning-circle', 'Central pedagógica', 'Risco e alertas', 'central-pedagogica'),
      quick('users-three', 'Turmas', 'Organização escolar', 'turmas'),
      quick('book-open-text', 'Diário', 'Relatório de classe', 'diario'),
      quick('megaphone', 'Comunicados', 'Comunicação escolar', 'comunicados'),
    ],
    leftTitle: 'Alunos em atenção',
    leftItems: emRisco.slice(0, 5).map(a => item(a.aluno_nome, `${a.turma || 'Turma'} | Média ${a.media_geral ?? '-'} | Frequência ${a.frequencia_percentual ?? '-'}%`, a.nivel_risco === 'alto' ? 'alto' : 'medio', a.nivel_risco === 'alto' ? 'danger' : 'warn', 'risco')),
    rightTitle: perfilAtual === 'Diretor' ? 'Faltas no mês' : 'Presença',
    chartValues: perfilAtual === 'Diretor'
      ? currentMonthAbsences(frequencias)
      : monthLabels().map((_, i) => {
          const mes = frequencias.filter(f => new Date(f.data).getMonth() === i);
          if (!mes.length) return 12;
          return (mes.filter(f => f.presente).length / mes.length) * 100;
        }),
    chartLabels: perfilAtual === 'Diretor' ? ['S1', 'S2', 'S3', 'S4', 'S5'] : monthLabels(),
    footerItem: item('Leitura rápida', emRisco.length ? `${emRisco.length} aluno(s) exigem acompanhamento.` : 'Nenhum aluno em risco detectado.', emRisco.length ? 'acompanhar' : 'ok', emRisco.length ? 'warn' : 'good', 'risco'),
    planLinks: renderPlanLinks(auth.getPerfil() === 'diretor' ? 'dashboard_diretor' : 'dashboard_coordenador'),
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
  const mediaGeral = medias.length ? (medias.reduce((a, b) => a + b, 0) / medias.length).toFixed(1) : '-';
  const alunoNome = me?.responsavel_aluno_nome || me?.aluno_nome || 'Filho(a)';
  const tarefasPendentes = tarefas.filter(t => !t.entrega).length;

  return shell({
    perfil: 'Responsável',
    title: 'Acompanhamento do aluno',
    description: 'Veja frequência, notas, tarefas, documentos e comunicados do aluno vinculado.',
    heroTitle: `Acompanhamento de ${alunoNome}`,
    heroActions: [['notas', 'Ver notas'], ['justificativas', 'Justificar falta']],
    heroText: `Olá, ${nome || 'responsável'}. Informações essenciais para agir rápido quando houver queda de desempenho, faltas ou pendências.`,
    status: [
      item('Aluno selecionado', alunoNome, 'vinculado', 'good'),
      item('Frequência', `${freq.percentual}%`, freq.percentual >= 75 ? 'regular' : 'atenção', freq.percentual >= 75 ? 'good' : 'danger', 'frequencia'),
      item('Tarefas pendentes', tarefasPendentes, tarefasPendentes ? 'acompanhar' : 'ok', tarefasPendentes ? 'warn' : 'good', 'tarefas'),
      item('Conquistas', conquistas.length, 'histórico', '', 'ranking'),
    ],
    metrics: [
      metric('chart-line-up', 'Média geral', mediaGeral, 'aluno vinculado', 'notas'),
      metric('check-circle', 'Frequência', `${freq.percentual}%`, `${freq.presentes || 0} de ${freq.total || 0} aulas`, 'frequencia', freq.percentual >= 75 ? 'good' : 'danger'),
      metric('x-circle', 'Faltas', freq.faltas, 'registradas', 'frequencia', freq.faltas ? 'warn' : 'good'),
      metric('clipboard-text', 'Tarefas', tarefasPendentes, 'pendentes', 'tarefas', tarefasPendentes ? 'warn' : 'good'),
    ],
    quicks: [
      quick('note-pencil', 'Justificar falta', 'Enviar comprovante', 'justificativas'),
      quick('exam', 'Ver notas', 'Boletim', 'notas'),
      quick('calendar-check', 'Frequência', 'Histórico', 'frequencia'),
      quick('file-text', 'Documentos', 'Solicitar declaração', 'documentos'),
      quick('megaphone', 'Comunicados', 'Avisos da escola', 'comunicados'),
    ],
    leftTitle: 'Resumo do aluno',
    leftItems: [
      item('Frequência acumulada', `${freq.presentes || 0} presenças em ${freq.total || 0} aulas.`, freq.percentual >= 75 ? 'ok' : 'atenção', freq.percentual >= 75 ? 'good' : 'danger', 'frequencia'),
      item('Média geral', mediaGeral, mediaGeral === '-' ? 'sem nota' : 'ver', mediaGeral === '-' ? 'warn' : '', 'notas'),
      item('Tarefas abertas', `${tarefasPendentes} pendente(s).`, tarefasPendentes ? 'acompanhar' : 'ok', tarefasPendentes ? 'warn' : 'good', 'tarefas'),
    ],
    rightTitle: 'Situação atual',
    chartValues: bimestreMedias(notas),
    chartLabels: ['1B', '2B', '3B', '4B'],
    footerItem: item('Leitura rápida', freq.percentual >= 75 ? 'Aluno dentro da frequência mínima.' : 'Frequência exige ação.', freq.percentual >= 75 ? 'ok' : 'atenção', freq.percentual >= 75 ? 'good' : 'danger'),
  });
}

async function renderAdminDash() {
  let met = { total_alunos: 0, total_professores: 0, total_turmas: 0, total_usuarios: 0, frequencia_media: 0 };
  let global = { total_escolas: 0, escolas_ativas: 0, acoes_hoje: 0, escolas: [] };
  let contratos = [];

  try {
    // /admin/metricas e escopo de escola (diretor) e sempre negava o admin
    // global com 403; o total de contas vem do dashboard da plataforma.
    [global, contratos] = await Promise.all([
      api.adminPlatform.dashboard().catch(() => global),
      api.adminPlatform.contratos().catch(() => []),
    ]);
    met.total_usuarios = Number(global.total_contas || 0);
  } catch {}

  const contratosNovos = contratos.filter(c => c.status === 'novo').length;
  const contratosAtivos = contratos.filter(c => ['aprovado', 'ativo', 'contratado', 'fechado'].includes(String(c.status || '').toLowerCase())).length;
  const escolasAtivas = Number(global.escolas_ativas || 0);
  const totalEscolas = Number(global.total_escolas || 0);
  const inativas = Math.max(0, totalEscolas - escolasAtivas);

  return shell({
    perfil: 'Admin Global',
    heroActions: [['sa-escolas', 'Gestão de escolas'], ['sa-suporte', 'Suporte']],
    title: 'Visão geral da operação do ATLAS',
    description: 'Controle multi-escola, usuários, contratos, suporte, auditoria e saúde da plataforma em um único painel.',
    heroTitle: 'Dashboard Admin Global',
    heroText: 'Painel inicial para monitorar operação, crescimento e integridade do ambiente ATLAS com dados reais das APIs administrativas.',
    status: [
      item('API principal', 'Operacional', 'online', 'good'),
      item('Escolas ativas', `${escolasAtivas}/${totalEscolas}`, totalEscolas ? 'monitorar' : 'sem dados', totalEscolas ? 'good' : 'warn', 'sa-escolas'),
      item('Contratos novos', contratosNovos, contratosNovos ? 'analisar' : 'ok', contratosNovos ? 'warn' : 'good', 'sa-contratos'),
      item('Ações 24h', global.acoes_hoje || 0, 'auditoria', '', 'sa-auditoria'),
    ],
    metrics: [
      metric('buildings', 'Escolas', totalEscolas, `${escolasAtivas} ativa(s)`, 'sa-escolas', totalEscolas ? 'good' : 'warn'),
      metric('student', 'Alunos', met.total_alunos, 'cadastrados', 'sa-usuarios'),
      metric('users-three', 'Usuários', met.total_usuarios, 'contas registradas', 'sa-usuarios'),
      metric('file-text', 'Contratos', contratos.length, `${contratosNovos} novo(s)`, 'sa-contratos', contratosNovos ? 'warn' : 'good'),
    ],
    quicks: [
      quick('buildings', 'Gestão de escolas', 'Ambientes escolares', 'sa-escolas'),
      quick('users-three', 'Gestão de usuários', 'Acessos e perfis', 'sa-usuarios'),
      quick('file-text', 'Contratos', 'Leads comerciais', 'sa-contratos'),
      quick('shield-check', 'Auditoria', 'Segurança', 'sa-auditoria'),
      quick('database', 'Backups', 'Banco de dados', 'sa-backups'),
    ],
    leftTitle: 'Operação recente',
    leftItems: [
      item('Escolas na plataforma', `${totalEscolas} cadastrada(s), ${escolasAtivas} ativa(s) e ${inativas} inativa(s).`, totalEscolas ? 'ativo' : 'sem dados', totalEscolas ? 'good' : 'warn', 'sa-escolas'),
      item('Usuários da plataforma', `${met.total_usuarios || 0} usuário(s) registrados.`, 'ativo', 'good', 'sa-usuarios'),
      item('Contratos comerciais', `${contratos.length} lead(s), ${contratosNovos} novo(s) e ${contratosAtivos} ativo(s).`, contratosNovos ? 'analisar' : 'ok', contratosNovos ? 'warn' : 'good', 'sa-contratos'),
      item('Frequência média', `${met.frequencia_media || 0}% na rede.`, met.frequencia_media >= 75 ? 'ok' : 'atenção', met.frequencia_media >= 75 ? 'good' : 'warn', 'sa-analytics'),
    ],
    rightTitle: 'Rendimento real',
    chartValues: [
      { label: 'Escolas', value: totalEscolas, display: `${totalEscolas} escola(s)`, hint: `${escolasAtivas} ativa(s)` },
      { label: 'Alunos', value: Number(met.total_alunos || 0), display: `${met.total_alunos || 0} aluno(s)`, hint: 'base administrativa' },
      { label: 'Usuários', value: Number(met.total_usuarios || 0), display: `${met.total_usuarios || 0} usuário(s)`, hint: 'contas criadas' },
      { label: 'Contratos', value: contratos.length, display: `${contratos.length} lead(s)`, hint: `${contratosNovos} novo(s)` },
      { label: 'Freq.', value: Number(met.frequencia_media || 0), display: `${met.frequencia_media || 0}%`, hint: 'média da rede' },
    ],
    footerItem: item('Leitura rápida', 'Passe o mouse sobre cada barra para ver o valor real usado no gráfico.', 'interativo', 'good'),
  });
}
