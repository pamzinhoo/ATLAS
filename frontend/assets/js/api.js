const DEFAULT_API_BASE = (() => {
  if (typeof window === 'undefined') return '/api';
  const host = window.location.hostname || 'localhost';

  if (host === 'localhost' || host === '127.0.0.1') {
    return `${window.location.protocol}//${host}:8000/api`;
  }

  return `${window.location.origin}/api`;
})();

const API_BASE =
  (typeof window !== 'undefined' && window.ATLAS_CONFIG?.apiUrl) ||
  DEFAULT_API_BASE;
const API_ORIGIN = API_BASE.replace(/\/api\/?$/, '');
const MFA_PENDING_STORAGE_KEY = 'atlas_mfa_pending_token';
let mfaPendingToken = typeof sessionStorage !== 'undefined'
  ? sessionStorage.getItem(MFA_PENDING_STORAGE_KEY)
  : null;
let refreshPromise = null;
let refreshStopped = false;

function setMfaPendingToken(token) {
  mfaPendingToken = token || null;
  if (typeof sessionStorage === 'undefined') return;
  if (mfaPendingToken) sessionStorage.setItem(MFA_PENDING_STORAGE_KEY, mfaPendingToken);
  else sessionStorage.removeItem(MFA_PENDING_STORAGE_KEY);
}

function hasMfaPendingToken() {
  return !!mfaPendingToken || (
    typeof sessionStorage !== 'undefined' &&
    !!sessionStorage.getItem(MFA_PENDING_STORAGE_KEY)
  );
}

function resetRefreshState() {
  refreshStopped = false;
}

function markRefreshStopped() {
  refreshStopped = true;
}

function stopRefreshAttempts() {
  if (refreshStopped) return;
  refreshStopped = true;
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('atlas:logout', { detail: 'expired' }));
  }
}

// Erros de validacao do FastAPI/Pydantic (422) vem em `detail` como uma
// LISTA de objetos {type, loc, msg, input}, nao uma string - sem isso,
// `new Error(detail)` vira "[object Object],[object Object],...".
function formatErrorDetail(detail) {
  if (Array.isArray(detail)) {
    return detail.map(item => {
      if (item && typeof item === 'object') {
        const campo = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : '';
        return campo ? `${campo}: ${item.msg || 'inválido'}` : (item.msg || 'Erro de validação');
      }
      return String(item);
    }).join('; ');
  }
  if (detail && typeof detail === 'object') return detail.msg || 'Erro de validação';
  return detail;
}

function apiFetch(path, options = {}) {
  return fetch(`${API_BASE}${path}`, {
    ...options,
    credentials: 'include',
  });
}

async function requestRaw(method, path, body = null, isForm = false) {
  const headers = {};
  if (body && !isForm) headers['Content-Type'] = 'application/json';
  if (mfaPendingToken && path.startsWith('/auth/mfa/')) {
    headers['X-ATLAS-MFA-Pending'] = mfaPendingToken;
  }

  const opts = { method, headers, credentials: 'include' };
  if (body) opts.body = isForm ? body : JSON.stringify(body);

  let res;
  try {
    res = await apiFetch(path, opts);
  } catch {
    throw new Error('Sem conexão com o servidor. Verifique sua internet ou tente novamente.');
  }

  // Estas rotas nunca devem tentar refresh automático em 401
  const isAuthRoute = path.startsWith('/auth/login') || path.startsWith('/auth/logout') || path.startsWith('/auth/refresh') || path.startsWith('/auth/google') || path.startsWith('/auth/mfa/') || path.startsWith('/auth/password-reset') || path.startsWith('/auth/magic-link');

  if (res.status === 401 && !isAuthRoute) {
    if (hasMfaPendingToken()) {
      throw new Error('Conclua a verificação em dois fatores para iniciar a sessão.');
    }
    const refreshed = await tryRefresh();
    if (refreshed) return requestRaw(method, path, body, isForm);
    if (path.startsWith('/auth/me')) stopRefreshAttempts();
    const expired = new Error('Sessão expirada. Faça login novamente.');
    expired.status = 401;
    throw expired;
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Erro desconhecido' }));
    const detail = err.detail === 'usuario_inativo'
      ? 'Usuário inativo. Procure a direção ou o administrador da escola.'
      : formatErrorDetail(err.detail) || 'Erro na requisição';
    const requestError = new Error(detail);
    requestError.status = res.status;
    requestError.code = err.detail || null;
    throw requestError;
  }
  if (res.status === 204) return null;
  const data = await res.json();
  if (data?.mfa_pending_token) {
    setMfaPendingToken(data.mfa_pending_token);
  } else if (path.startsWith('/auth/mfa/verify') || path.startsWith('/auth/mfa/backup-verify') || path.startsWith('/auth/mfa/confirm')) {
    setMfaPendingToken(null);
    resetRefreshState();
  } else if (path.startsWith('/auth/login') || path.startsWith('/auth/logout')) {
    setMfaPendingToken(null);
    if (path.startsWith('/auth/login')) resetRefreshState();
  }
  return data;
}

