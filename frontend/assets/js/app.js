import { auth } from './auth.js';
import { router } from './router.js';
import { api, getApiBase } from './api.js';
import './notify.js';
import { connectRealtime, disconnectRealtime } from './realtime.js';
import { renderDashboard } from './dashboard.js';
// Telas carregadas sob demanda: cada modulo so e baixado quando a rota abre
// (o router ja aguarda o handler). Antes, o login baixava o codigo de todos
// os perfis (ex.: admin.js para um professor).
const lazyRender = (load, name) => (...args) => load().then(m => m[name](...args));
const load_notas = () => import('./notas.js');
const renderNotas = lazyRender(load_notas, 'renderNotas');
const load_frequencia = () => import('./frequencia.js');
const renderFrequência = lazyRender(load_frequencia, 'renderFrequência');
const load_comunicados = () => import('./comunicados.js');
const renderAvisos = lazyRender(load_comunicados, 'renderAvisos');
const renderComunicados = lazyRender(load_comunicados, 'renderComunicados');
const load_chat = () => import('./chat.js');
const renderChat = lazyRender(load_chat, 'renderChat');
const load_biblioteca = () => import('./biblioteca.js');
const renderBiblioteca = lazyRender(load_biblioteca, 'renderBiblioteca');
const load_calendario = () => import('./calendario.js');
const renderCalendário = lazyRender(load_calendario, 'renderCalendário');
const load_cronograma = () => import('./cronograma.js');
const renderCronograma = lazyRender(load_cronograma, 'renderCronograma');
const load_ranking = () => import('./ranking.js');
const renderRanking = lazyRender(load_ranking, 'renderRanking');
const load_admin = () => import('./admin.js');
const renderAdmin = lazyRender(load_admin, 'renderAdmin');
const renderAdminEntrada = lazyRender(load_admin, 'renderAdminEntrada');
const load_coordenador = () => import('./coordenador.js');
const renderCoordenador = lazyRender(load_coordenador, 'renderCoordenador');
const renderCriarTurma = lazyRender(load_coordenador, 'renderCriarTurma');
const renderDesignarAluno = lazyRender(load_coordenador, 'renderDesignarAluno');
const renderDiretorProfissionais = lazyRender(load_coordenador, 'renderDiretorProfissionais');
const renderResponsaveisVinculados = lazyRender(load_coordenador, 'renderResponsaveisVinculados');
const load_cantina = () => import('./cantina.js');
const renderCantina = lazyRender(load_cantina, 'renderCantina');
const load_static_pages = () => import('./static-pages.js');
const renderWifi = lazyRender(load_static_pages, 'renderWifi');
const renderEmail = lazyRender(load_static_pages, 'renderEmail');
const renderContatos = lazyRender(load_static_pages, 'renderContatos');
const renderRedesSociais = lazyRender(load_static_pages, 'renderRedesSociais');
const renderManual = lazyRender(load_static_pages, 'renderManual');
const renderSobre = lazyRender(load_static_pages, 'renderSobre');
const renderNoticias = lazyRender(load_static_pages, 'renderNoticias');
const renderFuncoes = lazyRender(load_static_pages, 'renderFuncoes');
const renderPlataformas = lazyRender(load_static_pages, 'renderPlataformas');
const load_laboratorios = () => import('./laboratorios.js');
const renderLaboratorios = lazyRender(load_laboratorios, 'renderLaboratorios');
const load_tarefas = () => import('./tarefas.js');
const renderTarefas = lazyRender(load_tarefas, 'renderTarefas');
const load_mural = () => import('./mural.js');
const renderMural = lazyRender(load_mural, 'renderMural');
const load_reunioes = () => import('./reunioes.js');
const renderReunioes = lazyRender(load_reunioes, 'renderReunioes');
const load_diario = () => import('./diario.js');
const renderDiario = lazyRender(load_diario, 'renderDiario');
const load_documentos = () => import('./documentos.js');
const renderDocumentos = lazyRender(load_documentos, 'renderDocumentos');
const load_risco = () => import('./risco.js');
const renderRisco = lazyRender(load_risco, 'renderRisco');
const load_analytics_dashboard = () => import('./analytics-dashboard.js');
const renderAnalyticsDashboard = lazyRender(load_analytics_dashboard, 'renderAnalyticsDashboard');
const load_cantina_checkout = () => import('./cantina-checkout.js');
const renderCantinaCheckout = lazyRender(load_cantina_checkout, 'renderCantinaCheckout');
const load_academic = () => import('./academic.js');
const renderTurmas = lazyRender(load_academic, 'renderTurmas');
const renderAlunos = lazyRender(load_academic, 'renderAlunos');
const renderCentralPedagogica = lazyRender(load_academic, 'renderCentralPedagogica');
const load_prompt3 = () => import('./prompt3.js');
const renderPrompt3AdminAtualizacoes = lazyRender(load_prompt3, 'renderPrompt3AdminAtualizacoes');
const renderPrompt3AdminSuporte = lazyRender(load_prompt3, 'renderPrompt3AdminSuporte');
const renderPrompt3Atualizacoes = lazyRender(load_prompt3, 'renderPrompt3Atualizacoes');
const renderPrompt3CaixaEntrada = lazyRender(load_prompt3, 'renderPrompt3CaixaEntrada');
const renderPrompt3Saude = lazyRender(load_prompt3, 'renderPrompt3Saude');
const renderPrompt3Suporte = lazyRender(load_prompt3, 'renderPrompt3Suporte');

if (window.atlasReactShellReady) {
  await window.atlasReactShellReady;
}

// â”€â”€ Icon helper (Phosphor Icons) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
const ic = (name) => `<i class="ph ph-${name}"></i>`;

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

function safeExternalUrl(value) {
  const raw = String(value || '').trim();
  if (!raw) return '';
  try {
    const url = new URL(raw, window.location.origin);
    if (!['http:', 'https:'].includes(url.protocol)) return '';
    return url.href;
  } catch {
    return '';
  }
}

function safeIconName(value) {
  return String(value || '').replace(/[^a-z0-9-]/gi, '') || 'link';
}

let deferredPwaPrompt = null;
let lastRouteCacheUserKey = null;
let adminSessionTimer = null;

function currentRouteCacheUserKey() {
  const user = auth.user || {};
  return `${user.id || user.usuario_id || 'anon'}:${user.perfil || 'anon'}:${user.escola_id || 'sem-escola'}`;
}

function syncRouteCacheUser() {
  const key = currentRouteCacheUserKey();
  if (lastRouteCacheUserKey && lastRouteCacheUserKey !== key) {
    router.clearCache?.();
  }
  lastRouteCacheUserKey = key;
}

window.atlasCacheUserKey = currentRouteCacheUserKey;

function clearAdminSessionTimer() {
  if (adminSessionTimer) {
    clearTimeout(adminSessionTimer);
    adminSessionTimer = null;
  }
}

function scheduleAdminSessionExpiry() {
  clearAdminSessionTimer();
  const expiresAt = auth.getAdminSessionExpiresAt?.();
  if (!expiresAt) return;

  const delay = expiresAt - Date.now();
  const expire = () => {
    clearAdminSessionTimer();
    auth.logout()
      .catch(() => {})
      .finally(() => {
        window.dispatchEvent(new CustomEvent('atlas:logout', { detail: 'expired' }));
      });
  };

  if (delay <= 0 || auth.isAdminSessionExpired?.()) {
    expire();
    return;
  }

  adminSessionTimer = setTimeout(expire, delay);
}

window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault();
  deferredPwaPrompt = event;
  const btn = document.getElementById('config-install-pwa');
  if (btn) {
    btn.disabled = false;
    btn.textContent = 'Instalar PWA';
  }
});

window.addEventListener('appinstalled', () => {
  deferredPwaPrompt = null;
  const btn = document.getElementById('config-install-pwa');
  if (btn) {
    btn.disabled = true;
    btn.textContent = 'Instalado';
  }
});

// â”€â”€ Nav definitions by profile â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
function section(label) {
  return { isSection: true, label };
}

const NAV_CONFIG = {
  aluno: [
    section('Geral'),
    { icon: ic('house'),          label: 'Dashboard',  route: 'dashboard' },
    { icon: ic('bell'),          label: 'Avisos',     route: 'avisos' },
    { icon: ic('envelope-simple'), label: 'Caixa de Entrada', route: 'caixa-entrada' },
    section('Acadêmico'),
    { icon: ic('check-square'),  label: 'Frequência', route: 'frequencia' },
    {
      // Item-pai so abre o submenu; aponta para 'notas' porque a tela
      // 'turmas' e exclusiva da equipe/professor.
      icon: ic('users'), label: 'Turmas', route: 'notas',
      sub: [
        { label: 'Notas',    route: 'notas' },
        { label: 'Tarefas',  route: 'tarefas' },
        { label: 'Mural',    route: 'mural' },
      ]
    },
    { icon: ic('trophy'),        label: 'Ranking',    route: 'ranking' },
    section('Serviços'),
    {
      icon: ic('squares-four'), label: 'Recursos', route: 'funcoes',
      sub: [
        { label: 'Biblioteca',  route: 'biblioteca' },
        { label: 'Cantina',     route: 'cantina' },
        { label: 'Cantina - Fazer pedido', route: 'cantina-checkout' },
        { label: 'Documentos',  route: 'documentos' },
      ]
    },
    { icon: ic('heartbeat'),     label: 'Saúde',      route: 'saude' },
    { icon: ic('lifebuoy'),      label: 'Suporte',    route: 'suporte' },
    { icon: ic('calendar'),      label: 'Calendário', route: 'calendario' },
    section('Outros'),
    { icon: ic('squares-four'),  label: 'Plataformas',route: 'plataformas' },
    { icon: ic('newspaper'),     label: 'Notícias',   route: 'noticias' },
  ],
  professor: [
    section('Geral'),
    { icon: ic('house'),          label: 'Dashboard',    route: 'dashboard' },
    { icon: ic('bell'),          label: 'Avisos',       route: 'avisos' },
    { icon: ic('envelope-simple'), label: 'Caixa de Entrada', route: 'caixa-entrada' },
    section('Acadêmico'),
    { icon: ic('check-square'),  label: 'Frequência',   route: 'frequencia' },
    { icon: ic('clipboard-text'), label: 'Justificativas', route: 'justificativas' },
    {
      icon: ic('users'), label: 'Turmas', route: 'turmas',
      sub: [
        { label: 'Lançar Notas',  route: 'notas' },
        { label: 'Tarefas',       route: 'tarefas' },
        { label: 'Mural',         route: 'mural' },
        { label: 'Diário',        route: 'diario' },
      ]
    },
    section('Outros'),
    { icon: ic('calendar-check'), label: 'Reuniões',    route: 'reunioes' },
    { icon: ic('lifebuoy'),       label: 'Suporte',      route: 'suporte' },
    { icon: ic('flask'),          label: 'Laboratórios',route: 'laboratorios' },
    { icon: ic('calendar'),       label: 'Calendário',  route: 'calendario' },
    { icon: ic('megaphone'),      label: 'Comunicados', route: 'comunicados' },
  ],
  coordenador: [
    { icon: ic('bell'),          label: 'Avisos',       route: 'avisos' },
    { icon: ic('envelope-simple'), label: 'Caixa de Entrada', route: 'caixa-entrada' },
    section('Acadêmico'),
    { icon: ic('check-square'),  label: 'Frequência',   route: 'frequencia' },
    {
      icon: ic('users'), label: 'Turmas', route: 'turmas',
      sub: [
        { label: 'Notas',              route: 'notas' },
        { label: 'Fazer justificativa', route: 'fazer-justificativa' },
        { label: 'Criar turma',        route: 'coord-criar-turma' },
      ]
    },
    {
      icon: ic('briefcase'), label: 'Administração', route: 'administracao',
      sub: [
        { label: 'Adicionar profissionais', route: 'diretor-profissionais' },
        { label: 'Log de Justificativas', route: 'justificativas' },
        { label: 'Responsáveis vinculados', route: 'responsaveis-vinculados' },
        { label: 'Designar aluno', route: 'designar-aluno' },
        { label: 'Designar Professor', route: 'coord-professores' },
        { label: 'Cronograma de aula', route: 'cronograma' },
        { label: 'Diário de Classe',   route: 'diario' },
        { label: 'Documentos',         route: 'documentos' },
      ]
    },
    {
      icon: ic('chart-bar'), label: 'Analytics', route: 'risco',
      sub: [
        { label: 'Risco de Reprovação', route: 'risco' },
        { label: 'Painel Geral', route: 'analytics-geral' },
      ]
    },
    section('Comunicação'),
    { icon: ic('megaphone'),     label: 'Comunicados',  route: 'comunicados' },
    { icon: ic('lifebuoy'),      label: 'Suporte',      route: 'suporte' },
    { icon: ic('rocket-launch'), label: 'Atualizações', route: 'atualizacoes' },
    section('Outros'),
    { icon: ic('heartbeat'),     label: 'Saúde',        route: 'saude' },
    { icon: ic('calendar'),      label: 'Calendário',   route: 'calendario' },
    { icon: ic('flask'),         label: 'Laboratórios', route: 'laboratorios' },
  ],
  diretor: [
    { icon: ic('bell'),          label: 'Avisos',       route: 'avisos' },
    { icon: ic('envelope-simple'), label: 'Caixa de Entrada', route: 'caixa-entrada' },
    section('Acadêmico'),
    { icon: ic('check-square'),  label: 'Frequência',   route: 'frequencia' },
    {
      icon: ic('users'), label: 'Turmas', route: 'turmas',
      sub: [
        { label: 'Notas',              route: 'notas' },
        { label: 'Fazer justificativa', route: 'fazer-justificativa' },
        { label: 'Criar turma',        route: 'coord-criar-turma' },
      ]
    },
    {
      icon: ic('briefcase'), label: 'Administração', route: 'administracao',
      sub: [
        { label: 'Log de Justificativas', route: 'justificativas' },
        { label: 'Responsáveis vinculados', route: 'responsaveis-vinculados' },
        { label: 'Designar aluno', route: 'designar-aluno' },
        { label: 'Designar Professor', route: 'coord-professores' },
        { label: 'Cronograma de aula', route: 'cronograma' },
        { label: 'Diário de Classe',   route: 'diario' },
        { label: 'Documentos',         route: 'documentos' },
      ]
    },
    {
      icon: ic('chart-bar'), label: 'Analytics', route: 'risco',
      sub: [
        { label: 'Risco de Reprovação', route: 'risco' },
        { label: 'Painel Geral', route: 'analytics-geral' },
      ]
    },
    section('Comunicação'),
    { icon: ic('megaphone'),     label: 'Comunicados',  route: 'comunicados' },
    { icon: ic('lifebuoy'),      label: 'Suporte',      route: 'suporte' },
    { icon: ic('rocket-launch'), label: 'Atualizações', route: 'atualizacoes' },
    section('Outros'),
    { icon: ic('heartbeat'),     label: 'Saúde',        route: 'saude' },
    { icon: ic('calendar'),      label: 'Calendário',   route: 'calendario' },
    { icon: ic('flask'),         label: 'Reservas',     route: 'laboratorios' },
  ],
  responsavel: [
    section('Geral'),
    { icon: ic('house'),          label: 'Dashboard',     route: 'dashboard' },
    { icon: ic('bell'),          label: 'Avisos',         route: 'avisos' },
    { icon: ic('envelope-simple'), label: 'Caixa de Entrada', route: 'caixa-entrada' },
    section('Acompanhamento'),
    { icon: ic('check-square'),  label: 'Frequência',     route: 'frequencia' },
    {
      icon: ic('student'), label: 'Acompanhamento', route: 'notas',
      sub: [
        { label: 'Notas',          route: 'notas' },
        { label: 'Justificativas', route: 'justificativas' },
        { label: 'Tarefas',        route: 'tarefas' },
      ]
    },
    { icon: ic('calendar-check'), label: 'Reuniões',      route: 'reunioes' },
    { icon: ic('file-text'),      label: 'Documentos',    route: 'documentos' },
    section('Serviços'),
    { icon: ic('heartbeat'),      label: 'Saúde',         route: 'saude' },
    { icon: ic('lifebuoy'),       label: 'Suporte',       route: 'suporte' },
    { icon: ic('megaphone'),      label: 'Comunicados',   route: 'comunicados' },
    {
      icon: ic('squares-four'), label: 'Recursos', route: 'funcoes',
      sub: [
        { label: 'Biblioteca', route: 'biblioteca' },
        { label: 'Cantina',    route: 'cantina' },
        { label: 'Cantina - Fazer pedido', route: 'cantina-checkout' },
      ]
    },
  ],
  admin: [
    section('Geral'),
    { icon: ic('house'),          label: 'Dashboard Global', route: 'dashboard' },
    { icon: ic('envelope-simple'), label: 'Caixa de Entrada', route: 'caixa-entrada' },
    section('Gestão'),
    { icon: ic('buildings'),      label: 'Gestão de Escolas', route: 'sa-escolas' },
    { icon: ic('users-three'),    label: 'Gestão de Usuários', route: 'sa-usuarios' },
    { icon: ic('currency-dollar'), label: 'Financeiro', route: 'sa-financeiro' },
    { icon: ic('handshake'),      label: 'Contratos', route: 'sa-contratos' },
    { icon: ic('stack'),          label: 'Gestão de Planos', route: 'sa-planos' },
    section('Comunicação e suporte'),
    { icon: ic('lifebuoy'),       label: 'Suporte', route: 'sa-suporte' },
    { icon: ic('megaphone'),      label: 'Comunicação Global', route: 'sa-comunicacao' },
    section('Operação e segurança'),
    { icon: ic('chart-bar'),      label: 'Analytics Educacional', route: 'sa-analytics' },
    { icon: ic('puzzle-piece'),   label: 'Gestão de Módulos', route: 'sa-modulos' },
    { icon: ic('flag'),           label: 'Feature Flags', route: 'sa-flags' },
    { icon: ic('list-bullets'),   label: 'Segurança e Auditoria', route: 'sa-auditoria' },
    { icon: ic('shield-check'),   label: 'MFA Diretores', route: 'sa-mfa-diretores' },
    { icon: ic('cpu'),            label: 'Monitoramento Técnico', route: 'sa-sistema' },
    { icon: ic('database'),       label: 'Backups', route: 'sa-backups' },
    { icon: ic('qr-code'),        label: 'Pix das Cantinas', route: 'sa-cantina-pix' },
    { icon: ic('rocket-launch'),  label: 'Central de Atualizações', route: 'sa-atualizacoes' },
    { icon: ic('headset'),        label: 'Modo Suporte', route: 'sa-modo-suporte' },
  ],
};

