import { api } from './api.js';
import { notify } from './notify.js';

// ── Sessao compartilhada entre abas ─────────────────────────────────────────
// O login fica num cookie httpOnly unico do navegador: entrar com outra conta
// numa aba troca a conta de TODAS as abas. Sem aviso, a aba antiga continuava
// mostrando o perfil anterior enquanto agia (e salvava) como a conta nova.
// Agora cada login/logout e anunciado e as outras abas se atualizam.
const SESSAO_EVENTO = 'atlas_sessao_evento';
const AVISO_SESSAO = 'atlas_aviso_sessao';
const ABA_ID = Math.random().toString(36).slice(2);
const PERFIL_NOME = {
  admin: 'administrador', diretor: 'diretor', coordenador: 'coordenação',
  professor: 'professor', aluno: 'aluno', responsavel: 'responsável',
};
let canalSessao = null;
try { canalSessao = new BroadcastChannel('atlas-sessao'); } catch {}
let recarregando = false;
let avisoJaMostrado = false;

function chaveSessao(u) {
  return u ? `${u.usuario_id || u.id || ''}|${u.modo_suporte ? 'suporte' : ''}` : '';
}

function descreverConta(u) {
  const nome = String(u?.nome || '').trim().split(/\s+/)[0] || 'outra conta';
  const perfil = PERFIL_NOME[u?.perfil];
  return perfil ? `${nome} (${perfil})` : nome;
}

function anunciarSessao(user) {
  const msg = { origem: ABA_ID, chave: chaveSessao(user), nome: user?.nome || '', perfil: user?.perfil || '', t: Date.now() };
  try { canalSessao?.postMessage(msg); } catch {}
  // Fallback para navegadores sem BroadcastChannel (evento 'storage').
  try { localStorage.setItem(SESSAO_EVENTO, JSON.stringify(msg)); } catch {}
}

function guardarAviso(texto) {
  try { sessionStorage.setItem(AVISO_SESSAO, texto); } catch {}
}

function receberSessao(msg) {
  if (!msg || msg.origem === ABA_ID || recarregando) return;
  // Aba sem ninguem logado (tela de login) nao precisa reagir.
  if (!auth.user || chaveSessao(auth.user) === msg.chave) return;
  recarregando = true;
  guardarAviso(msg.chave
    ? `Você entrou como ${descreverConta(msg)} em outra aba. Esta aba foi atualizada para essa conta.`
    : 'Você saiu da conta em outra aba.');
  window.location.reload();
}

canalSessao?.addEventListener('message', (e) => receberSessao(e.data));
window.addEventListener('storage', (e) => {
  if (e.key !== SESSAO_EVENTO || !e.newValue) return;
  try { receberSessao(JSON.parse(e.newValue)); } catch {}
});

// Mostra o aviso guardado antes do recarregamento.
function mostrarAvisoSessao() {
  let texto = null;
  try { texto = sessionStorage.getItem(AVISO_SESSAO); sessionStorage.removeItem(AVISO_SESSAO); } catch {}
  if (!texto) return;
  avisoJaMostrado = true;
  setTimeout(() => notify.toast(texto, { type: 'warning', duration: 9000 }), 600);
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mostrarAvisoSessao, { once: true });
else mostrarAvisoSessao();

function persistableUser(user = {}) {
  const { codigo_responsavel, access_token_responsavel, ...safeUser } = user || {};
  return safeUser;
}