// Requisicoes de escrita (POST/PUT/PATCH/DELETE) identicas (mesmo metodo +
// rota + corpo) feitas enquanto uma anterior ainda esta em andamento
// reaproveitam a mesma promise em vez de disparar uma nova chamada ao
// servidor. Isso evita registros duplicados/quadruplicados (ex: ticket de
// suporte, comunicado, etc.) quando o usuario clica no botao de enviar mais
// de uma vez rapidamente antes da primeira resposta chegar.
const _pendingMutations = new Map();

function request(method, path, body = null, isForm = false) {
  if (method === 'GET') return requestRaw(method, path, body, isForm);

  const dedupeKey = `${method} ${path} ${isForm ? '[form]' : JSON.stringify(body || {})}`;
  const inFlight = _pendingMutations.get(dedupeKey);
  if (inFlight) return inFlight;

  const exec = requestRaw(method, path, body, isForm).finally(() => {
    if (_pendingMutations.get(dedupeKey) === exec) _pendingMutations.delete(dedupeKey);
  });
  _pendingMutations.set(dedupeKey, exec);
  return exec;
}

async function tryRefresh() {
  if (hasMfaPendingToken()) return false;
  if (refreshStopped) return false;
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await apiFetch('/auth/refresh', { method: 'POST' });
        if (res.ok) {
          const data = await res.json().catch(() => null);
          if (data?.mfa_required) {
            if (data.mfa_pending_token) setMfaPendingToken(data.mfa_pending_token);
            markRefreshStopped();
            return false;
          }
          resetRefreshState();
          return true;
        }
        if ([401, 403, 429].includes(res.status) && !hasMfaPendingToken()) {
          stopRefreshAttempts();
        }
        return false;
      } catch {
        return false;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

export const api = {
  get: (path) => request('GET', path),
  post: (path, body) => request('POST', path, body),
  put: (path, body) => request('PUT', path, body),
  del: (path) => request('DELETE', path),
  upload: (path, formData) => request('POST', path, formData, true),
  uploadPut: (path, formData) => request('PUT', path, formData, true),

  auth: {
    login: (email, senha, lembrar) => request('POST', '/auth/login', { email, senha, lembrar }),
    cadastro: (nome, email, senha, lembrar, perfil = 'aluno', codigo_responsavel = null) =>
      request('POST', '/auth/cadastro', { nome, email, senha, lembrar, perfil, codigo_responsavel }),
    googleStartUrl: () => `${API_BASE}/auth/google/start`,
    logout: () => request('POST', '/auth/logout'),
    logoutAll: () => request('POST', '/auth/logout-all'),
    me: () => request('GET', '/auth/me'),
    meuHistorico: (limit = 50) => request('GET', `/auth/me/auditoria?limit=${limit}`),
    versaoAtual: () => request('GET', '/admin-global/versao-atual'),
    resendVerification: () => request('POST', '/auth/resend-verification'),
    consentimento: (v) => request('PUT', '/auth/consentimento', { consentimento: v }),
    vincularResponsavel: (codigo) => request('POST', '/auth/responsavel/vincular', { codigo }),
    vincularAlunoEscola: (codigo_escolar) => request('POST', '/auth/aluno/vincular-escola', { codigo_escolar }),
    vincularEscola: (codigo_escolar) => request('POST', '/auth/aluno/vincular-escola', { codigo_escolar }),
    escolaCodigo: () => request('GET', '/auth/escola/codigo'),
    passwordResetRequest: (email) => request('POST', '/auth/password-reset/request', { email }),
    passwordResetConfirm: (token, nova_senha) => request('POST', '/auth/password-reset/confirm', { token, nova_senha }),
    magicLinkRequest: (email) => request('POST', '/auth/magic-link/request', { email }),
    magicLinkConfirm: (token) => request('POST', '/auth/magic-link/confirm', { token }),
    mfa: {
      setPendingToken: (token) => setMfaPendingToken(token),
      clearPendingToken: () => setMfaPendingToken(null),
      hasPendingToken: () => hasMfaPendingToken(),
      verify: (totp_code) => request('POST', '/auth/mfa/verify', { totp_code }),
      backupVerify: (backup_code) => request('POST', '/auth/mfa/backup-verify', { backup_code }),
      setup: (senha = null) => request('POST', '/auth/mfa/setup', senha ? { senha } : {}),
      confirm: (totp_code) => request('POST', '/auth/mfa/confirm', { totp_code }),
      disable: (senha, totp_code) => request('POST', '/auth/mfa/disable', { senha, totp_code }),
      regenerateBackupCodes: (totp_code) => request('POST', '/auth/mfa/backup-codes/regenerate', { totp_code }),
      status: () => request('GET', '/auth/mfa/status'),
      emailVerify: (code) => request('POST', '/auth/mfa/email/verify', { code }),
      emailResend: () => request('POST', '/auth/mfa/email/resend', {}),
    },
  },
  notas: {
    list: (params = {}) => request('GET', '/notas/?' + new URLSearchParams(params)),
    create: (body) => request('POST', '/notas/', body),
    update: (id, body) => request('PUT', `/notas/${id}`, body),
    boletim: (alunoId, ano) => request('GET', `/notas/boletim/${alunoId}?ano_letivo=${ano}`),
  },
  frequencia: {
    list: (params = {}) => request('GET', '/frequencia/?' + new URLSearchParams(params)),
    batch: (body) => request('POST', '/frequencia/batch', body),
    percentual: (alunoId) => request('GET', `/frequencia/percentual/${alunoId}`),
    justificativas: (params = {}) => request('GET', '/frequencia/justificativas?' + new URLSearchParams(params)),
    criarJustificativa: (body) => request('POST', '/frequencia/justificativas', body),
    avaliarJustificativa: (id, status, obs) => request('PUT', `/frequencia/justificativas/${id}?status=${status}&obs=${obs || ''}`),
  },
  comunicados: {
    list: (params = {}) => request('GET', '/comunicados/?' + new URLSearchParams(params)),
    create: (body) => request('POST', '/comunicados/', body),
    delete: (id) => request('DELETE', `/comunicados/${id}`),
    notificacoes: () => request('GET', '/comunicados/notificacoes'),
    marcarLida: (id) => request('PUT', `/comunicados/notificacoes/${id}/lida`),
    marcarTodasLidas: (tipo = '') => request('PUT', '/comunicados/notificacoes/lidas' + (tipo ? `?tipo=${encodeURIComponent(tipo)}` : '')),
    apagarNotificacao: (id) => request('DELETE', `/comunicados/notificacoes/${id}`),
    apagarTodasNotificacoes: () => request('DELETE', '/comunicados/notificacoes'),
  },
  chat: {
    historico: (turmaId) => request('GET', `/chat/historico/${turmaId}`),
    wsTicket: () => request('GET', '/chat/ws-ticket'),
  },
  realtime: {
    wsTicket: () => request('GET', '/realtime/ws-ticket'),
  },
  biblioteca: {
    livros: (params = {}) => request('GET', '/biblioteca/livros?' + new URLSearchParams(params)),
    criarLivro: (formData) => request('POST', '/biblioteca/livros', formData, true),
    emprestimos: (params = {}) => request('GET', '/biblioteca/emprestimos?' + new URLSearchParams(params)),
    emprestar: (body) => request('POST', '/biblioteca/emprestimos', body),
    devolver: (id, data) => request('PUT', `/biblioteca/emprestimos/${id}/devolver?data_real=${data}`),
  },
  cantina: {
    produtos: (params = {}) => request('GET', '/cantina/produtos?' + new URLSearchParams(params)),
    criarProduto: (body) => request('POST', '/cantina/produtos', body),
    atualizarProduto: (id, body) => request('PUT', `/cantina/produtos/${id}`, body),
    removerProduto: (id) => request('DELETE', `/cantina/produtos/${id}`),
    pixKey: () => request('GET', '/cantina/pix-key'),
    criarPedido: (itens) => request('POST', '/cantina/pedidos', { itens }),
    pedidos: () => request('GET', '/cantina/pedidos'),
    confirmarPedido: (id) => request('PUT', `/cantina/pedidos/${id}/confirmar`),
  },
  calendario: {
    list: (params = {}) => request('GET', '/calendario/?' + new URLSearchParams(params)),
    create: (body) => request('POST', '/calendario/', body),
    delete: (id) => request('DELETE', `/calendario/${id}`),
    syncSeed: () => request('POST', '/calendario/sync-seed'),
    seedNoticias: () => request('GET', '/calendario/seed-noticias'),
    turmasDisponiveis: () => request('GET', '/calendario/turmas-disponiveis'),
  },
  cronograma: {
    list: (params = {}) => request('GET', '/cronograma/?' + new URLSearchParams(params)),
    save: (body) => request('PUT', '/cronograma/', body),
  },
  laboratorios: {
    list: () => request('GET', '/laboratorios/'),
    reservas: (params = {}) => request('GET', '/laboratorios/reservas?' + new URLSearchParams(params)),
    reservar: (body) => request('POST', '/laboratorios/reservas', body),
    cancelar: (id) => request('DELETE', `/laboratorios/reservas/${id}`),
  },
  ranking: {
    get: (turmaId, mes) => request('GET', `/ranking/${turmaId}?mes=${mes || ''}`),
    recalcular: (turmaId, mes) => request('POST', `/ranking/recalcular/${turmaId}?mes=${mes}`),
  },
  admin: {
    metricas: () => request('GET', '/admin/metricas'),
    alunos: () => request('GET', '/admin/alunos'),
    criarAluno: (body) => request('POST', '/admin/alunos', body),
    deletarAluno: (id) => request('DELETE', `/admin/alunos/${id}`),
    professores: () => request('GET', '/admin/professores'),
    criarProfessor: (body) => request('POST', '/admin/professores', body),
    deletarProfessor: (id) => request('DELETE', `/admin/professores/${id}`),
    profissionais: () => request('GET', '/admin/profissionais'),
    criarProfissional: (body) => request('POST', '/admin/profissionais', body),
    turmas: () => request('GET', '/admin/turmas'),
    criarTurma: (body) => request('POST', '/admin/turmas', body),
    deletarTurma: (id) => request('DELETE', `/admin/turmas/${id}`),
    disciplinas: (turmaId) => request('GET', `/admin/disciplinas?turma_id=${turmaId || ''}`),
    criarDisciplina: (body) => request('POST', '/admin/disciplinas', body),
    minhasTurmas: () => request('GET', '/admin/minhas-turmas'),
    minhasDisciplinas: (turmaId) => request('GET', `/admin/minhas-disciplinas?turma_id=${turmaId || ''}`),
    alunosDaTurma: (turmaId) => request('GET', `/admin/minhas-turmas/${turmaId}/alunos`),
    auditoria: () => request('GET', '/admin/auditoria'),
    usuarios: () => request('GET', '/admin/usuarios'),
    responsaveisVinculados: () => request('GET', '/admin/responsaveis-vinculados'),
  },
  adminPlatform: {
    dashboard:      ()           => request('GET',  '/admin-global/dashboard'),
    escolas:        ()           => request('GET',  '/admin-global/escolas'),
    criarEscola:    (body)       => request('POST', '/admin-global/escolas', body),
    atualizarEscola:(id, body)   => request('PUT',  `/admin-global/escolas/${id}`, body),
    toggleEscola:   (id)         => request('PUT',  `/admin-global/escolas/${id}/toggle`),
    excluirEscola:  (id)         => request('DELETE', `/admin-global/escolas/${id}`),
    escola:         (id)         => request('GET',  `/admin-global/escolas/${id}`),
    usuarios:       (p = {})     => request('GET',  '/admin-global/usuarios?' + new URLSearchParams(p)),
    criarUsuario:   (body)       => request('POST', '/admin-global/usuarios', body),
    toggleUsuario:  (id)         => request('PUT',  `/admin-global/usuarios/${id}/toggle`),
    resetSenha:     (id, senha)  => request('PUT',  `/admin-global/usuarios/${id}/senha`, { senha }),
    atribuirEscola: (uid, eid)   => request('PUT',  `/admin-global/usuarios/${uid}/escola`, { escola_id: eid }),
    auditoria:      (p = {})     => request('GET',  '/admin-global/auditoria?' + new URLSearchParams(p)),
    sistema:        ()           => request('GET',  '/admin-global/sistema'),
    contratos:      ()           => request('GET',  '/contracts/admin'),
    atualizarContratoStatus: (id, status) => request('PATCH', `/contracts/admin/${id}/status`, { status }),
    excluirContrato: (id)        => request('DELETE', `/contracts/admin/${id}`),
    planos:         ()           => request('GET',  '/admin-global/planos'),
    criarPlano:     (body)       => request('POST', '/admin-global/planos', body),
    atualizarPlano: (id, body)   => request('PUT',  `/admin-global/planos/${id}`, body),
    duplicarPlano:  (id)         => request('POST', `/admin-global/planos/${id}/duplicar`),
    togglePlano:    (id)         => request('PUT',  `/admin-global/planos/${id}/toggle`),
    excluirPlano:   (id)         => request('DELETE', `/admin-global/planos/${id}`),
    vincularPlanoAdicional:   (escolaId, planoId) => request('POST', `/admin-global/escolas/${escolaId}/planos-adicionais`, { plano_id: planoId }),
    desvincularPlanoAdicional: (escolaId, vinculoId) => request('DELETE', `/admin-global/escolas/${escolaId}/planos-adicionais/${vinculoId}`),
    enviarComunicado: (body)     => request('POST', '/admin-global/comunicacao', body),
    listarAtualizacoes: ()       => request('GET', '/admin-global/atualizacoes'),
    publicarAtualizacao: (body)  => request('POST', '/admin-global/atualizacoes', body),
    excluirAtualizacao: (id)      => request('DELETE', `/admin-global/atualizacoes/${id}`),
    listarBackups:   ()          => request('GET', '/admin-global/backups'),
    gerarBackup:     ()          => request('POST', '/admin-global/backups/manual'),
    salvarBackup:     ()          => request('POST', '/admin-global/backups/manual'),
    listarDiretoresMfa: ()        => request('GET', '/admin-global/diretores'),
    resetMfaDiretor: (id)         => request('POST', `/admin-global/diretores/${id}/mfa/reset`),
    cantinaPixKey:      (escolaId) => request('GET', `/admin-global/cantinas/${escolaId}/pix-key`),
    atualizarCantinaPixKey: (escolaId, pix_key, pix_key_type, senha) =>
      request('PUT', `/admin-global/cantinas/${escolaId}/pix-key`, { pix_key, pix_key_type, senha }),
    suporteUsuarios: (p = {})    => request('GET', '/admin-global/suporte/usuarios?' + new URLSearchParams(p)),
    entrarModoSuporte: (id, body) => request('POST', `/admin-global/suporte/entrar-como/${id}`, body),
    finalizarModoSuporte: (body = {}) => request('POST', '/admin-global/suporte/finalizar', body),
  },
  coordenador: {
    turmas:            ()           => request('GET',  '/coordenador/turmas'),
    criarTurma:        (body)       => request('POST', '/coordenador/turmas', body),
    deletarTurma:      (id)         => request('DELETE', `/coordenador/turmas/${id}`),
    alunos:            ()           => request('GET',  '/coordenador/alunos'),
    centralPedagogica: (turmaId)    => request('GET',  '/coordenador/central-pedagogica' + (turmaId ? '?turma_id=' + turmaId : '')),
    designarAluno:     (alunoId, turmaId) => request('PUT', `/coordenador/alunos/${alunoId}/turma`, { turma_id: turmaId }),
    professores:       ()           => request('GET',  '/coordenador/professores'),
    disciplinas:       (turmaId)    => request('GET',  `/coordenador/disciplinas?turma_id=${turmaId || ''}`),
    criarDisciplina:   (body)       => request('POST', '/coordenador/disciplinas', body),
    atribuirProfessor: (discId, professorId) => request('PUT', `/coordenador/disciplinas/${discId}/professor`, { professor_id: professorId }),
    removerDisciplina: (id)         => request('DELETE', `/coordenador/disciplinas/${id}`),
  },
  conquistas: {
    list: (alunoId) => request('GET', `/conquistas/${alunoId ? '?aluno_id=' + alunoId : ''}`),
    verificar: (alunoId) => request('POST', `/conquistas/verificar/${alunoId}`),
    catalogo: () => request('GET', '/conquistas/catalogo'),
  },
  mural: {
    list: (turmaId) => request('GET', `/mural/${turmaId ? '?turma_id=' + turmaId : ''}`),
    create: (fd) => request('POST', '/mural/', fd, true),
    fixar: (id) => request('PUT', `/mural/${id}/fixar`),
    delete: (id) => request('DELETE', `/mural/${id}`),
  },
  reunioes: {
    slots: (params) => request('GET', '/reunioes/slots?' + new URLSearchParams(params || {})),
    criarSlot: (data, horario) => request('POST', `/reunioes/slots?data=${data}&horario=${horario}`),
    deletarSlot: (id) => request('DELETE', `/reunioes/slots/${id}`),
    agendar: (slotId, motivo) => request('POST', `/reunioes/agendar/${slotId}?motivo=${encodeURIComponent(motivo || '')}`),
    cancelar: (agId) => request('PUT', `/reunioes/agendamentos/${agId}/cancelar`),
    meusAgendamentos: () => request('GET', '/reunioes/meus-agendamentos'),
  },
  documentos: {
    list: () => request('GET', '/documentos/'),
    solicitar: (tipo) => request('POST', `/documentos/solicitar?tipo=${tipo}`),
    assinar: (id) => request('POST', `/documentos/${id}/assinar`),
  },
  analytics: {
    risco: (turmaId) => request('GET', `/analytics/risco-reprovacao${turmaId ? '?turma_id=' + turmaId : ''}`),
    desempenho: (turmaId) => request('GET', `/analytics/desempenho-turma/${turmaId}`),
    dashboardGeral: () => request('GET', '/analytics/dashboard-geral'),
  },
  saude: {
    list: (params = {}) => request('GET', '/saude/chamados?' + new URLSearchParams(params)),
    create: (body) => request('POST', '/saude/chamados', body),
    update: (id, body) => request('PUT', `/saude/chamados/${id}`, body),
  },
  suporte: {
    list: (params = {}) => request('GET', '/suporte/tickets?' + new URLSearchParams(params)),
    create: (body) => request('POST', '/suporte/tickets', body),
    update: (id, body) => request('PUT', `/suporte/tickets/${id}`, body),
  },
};

export function getApiBase() {
  return API_BASE;
}

// URL absoluta do backend, usada apenas onde uma origem relativa nao serve:
// o handshake de WebSocket vai direto para o backend (o proxy do front so
// encaminha HTTP normal), entao nao pode usar o caminho relativo de API_BASE.
export function getWsApiBase() {
  return (typeof window !== 'undefined' && window.ATLAS_CONFIG?.wsApiUrl) || API_BASE;
}

export function resolveApiAssetUrl(path) {
  if (!path) return '';
  if (/^https?:\/\//i.test(path)) return path;
  if (path.startsWith('/')) return `${API_ORIGIN}${path}`;
  return `${API_ORIGIN}/${path}`;
}