function getProfileNav(perfil) {
  const items = NAV_CONFIG[perfil] || NAV_CONFIG['aluno'];

  if (perfil === 'coordenador') {
    return [
      section('Geral'),
      { icon: ic('house'), label: 'Dashboard', route: 'dashboard' },
      { icon: ic('student'), label: 'Alunos', route: 'alunos' },
      { icon: ic('warning-circle'), label: 'Central Pedagógica', route: 'central-pedagogica' },
      { icon: ic('books'), label: 'Biblioteca', route: 'biblioteca' },
      { icon: ic('wallet'), label: 'Cantina / Comprovantes', route: 'cantina' },
      { icon: ic('shopping-cart'), label: 'Cantina - Pedidos', route: 'cantina-checkout' },
      { icon: ic('chart-line-up'), label: 'Painel Geral', route: 'analytics-geral' },
      ...items
        .filter(item => item.route !== 'risco')
        .map(item => item.sub
          ? {
              ...item,
              sub: item.sub.filter(s => !['coord-criar-turma', 'diretor-profissionais', 'designar-aluno', 'coord-professores'].includes(s.route)),
            }
          : item
        )
        .filter(item => !item.sub || item.sub.length),
    ];
  }

  if (perfil === 'diretor') {
    return [
      section('Geral'),
      { icon: ic('house'), label: 'Dashboard', route: 'dashboard' },
      { icon: ic('student'), label: 'Alunos', route: 'alunos' },
      { icon: ic('warning-circle'), label: 'Central Pedagógica', route: 'central-pedagogica' },
      { icon: ic('books'), label: 'Biblioteca', route: 'biblioteca' },
      { icon: ic('wallet'), label: 'Cantina / Comprovantes', route: 'cantina' },
      { icon: ic('shopping-cart'), label: 'Cantina - Pedidos', route: 'cantina-checkout' },
      { icon: ic('users-three'), label: 'Gestão de Pessoas', route: 'diretor-profissionais' },
      { icon: ic('gear-six'), label: 'Configurações da Escola', route: 'escola-config' },
      { icon: ic('chart-bar'), label: 'Relatórios Executivos', route: 'risco' },
      { icon: ic('chart-line-up'), label: 'Painel Geral', route: 'analytics-geral' },
      ...items
        .filter(item => item.route !== 'risco')
        .filter(item => item.route !== 'laboratorios')
        .map(item => item.sub
          ? {
              ...item,
              sub: item.sub.filter(s => s.route !== 'diretor-profissionais'),
            }
          : item
        ),
    ];
  }

  return items;
}

// â”€â”€ Register all routes â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
function collectNavRoutes(items = [], target = new Set()) {
  items.forEach(item => {
    if (item.route) target.add(item.route);
    (item.sub || []).forEach(sub => {
      if (sub.route) target.add(sub.route);
    });
  });
  return target;
}

function getAllowedRoutes(perfil = auth.getPerfil()) {
  const allowed = collectNavRoutes(getProfileNav(perfil));
  [
    'dashboard', 'manual', 'sobre', 'email', 'wifi', 'contatos', 'redes-sociais',
    'calendario', 'cronograma',
  ].forEach(route => allowed.add(route));

  if (['aluno', 'responsavel'].includes(perfil)) {
    ['notas', 'tarefas', 'ranking'].forEach(route => allowed.add(route));
  }

  if (perfil === 'aluno') {
    allowed.add('comunicados');
  }

  if (['professor', 'coordenador', 'diretor', 'admin'].includes(perfil)) {
    allowed.add('ranking');
  }

  if (perfil === 'admin') {
    // Admin global nao pertence a uma escola: a API nega calendario e
    // cronograma escolares (403), entao esses atalhos nao sao oferecidos.
    ['calendario', 'cronograma'].forEach(route => allowed.delete(route));
    [
      'admin-entrada', 'sa-dashboard', 'sa-escolas', 'sa-usuarios', 'sa-auditoria',
      'sa-sistema', 'sa-financeiro', 'sa-contratos', 'sa-planos', 'sa-suporte',
      'sa-comunicacao', 'sa-analytics', 'sa-modulos', 'sa-flags', 'sa-backups',
      'sa-mfa-diretores', 'sa-cantina-pix', 'sa-atualizacoes', 'sa-configuracoes', 'sa-modo-suporte',
    ].forEach(route => allowed.add(route));
  }

  return allowed;
}

function canAccessRoute(route, perfil = auth.getPerfil()) {
  if (auth.isAccessBlocked()) return false;
  if (!route) return true;
  return getAllowedRoutes(perfil).has(route);
}

function renderBlockedRoute(route) {
  const page = document.getElementById('page-content');
  if (!page) return renderAccessGate();
  page.innerHTML = `
    <div class="card">
      <div class="section-title">ACESSO INDISPONIVEL</div>
      <p style="color:var(--text-light);line-height:1.6;margin:0">
        Esta área não está liberada para o perfil atual.
      </p>
    </div>`;
  document.querySelectorAll('.nav-item, .nav-subitem, .quick-btn').forEach(el => {
    el.classList.toggle('active', el.dataset.route === route);
  });
}

function registerRoutes() {
  router.register('dashboard', renderDashboard);
  router.register('avisos', renderAvisos);
  router.register('comunicados', renderComunicados);
  router.register('notas', renderNotas);
  router.register('boletim', renderNotas);
  router.register('frequencia', renderFrequência);
  router.register('justificativas', renderFrequência);
  router.register('fazer-justificativa', renderFrequência);
  router.register('responsaveis-vinculados', renderResponsaveisVinculados);
  router.register('alunos', renderAlunos);
  router.register('central-pedagogica', renderCentralPedagogica);
  router.register('designar-aluno', renderDesignarAluno);
  router.register('diretor-profissionais', renderDiretorProfissionais);
  router.register('chat', renderChat);
  router.register('biblioteca', renderBiblioteca);
  router.register('cantina', renderCantina);
  router.register('calendario', renderCalendário);
  router.register('cronograma', renderCronograma);
  router.register('ranking', renderRanking);
  router.register('laboratorios', renderLaboratorios);
  router.register('wifi', renderWifi);
  router.register('email', renderEmail);
  router.register('contatos', renderContatos);
  router.register('redes-sociais', renderRedesSociais);
  router.register('manual', renderManual);
  router.register('sobre', renderSobre);
  router.register('noticias', renderNoticias);
  router.register('funcoes', renderFuncoes);
  router.register('plataformas', renderPlataformas);
  router.register('saude', renderPrompt3Saude);
  router.register('suporte', renderPrompt3Suporte);
  router.register('atualizacoes', renderPrompt3Atualizacoes);
  router.register('caixa-entrada', renderPrompt3CaixaEntrada);
  // Admin da plataforma - painel multi-escola
  router.register('admin-entrada', renderAdminEntrada);
  router.register('sa-dashboard', () => renderAdmin('sa-dashboard'));
  router.register('sa-escolas',   () => renderAdmin('sa-escolas'));
  router.register('sa-usuarios',  () => renderAdmin('sa-usuarios'));
  router.register('sa-auditoria', () => renderAdmin('sa-auditoria'));
  router.register('sa-sistema',   () => renderAdmin('sa-sistema'));
  ['financeiro', 'contratos', 'planos', 'suporte', 'comunicacao', 'analytics', 'modulos', 'flags', 'backups', 'mfa-diretores', 'cantina-pix', 'atualizacoes', 'configuracoes', 'modo-suporte']
    .forEach(name => router.register(`sa-${name}`, () => renderAdmin(`sa-${name}`)));
  router.register('turmas', renderTurmas);
  router.register('turmas-lista', renderTurmas);
  router.register('coord-professores', renderCoordenador);
  router.register('coord-criar-turma', renderCriarTurma);
  router.register('tarefas', renderTarefas);
  router.register('mural', renderMural);
  router.register('reunioes', renderReunioes);
  router.register('diario', renderDiario);
  router.register('diario-relatorio', renderDiario);
  router.register('documentos', renderDocumentos);
  router.register('risco', renderRisco);
  router.register('analytics-geral', renderAnalyticsDashboard);
  router.register('cantina-checkout', renderCantinaCheckout);
  router.register('escola-config', renderEscolaConfig);
}

// â”€â”€ Build sidebar nav â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
function buildNav(perfil) {
  const items = getProfileNav(perfil);
  const container = document.getElementById('nav-items');
  if (!container) return;
  if (auth.isAccessBlocked()) {
    container.innerHTML = '';
    return;
  }

  container.innerHTML = '';
  items.forEach(item => {
    if (item.isSection) {
      const label = document.createElement('div');
      label.className = 'nav-section-label';
      label.textContent = item.label;
      container.appendChild(label);
      return;
    }

    const el = document.createElement('div');
    el.className = 'nav-item';
    el.dataset.route = item.route;
    el.dataset.label = item.label;   // para o tooltip quando recolhido

    if (item.sub) {
      el.classList.add('nav-group');
      el.setAttribute('role', 'button');
      el.setAttribute('tabindex', '0');
      el.setAttribute('aria-expanded', 'false');
      el.setAttribute('title', `${item.label}: abrir opções`);
      el.innerHTML = `
        <span class="nav-icon">${item.icon}</span>
        <span class="nav-label">${item.label}</span>
        <span class="nav-arrow"><i class="ph ph-caret-down" style="font-size:12px"></i></span>`;

      const sub = document.createElement('div');
      sub.className = 'nav-submenu';
      const subItems = item.sub || [];

      subItems.forEach(s => {
        const si = document.createElement('div');
        si.className = 'nav-subitem';
        si.dataset.route = s.route;
        si.textContent = s.label;
        si.addEventListener('click', (e) => {
          e.stopPropagation();
          router.navigate(s.route);
          window.atlasCloseMobileSidebar?.();
        });
        sub.appendChild(si);
      });

      const toggleGroup = () => {
        // Se sidebar recolhida, apenas navega para a primeira sub-rota
        const sidebar = document.getElementById('sidebar');
        if (sidebar?.classList.contains('collapsed')) {
          router.navigate(subItems[0].route);
          window.atlasCloseMobileSidebar?.();
          return;
        }
        el.classList.toggle('open');
        sub.classList.toggle('open');
        el.setAttribute('aria-expanded', sub.classList.contains('open') ? 'true' : 'false');
      };

      el.addEventListener('click', toggleGroup);
      el.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          toggleGroup();
        }
      });

      container.appendChild(el);
      container.appendChild(sub);
    } else {
      const badgeMarkup = item.route === 'caixa-entrada'
        ? `<span class="notif-badge" id="nav-notif-badge" style="display:none;margin-left:auto;position:static;min-width:20px;height:20px">0</span>`
        : '';
      el.innerHTML = `<span class="nav-icon">${item.icon}</span><span class="nav-label">${item.label}</span>${badgeMarkup}`;
      el.addEventListener('click', () => {
        router.navigate(item.route);
        window.atlasCloseMobileSidebar?.();
      });
      container.appendChild(el);
    }
  });
}

// â”€â”€ Notifications â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
let notificationsTimer = null;

async function loadNotifications() {
  try {
    const data = await api.comunicados.notificacoes();
    const badge = document.getElementById('notif-badge');
    const navBadge = document.getElementById('nav-notif-badge');
    if (badge) {
      badge.textContent = data.nao_lidas;
      badge.style.display = data.nao_lidas > 0 ? 'flex' : 'none';
    }
    if (navBadge) {
      navBadge.textContent = data.nao_lidas;
      navBadge.style.display = data.nao_lidas > 0 ? 'flex' : 'none';
    }
  } catch {}
}