export const auth = {
  user: null,

  async login(email, senha, lembrar) {
    const data = await api.auth.login(email, senha, lembrar);
    if (!data?.mfa_required) this.storeSession(data, lembrar);
    return data;
  },

  async cadastro(nome, email, senha, lembrar, perfil = 'aluno', codigoResponsavel = null) {
    const data = await api.auth.cadastro(nome, email, senha, lembrar, perfil, codigoResponsavel);
    this.storeSession(data, lembrar);
    return data;
  },

  storeSession(data = {}, lembrar) {
    // O JWT de autenticação trafega EXCLUSIVAMENTE via cookie httpOnly definido pelo servidor.
    // Aqui guardamos apenas o perfil público do usuário para evitar flash de UI no reload.
    // lembrar=true  → perfil persiste no localStorage (sessão entre abas/dias).
    // lembrar=false → perfil fica em sessionStorage (some ao fechar o browser).
    const store = lembrar ? localStorage : sessionStorage;
    localStorage.removeItem('atlas_user');
    sessionStorage.removeItem('atlas_user');
    this.user = {
      id: data.id || data.usuario_id || null,
      usuario_id: data.usuario_id || data.id || null,
      nome: data.nome || 'Usuario',
      perfil: data.perfil || 'aluno',
      escola_id: data.escola_id || null,
      escola_nome: data.escola_nome || null,
      escola_codigo: data.escola_codigo || null,
      escola_vinculada_em: data.escola_vinculada_em || null,
      access_status: data.access_status || 'ok',
      access_token_responsavel: data.access_token_responsavel || null,
      email_verificado: !!data.email_verificado,
      aluno_id: data.aluno_id || null,
      aluno_nome: data.aluno_nome || null,
      aluno_turma_id: data.aluno_turma_id || null,
      aluno_turma_nome: data.aluno_turma_nome || null,
      aluno_responsavel_id: data.aluno_responsavel_id || null,
      aluno_responsavel_nome: data.aluno_responsavel_nome || null,
      responsavel_aluno_id: data.responsavel_aluno_id || null,
      responsavel_aluno_nome: data.responsavel_aluno_nome || null,
      responsavel_aluno_turma_id: data.responsavel_aluno_turma_id || null,
      responsavel_aluno_turma_nome: data.responsavel_aluno_turma_nome || null,
      codigo_responsavel: data.codigo_responsavel || null,
      responsavel_vinculado: !!data.responsavel_vinculado,
      pacotes: Array.isArray(data.pacotes) ? data.pacotes : [],
      pacote_redes_sociais_links: data.pacote_redes_sociais_links || null,
      modo_suporte: !!data.modo_suporte,
      impersonated_by: data.impersonated_by || null,
      suporte_sessao_id: data.suporte_sessao_id || null,
    };
    store.setItem('atlas_user', JSON.stringify(persistableUser(this.user)));
    anunciarSessao(this.user);
  },

  async logout() {
    try { await api.auth.logout(); } catch {}
    // O cookie httpOnly é apagado pelo backend no endpoint /auth/logout acima.
    // Aqui limpamos apenas o cache de perfil local.
    localStorage.removeItem('atlas_user');
    sessionStorage.removeItem('atlas_user');
    const tinhaConta = !!this.user;
    this.user = null;
    if (tinhaConta) anunciarSessao(null);
  },

  loadStored() {
    const raw = localStorage.getItem('atlas_user') || sessionStorage.getItem('atlas_user');
    if (raw) {
      try {
        const stored = JSON.parse(raw);
        // Admin nao tem mais expiracao local de 10 min: a sessao segue o cookie
        // como nos demais perfis. Limpa o campo legado de sessoes antigas.
        delete stored.admin_session_expires_at;
        this.user = stored;
        return true;
      } catch {}
    }
    return false;
  },

  isLoggedIn() {
    return !!this.user;
  },

  getAdminSessionExpiresAt() {
    // Sem logout automatico do admin: nenhuma expiracao local agendada.
    return null;
  },

  isAdminSessionExpired() {
    const expiresAt = this.getAdminSessionExpiresAt();
    return !!expiresAt && expiresAt <= Date.now();
  },

  getPerfil() {
    return this.user?.perfil || null;
  },

  getNome() {
    return this.user?.nome || 'Usuário';
  },

  getId() {
    return this.user?.id || null;
  },

  getEscolaNome() {
    return this.user?.escola_nome || null;
  },

  getEscolaCodigo() {
    return this.user?.escola_codigo || null;
  },

  getEscolaVinculadaEm() {
    return this.user?.escola_vinculada_em || null;
  },

  getCodigoResponsavel() {
    return this.user?.codigo_responsavel || null;
  },

  isAccessBlocked() {
    const status = this.user?.access_status;
    return status && status !== 'ok';
  },

  getPacotes() {
    return Array.isArray(this.user?.pacotes) ? this.user.pacotes : [];
  },

  getSocialLinks() {
    return this.user?.pacote_redes_sociais_links || null;
  },

  hasPackage(pacote) {
    return this.getPacotes().includes(pacote);
  },

  updateFromMe(me = {}) {
    if (!me) return;
    const anterior = this.user;
    const novoId = me.usuario_id || me.id || null;
    const anteriorId = anterior?.usuario_id || anterior?.id || null;
    // O servidor (cookie) e quem manda: se a conta mudou por fora desta aba,
    // nao reaproveita dados da conta anterior e avisa quem esta usando.
    const trocouConta = !!(anteriorId && novoId && String(anteriorId) !== String(novoId));
    if (trocouConta && !avisoJaMostrado) {
      avisoJaMostrado = true;
      setTimeout(() => notify.toast(`Você está conectado como ${descreverConta(me)}. A conta foi trocada em outra aba.`, { type: 'warning', duration: 9000 }), 600);
    }
    this.user = {
      ...(trocouConta ? {} : (anterior || {})),
      id: me.id || me.usuario_id || this.user?.id || null,
      usuario_id: me.usuario_id || me.id || this.user?.usuario_id || null,
      nome: me.nome || this.user?.nome || 'Usuario',
      perfil: me.perfil || this.user?.perfil || 'aluno',
      escola_id: me.escola_id || null,
      escola_nome: me.escola_nome || null,
      escola_codigo: me.escola_codigo || null,
      escola_vinculada_em: me.escola_vinculada_em || null,
      access_status: me.access_status || 'ok',
      access_token_responsavel: me.access_token_responsavel || null,
      email_verificado: !!me.email_verificado,
      aluno_id: me.aluno_id || null,
      aluno_nome: me.aluno_nome || null,
      aluno_turma_id: me.aluno_turma_id || null,
      aluno_turma_nome: me.aluno_turma_nome || null,
      aluno_responsavel_id: me.aluno_responsavel_id || null,
      aluno_responsavel_nome: me.aluno_responsavel_nome || null,
      responsavel_aluno_id: me.responsavel_aluno_id || null,
      responsavel_aluno_nome: me.responsavel_aluno_nome || null,
      responsavel_aluno_turma_id: me.responsavel_aluno_turma_id || null,
      responsavel_aluno_turma_nome: me.responsavel_aluno_turma_nome || null,
      codigo_responsavel: me.codigo_responsavel || null,
      responsavel_vinculado: !!me.responsavel_vinculado,
      pacotes: Array.isArray(me.pacotes) ? me.pacotes : [],
      pacote_redes_sociais_links: me.pacote_redes_sociais_links || null,
      modo_suporte: !!me.modo_suporte,
      impersonated_by: me.impersonated_by || null,
      suporte_sessao_id: me.suporte_sessao_id || null,
    };
    delete this.user.admin_session_expires_at;
    const rawLocal = localStorage.getItem('atlas_user');
    const targetStore = rawLocal ? localStorage : sessionStorage;
    targetStore.setItem('atlas_user', JSON.stringify(persistableUser(this.user)));
    // Entrar/sair do modo suporte tambem troca a conta do cookie.
    if (anterior && chaveSessao(anterior) !== chaveSessao(this.user)) anunciarSessao(this.user);
  },

  getAccessStatus() {
    const status = this.user?.access_status;
    if (!status || status === 'ok') {
      return { status: 'ok', block_reason: null, blocked: false };
    }
    if (status === 'pending_responsible') {
      return { status, block_reason: 'responsavel', blocked: true, message: 'Vincule responsável' };
    }
    if (status === 'pending_email_verification') {
      return { status, block_reason: 'email', blocked: true, message: 'Confirme seu e-mail' };
    }
    if (status === 'pending_school') {
      return { status, block_reason: 'escola', blocked: true, message: 'Vincule escola' };
    }
    return { status, blocked: false };
  },

  isSupportMode() {
    return !!this.user?.modo_suporte;
  },
};