// â”€â”€ Init â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
async function init() {
  if (window.__ATLAS_APP_INITIALIZED__) return;
  window.__ATLAS_APP_INITIALIZED__ = true;
  registerRoutes();
  setupAtlasIntroOnce();
  // Backend no plano free do Render dorme apos ~15 min sem uso e leva dezenas
  // de segundos para acordar. Dispara um ping leve ja na abertura, para ele ir
  // acordando enquanto a pessoa digita e-mail e senha.
  try { fetch(`${getApiBase()}/health`, { cache: 'no-store', credentials: 'omit' }).catch(() => {}); } catch {}

  // Login form
  const authCarousel = document.getElementById('auth-carousel');
  const authLoginBtn = document.getElementById('btn-auth-login');
  const authCadastroBtn = document.getElementById('btn-auth-cadastro');
  const loginBtn = document.getElementById('btn-login-submit');
  const googleBtn = document.getElementById('btn-google-login');
  const googleCadastroBtn = document.getElementById('btn-google-cadastro');
  const emailIn = document.getElementById('login-email');
  const senhaIn = document.getElementById('login-senha');
  const loginPassToggle = document.getElementById('btn-toggle-pass');
  const lembrarIn = document.getElementById('login-lembrar');
  const errorDiv = document.getElementById('login-error');
  const cadastroBtn = document.getElementById('btn-cadastro-submit');
  const cadastroNomeIn = document.getElementById('cadastro-nome');
  const cadastroEmailIn = document.getElementById('cadastro-email');
  const cadastroPerfilIn = document.getElementById('cadastro-perfil');
  const cadastroTokenWrap = document.getElementById('cadastro-token-wrap');
  const cadastroTokenIn = document.getElementById('cadastro-token');
  const cadastroSenhaIn = document.getElementById('cadastro-senha');
  const cadastroPassToggle = document.getElementById('btn-toggle-cadastro-pass');
  const cadastroLembrarIn = document.getElementById('cadastro-lembrar');
  const cadastroErrorDiv = document.getElementById('cadastro-error');

  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const showAuthError = (el, msg, field) => {
    if (!el) return;
    el.textContent = msg;
    el.classList.add('visible');
    field?.focus();
  };
  // Traduz mensagens cruas do backend para algo que o usuario entenda.
  const friendlyAuthError = (msg, fallback) => {
    const m = String(msg || '').trim();
    if (!m) return fallback;
    if (/^e-?mail inv[aá]lido\.?$/i.test(m)) return 'E-mail inválido. Confira o endereço digitado.';
    if (/^usuario_inativo$/i.test(m)) return 'Sua conta está desativada. Procure a secretaria da escola.';
    return m;
  };

  const setAuthMode = (mode) => {
    const isCadastro = mode === 'cadastro';
    authCarousel?.classList.toggle('show-register', isCadastro);
    errorDiv?.classList.remove('visible');
    cadastroErrorDiv?.classList.remove('visible');
  };

  authCadastroBtn?.addEventListener('click', () => setAuthMode('cadastro'));
  authLoginBtn?.addEventListener('click', () => setAuthMode('login'));
  initCookieConsent();
  loginPassToggle?.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!senhaIn) return;
    senhaIn.type = senhaIn.type === 'password' ? 'text' : 'password';
    loginPassToggle.setAttribute('aria-label', senhaIn.type === 'password' ? 'Mostrar senha' : 'Ocultar senha');
    loginPassToggle.innerHTML = senhaIn.type === 'password'
      ? '<i class="ph ph-eye" aria-hidden="true"></i>'
      : '<i class="ph ph-eye-slash" aria-hidden="true"></i>';
  }, true);
  cadastroPassToggle?.addEventListener('click', () => {
    if (!cadastroSenhaIn) return;
    cadastroSenhaIn.type = cadastroSenhaIn.type === 'password' ? 'text' : 'password';
    cadastroPassToggle.setAttribute('aria-label', cadastroSenhaIn.type === 'password' ? 'Mostrar senha' : 'Ocultar senha');
    cadastroPassToggle.innerHTML = cadastroSenhaIn.type === 'password'
      ? '<i class="ph ph-eye" aria-hidden="true"></i>'
      : '<i class="ph ph-eye-slash" aria-hidden="true"></i>';
  });
  const cadastroDomains = document.getElementById('cadastro-domains');
  cadastroPerfilIn?.addEventListener('change', () => {
    const isResponsavel = cadastroPerfilIn.value === 'responsavel';
    if (cadastroDomains) {
      cadastroDomains.textContent = isResponsavel
        ? 'Responsáveis podem usar qualquer e-mail pessoal.'
        : 'Use seu e-mail @escola.pr.gov.br';
    }
    if (cadastroEmailIn) cadastroEmailIn.placeholder = isResponsavel ? 'seu@email.com' : 'nome@escola.pr.gov.br';
    const cadLabel = document.getElementById('cadastro-email-label');
    if (cadLabel) cadLabel.textContent = isResponsavel ? 'E-mail' : 'E-mail institucional';
    const cadSub = document.getElementById('cadastro-subtitle');
    if (cadSub) cadSub.textContent = isResponsavel ? 'Cadastre-se com seu e-mail pessoal' : 'Cadastre-se com seu e-mail da escola';
    if (cadastroTokenWrap) cadastroTokenWrap.style.display = isResponsavel ? 'flex' : 'none';
    if (!isResponsavel && cadastroTokenIn) cadastroTokenIn.value = '';
  });
  cadastroTokenIn?.addEventListener('input', (e) => {
    const raw = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').replace(/^ATL/, '');
    const body = raw.slice(0, 8);
    e.target.value = `ATL-${body.slice(0, 4)}${body.length > 4 ? '-' + body.slice(4) : ''}`.replace(/-$/, '');
  });

  const googleResult = consumeGoogleLoginResult();
  if (googleResult?.mfa_required) _clearPendingLocalSession();
  const shouldShowAppFromGoogle = !!googleResult?.ok && !googleResult?.mfa_required;
  if (googleResult?.error && errorDiv) {
    errorDiv.textContent = googleResult.error;
    errorDiv.classList.add('visible');
  }

  const googleError = sessionStorage.getItem('atlas_google_error');
  if (googleError && errorDiv) {
    sessionStorage.removeItem('atlas_google_error');
    errorDiv.textContent = googleError;
    errorDiv.classList.add('visible');
  }

  // Detect password reset link (#atlas_reset=<token>) — handle before auto-login check
  const _resetHash = window.location.hash;
  if (_resetHash.startsWith('#atlas_reset=')) {
    const _resetToken = decodeURIComponent(_resetHash.slice('#atlas_reset='.length));
    history.replaceState(null, '', window.location.pathname + window.location.search);
    _showPasswordResetConfirmForm(_resetToken);
  }

  // Detect magic link (#atlas_magic=<token>) — never consumed automatically (only on button click)
  if (_resetHash.startsWith('#atlas_magic=')) {
    const _magicToken = decodeURIComponent(_resetHash.slice('#atlas_magic='.length));
    history.replaceState(null, '', window.location.pathname + window.location.search);
    _showMagicLinkConfirmStep(_magicToken);
  }

  document.getElementById('btn-forgot-password')?.addEventListener('click', (e) => {
    e.preventDefault();
    _showPasswordResetRequestForm();
  });

  document.getElementById('btn-magic-link')?.addEventListener('click', (e) => {
    e.preventDefault();
    _showMagicLinkRequestForm();
  });

  const resetGoogleButtons = () => {
    if (googleBtn) {
      googleBtn.disabled = false;
      const label = googleBtn.querySelector('span:last-child');
      if (label) label.textContent = 'Entrar com Google';
    }
    if (googleCadastroBtn) {
      googleCadastroBtn.disabled = false;
      const label = googleCadastroBtn.querySelector('span:last-child');
      if (label) label.textContent = 'Cadastrar com Google';
    }
  };

  window.addEventListener('pageshow', resetGoogleButtons);
  window.addEventListener('focus', resetGoogleButtons);

  loginBtn?.addEventListener('click', async () => {
    errorDiv.classList.remove('visible');
    const emailVal = emailIn.value.trim();
    if (!emailVal) return showAuthError(errorDiv, 'Informe seu e-mail.', emailIn);
    if (!EMAIL_RE.test(emailVal)) return showAuthError(errorDiv, 'E-mail inválido. Confira o endereço digitado.', emailIn);
    if (!senhaIn.value) return showAuthError(errorDiv, 'Informe sua senha.', senhaIn);
    loginBtn.disabled = true;
    const loginSteps = ['Validando acesso...', 'Carregando perfil...', 'Preparando painel...'];
    let loginStepIndex = 0;
    loginBtn.textContent = loginSteps[loginStepIndex];
    const loginFeedbackTimer = setInterval(() => {
      loginStepIndex = Math.min(loginStepIndex + 1, loginSteps.length - 1);
      loginBtn.textContent = loginSteps[loginStepIndex];
    }, 1500);
    errorDiv.classList.remove('visible');
    try {
      const loginData = await auth.login(emailIn.value.trim(), senhaIn.value, lembrarIn?.checked);

      if (loginData?.mfa_required) {
        _clearPendingLocalSession();
        if (loginData.mfa_setup_required) _showMfaSetupStep();
        else _showMfaStep();
        return;
      }

      let meFromLogin = normalizeUserPayload(loginData || {});

      // Confirma /me quando possível. Se /me falhar, o login ainda continua usando o retorno do /login.
      try {
        const freshMe = await api.auth.me();
        meFromLogin = normalizeUserPayload(freshMe || meFromLogin);
        auth.updateFromMe(meFromLogin);
      } catch {}

      await showApp(meFromLogin);
    } catch (e) {
      errorDiv.textContent = friendlyAuthError(e.message, 'Não foi possível entrar. Tente novamente.');
      errorDiv.classList.add('visible');
    } finally {
      clearInterval(loginFeedbackTimer);
      loginBtn.disabled = false;
      loginBtn.textContent = 'Entrar';
    }
  });

  function _clearPendingLocalSession() {
    localStorage.removeItem('atlas_user');
    sessionStorage.removeItem('atlas_user');
    auth.user = null;
  }

  function _handleExpiredMfaSession(e, errEl) {
    if (e?.status !== 401) return false;
    api.auth.mfa.clearPendingToken();
    _clearPendingLocalSession();
    if (errEl) {
      errEl.textContent = e.message || 'Sessao MFA expirada. Faca login novamente.';
      errEl.classList.add('visible');
    }
    setTimeout(() => window.location.reload(), 900);
    return true;
  }

  async function _finishMfaLogin(result, options = {}) {
    let me = normalizeUserPayload(result || {});
    if (result?.mfa_required || !me.perfil || !(me.id || me.usuario_id)) {
      _clearPendingLocalSession();
      throw new Error('Codigo validado, mas a sessao nao retornou usuario valido. Faca login novamente.');
    }
    api.auth.mfa.clearPendingToken();
    auth.storeSession(me, !!options.lembrar);
    try {
      const freshMe = await api.auth.me();
      me = normalizeUserPayload(freshMe || me);
      auth.storeSession(me, !!options.lembrar);
    } catch {
      throw new Error('Codigo validado, mas a sessao definitiva nao foi confirmada. Faca login novamente.');
    }
    try {
      await showApp(me);
    } catch (e) {
      forceAppVisible();
      const page = document.getElementById('page-content');
      if (page) {
        page.innerHTML = `<div class="card"><h2>Login concluído</h2><p>O painel abriu em modo seguro porque ocorreu um erro na tela inicial: ${e?.message || e}</p></div>`;
      }
    }
  }

  async function _showMfaSetupStep() {
    const panel = document.querySelector('#auth-carousel .auth-carousel-track .login-form-box.auth-panel');
    if (!panel) return;
    panel.innerHTML = `
      <div class="login-form-header">
        <h2>Configurar verificacao em dois fatores</h2>
        <p>Configure seu aplicativo autenticador para concluir o acesso</p>
      </div>
      <div id="mfa-setup-error" class="login-error"></div>
      <button class="btn-login" id="mfa-setup-start">Iniciar configuração</button>
    `;

    const err = document.getElementById('mfa-setup-error');
    const startBtn = document.getElementById('mfa-setup-start');

    function _showBackupCodesBeforeLogin(result) {
      const codes = Array.isArray(result?.backup_codes) ? result.backup_codes : [];
      if (!codes.length) return false;

      panel.innerHTML = `
        <div class="login-form-header">
          <h2>Guarde seus codigos de recuperacao</h2>
          <p>Use estes codigos se perder acesso ao aplicativo autenticador</p>
        </div>
        <div class="form-group">
          <label for="mfa-backup-codes-output">Codigos de recuperacao</label>
          <textarea id="mfa-backup-codes-output" readonly rows="8" style="resize:none;font-family:monospace"></textarea>
        </div>
        <button class="btn-login" id="mfa-copy-backup-codes">Copiar codigos</button>
        <button class="btn-login" id="mfa-continue-after-backup" style="margin-top:10px">Ja guardei, entrar</button>
      `;

      const output = document.getElementById('mfa-backup-codes-output');
      const copyBtn = document.getElementById('mfa-copy-backup-codes');
      const continueBtn = document.getElementById('mfa-continue-after-backup');
      const backupErr = document.createElement('div');
      backupErr.className = 'login-error';
      continueBtn?.before(backupErr);
      if (output) output.value = codes.join('\n');
      copyBtn?.addEventListener('click', async () => {
        output?.select();
        try { await navigator.clipboard?.writeText(codes.join('\n')); } catch {}
        copyBtn.textContent = 'Codigos copiados';
      });
      continueBtn?.addEventListener('click', async () => {
        continueBtn.disabled = true;
        continueBtn.textContent = 'Entrando...';
        backupErr.classList.remove('visible');
        try {
          if (result?.mfa_email_required) { _showEmailOtpStep(); return; }
          await _finishMfaLogin(result, { lembrar: !!lembrarIn?.checked || !!googleResult?.mfa_required });
        } catch (e) {
          backupErr.textContent = e.message || 'Nao foi possivel iniciar a sessao. Faca login novamente.';
          backupErr.classList.add('visible');
          continueBtn.disabled = false;
          continueBtn.textContent = 'Ja guardei, entrar';
        }
      });
      output?.focus();
      return true;
    }

    async function _startSetup() {
      startBtn.disabled = true;
      startBtn.textContent = 'Preparando...';
      err.classList.remove('visible');
      try {
        const setup = await api.auth.mfa.setup();
        panel.innerHTML = `
          <div class="login-form-header">
            <h2>Configurar verificacao em dois fatores</h2>
            <p>Adicione esta chave no seu aplicativo autenticador e informe o codigo gerado</p>
          </div>
          <div class="form-group">
            <label for="mfa-setup-secret">Chave de configuração</label>
            <input type="text" id="mfa-setup-secret" readonly>
          </div>
          <div class="form-group">
            <label for="mfa-setup-uri">URI do autenticador</label>
            <input type="text" id="mfa-setup-uri" readonly>
          </div>
          <div class="form-group">
            <label for="mfa-setup-code">Codigo de verificacao</label>
            <input type="text" id="mfa-setup-code" placeholder="000000" maxlength="6" inputmode="numeric" autocomplete="one-time-code" style="font-size:22px;letter-spacing:6px;text-align:center">
          </div>
          <div id="mfa-setup-confirm-error" class="login-error"></div>
          <button class="btn-login" id="mfa-setup-confirm">Confirmar e entrar</button>
        `;
        const codeInput = document.getElementById('mfa-setup-code');
        const confirmBtn = document.getElementById('mfa-setup-confirm');
        const confirmErr = document.getElementById('mfa-setup-confirm-error');
        const secretInput = document.getElementById('mfa-setup-secret');
        const uriInput = document.getElementById('mfa-setup-uri');
        if (secretInput) secretInput.value = setup.secret || '';
        if (uriInput) uriInput.value = setup.uri || '';
        codeInput?.focus();

        async function _confirmSetup() {
          confirmBtn.disabled = true;
          confirmBtn.textContent = 'Confirmando...';
          confirmErr.classList.remove('visible');
          try {
            const result = await api.auth.mfa.confirm(codeInput.value.trim());
            if (_showBackupCodesBeforeLogin(result)) return;
            await _finishMfaLogin(result, { lembrar: !!lembrarIn?.checked || !!googleResult?.mfa_required });
          } catch (e) {
            if (_handleExpiredMfaSession(e, confirmErr)) return;
            confirmErr.textContent = e.message || 'Codigo incorreto.';
            confirmErr.classList.add('visible');
            confirmBtn.disabled = false;
            confirmBtn.textContent = 'Confirmar e entrar';
            codeInput.value = '';
            codeInput.focus();
          }
        }

        confirmBtn?.addEventListener('click', _confirmSetup);
        codeInput?.addEventListener('keydown', (e) => { if (e.key === 'Enter') _confirmSetup(); });
      } catch (e) {
        if (_handleExpiredMfaSession(e, err)) return;
        err.textContent = e.message || 'Não foi possível iniciar a configuração do MFA.';
        err.classList.add('visible');
        startBtn.disabled = false;
        startBtn.textContent = 'Iniciar configuração';
      }
    }

    startBtn?.addEventListener('click', _startSetup);
    _startSetup();
  }

  function _showMfaStep() {
    const panel = document.querySelector('#auth-carousel .auth-carousel-track .login-form-box.auth-panel');
    if (!panel) return;
    panel.innerHTML = `
      <div class="login-form-header">
        <h2>Verificacao em dois fatores</h2>
        <p>Digite o codigo de 6 digitos do seu autenticador</p>
      </div>
      <div class="form-group">
        <label for="mfa-totp-input">Codigo de verificacao</label>
        <input type="text" id="mfa-totp-input" placeholder="000000" maxlength="6" inputmode="numeric" autocomplete="one-time-code" style="font-size:22px;letter-spacing:6px;text-align:center">
      </div>
      <div id="mfa-totp-error" class="login-error"></div>
      <button class="btn-login" id="mfa-totp-submit">Verificar</button>
      <p class="login-lgpd" style="text-align:center;margin-top:14px">
        <a href="#" id="mfa-use-backup-link">Usar codigo de recuperacao</a>
      </p>
    `;
    const input = document.getElementById('mfa-totp-input');
    const btn = document.getElementById('mfa-totp-submit');
    const err = document.getElementById('mfa-totp-error');
    input?.focus();
    async function _submitMfa() {
      if (btn?.disabled) return;
      btn.disabled = true;
      btn.textContent = 'Verificando...';
      err.classList.remove('visible');
      try {
        const result = await api.auth.mfa.verify(input.value.trim());
        if (result?.mfa_email_required) { _showEmailOtpStep(); return; }
        await _finishMfaLogin(result, { lembrar: !!lembrarIn?.checked || !!googleResult?.mfa_required });
      } catch (e) {
        if (_handleExpiredMfaSession(e, err)) return;
        err.textContent = e.message || 'Codigo incorreto ou sessao nao criada. Faca login novamente.';
        err.classList.add('visible');
        btn.disabled = false;
        btn.textContent = 'Verificar';
        input.value = '';
        input.focus();
      }
    }
    btn?.addEventListener('click', _submitMfa);
    input?.addEventListener('keydown', (e) => { if (e.key === 'Enter') _submitMfa(); });
    document.getElementById('mfa-use-backup-link')?.addEventListener('click', (e) => { e.preventDefault(); _showBackupCodeStep(); });
  }

  function _showEmailOtpStep() {
    const panel = document.querySelector('#auth-carousel .auth-carousel-track .login-form-box.auth-panel');
    if (!panel) return;
    panel.innerHTML = `
      <div class="login-form-header">
        <h2>Verificacao adicional por e-mail</h2>
        <p>Enviamos um codigo de 6 digitos para o seu e-mail cadastrado</p>
      </div>
      <div class="form-group">
        <label for="mfa-email-input">Codigo recebido por e-mail</label>
        <input type="text" id="mfa-email-input" placeholder="000000" maxlength="6" inputmode="numeric" autocomplete="one-time-code" style="font-size:22px;letter-spacing:6px;text-align:center">
      </div>
      <div id="mfa-email-error" class="login-error"></div>
      <button class="btn-login" id="mfa-email-submit">Verificar</button>
      <p class="login-lgpd" style="text-align:center;margin-top:14px">
        <a href="#" id="mfa-email-resend-link">Reenviar codigo</a>
      </p>
    `;
    const input = document.getElementById('mfa-email-input');
    const btn = document.getElementById('mfa-email-submit');
    const err = document.getElementById('mfa-email-error');
    input?.focus();
    async function _submitEmailOtp() {
      if (btn?.disabled) return;
      btn.disabled = true;
      btn.textContent = 'Verificando...';
      err.classList.remove('visible');
      try {
        const result = await api.auth.mfa.emailVerify(input.value.trim());
        await _finishMfaLogin(result, { lembrar: !!lembrarIn?.checked || !!googleResult?.mfa_required });
      } catch (e) {
        if (_handleExpiredMfaSession(e, err)) return;
        err.textContent = e.message || 'Codigo incorreto ou expirado.';
        err.classList.add('visible');
        btn.disabled = false;
        btn.textContent = 'Verificar';
        input.value = '';
        input.focus();
      }
    }
    btn?.addEventListener('click', _submitEmailOtp);
    input?.addEventListener('keydown', (e) => { if (e.key === 'Enter') _submitEmailOtp(); });
    document.getElementById('mfa-email-resend-link')?.addEventListener('click', async (e) => {
      e.preventDefault();
      err.classList.remove('visible');
      try {
        await api.auth.mfa.emailResend();
        err.textContent = 'Codigo reenviado.';
        err.classList.add('visible');
      } catch (e2) {
        if (_handleExpiredMfaSession(e2, err)) return;
        err.textContent = e2.message || 'Nao foi possivel reenviar o codigo agora.';
        err.classList.add('visible');
      }
    });
  }

  function _showBackupCodeStep() {
    const panel = document.querySelector('#auth-carousel .auth-carousel-track .login-form-box.auth-panel');
    if (!panel) return;
    panel.innerHTML = `
      <div class="login-form-header">
        <h2>Codigo de recuperacao</h2>
        <p>Use um dos seus 8 codigos de backup</p>
      </div>
      <div class="form-group">
        <label for="mfa-backup-input">Codigo de recuperacao</label>
        <input type="text" id="mfa-backup-input" placeholder="XXXXX-XXXXX" maxlength="11" style="text-transform:uppercase;font-size:18px;letter-spacing:3px;text-align:center">
      </div>
      <div id="mfa-backup-error" class="login-error"></div>
      <button class="btn-login" id="mfa-backup-submit">Usar codigo</button>
    `;
    const input = document.getElementById('mfa-backup-input');
    const btn = document.getElementById('mfa-backup-submit');
    const err = document.getElementById('mfa-backup-error');
    input?.focus();
    async function _submitBackup() {
      if (btn?.disabled) return;
      btn.disabled = true;
      btn.textContent = 'Verificando...';
      err.classList.remove('visible');
      try {
        const result = await api.auth.mfa.backupVerify(input.value.trim());
        if (result?.mfa_email_required) { _showEmailOtpStep(); return; }
        await _finishMfaLogin(result, { lembrar: !!lembrarIn?.checked || !!googleResult?.mfa_required });
      } catch (e) {
        if (_handleExpiredMfaSession(e, err)) return;
        err.textContent = e.message || 'Codigo invalido, ja utilizado ou sessao nao criada.';
        err.classList.add('visible');
        btn.disabled = false;
        btn.textContent = 'Usar codigo';
        input.value = '';
        input.focus();
      }
    }
    btn?.addEventListener('click', _submitBackup);
    input?.addEventListener('keydown', (e) => { if (e.key === 'Enter') _submitBackup(); });
  }

  function _loginPanel() {
    return document.querySelector('#auth-carousel .auth-carousel-track .login-form-box.auth-panel');
  }

  function _showPasswordResetRequestForm() {
    const panel = _loginPanel();
    if (!panel) return;
    panel.innerHTML = `
      <div class="login-form-header">
        <h2>Recuperar senha</h2>
        <p>Informe seu e-mail e enviaremos instrucoes</p>
      </div>
      <div class="form-group">
        <label for="reset-email-input">E-mail institucional</label>
        <input type="email" id="reset-email-input" placeholder="nome@escola.pr.gov.br" autocomplete="email">
      </div>
      <div id="reset-request-msg" class="login-error" style="color:var(--success,#16a34a)"></div>
      <div id="reset-request-error" class="login-error"></div>
      <button class="btn-login" id="reset-request-submit">Enviar instrucoes</button>
      <p class="login-lgpd" style="text-align:center;margin-top:12px">
        <a href="#" id="reset-back-login">Voltar ao login</a>
      </p>
    `;
    const input = document.getElementById('reset-email-input');
    const btn = document.getElementById('reset-request-submit');
    const msg = document.getElementById('reset-request-msg');
    const err = document.getElementById('reset-request-error');
    input?.focus();
    document.getElementById('reset-back-login')?.addEventListener('click', (e) => { e.preventDefault(); location.reload(); });
    async function _submit() {
      btn.disabled = true;
      btn.textContent = 'Enviando...';
      msg.style.display = 'none';
      err.classList.remove('visible');
      try {
        const result = await api.auth.passwordResetRequest(input.value.trim());
        msg.style.display = 'block';
        msg.textContent = result.message || 'Se este e-mail existir, enviaremos instrucoes.';
        btn.style.display = 'none';
        input.disabled = true;
      } catch (e) {
        err.textContent = e.message || 'Erro ao enviar. Tente novamente.';
        err.classList.add('visible');
        btn.disabled = false;
        btn.textContent = 'Enviar instrucoes';
      }
    }
    btn?.addEventListener('click', _submit);
    input?.addEventListener('keydown', (e) => { if (e.key === 'Enter') _submit(); });
  }

  function _showPasswordResetConfirmForm(token) {
    const loginPage = document.getElementById('login-page');
    if (loginPage) loginPage.classList.add('visible');
    const panel = _loginPanel();
    if (!panel) return;
    panel.innerHTML = `
      <div class="login-form-header">
        <h2>Nova senha</h2>
        <p>Crie uma nova senha segura para sua conta</p>
      </div>
      <div class="form-group">
        <label for="reset-new-senha">Nova senha</label>
        <div class="input-password-wrap">
          <input type="password" id="reset-new-senha" placeholder="Minimo 8 caracteres" autocomplete="new-password">
          <button type="button" class="btn-toggle-pass" id="reset-toggle-pass" tabindex="-1" aria-label="Mostrar senha">
            <i class="ph ph-eye" aria-hidden="true"></i>
          </button>
        </div>
      </div>
      <div class="form-group">
        <label for="reset-confirm-senha">Confirmar nova senha</label>
        <input type="password" id="reset-confirm-senha" placeholder="Repita a nova senha" autocomplete="new-password">
      </div>
      <div id="reset-confirm-error" class="login-error"></div>
      <button class="btn-login" id="reset-confirm-submit">Redefinir senha</button>
    `;
    const senhaIn = document.getElementById('reset-new-senha');
    const confirmIn = document.getElementById('reset-confirm-senha');
    const toggleBtn = document.getElementById('reset-toggle-pass');
    const btn = document.getElementById('reset-confirm-submit');
    const err = document.getElementById('reset-confirm-error');
    senhaIn?.focus();
    toggleBtn?.addEventListener('click', () => {
      if (!senhaIn) return;
      senhaIn.type = senhaIn.type === 'password' ? 'text' : 'password';
      toggleBtn.innerHTML = senhaIn.type === 'password' ? '<i class="ph ph-eye" aria-hidden="true"></i>' : '<i class="ph ph-eye-slash" aria-hidden="true"></i>';
    });
    async function _submit() {
      const senha = senhaIn?.value || '';
      const confirmSenha = confirmIn?.value || '';
      err.classList.remove('visible');
      if (senha.length < 8) {
        err.textContent = 'A senha deve ter pelo menos 8 caracteres.';
        err.classList.add('visible');
        return;
      }
      if (senha !== confirmSenha) {
        err.textContent = 'As senhas não coincidem.';
        err.classList.add('visible');
        return;
      }
      btn.disabled = true;
      btn.textContent = 'Redefinindo...';
      try {
        const result = await api.auth.passwordResetConfirm(token, senha);
        panel.innerHTML = `
          <div class="login-form-header">
            <h2>Senha redefinida!</h2>
            <p>${result.message || 'Faca login com a nova senha.'}</p>
          </div>
          <button class="btn-login" id="reset-go-login">Ir para o login</button>
        `;
        document.getElementById('reset-go-login')?.addEventListener('click', () => location.reload());
      } catch (e) {
        err.textContent = e.message || 'Token invalido ou expirado.';
        err.classList.add('visible');
        btn.disabled = false;
        btn.textContent = 'Redefinir senha';
      }
    }
    btn?.addEventListener('click', _submit);
    [senhaIn, confirmIn].forEach(el => el?.addEventListener('keydown', (e) => { if (e.key === 'Enter') _submit(); }));
  }

  function _showMagicLinkRequestForm() {
    const panel = _loginPanel();
    if (!panel) return;
    panel.innerHTML = `
      <div class="login-form-header">
        <h2>Entrar sem senha</h2>
        <p>Enviaremos um link de acesso para seu e-mail</p>
      </div>
      <div class="form-group">
        <label for="magic-email-input">E-mail institucional</label>
        <input type="email" id="magic-email-input" placeholder="nome@escola.pr.gov.br" autocomplete="email">
      </div>
      <div id="magic-request-msg" class="login-error" style="color:var(--success,#16a34a);display:none"></div>
      <div id="magic-request-error" class="login-error"></div>
      <button class="btn-login" id="magic-request-submit">Enviar link de acesso</button>
      <p class="login-lgpd" style="text-align:center;margin-top:12px">
        <a href="#" id="magic-back-login">Voltar ao login</a>
      </p>
    `;
    const input = document.getElementById('magic-email-input');
    const btn = document.getElementById('magic-request-submit');
    const msg = document.getElementById('magic-request-msg');
    const err = document.getElementById('magic-request-error');
    input?.focus();
    document.getElementById('magic-back-login')?.addEventListener('click', (e) => { e.preventDefault(); location.reload(); });
    async function _submit() {
      btn.disabled = true;
      btn.textContent = 'Enviando...';
      msg.style.display = 'none';
      err.classList.remove('visible');
      try {
        const result = await api.auth.magicLinkRequest(input.value.trim());
        msg.style.display = 'block';
        msg.textContent = result.message || 'Se este e-mail existir, enviaremos um link de acesso.';
        btn.style.display = 'none';
        input.disabled = true;
      } catch (e) {
        err.textContent = e.message || 'Erro ao enviar. Tente novamente.';
        err.classList.add('visible');
        btn.disabled = false;
        btn.textContent = 'Enviar link de acesso';
      }
    }
    btn?.addEventListener('click', _submit);
    input?.addEventListener('keydown', (e) => { if (e.key === 'Enter') _submit(); });
  }

  function _showMagicLinkConfirmStep(token) {
    const loginPage = document.getElementById('login-page');
    if (loginPage) loginPage.classList.add('visible');
    const panel = _loginPanel();
    if (!panel) return;
    panel.innerHTML = `
      <div class="login-form-header">
        <h2>Confirmar acesso</h2>
        <p>Clique no botao abaixo para entrar na sua conta</p>
      </div>
      <div id="magic-confirm-msg" class="login-error" style="color:var(--success,#16a34a);display:none"></div>
      <div id="magic-confirm-error" class="login-error"></div>
      <button class="btn-login" id="magic-confirm-submit">Confirmar acesso</button>
      <p class="login-lgpd" style="text-align:center;margin-top:12px">
        <a href="#" id="magic-confirm-back">Cancelar</a>
      </p>
    `;
    const btn = document.getElementById('magic-confirm-submit');
    const msg = document.getElementById('magic-confirm-msg');
    const err = document.getElementById('magic-confirm-error');
    document.getElementById('magic-confirm-back')?.addEventListener('click', (e) => { e.preventDefault(); location.reload(); });
    btn?.addEventListener('click', async () => {
      btn.disabled = true;
      btn.textContent = 'Verificando...';
      err.classList.remove('visible');
      try {
        const result = await api.auth.magicLinkConfirm(token);
        if (result.mfa_required) {
          _clearPendingLocalSession();
          if (result.mfa_setup_required) _showMfaSetupStep();
          else _showMfaStep();
          return;
        }
        msg.style.display = 'block';
        msg.textContent = 'Acesso confirmado! Entrando...';
        btn.style.display = 'none';
        auth.storeSession(result, false);
        await showApp(normalizeUserPayload(result));
      } catch (e) {
        err.textContent = e.message || 'Token invalido ou expirado.';
        err.classList.add('visible');
        btn.disabled = false;
        btn.textContent = 'Confirmar acesso';
      }
    });
  }

  googleBtn?.addEventListener('click', () => {
    if (errorDiv) errorDiv.classList.remove('visible');
    googleBtn.disabled = true;
    googleBtn.querySelector('span:last-child').textContent = 'Abrindo Google...';
    window.location.href = api.auth.googleStartUrl();
  });

  googleCadastroBtn?.addEventListener('click', () => {
    if (cadastroErrorDiv) cadastroErrorDiv.classList.remove('visible');
    googleCadastroBtn.disabled = true;
    googleCadastroBtn.querySelector('span:last-child').textContent = 'Abrindo Google...';
    window.location.href = api.auth.googleStartUrl();
  });

  if (googleResult?.mfa_required) {
    if (googleResult.mfa_setup_required) _showMfaSetupStep();
    else _showMfaStep();
  }


  cadastroBtn?.addEventListener('click', async () => {
    cadastroErrorDiv.classList.remove('visible');
    const cadEmail = cadastroEmailIn.value.trim();
    if (!cadastroNomeIn.value.trim()) return showAuthError(cadastroErrorDiv, 'Informe seu nome completo.', cadastroNomeIn);
    if (!cadEmail) return showAuthError(cadastroErrorDiv, 'Informe seu e-mail.', cadastroEmailIn);
    if (!EMAIL_RE.test(cadEmail)) return showAuthError(cadastroErrorDiv, 'E-mail inválido. Confira o endereço digitado.', cadastroEmailIn);
    if (!cadastroSenhaIn.value) return showAuthError(cadastroErrorDiv, 'Crie uma senha para o ATLAS.', cadastroSenhaIn);
    cadastroBtn.disabled = true;
    cadastroBtn.textContent = 'Cadastrando...';
    cadastroErrorDiv.classList.remove('visible');
    try {
      await auth.cadastro(
        cadastroNomeIn.value.trim(),
        cadastroEmailIn.value.trim(),
        cadastroSenhaIn.value,
        cadastroLembrarIn?.checked,
        cadastroPerfilIn?.value || 'aluno',
        cadastroTokenIn?.value?.trim() || null,
      );
      await showApp();
    } catch (e) {
      cadastroErrorDiv.textContent = friendlyAuthError(e.message, 'Não foi possível concluir o cadastro. Tente novamente.');
      cadastroErrorDiv.classList.add('visible');
    } finally {
      cadastroBtn.disabled = false;
      cadastroBtn.textContent = 'Cadastrar';
    }
  });

  [emailIn, senhaIn].forEach(el => el?.addEventListener('keydown', e => {
    if (e.key === 'Enter') loginBtn?.click();
  }));
  [cadastroNomeIn, cadastroEmailIn, cadastroSenhaIn].forEach(el => el?.addEventListener('keydown', e => {
    if (e.key === 'Enter') cadastroBtn?.click();
  }));

  // Check existing session
  if (!shouldShowAppFromGoogle && !api.auth.mfa.hasPendingToken() && auth.loadStored() && auth.isLoggedIn()) {
    // Valida se o token ainda Ã© aceito pelo servidor antes de entrar
    try {
      const me = await api.auth.me();
      auth.updateFromMe(me);
      await showApp(me);
    } catch (e) {
      if (e?.status === 401 || e?.status === 403) {
        // Token expirado ou invalido: limpa e fica na tela de login.
        await auth.logout();
      } else {
        // Sem rede ou servidor fora do ar: nao desloga (PWA offline). Entra com
        // o perfil guardado; as telas tratam as falhas de API individualmente.
        try { await showApp(auth.user); } catch {}
      }
    }
  }

  // Logout
  document.getElementById('btn-logout')?.addEventListener('click', async () => {
    await auth.logout();
    window.location.reload();
  });

  // Itens fixos do rodape da sidebar (Manual, Sobre) nao fazem parte do
  // #nav-items gerado por buildNav(), entao precisam de bind proprio.
  document.querySelectorAll('.sidebar-footer .nav-item[data-route]').forEach(el => {
    el.addEventListener('click', () => {
      router.navigate(el.dataset.route);
      window.atlasCloseMobileSidebar?.();
    });
  });

  window.addEventListener('atlas:logout', (e) => {
    if (api.auth.mfa.hasPendingToken()) return;
    _clearPendingLocalSession();
    hideApp(e.detail === 'expired');
  });

  // â”€â”€ Sidebar retrÃ¡til â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  const sidebar = document.getElementById('sidebar');
  const hamburger = document.getElementById('sidebar-toggle');
  const MOBILE_SIDEBAR_BREAKPOINT = 768;
  let lastSidebarViewportMobile = window.innerWidth <= MOBILE_SIDEBAR_BREAKPOINT;

  function isMobileSidebarViewport() {
    return window.innerWidth <= MOBILE_SIDEBAR_BREAKPOINT;
  }

  function setSidebarCollapsed(collapsed, { persist = !isMobileSidebarViewport() } = {}) {
    if (!sidebar) return;
    const mobile = isMobileSidebarViewport();
    sidebar.classList.toggle('collapsed', collapsed);
    document.body.classList.toggle('sidebar-collapsed', collapsed);
    document.body.classList.toggle('is-mobile-viewport', mobile);
    document.body.classList.toggle('app-mobile-sidebar-open', mobile && !collapsed);
    document.querySelector('.header-logo')?.classList.toggle('collapsed', collapsed);
    if (persist) {
      localStorage.setItem('atlas_sidebar_collapsed', collapsed ? '1' : '0');
    }
  }

  function syncSidebarViewport(force = false) {
    const isMobile = isMobileSidebarViewport();
    document.body.classList.toggle('is-mobile-viewport', isMobile);
    if (force || isMobile !== lastSidebarViewportMobile) {
      const savedCollapsed = localStorage.getItem('atlas_sidebar_collapsed') === '1';
      setSidebarCollapsed(isMobile ? true : savedCollapsed, { persist: false });
      lastSidebarViewportMobile = isMobile;
      return;
    }
    document.body.classList.toggle('app-mobile-sidebar-open', isMobile && !sidebar?.classList.contains('collapsed'));
  }

  window.atlasIsMobileViewport = isMobileSidebarViewport;
  window.atlasSetSidebarCollapsed = setSidebarCollapsed;
  window.atlasCloseMobileSidebar = function atlasCloseMobileSidebar() {
    if (isMobileSidebarViewport()) setSidebarCollapsed(true, { persist: false });
  };

  hamburger?.addEventListener('click', (event) => {
    event.preventDefault();
    event.stopPropagation();
    setSidebarCollapsed(!sidebar?.classList.contains('collapsed'));
  });

  // Restaurar estado salvo
  syncSidebarViewport(true);
  window.addEventListener('resize', () => syncSidebarViewport());

  // ── Sidebar redimensionável (arrastar a borda) ──────────────────────────
  const sidebarResizeHandle = document.getElementById('sidebar-resize-handle');
  const SIDEBAR_MIN_W = 160;
  const SIDEBAR_MAX_W = 420;
  const SIDEBAR_COLLAPSE_THRESHOLD = 95;

  function applySidebarWidth(px) {
    document.documentElement.style.setProperty('--sidebar-w', px + 'px');
  }

  (function restoreSidebarWidth() {
    if (isMobileSidebarViewport()) return;
    const saved = parseInt(localStorage.getItem('atlas_sidebar_width'), 10);
    if (saved >= SIDEBAR_MIN_W && saved <= SIDEBAR_MAX_W) applySidebarWidth(saved);
  })();

  if (sidebarResizeHandle && sidebar) {
    let dragging = false;

    const onPointerMove = (event) => {
      if (!dragging) return;
      const rawWidth = event.clientX - sidebar.getBoundingClientRect().left;
      if (rawWidth < SIDEBAR_COLLAPSE_THRESHOLD) {
        setSidebarCollapsed(true, { persist: false });
      } else {
        setSidebarCollapsed(false, { persist: false });
        applySidebarWidth(Math.min(SIDEBAR_MAX_W, Math.max(SIDEBAR_MIN_W, rawWidth)));
      }
    };

    const endDrag = () => {
      if (!dragging) return;
      dragging = false;
      sidebarResizeHandle.classList.remove('active');
      document.body.classList.remove('sidebar-resizing');
      document.removeEventListener('pointermove', onPointerMove);
      document.removeEventListener('pointerup', endDrag);
      const collapsed = sidebar.classList.contains('collapsed');
      localStorage.setItem('atlas_sidebar_collapsed', collapsed ? '1' : '0');
      if (!collapsed) {
        localStorage.setItem('atlas_sidebar_width', String(Math.round(sidebar.getBoundingClientRect().width)));
      }
    };

    sidebarResizeHandle.addEventListener('pointerdown', (event) => {
      if (isMobileSidebarViewport()) return;
      event.preventDefault();
      dragging = true;
      sidebarResizeHandle.classList.add('active');
      document.body.classList.add('sidebar-resizing');
      document.addEventListener('pointermove', onPointerMove);
      document.addEventListener('pointerup', endDrag);
    });
  }

  // Quick bar buttons
  bindRouteElements();

  // Notification popup close
  document.getElementById('notif-popup-close')?.addEventListener('click', () => {
    document.getElementById('notif-popup').style.display = 'none';
  });

  const syncVersaoAtlas = () => {
    const el = document.getElementById('config-versao');
    if (!el) return;
    api.auth.versaoAtual().then(r => { el.textContent = r.versao; }).catch(() => {});
  };

  const syncResponsavelVinculo = () => {
    const wrap = document.getElementById('config-responsavel-vinculo');
    if (!wrap) return;
    if (auth.getPerfil() !== 'responsavel') {
      wrap.style.display = 'none';
      return;
    }
    wrap.style.display = '';
    const nomeEl = document.getElementById('config-responsavel-aluno-nome');
    const form = document.getElementById('config-responsavel-vincular-form');
    const vinculado = !!auth.user?.responsavel_vinculado;
    if (nomeEl) nomeEl.textContent = vinculado ? (auth.user?.responsavel_aluno_nome || '—') : 'Nenhum aluno vinculado';
    if (form) form.style.display = vinculado ? 'none' : 'flex';
  };

  const syncAlertasResponsavel = async () => {
    const sec = document.getElementById('config-alertas');
    const lista = document.getElementById('config-alertas-lista');
    const err = document.getElementById('config-alertas-erro');
    if (!sec || !lista) return;
    sec.hidden = auth.getPerfil() !== 'responsavel';
    if (sec.hidden) return;
    err?.classList.remove('visible');
    const desenhar = (prefs) => {
      lista.innerHTML = prefs.map(p => `
        <div class="cfg-row">
          <label class="cfg-label" for="cfg-alerta-${p.tipo}">${esc(p.descricao)}</label>
          <label class="cfg-toggle">
            <input type="checkbox" id="cfg-alerta-${p.tipo}" data-alerta="${p.tipo}" ${p.ativo ? 'checked' : ''}>
            <span class="cfg-toggle-track"><span class="cfg-toggle-thumb"></span></span>
          </label>
        </div>`).join('');
    };
    try {
      desenhar(await api.get('/alertas/preferencias'));
    } catch (e) {
      lista.innerHTML = '';
      if (err) { err.textContent = 'Não foi possível carregar os avisos agora.'; err.classList.add('visible'); }
    }
  };

  document.getElementById('config-alertas-lista')?.addEventListener('change', async (e) => {
    const input = e.target.closest('input[data-alerta]');
    if (!input) return;
    const err = document.getElementById('config-alertas-erro');
    err?.classList.remove('visible');
    const caixas = [...document.querySelectorAll('#config-alertas-lista input[data-alerta]')];
    const desligados = caixas.filter(c => !c.checked).map(c => c.dataset.alerta);
    caixas.forEach(c => { c.disabled = true; });
    try {
      await api.put('/alertas/preferencias', { desligados });
    } catch (ex) {
      input.checked = !input.checked;
      if (err) { err.textContent = 'Não foi possível salvar. Tente de novo.'; err.classList.add('visible'); }
    } finally {
      caixas.forEach(c => { c.disabled = false; });
    }
  });

  document.getElementById('config-responsavel-vincular-btn')?.addEventListener('click', async () => {
    const btn = document.getElementById('config-responsavel-vincular-btn');
    const err = document.getElementById('config-responsavel-vincular-error');
    const codigo = document.getElementById('config-responsavel-codigo')?.value?.trim();
    if (err) err.classList.remove('visible');
    if (!codigo) return;
    btn.disabled = true;
    btn.textContent = 'Vinculando...';
    try {
      await api.auth.vincularResponsavel(codigo);
      await refreshUserContext();
      syncResponsavelVinculo();
    } catch (e) {
      if (err) { err.textContent = e.message; err.classList.add('visible'); }
    } finally {
      btn.disabled = false;
      btn.textContent = 'Vincular';
    }
  });

  document.getElementById('config-responsavel-codigo')?.addEventListener('input', (e) => {
    const raw = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').replace(/^ATL/, '');
    const body = raw.slice(0, 8);
    e.target.value = `ATL-${body.slice(0, 4)}${body.length > 4 ? '-' + body.slice(4) : ''}`.replace(/-$/, '');
  });

  const openConfigModal = () => {
    if (auth.isAccessBlocked()) {
      renderAccessGate();
      return;
    }
    document.getElementById('config-user-nome').textContent = auth.getNome();
    document.getElementById('config-user-perfil').textContent = capitalize(auth.getPerfil() || '---');
    syncAccessibilityControls();
    syncVersaoAtlas();
    syncResponsavelVinculo();
    syncAlertasResponsavel();
    document.getElementById('modal-config').classList.add('open');
    window.atlasCloseMobileSidebar?.();
  };

  // Header perfil button
  document.getElementById('btn-perfil')?.addEventListener('click', openConfigModal);
  document.getElementById('btn-notif')?.addEventListener('click', () => {
    router.navigate('caixa-entrada');
    window.atlasCloseMobileSidebar?.();
  });
  window.addEventListener('atlas:notificacoes-atualizadas', loadNotifications);

  // â”€â”€ Config modal â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  initAccessibility();

  document.getElementById('btn-config')?.addEventListener('click', () => {
    if (auth.isAccessBlocked()) {
      renderAccessGate();
      return;
    }
    // Preenche dados da conta
    document.getElementById('config-user-nome').textContent   = auth.getNome();
    document.getElementById('config-user-perfil').textContent = capitalize(auth.getPerfil() || '—');

    // Sincroniza controles com valores salvos
    syncAccessibilityControls();
    syncVersaoAtlas();
    syncResponsavelVinculo();
    syncAlertasResponsavel();
    document.getElementById('modal-config').classList.add('open');
  });

  // Esc fecha o modal de Configuracoes (o X e o clique fora ja fechavam).
  document.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Escape') return;
    const modal = document.getElementById('modal-config');
    if (modal?.classList.contains('open')) modal.classList.remove('open');
  });
  document.getElementById('modal-config-close')?.addEventListener('click', () => {
    document.getElementById('modal-config').classList.remove('open');
  });
  document.getElementById('config-install-pwa')?.addEventListener('click', async () => {
    const btn = document.getElementById('config-install-pwa');
    if (!deferredPwaPrompt) {
      alert('Se a instalação não aparecer, use o menu do navegador e escolha "Instalar aplicativo".');
      return;
    }
    btn.disabled = true;
    deferredPwaPrompt.prompt();
    await deferredPwaPrompt.userChoice.catch(() => null);
    deferredPwaPrompt = null;
    btn.textContent = 'Instalar PWA';
    btn.disabled = false;
  });
  document.getElementById('config-logout-btn')?.addEventListener('click', async () => {
    document.getElementById('modal-config').classList.remove('open');
    await auth.logout();
    window.location.reload();
  });
  document.getElementById('modal-config')?.addEventListener('click', (e) => {
    if (e.target === document.getElementById('modal-config'))
      document.getElementById('modal-config').classList.remove('open');
  });

  if (shouldShowAppFromGoogle) {
    try {
      const me = normalizeUserPayload(await api.auth.me());
      auth.storeSession(me, false);
      await showApp(me);
    } catch (e) {
      if (errorDiv) {
        errorDiv.textContent = e.message || 'Nao foi possivel concluir o login com o Google.';
        errorDiv.classList.add('visible');
      }
    }
  }
}

// Expor navegaÃ§Ã£o globalmente para uso nos templates
window.atlasNav = (route, options) => router.navigate(route, options);
window.atlasCanAccessRoute = (route) => canAccessRoute(route);
// Telas que alteram dados (ex.: comunicados) disparam este evento para
// recarregar a rota atual sem usar o cache; detail.invalidate lista outras
// rotas em cache que mostram os mesmos dados.
window.addEventListener('atlas:reload-page', (event) => {
  (event.detail?.invalidate || []).forEach(route => router.invalidate(route));
  router.navigate(window.atlasCurrentRoute || 'dashboard', { forceRefresh: true });
});
window.atlasHandleBlockedRoute = (route) => {
  if (auth.isAccessBlocked()) return renderAccessGate();
  return renderBlockedRoute(route);
};

function bindRouteElements(root = document) {
  root.querySelectorAll('[data-route]').forEach(el => {
    if (el.classList.contains('nav-item') || el.classList.contains('nav-subitem')) return;
    if (el.dataset.routeBound === '1') return;
    el.dataset.routeBound = '1';
    el.addEventListener('click', () => {
      router.navigate(el.dataset.route);
      window.atlasCloseMobileSidebar?.();
    });
  });
}

function normalizeUserPayload(data = {}) {
  return {
    ...data,
    id: data.id || data.usuario_id || auth.user?.id || null,
    usuario_id: data.usuario_id || data.id || auth.user?.id || null,
    nome: data.nome || auth.user?.nome || 'Usuário',
    perfil: data.perfil || auth.user?.perfil || 'aluno',
    access_status: data.access_status || 'ok',
    access_token_responsavel: data.access_token_responsavel || null,
    codigo_responsavel: data.codigo_responsavel || null,
    pacotes: Array.isArray(data.pacotes) ? data.pacotes : [],
    modo_suporte: !!data.modo_suporte,
    impersonated_by: data.impersonated_by || null,
    suporte_sessao_id: data.suporte_sessao_id || null,
  };
}

function forceAppVisible() {
  const login = document.getElementById('login-page');
  const appEl = document.getElementById('app');
  document.getElementById('atlas-intro')?.classList.add('is-hidden');
  document.querySelector('.cookie-consent')?.remove();
  document.body.classList.remove('atlas-access-locked');
  if (login) {
    login.classList.remove('visible');
    login.style.display = 'none';
    login.style.pointerEvents = 'none';
  }
  if (appEl) {
    appEl.style.display = 'flex';
    appEl.style.flexDirection = 'column';
    // 100dvh acompanha a barra do navegador no celular (deitado, 100vh passava da tela).
    appEl.style.height = (window.CSS?.supports?.('height', '100dvh')) ? '100dvh' : '100vh';
  }
}

function renderSupportBanner() {
  let banner = document.getElementById('suporte-banner');
  if (!banner) {
    banner = document.createElement('div');
    banner.id = 'suporte-banner';
    banner.className = 'suporte-banner hidden';
    banner.innerHTML = '<span id="suporte-banner-text"></span><button id="btn-voltar-admin" type="button">Voltar para Admin</button>';
    document.body.appendChild(banner);
  }

  const active = auth.isSupportMode();
  const text = document.getElementById('suporte-banner-text');
  const button = document.getElementById('btn-voltar-admin');
  document.body.classList.toggle('suporte-mode', active);
  banner.classList.toggle('hidden', !active);
  if (!active) return;

  if (text) {
    text.textContent = `Modo suporte ativo - Visualizando como ${auth.getNome()} / ${capitalize(auth.getPerfil() || 'usuário')}`;
  }
  if (button && button.dataset.bound !== '1') {
    button.dataset.bound = '1';
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        await api.adminPlatform.finalizarModoSuporte({ suporte_sessao_id: auth.user?.suporte_sessao_id || null });
        auth.updateFromMe(await api.auth.me());
        window.location.reload();
      } catch (e) {
        if ((e.message || '').includes('Sem conexão com o servidor')) {
          const redirectTo = `${window.location.origin}${window.location.pathname}${window.location.hash}`;
          window.location.href = `${getApiBase()}/admin-global/suporte/finalizar-redirect?redirect_to=${encodeURIComponent(redirectTo)}`;
          return;
        }
        alert(e.message);
        button.disabled = false;
      }
    });
  }
}

async function safeNavigateAfterLogin(perfil) {
  const route = perfil === 'admin' ? 'sa-dashboard' : 'dashboard';
  try {
    await router.navigate(route);
  } catch (e) {
    const page = document.getElementById('page-content');
    if (page) {
      page.innerHTML = `<div class="card"><h2>Login concluído</h2><p>O acesso foi liberado, mas a rota inicial falhou: ${e?.message || e}</p></div>`;
    }
  }
}


function socialPayloadForPosition(perfil, posicao = 'banner') {
  const data = auth.getSocialLinks?.() || null;
  if (!data) return [];
  const posicoes = Array.isArray(data.posicoes_links) ? data.posicoes_links : [];
  const perfilPos = `dashboard_${perfil}`;
  if (!posicoes.includes(posicao) && !posicoes.includes(perfilPos)) return [];
  const links = data.links_sociais || {};
  const items = [];
  const defs = [
    ['instagram','Instagram','instagram-logo'],
    ['tiktok','TikTok','tiktok-logo'],
    ['facebook','Facebook','facebook-logo'],
    ['whatsapp','WhatsApp','whatsapp-logo'],
  ];
  defs.forEach(([key,label,icon]) => { if (links[key]) items.push({label, url:links[key], icon}); });
  if (data.link_personalizado?.url) items.push({ label:data.link_personalizado.titulo || 'Link', url:data.link_personalizado.url, img:data.link_personalizado.icone || '' });
  return items;
}

function renderHeaderSocialZone(perfil) {
  const zone = document.getElementById('header-social-zone');
  if (!zone) return;
  const items = socialPayloadForPosition(perfil, 'banner');
  // Sem links configurados no plano: a faixa some (sem placeholder vazio).
  zone.classList.toggle('header-banner-empty', !items.length);
  zone.classList.toggle('header-banner-hidden', !items.length);
  if (!items.length) {
    zone.innerHTML = '';
    return;
  }
  zone.innerHTML = `<div class="header-social-links">${items.map(item => { const url = safeExternalUrl(item.url); if (!url) return ''; const img = safeExternalUrl(item.img); return `<a class="header-social-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${img ? `<img src="${esc(img)}" alt="">` : `<i class="ph ph-${safeIconName(item.icon)}"></i>`}<span>${esc(item.label)}</span></a>`; }).join('')}</div>`;
}

function syncQuickBar() {
  const quickBar = document.getElementById('quick-bar');
  if (!quickBar) return;
  if (auth.isAccessBlocked()) {
    quickBar.style.display = 'none';
    return;
  }
  quickBar.style.display = '';

  const socialData = auth.getSocialLinks?.() || null;
  const socialPositions = Array.isArray(socialData?.posicoes_links) ? socialData.posicoes_links : [];
  const hasSocial = auth.hasPackage('redes_sociais') || socialPositions.includes('atalhos') || !!socialData?.links_sociais || !!socialData?.link_personalizado?.url;
  let socialBtn = quickBar.querySelector('[data-quick-social="1"]');

  if (hasSocial && !socialBtn) {
    socialBtn = document.createElement('button');
    socialBtn.className = 'quick-btn';
    socialBtn.dataset.route = 'redes-sociais';
    socialBtn.dataset.quickSocial = '1';
    socialBtn.textContent = 'REDES SOCIAIS';

    const wifiBtn = quickBar.querySelector('[data-route="wifi"]');
    if (wifiBtn?.nextSibling) quickBar.insertBefore(socialBtn, wifiBtn.nextSibling);
    else quickBar.appendChild(socialBtn);
  }

  if (!hasSocial && socialBtn) {
    socialBtn.remove();
  }

  // Evita atalho duplicado: se a rota ja esta no primeiro nivel do menu lateral,
  // o chip some. Rotas que so existem em submenu mantem o chip (submenu fica
  // escondido com a sidebar recolhida).
  const sidebarRoutes = new Set(
    [...document.querySelectorAll('#nav-items > .nav-item:not(.nav-group)[data-route]')].map(el => el.dataset.route)
  );
  quickBar.querySelectorAll('[data-route]').forEach(btn => {
    btn.hidden = !canAccessRoute(btn.dataset.route) || sidebarRoutes.has(btn.dataset.route);
  });
  bindRouteElements(quickBar);
}

async function refreshUserContext() {
  if (!auth.isLoggedIn()) return null;
  try {
    const me = await api.auth.me();
    auth.updateFromMe(me);
    return me;
  } catch {
    return null;
  }
}

function applyAccessLockLayout() {
  const locked = auth.isAccessBlocked();
  document.body.classList.toggle('atlas-access-locked', locked);
  const footer = document.querySelector('#sidebar .sidebar-footer');
  if (footer) footer.style.display = locked ? 'none' : '';
  const notifBtn = document.getElementById('btn-notif');
  const perfilBtn = document.getElementById('btn-perfil');
  if (notifBtn) notifBtn.style.display = locked ? 'none' : '';
  if (perfilBtn) perfilBtn.style.display = locked ? 'none' : '';
}

function formatSchoolCodeInput(value) {
  const raw = String(value || '').toUpperCase().replace(/[^A-Z0-9]/g, '').replace(/^ES/, '');
  const body = raw.slice(0, 8);
  return `ES-${body.slice(0, 4)}${body.length > 4 ? '-' + body.slice(4) : ''}`.replace(/-$/, '');
}

function renderAccessGate() {
  const me = auth.user || {};
  if (me?.access_status && me.access_status !== 'ok') {
    showAccessGate(me);
    return;
  }
  const status = auth.getAccessStatus() || {};
  const page = document.getElementById('page-content');
  if (!page) return;

  if (status.block_reason === 'email' && me.perfil === 'responsavel') {
    page.innerHTML = `
      <div class="atlas-gate-shell">
        <div class="atlas-gate-card">
          <div class="atlas-gate-kicker">Acesso bloqueado</div>
          <h2>Verifique seu e-mail</h2>
          <p>Envie o link de verificacao e confirme seu e-mail para liberar o acesso aos dados do aluno.</p>
          <div id="email-verification-error" class="login-error" style="margin-top:10px"></div>
          <div class="atlas-gate-actions">
            <button class="btn btn-primary" id="btn-resend-verification">Enviar link de verificacao</button>
            <button class="btn btn-secondary" id="btn-refresh-gate">Atualizar status</button>
            <button class="btn btn-secondary" id="btn-gate-logout">Sair</button>
          </div>
        </div>
      </div>`;
    document.getElementById('btn-resend-verification')?.addEventListener('click', async () => {
      const btn = document.getElementById('btn-resend-verification');
      const err = document.getElementById('email-verification-error');
      if (err) err.classList.remove('visible');
      btn.disabled = true;
      btn.textContent = 'Enviando...';
      try {
        await api.auth.resendVerification();
        if (err) {
          err.textContent = 'Link enviado. Verifique sua caixa de entrada.';
          err.classList.add('visible');
        }
      } catch (e) {
        if (err) {
          err.textContent = e.message;
          err.classList.add('visible');
        }
      } finally {
        btn.disabled = false;
        btn.textContent = 'Enviar link de verificacao';
      }
    });
    document.getElementById('btn-refresh-gate')?.addEventListener('click', async () => {
      await refreshUserContext();
      applyAccessLockLayout();
      if (auth.isAccessBlocked()) renderAccessGate();
      else showApp();
    });
  } else if (status.block_reason === 'responsavel' && me.perfil === 'responsavel') {
    page.innerHTML = `
      <div class="atlas-gate-shell">
        <div class="atlas-gate-card">
          <div class="atlas-gate-kicker">Vinculação obrigatória</div>
          <h2>Vincule o aluno</h2>
          <p>Informe o token do aluno para liberar o acesso.</p>
          <div class="field">
            <label>Token do responsável</label>
            <input id="responsavel-code-input" placeholder="ATL-X7K9-P4M2" maxlength="13" style="text-transform:uppercase">
          </div>
          <div id="responsavel-code-error" class="login-error" style="margin-top:10px"></div>
          <div class="atlas-gate-actions">
            <button class="btn btn-primary" id="btn-responsavel-code">Vincular aluno</button>
            <button class="btn btn-secondary" id="btn-gate-logout">Sair</button>
          </div>
        </div>
      </div>`;
    document.getElementById('responsavel-code-input')?.addEventListener('input', (e) => {
      const raw = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').replace(/^ATL/, '');
      const body = raw.slice(0, 8);
      e.target.value = `ATL-${body.slice(0, 4)}${body.length > 4 ? '-' + body.slice(4) : ''}`.replace(/-$/, '');
    });
    document.getElementById('btn-responsavel-code')?.addEventListener('click', async () => {
      const btn = document.getElementById('btn-responsavel-code');
      const err = document.getElementById('responsavel-code-error');
      const codigo = document.getElementById('responsavel-code-input')?.value?.trim();
      if (err) err.classList.remove('visible');
      btn.disabled = true;
      btn.textContent = 'Vinculando...';
      try {
      await api.auth.vincularResponsavel(codigo);
        await refreshUserContext();
        applyAccessLockLayout();
        if (auth.isAccessBlocked()) renderAccessGate();
        else showApp();
      } catch (e) {
        if (err) {
          err.textContent = e.message;
          err.classList.add('visible');
        }
      } finally {
        btn.disabled = false;
        btn.textContent = 'Vincular aluno';
      }
    });
  } else if (status.block_reason === 'responsavel' && me.perfil === 'aluno') {
    const codigo = auth.getCodigoResponsavel() || '';
    page.innerHTML = `
      <div class="atlas-gate-shell">
        <div class="atlas-gate-card">
          <div class="atlas-gate-kicker">Vinculação obrigatória</div>
          <h2>Aguardando responsável</h2>
          <p>Seu acesso será liberado quando um responsável concluir a vinculação com o token abaixo.</p>
          <div class="atlas-gate-code">${codigo}</div>
          <div class="atlas-gate-actions">
            <button class="btn btn-primary" id="btn-copy-responsavel-code">Copiar token</button>
            <button class="btn btn-secondary" id="btn-refresh-gate">Atualizar status</button>
            <button class="btn btn-secondary" id="btn-gate-logout">Sair</button>
          </div>
        </div>
      </div>`;
    document.getElementById('btn-copy-responsavel-code')?.addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(codigo); } catch {}
    });
    document.getElementById('btn-refresh-gate')?.addEventListener('click', async () => {
      await refreshUserContext();
      applyAccessLockLayout();
      if (auth.isAccessBlocked()) renderAccessGate();
      else showApp();
    });
  } else if (status.block_reason === 'escola' && me.perfil === 'aluno') {
    page.innerHTML = `
      <div class="atlas-gate-shell">
        <div class="atlas-gate-card">
          <div class="atlas-gate-kicker">Vinculação escolar obrigatória</div>
          <h2>Informe o código escolar</h2>
          <p>O acesso acadêmico só será liberado após a vinculação com uma escola válida.</p>
          <div class="field">
            <label>Código escolar</label>
            <input id="aluno-school-code-input" placeholder="ES-6K2D-2J6M" maxlength="12" style="text-transform:uppercase">
          </div>
          <div id="aluno-school-code-error" class="login-error" style="margin-top:10px"></div>
          <div class="atlas-gate-actions">
            <button class="btn btn-primary" id="btn-aluno-school-code">Vincular escola</button>
            <button class="btn btn-secondary" id="btn-gate-logout">Sair</button>
          </div>
        </div>
      </div>`;
    document.getElementById('aluno-school-code-input')?.addEventListener('input', (e) => {
      e.target.value = formatSchoolCodeInput(e.target.value);
    });
    document.getElementById('btn-aluno-school-code')?.addEventListener('click', async () => {
      const btn = document.getElementById('btn-aluno-school-code');
      const err = document.getElementById('aluno-school-code-error');
      const codigo = document.getElementById('aluno-school-code-input')?.value?.trim();
      if (err) err.classList.remove('visible');
      btn.disabled = true;
      btn.textContent = 'Vinculando...';
      try {
        await api.auth.vincularAlunoEscola(codigo);
        await refreshUserContext();
        applyAccessLockLayout();
        showApp();
      } catch (e) {
        if (err) {
          err.textContent = e.message;
          err.classList.add('visible');
        }
      } finally {
        btn.disabled = false;
        btn.textContent = 'Vincular escola';
      }
    });
  }

  document.getElementById('btn-gate-logout')?.addEventListener('click', async () => {
    await auth.logout();
    window.location.reload();
  });
}

async function showApp(preloadedMe = null) {
  try {
    const normalizedPreloaded = preloadedMe ? normalizeUserPayload(preloadedMe) : null;
    if (normalizedPreloaded) auth.updateFromMe(normalizedPreloaded);

    let perfil = normalizedPreloaded?.perfil || auth.getPerfil() || 'aluno';
    forceAppVisible();
    _removeGate?.();

    const label = document.getElementById('header-perfil-label');
    if (label) label.textContent = (auth.getNome() || normalizedPreloaded?.nome || 'Usuário').split(' ')[0].toUpperCase();

    let me = normalizedPreloaded || auth.user;
    if (!preloadedMe) {
      const fresh = await refreshUserContext();
      if (fresh) me = normalizeUserPayload(fresh);
    }
    me = normalizeUserPayload(me || {});
    auth.updateFromMe(me);
    syncRouteCacheUser();
    perfil = me.perfil || perfil;
    if (label) label.textContent = (auth.getNome() || me.nome || 'Usuário').split(' ')[0].toUpperCase();
    renderSupportBanner();
    scheduleAdminSessionExpiry();

    applyAccessLockLayout();
    buildNav(perfil);
    syncQuickBar();
    renderHeaderSocialZone(perfil);

    const notifBtn = document.getElementById('btn-notif');
    const notifBadge = document.getElementById('notif-badge');
    if (notificationsTimer) clearInterval(notificationsTimer);
    if (perfil === 'admin' || auth.isAccessBlocked()) {
      if (notifBtn) notifBtn.style.display = 'none';
      if (notifBadge) { notifBadge.textContent = '0'; notifBadge.style.display = 'none'; }
    } else {
      if (notifBtn) notifBtn.style.display = '';
      loadNotifications();
      notificationsTimer = setInterval(loadNotifications, 60000);
      connectRealtime();
    }

    if (me.access_status && me.access_status !== 'ok') {
      renderAccessGate();
      return;
    }

    if (auth.isAccessBlocked()) {
      renderAccessGate();
      return;
    }

    await safeNavigateAfterLogin(perfil);
    setTimeout(() => initPushNotifications(), 3000);
  } catch (e) {
    // Último fallback: nunca deixar o usuário preso na tela de login se a API já autenticou.
    forceAppVisible();
    const page = document.getElementById('page-content');
    if (page) {
      page.innerHTML = `<div class="card"><h2>Login concluído</h2><p>O painel abriu em modo seguro porque ocorreu um erro na tela inicial: ${e?.message || e}</p></div>`;
    }
  }
}

function hideApp(showExpired = false) {
  clearAdminSessionTimer();
  router.clearCache?.();
  lastRouteCacheUserKey = null;
  const appNode = document.getElementById('app');
  const loginNode = document.getElementById('login-page');
  if (appNode) appNode.style.display = 'none';
  document.body.classList.remove('suporte-mode');
  document.getElementById('suporte-banner')?.classList.add('hidden');
  if (loginNode) {
    loginNode.style.display = '';
    loginNode.style.pointerEvents = '';
    loginNode.classList.add('visible');
  }
  document.getElementById('nav-items').innerHTML = '';
  document.getElementById('header-perfil-label').textContent = 'LOGIN';
  document.body.classList.remove('atlas-access-locked');
  const footer = document.querySelector('#sidebar .sidebar-footer');
  if (footer) footer.style.display = '';
  const quickBar = document.getElementById('quick-bar');
  if (quickBar) quickBar.style.display = '';
  if (notificationsTimer) {
    clearInterval(notificationsTimer);
    notificationsTimer = null;
  }
  disconnectRealtime();
  const notifBtn = document.getElementById('btn-notif');
  const notifBadge = document.getElementById('notif-badge');
  if (notifBtn) notifBtn.style.display = '';
  if (notifBadge) {
    notifBadge.textContent = '0';
    notifBadge.style.display = 'none';
  }

  // Limpar campos do form
  const emailIn = document.getElementById('login-email');
  const senhaIn = document.getElementById('login-senha');
  const errorDiv = document.getElementById('login-error');
  if (senhaIn) senhaIn.value = '';
  if (errorDiv) {
    if (showExpired) {
      errorDiv.textContent = 'Sessão expirada. Faça login novamente.';
      errorDiv.classList.add('visible');
    } else {
      errorDiv.classList.remove('visible');
    }
  }
}

document.addEventListener('DOMContentLoaded', init, { once: true });

// â”€â”€ Service Worker + Push Notifications â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
if ('serviceWorker' in navigator) {
  const isLocal = ['localhost', '127.0.0.1'].includes(window.location.hostname);
  navigator.serviceWorker.getRegistrations().then(regs => {
    regs.forEach(r => r.unregister());
  }).then(() => {
    if (isLocal) return; // em desenvolvimento, SW/cache atrapalha o teste de login
    return navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(reg => reg.update()).catch(() => {});
  });
}

function setupAtlasIntroOnce() {
  const intro = document.getElementById('atlas-intro');
  if (!intro) return;
  intro.style.pointerEvents = 'none';
  // Rede de seguranca: a intro nunca segura o login por mais de ~2,5s.
  setTimeout(() => intro.classList.add('is-hidden'), 2500);
  // Qualquer clique ou tecla pula a intro.
  const skip = () => intro.classList.add('is-hidden');
  document.addEventListener('pointerdown', skip, { once: true });
  document.addEventListener('keydown', skip, { once: true });
  const key = 'atlas_intro_seen';
  let seen = false;
  try { seen = localStorage.getItem(key) === '1'; } catch (_) {}
  if (seen) {
    intro.classList.add('is-hidden');
    return;
  }

  const steps = [
    { msg: 'Verificando credenciais', pct: 25, dur: 180 },
    { msg: 'Carregando dados escolares', pct: 55, dur: 200 },
    { msg: 'Aplicando permissões', pct: 80, dur: 180 },
    { msg: 'Iniciando sistema', pct: 100, dur: 160 },
  ];
  const bar = document.getElementById('atlas-intro-bar');
  const msg = document.getElementById('atlas-intro-msg');
  const pct = document.getElementById('atlas-intro-pct');
  const dot = document.getElementById('atlas-intro-dot');
  let current = 0;

  const finish = () => {
    if (dot) {
      dot.style.animation = 'none';
      dot.style.background = '#22c55e';
    }
    try { localStorage.setItem(key, '1'); } catch (_) {}
    setTimeout(() => {
      intro.classList.add('is-exiting');
      setTimeout(() => intro.classList.add('is-hidden'), 450);
    }, 200);
  };

  const runStep = () => {
    if (current >= steps.length) {
      finish();
      return;
    }
    const step = steps[current];
    if (msg) {
      msg.style.opacity = '0';
      setTimeout(() => {
        msg.textContent = step.msg;
        msg.style.opacity = '1';
      }, 150);
    }
    if (bar) bar.style.width = step.pct + '%';
    const startPct = current === 0 ? 0 : steps[current - 1].pct;
    const endPct = step.pct;
    const countDur = step.dur * .7;
    const startTime = performance.now();
    const animCount = (now) => {
      const progress = Math.min((now - startTime) / countDur, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      if (pct) pct.textContent = Math.round(startPct + (endPct - startPct) * eased) + '%';
      if (progress < 1) requestAnimationFrame(animCount);
    };
    requestAnimationFrame(animCount);
    current += 1;
    setTimeout(runStep, step.dur);
  };

  setTimeout(runStep, 500);
}

async function initPushNotifications() {
  if (!('Notification' in window) || !('serviceWorker' in navigator)) return;
  if (Notification.permission === 'denied') return;
  try {
    const vapidRes = await api.get('/push/vapid-public-key');
    const publicKey = vapidRes?.publicKey;
    if (!publicKey) return;
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') return;
    const reg = await navigator.serviceWorker.ready;
    const sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(publicKey),
    });
    const subJson = sub.toJSON();
    await api.post('/push/subscribe', {
      endpoint: subJson.endpoint,
      p256dh: subJson.keys.p256dh,
      auth_key: subJson.keys.auth,
    });
  } catch {}
}

function urlBase64ToUint8Array(base64String) {
  const padding = '='.repeat((4 - base64String.length % 4) % 4);
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
  const rawData = atob(base64);
  return Uint8Array.from([...rawData].map(c => c.charCodeAt(0)));
}

// ExpÃµe para chamada apÃ³s login
window.initPushNotifications = initPushNotifications;

// â”€â”€ Helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
function consumeGoogleLoginResult() {
  const queryResult = consumeGoogleLoginQueryResult();
  if (queryResult) return queryResult;

  if (!window.location.hash.startsWith('#atlas_google=')) return null;

  const raw = window.location.hash.slice('#atlas_google='.length);
  window.history.replaceState(null, document.title, window.location.pathname + window.location.search);

  try {
    const payload = JSON.parse(decodeURIComponent(raw));
    if (!payload.ok) {
      return { ok: false, error: payload.error || 'Não foi possível entrar com o Google.' };
    }

    const token = payload.token;
    localStorage.removeItem('atlas_token');
    localStorage.removeItem('atlas_refresh');
    sessionStorage.removeItem('atlas_token');
    sessionStorage.removeItem('atlas_refresh');
    if (token?.mfa_required) {
      if (token.mfa_pending_token) api.auth.mfa.setPendingToken(token.mfa_pending_token);
      return { ok: true, mfa_required: true, mfa_setup_required: !!token.mfa_setup_required };
    }

    auth.storeSession(token, false);
    return { ok: true };
  } catch {
    return { ok: false, error: 'Não foi possível concluir o login com o Google.' };
  }
}

function consumeGoogleLoginQueryResult() {
  const url = new URL(window.location.href);
  const params = url.searchParams;
  const googleErrorCodes = new Set([
    'usuario_nao_cadastrado',
    'usuario_inativo',
    'email_nao_verificado',
    'dominio_nao_permitido',
    'oauth_state_invalido',
    'oauth_token_exchange_failed',
    'oauth_userinfo_failed',
    'database_error',
    'oauth_callback_failed',
    'google_oauth_failed',
  ]);
  const hasGoogleResult =
    params.has('google_success') ||
    params.has('google_mfa') ||
    googleErrorCodes.has(params.get('error') || '');
  if (!hasGoogleResult) return null;

  const errorCode = params.get('error');
  const result = errorCode
    ? { ok: false, error: googleOauthErrorMessage(errorCode) }
    : {
        ok: true,
        mfa_required: params.get('google_mfa') === '1',
        mfa_setup_required: params.get('mfa_setup_required') === '1',
      };

  ['google_success', 'google_mfa', 'mfa_setup_required', 'error'].forEach((key) => {
    params.delete(key);
  });
  const clean = `${url.pathname}${params.toString() ? `?${params.toString()}` : ''}${url.hash || ''}`;
  window.history.replaceState(null, document.title, clean);
  return result;
}

function googleOauthErrorMessage(code) {
  const messages = {
    usuario_nao_cadastrado: 'Conta nao cadastrada. Solicite seu cadastro antes de usar o Google.',
    usuario_inativo: 'Usuário inativo. Procure a direção ou o administrador da escola.',
    email_nao_verificado: 'E-mail Google nao verificado pelo provedor.',
    dominio_nao_permitido: 'Use um e-mail institucional autorizado.',
    oauth_state_invalido: 'Sua sessão expirou. Faça login novamente.',
    oauth_token_exchange_failed: 'Nao foi possivel confirmar o login com o Google.',
    oauth_userinfo_failed: 'Nao foi possivel buscar os dados da conta Google.',
    database_error: 'Nao foi possivel concluir o login agora. Tente novamente.',
    oauth_callback_failed: 'Nao foi possivel concluir o login com o Google.',
    google_oauth_failed: 'Nao foi possivel concluir o login com o Google.',
  };
  return messages[code] || messages.oauth_callback_failed;
}

function capitalize(s) {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}

function initCookieConsent() {
  if (localStorage.getItem('atlas_cookie_ok') === '1') return;
  const banner = document.createElement('div');
  banner.className = 'cookie-consent';
  banner.innerHTML = `
    <div>
      <strong>Cookies do ATLAS</strong>
      <span>Usamos apenas cookies e armazenamento local necessários para login, segurança e preferências.</span>
      <span><a href="politica-privacidade.html">Política de Privacidade</a> | <a href="termos-uso.html">Termos de Uso</a></span>
    </div>
    <button id="btn-cookie-ok" type="button">Aceitar</button>`;
  document.body.appendChild(banner);
  banner.querySelector('#btn-cookie-ok')?.addEventListener('click', () => {
    localStorage.setItem('atlas_cookie_ok', '1');
    banner.remove();
  });
}

// â”€â”€ ConfiguraÃ§Ãµes da Escola (cÃ³digo para diretor) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

async function renderEscolaConfig() {
  let codigoEscola = null;

  setTimeout(async () => {
    try {
      const res = await api.auth.escolaCodigo();
      codigoEscola = res.codigo;
      document.getElementById('escola-codigo-display').textContent = codigoEscola;
    } catch (e) {
      document.getElementById('escola-codigo-display').textContent = 'Erro ao carregar.';
    }

    document.getElementById('btn-copiar-codigo-escola')?.addEventListener('click', () => {
      if (!codigoEscola) return;
      navigator.clipboard?.writeText(codigoEscola).catch(() => {});
      const btn = document.getElementById('btn-copiar-codigo-escola');
      btn.textContent = 'Copiado!';
      setTimeout(() => { btn.textContent = 'Copiar código'; }, 2000);
    });
  }, 0);

  return `
    <div class="page-header"><h1>Configurações da Escola</h1></div>
    <div class="card" style="max-width:480px;margin-top:24px">
      <h3 style="margin-bottom:16px">Código de Acesso da Escola</h3>
      <p style="font-size:14px;color:var(--text-light);margin-bottom:20px;line-height:1.6">
        Compartilhe este código com os alunos para que eles possam vincular suas contas à escola.
        Apenas diretores podem ver este código.
      </p>
      <div id="escola-codigo-display"
        style="font-size:28px;font-weight:900;letter-spacing:4px;text-align:center;
               background:var(--sidebar-bg,#1e293b);color:#fff;border-radius:12px;
               padding:24px;margin-bottom:16px;font-family:monospace;min-height:80px;
               display:flex;align-items:center;justify-content:center">
        Carregando...
      </div>
      <button id="btn-copiar-codigo-escola" class="btn btn-primary" style="width:100%">
        Copiar código
      </button>
    </div>`;
}

// â”€â”€ Gate de acesso obrigatÃ³rio (vinculaÃ§Ã£o bloqueante) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

function _removeGate() {
  document.getElementById('atlas-access-gate')?.remove();
}

function showAccessGate(me) {
  _removeGate();
  const gate = document.createElement('div');
  gate.id = 'atlas-access-gate';
  gate.style.cssText = [
    'position:fixed', 'inset:0', 'z-index:9999',
    'background:var(--bg,#f1f5f9)',
    'display:flex', 'align-items:center', 'justify-content:center',
    'flex-direction:column', 'padding:24px', 'overflow-y:auto',
  ].join(';');

  if (me.access_status === 'pending_email_verification') {
    gate.innerHTML = _gateHtmlEmailVerification();
  } else if (me.access_status === 'pending_responsible') {
    gate.innerHTML = me.perfil === 'aluno'
      ? _gateHtmlAlunoEsperandoResponsavel(me.access_token_responsavel || me.codigo_responsavel)
      : _gateHtmlResponsavelVincular();
  } else if (me.access_status === 'pending_school') {
    gate.innerHTML = _gateHtmlVincularEscola();
  }

  document.body.appendChild(gate);
  _bindGateEvents(me);
}

function _gateHtmlEmailVerification() {
  return `
    <div style="max-width:460px;width:100%">
      <div style="font-size:36px;margin-bottom:8px;text-align:center">✉</div>
      <h2 style="font-size:18px;font-weight:800;color:var(--sidebar-bg,#1e293b);margin-bottom:8px;text-align:center">
        Verifique seu e-mail
      </h2>
      <p style="font-size:14px;color:var(--text-light,#64748b);margin-bottom:20px;text-align:center;line-height:1.6">
        Seu acesso só será liberado após a confirmação do e-mail. Reenvie o link e depois atualize o status.
      </p>
      <div id="gate-email-error" class="login-error" style="margin-top:8px"></div>
      <button id="gate-email-submit" class="btn btn-primary" style="width:100%;margin-top:14px">
        Enviar link de verificacao
      </button>
      <button id="gate-check-status" class="btn btn-secondary" style="width:100%;margin-top:10px">
        Atualizar status
      </button>
      <button id="gate-logout" class="btn btn-secondary" style="width:100%;margin-top:10px">Sair</button>
    </div>`;
}

function _gateHtmlAlunoEsperandoResponsavel(token) {
  return `
    <div style="max-width:460px;width:100%;text-align:center">
      <h2 style="font-size:18px;font-weight:800;color:var(--sidebar-bg,#1e293b);margin-bottom:8px">
        Aguardando vínculo com responsável
      </h2>
      <p style="font-size:14px;color:var(--text-light,#64748b);margin-bottom:24px;line-height:1.6">
        Sua conta precisa ser vinculada a um responsável antes de acessar o ATLAS. Compartilhe o código abaixo com seu responsável. Ele deverá usar esse código ao criar ou acessar a conta dele.
      </p>
      <div style="font-size:26px;font-weight:900;letter-spacing:3px;text-align:center;
           background:var(--sidebar-bg,#1e293b);color:#fff;border-radius:12px;
           padding:20px 24px;margin-bottom:14px;font-family:monospace">
        ${token || '—'}
      </div>
      <button id="gate-copy-token" class="btn btn-secondary" style="margin-bottom:20px">
        Copiar código
      </button>
      <hr style="border:none;border-top:1px solid var(--border,#e2e8f0);margin-bottom:20px">
      <button id="gate-check-status" class="btn btn-primary" style="width:100%;margin-bottom:10px">
        Já vinculei - verificar agora
      </button>
      <button id="gate-logout" class="btn btn-secondary" style="width:100%">Sair</button>
    </div>`;
}

function _gateHtmlResponsavelVincular() {
  return `
    <div style="max-width:420px;width:100%">
      <h2 style="font-size:18px;font-weight:800;color:var(--sidebar-bg,#1e293b);margin-bottom:8px;text-align:center">
        Vincular aluno
      </h2>
      <p style="font-size:14px;color:var(--text-light,#64748b);margin-bottom:20px;text-align:center;line-height:1.6">
        Informe o código ATL fornecido pelo aluno para vincular sua conta de responsável.
      </p>
      <div class="field">
        <label for="gate-resp-code">Código do aluno</label>
        <input id="gate-resp-code" placeholder="ATL-XXXX-XXXX" maxlength="13"
          style="text-transform:uppercase;font-size:18px;text-align:center;letter-spacing:2px">
      </div>
      <div id="gate-resp-error" class="login-error" style="margin-top:8px"></div>
      <button id="gate-resp-submit" class="btn btn-primary" style="width:100%;margin-top:14px">
        Vincular
      </button>
      <button id="gate-logout" class="btn btn-secondary" style="width:100%;margin-top:10px">Sair</button>
    </div>`;
}

function _gateHtmlVincularEscola() {
  return `
    <div style="max-width:420px;width:100%">
      <div style="font-size:36px;margin-bottom:8px;text-align:center;color:var(--primary)"><i class="ph ph-buildings"></i></div>
      <h2 style="font-size:18px;font-weight:800;color:var(--sidebar-bg,#1e293b);margin-bottom:8px;text-align:center">
        Vincular à Escola
      </h2>
      <p style="font-size:14px;color:var(--text-light,#64748b);margin-bottom:20px;text-align:center;line-height:1.6">
        Informe o código escolar para liberar o acesso completo ao ATLAS.
        Solicite o código ao Diretor da sua escola.
      </p>
      <div class="field">
        <label for="gate-school-code">Código escolar</label>
        <input id="gate-school-code" placeholder="ES-XXXX-XXXX" maxlength="12"
          style="text-transform:uppercase;font-size:18px;text-align:center;letter-spacing:2px">
      </div>
      <div id="gate-school-error" class="login-error" style="margin-top:8px"></div>
      <button id="gate-school-submit" class="btn btn-primary" style="width:100%;margin-top:14px">
        Vincular Escola
      </button>
      <button id="gate-logout" class="btn btn-secondary" style="width:100%;margin-top:10px">Sair</button>
    </div>`;
}

function _bindGateEvents(me) {
  // Logout sempre disponÃ­vel
  document.getElementById('gate-logout')?.addEventListener('click', async () => {
    await auth.logout();
    window.location.reload();
  });

  // --- Aluno esperando responsÃ¡vel ---
  document.getElementById('gate-copy-token')?.addEventListener('click', () => {
    const token = me.access_token_responsavel || me.codigo_responsavel || '';
    navigator.clipboard?.writeText(token).catch(() => {});
    const btn = document.getElementById('gate-copy-token');
    if (btn) { btn.textContent = 'Copiado!'; setTimeout(() => { btn.textContent = 'Copiar código'; }, 2000); }
  });

  document.getElementById('gate-check-status')?.addEventListener('click', async () => {
    const btn = document.getElementById('gate-check-status');
    btn.disabled = true;
    btn.textContent = 'Verificando...';
    try {
      const fresh = normalizeUserPayload(await api.auth.me());
      auth.updateFromMe(fresh);
      _removeGate();
      if (fresh.access_status && fresh.access_status !== 'ok') {
        showAccessGate(fresh);
      } else {
        router.navigate('dashboard');
        setTimeout(() => initPushNotifications(), 3000);
      }
    } catch {
      btn.disabled = false;
      btn.textContent = me.access_status === 'pending_email_verification'
        ? 'Atualizar status'
        : 'Já vinculei - verificar agora';
    }
  });

  // --- ResponsÃ¡vel: vincular ao aluno ---
  document.getElementById('gate-email-submit')?.addEventListener('click', async () => {
    const btn = document.getElementById('gate-email-submit');
    const err = document.getElementById('gate-email-error');
    if (err) err.classList.remove('visible');
    btn.disabled = true;
    btn.textContent = 'Enviando...';
    try {
      await api.auth.resendVerification();
      if (err) {
        err.textContent = 'Link enviado. Verifique sua caixa de entrada.';
        err.classList.add('visible');
      }
    } catch (e) {
      if (err) {
        err.textContent = e.message;
        err.classList.add('visible');
      }
    } finally {
      btn.disabled = false;
      btn.textContent = 'Enviar link de verificacao';
    }
  });

  const respCode = document.getElementById('gate-resp-code');
  if (respCode) {
    respCode.focus();
    respCode.addEventListener('input', (e) => {
      const raw = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').replace(/^ATL/, '');
      const body = raw.slice(0, 8);
      e.target.value = `ATL-${body.slice(0, 4)}${body.length > 4 ? '-' + body.slice(4) : ''}`.replace(/-$/, '');
    });
  }

  document.getElementById('gate-resp-submit')?.addEventListener('click', async () => {
    const btn = document.getElementById('gate-resp-submit');
    const err = document.getElementById('gate-resp-error');
    const code = document.getElementById('gate-resp-code')?.value?.trim();
    if (err) err.classList.remove('visible');
    btn.disabled = true;
    btn.textContent = 'Vinculando...';
    try {
      await api.auth.vincularResponsavel(code);
      const fresh = normalizeUserPayload(await api.auth.me());
      auth.updateFromMe(fresh);
      _removeGate();
      if (fresh.access_status && fresh.access_status !== 'ok') {
        showAccessGate(fresh);
      } else {
        router.navigate('dashboard');
        setTimeout(() => initPushNotifications(), 3000);
      }
    } catch (e) {
      if (err) { err.textContent = e.message; err.classList.add('visible'); }
      btn.disabled = false;
      btn.textContent = 'Vincular';
    }
  });

  // --- Aluno: vincular ÃƒÂ  escola ---
  const schoolCode = document.getElementById('gate-school-code');
  if (schoolCode) {
    schoolCode.focus();
    schoolCode.addEventListener('input', (e) => {
      const raw = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').replace(/^ES/, '');
      const body = raw.slice(0, 8);
      e.target.value = `ES-${body.slice(0, 4)}${body.length > 4 ? '-' + body.slice(4) : ''}`.replace(/-$/, '');
    });
  }

  document.getElementById('gate-school-submit')?.addEventListener('click', async () => {
    const btn = document.getElementById('gate-school-submit');
    const err = document.getElementById('gate-school-error');
    const code = document.getElementById('gate-school-code')?.value?.trim();
    if (err) err.classList.remove('visible');
    btn.disabled = true;
    btn.textContent = 'Vinculando...';
    try {
      await api.auth.vincularEscola(code);
      const fresh = normalizeUserPayload(await api.auth.me());
      auth.updateFromMe(fresh);
      _removeGate();
      if (fresh.access_status && fresh.access_status !== 'ok') {
        showAccessGate(fresh);
      } else {
        router.navigate('dashboard');
        setTimeout(() => initPushNotifications(), 3000);
      }
    } catch (e) {
      if (err) { err.textContent = e.message; err.classList.add('visible'); }
      btn.disabled = false;
      btn.textContent = 'Vincular Escola';
    }
  });
}

// â”€â”€ Acessibilidade â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
const A11Y_KEY = 'atlas_a11y';

// Copia em memoria: se o navegador nao deixar gravar (modo privado, cota
// cheia, WebView restrito), mudar a fonte nao pode "esquecer" o tema escuro.
let a11yMem = null;

function getA11ySettings() {
  let salvo = null;
  try { salvo = JSON.parse(localStorage.getItem(A11Y_KEY)); } catch {}
  const s = { ...(salvo || {}), ...(a11yMem || {}) };
  // O tema pode ter sido trocado fora daqui (botao da tela de login).
  if (document.body) s.darkMode = document.body.classList.contains('dark-mode');
  return s;
}

function saveA11ySettings(s) {
  a11yMem = { ...s };
  // Modo privado (iOS Safari) ou cota cheia lançam exceção: as preferências
  // continuam valendo na sessão mesmo sem persistir.
  try { localStorage.setItem(A11Y_KEY, JSON.stringify(s)); } catch {}
}

function applyA11ySettings(s = getA11ySettings()) {
  const body = document.body;
  const sidebar = document.getElementById('sidebar');
  const contentPanel = document.getElementById('content-panel');
  const modalConfig = document.getElementById('modal-config');

  // Tamanho de fonte â€” aplica em todos os containers; o CSS usa em para herdar
  const size = s.fontSize || 14;
  if (sidebar) sidebar.style.fontSize = size + 'px';
  if (contentPanel) contentPanel.style.fontSize = size + 'px';
  if (modalConfig) modalConfig.style.fontSize = size + 'px';

  // SaturaÃ§Ã£o e contraste â€” aplicados apenas no content-panel (nÃ£o na sidebar)
  const sat = s.saturation ?? 100;
  const contrast = s.contrast ? 1.4 : 1;
  if (contentPanel) contentPanel.style.filter = `saturate(${sat}%) contrast(${contrast})`;

  // Classe usada para reforÃ§ar bordas via CSS em alto contraste
  body.classList.toggle('high-contrast', !!s.contrast);

  // Sublinhar
  body.classList.toggle('underline-links', !!s.underline);

  // Tema escuro
  body.classList.toggle('dark-mode', !!s.darkMode);
}

function syncAccessibilityControls() {
  const s = getA11ySettings();

  const fontEl = document.getElementById('cfg-font-size');
  const fontVal = document.getElementById('cfg-font-val');
  const satEl  = document.getElementById('cfg-saturation');
  const satVal = document.getElementById('cfg-sat-val');
  const contEl = document.getElementById('cfg-contrast');
  const ulEl   = document.getElementById('cfg-underline');
  const dmEl   = document.getElementById('cfg-dark-mode');

  if (fontEl) { fontEl.value = s.fontSize || 14; }
  if (fontVal) fontVal.textContent = (s.fontSize || 14) + 'px';
  if (satEl)  { satEl.value = s.saturation ?? 100; }
  if (satVal) satVal.textContent = (s.saturation ?? 100) + '%';
  if (contEl) contEl.checked = !!s.contrast;
  if (ulEl)   ulEl.checked   = !!s.underline;
  if (dmEl)   dmEl.checked   = !!s.darkMode;
}

function initAccessibility() {
  // Aplica ao carregar
  applyA11ySettings();

  // Tamanho de fonte
  document.getElementById('cfg-font-size')?.addEventListener('input', (e) => {
    const val = parseInt(e.target.value);
    const s = getA11ySettings();
    s.fontSize = val;
    saveA11ySettings(s);
    applyA11ySettings(s);
    const el = document.getElementById('cfg-font-val');
    if (el) el.textContent = val + 'px';
  });

  // SaturaÃ§Ã£o
  document.getElementById('cfg-saturation')?.addEventListener('input', (e) => {
    const val = parseInt(e.target.value);
    const s = getA11ySettings();
    s.saturation = val;
    saveA11ySettings(s);
    applyA11ySettings(s);
    const el = document.getElementById('cfg-sat-val');
    if (el) el.textContent = val + '%';
  });

  // Alto contraste
  document.getElementById('cfg-contrast')?.addEventListener('change', (e) => {
    const s = getA11ySettings();
    s.contrast = e.target.checked;
    saveA11ySettings(s);
    applyA11ySettings(s);
  });

  // Sublinhar
  document.getElementById('cfg-underline')?.addEventListener('change', (e) => {
    const s = getA11ySettings();
    s.underline = e.target.checked;
    saveA11ySettings(s);
    applyA11ySettings(s);
  });

  // Tema escuro
  document.getElementById('cfg-dark-mode')?.addEventListener('change', (e) => {
    const s = getA11ySettings();
    s.darkMode = e.target.checked;
    saveA11ySettings(s);
    applyA11ySettings(s);
  });

  // Fallback do toggle de tema da tela de login: o bind principal vive no
  // react-shell.js, que depende de CDN externo (esm.sh). Se o CDN falhar ou o
  // navegador não suportar módulos, este delegado garante que o botão funcione.
  document.addEventListener('click', (ev) => {
    const btn = ev.target.closest?.('#login-theme-toggle');
    if (!btn || btn.dataset.atlasThemeBound === '1') return;
    const s = getA11ySettings();
    s.darkMode = !document.body.classList.contains('dark-mode');
    saveA11ySettings(s);
    applyA11ySettings(s);
    const dark = !!s.darkMode;
    btn.innerHTML = dark
      ? '<i class="ph ph-sun" aria-hidden="true"></i><span>Modo claro</span>'
      : '<i class="ph ph-moon-stars" aria-hidden="true"></i><span>Modo escuro</span>';
    btn.setAttribute('aria-label', dark ? 'Ativar modo claro' : 'Ativar modo escuro');
  });
}

// InicializaÃ§Ã£o protegida: evita binds duplicados em botÃµes, prompts e menus.
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init, { once: true });
} else {
  init();
}

// CorreÃ§Ã£o definitiva da barra lateral retrÃ¡til em todos os perfis.
// Usa captura e stopImmediatePropagation para impedir binds duplicados antigos.
(function bindAtlasSidebarFallback() {
  function applyCollapsed(collapsed) {
    if (typeof window.atlasSetSidebarCollapsed === 'function') {
      window.atlasSetSidebarCollapsed(collapsed);
      return;
    }
    const sidebar = document.getElementById('sidebar');
    if (!sidebar) return;
    sidebar.classList.toggle('collapsed', collapsed);
    document.body.classList.toggle('sidebar-collapsed', collapsed);
    document.querySelector('.header-logo')?.classList.toggle('collapsed', collapsed);
    localStorage.setItem('atlas_sidebar_collapsed', collapsed ? '1' : '0');
  }

  window.atlasToggleSidebar = function atlasToggleSidebar() {
    const sidebar = document.getElementById('sidebar');
    applyCollapsed(!sidebar?.classList.contains('collapsed'));
  };

  function bindButton() {
    const btn = document.getElementById('sidebar-toggle');
    if (!btn || btn.dataset.atlasBound === '1') return;
    btn.dataset.atlasBound = '1';
    btn.setAttribute('role', 'button');
    btn.setAttribute('tabindex', '0');
    btn.onclick = (event) => {
      event.preventDefault();
      event.stopPropagation();
      window.atlasToggleSidebar();
      return false;
    };
    btn.onkeydown = (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        window.atlasToggleSidebar();
      }
    };
  }

  document.addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target : event.target?.parentElement;
    const toggle = target?.closest?.('#sidebar-toggle');
    if (toggle) {
      event.preventDefault();
      event.stopPropagation();
      event.stopImmediatePropagation();
      window.atlasToggleSidebar();
      return;
    }
    const clickedInsideSidebar = target?.closest?.('#sidebar');
    if (window.atlasIsMobileViewport?.() && document.body.classList.contains('app-mobile-sidebar-open') && !clickedInsideSidebar) {
      window.atlasCloseMobileSidebar?.();
    }
  }, true);

  window.addEventListener('DOMContentLoaded', () => {
    applyCollapsed(localStorage.getItem('atlas_sidebar_collapsed') === '1');
    bindButton();
  });
  setInterval(bindButton, 500);
})();
