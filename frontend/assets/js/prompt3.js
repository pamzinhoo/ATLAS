import { api } from './api.js';
import { auth } from './auth.js';
import { notify } from './notify.js';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}

function fmtDate(value) {
  if (!value) return '-';
  try {
    return new Date(value).toLocaleString('pt-BR');
  } catch {
    return String(value);
  }
}

function statusBadge(status) {
  const map = {
    aberto: 'badge-blue',
    andamento: 'badge-yellow',
    resolvido: 'badge-green',
    encerrado: 'badge-gray',
    pendente: 'badge-yellow',
    agendado: 'badge-blue',
    em_atendimento: 'badge-yellow',
    concluido: 'badge-green',
  };
  const labels = {
    aberto: 'Aberto', andamento: 'Em andamento', resolvido: 'Resolvido', encerrado: 'Encerrado',
    pendente: 'Pendente', agendado: 'Agendado', em_atendimento: 'Em atendimento', concluido: 'Concluído',
  };
  return `<span class="badge ${map[status] || 'badge-blue'}">${esc(labels[status] || status || '-')}</span>`;
}

const SAUDE_STATUS_LABELS = {
  pendente: 'Pendente',
  agendado: 'Agendado',
  em_atendimento: 'Em atendimento',
  concluido: 'Concluído',
};

function refresh(route) {
  window.atlasNav?.(route);
}

export async function renderPrompt3Suporte() {
  const perfil = auth.getPerfil();
  const canSeeSchool = perfil === 'diretor';
  let tickets = [];
  try { tickets = await api.suporte.list(); } catch {}

  setTimeout(() => {
    document.getElementById('btn-p3-ticket-add')?.addEventListener('click', () => {
      document.getElementById('p3-ticket-modal')?.classList.add('open');
    });
    document.getElementById('p3-ticket-modal-close')?.addEventListener('click', () => {
      document.getElementById('p3-ticket-modal')?.classList.remove('open');
    });
    document.getElementById('btn-p3-ticket-save')?.addEventListener('click', async (e) => {
      const btn = e.currentTarget;
      if (btn.dataset.busy === '1') return; // evita duplo clique enviando o ticket 2x/4x
      const titulo = document.getElementById('p3-ticket-titulo')?.value?.trim();
      const categoria = document.getElementById('p3-ticket-categoria')?.value?.trim();
      const descricao = document.getElementById('p3-ticket-desc')?.value?.trim();
      const prioridade = (document.getElementById('p3-ticket-prioridade')?.value || 'media').toLowerCase();
      const pessoal = !!document.getElementById('p3-ticket-pessoal')?.checked;
      if (!titulo || !categoria || !descricao) {
        alert('Preencha título, categoria e descrição.');
        return;
      }
      btn.dataset.busy = '1';
      btn.disabled = true;
      try {
        await api.suporte.create({ titulo, categoria, descricao, prioridade, pessoal });
        notify.success('Ticket enviado com sucesso.');
        refresh('suporte');
      } catch (e) {
        alert(e.message);
      } finally {
        btn.disabled = false;
        delete btn.dataset.busy;
      }
    });
  }, 50);

  return `
    <div class="page-header"><h2>Suporte</h2></div>
    <div style="display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:12px;flex-wrap:wrap">
      <p style="color:var(--text-light);margin:0">${canSeeSchool ? 'Diretor acompanha apenas tickets da própria escola.' : 'Você acompanha apenas os seus tickets.'}</p>
      <button class="btn btn-primary" id="btn-p3-ticket-add">+ Abrir Ticket</button>
    </div>
    <div class="card">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Protocolo</th><th>Título</th><th>Categoria</th><th>Prioridade</th><th>Status</th><th>Descrição</th></tr></thead>
          <tbody>
            ${tickets.map(t => `
              <tr>
                <td><strong>${esc(t.protocolo || `#${t.id}`)}</strong><br><small>${fmtDate(t.created_at)}</small></td>
                <td><strong>${esc(t.titulo || '-')}</strong>${t.resposta_admin ? `<br><small style="color:var(--text-light)">Retorno: ${esc(t.resposta_admin)}</small>` : ''}</td>
                <td>${esc(t.categoria)}</td>
                <td>${esc(t.prioridade || '-')}</td>
                <td>${statusBadge(t.status)}</td>
                <td>${esc(t.descricao || '-')}</td>
              </tr>
            `).join('') || '<tr><td colspan="6" style="text-align:center;color:var(--text-light);padding:24px">Nenhum ticket encontrado.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
    <div class="modal-overlay" id="p3-ticket-modal">
      <div class="modal" style="max-width:640px">
        <div class="modal-header"><h3>Abrir ticket para o Admin</h3><button class="modal-close" id="p3-ticket-modal-close" aria-label="Fechar">✕</button></div>
        <div class="form-row">
          <div class="field"><label>Prioridade</label><select id="p3-ticket-prioridade"><option value="baixa">Baixa</option><option value="media" selected>Média</option><option value="alta">Alta</option><option value="critica">Crítica</option></select></div>
          <div class="field"><label>Categoria</label><input id="p3-ticket-categoria" placeholder="Login, Cantina, Comunicação..."></div>
          <div class="field" style="grid-column:1/-1"><label>Título</label><input id="p3-ticket-titulo" placeholder="Resumo do problema"></div>
          <div class="field" style="grid-column:1/-1"><label>Descrição</label><textarea id="p3-ticket-desc" rows="5" placeholder="Explique o problema com detalhes"></textarea></div>
          <div class="field" style="grid-column:1/-1"><label style="display:flex;align-items:center;gap:8px;font-weight:normal"><input type="checkbox" id="p3-ticket-pessoal" style="width:auto"> Assunto pessoal (o diretor da escola não verá este ticket, só o suporte ATLAS)</label></div>
        </div>
        <button class="btn btn-primary" id="btn-p3-ticket-save" style="width:100%;margin-top:12px">Enviar ticket</button>
      </div>
    </div>`;
}

export async function renderPrompt3AdminSuporte() {
  let tickets = [];
  try { tickets = await api.suporte.list(); } catch {}

  setTimeout(() => {
    document.querySelectorAll('[data-p3-ticket-save]').forEach(btn => btn.addEventListener('click', async () => {
      const ticketId = btn.dataset.p3TicketSave;
      const status = document.getElementById(`p3-ticket-status-${ticketId}`)?.value || 'andamento';
      const resposta = document.getElementById(`p3-ticket-resposta-${ticketId}`)?.value?.trim() || '';
      try {
        await api.suporte.update(ticketId, { status, resposta_admin: resposta });
        notify.success('Ticket atualizado com sucesso.');
        refresh('sa-suporte');
      } catch (e) {
        alert(e.message);
      }
    }));
  }, 50);

  return `
    <div class="page-header"><h2>Suporte</h2></div>
    <div class="card">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Protocolo</th><th>Título / Descrição</th><th>Categoria</th><th>Prioridade</th><th>Status</th><th>Resposta admin</th><th>Ações</th></tr></thead>
          <tbody>
            ${tickets.map(t => `
              <tr>
                <td><strong>${esc(t.protocolo || `#${t.id}`)}</strong><br><small>${fmtDate(t.created_at)}</small></td>
                <td><strong>${esc(t.titulo || '-')}</strong>${t.pessoal ? ' <span class="badge badge-yellow">Pessoal</span>' : ''}<br><small>${esc(t.descricao || '-')}</small></td>
                <td>${esc(t.categoria)}</td>
                <td>${esc(t.prioridade || '-')}</td>
                <td>${statusBadge(t.status)}</td>
                <td><textarea id="p3-ticket-resposta-${t.id}" rows="3" placeholder="Resposta do suporte">${esc(t.resposta_admin || '')}</textarea></td>
                <td><select id="p3-ticket-status-${t.id}" style="padding:9px 12px;border:1.5px solid var(--border);border-radius:8px;background:var(--bg);color:var(--text);font-size:1em;min-width:140px;margin-bottom:8px"><option value="aberto" ${t.status === 'aberto' ? 'selected' : ''}>Aberto</option><option value="andamento" ${t.status === 'andamento' ? 'selected' : ''}>Andamento</option><option value="resolvido" ${t.status === 'resolvido' ? 'selected' : ''}>Resolvido</option><option value="encerrado" ${t.status === 'encerrado' ? 'selected' : ''}>Encerrado</option></select><button class="btn btn-primary btn-sm" data-p3-ticket-save="${t.id}">Salvar</button></td>
              </tr>
            `).join('') || '<tr><td colspan="7" style="text-align:center;color:var(--text-light);padding:24px">Nenhum ticket encontrado.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>`;
}

export async function renderPrompt3Atualizacoes() {
  let updates = [];
  try { updates = (await api.adminPlatform.listarAtualizacoes()).items || []; } catch {}

  setTimeout(() => {
    document.querySelectorAll('[data-p3-update-read]').forEach(btn => btn.addEventListener('click', async () => {
      try {
        await api.comunicados.marcarTodasLidas('atualizacao');
        refresh('atualizacoes');
      } catch (e) {
        alert(e.message);
      }
    }));
  }, 50);

  return `
    <div class="page-header"><h2>Atualizações do Sistema</h2></div>
    <div class="card">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Versão</th><th>Título</th><th>Descrição</th><th>Data de implementação</th><th>Ações</th></tr></thead>
          <tbody>
            ${updates.map(u => `
              <tr>
                <td><strong>${esc(u.versao || '-')}</strong></td>
                <td>${esc(u.titulo || '-')}</td>
                <td>${esc(u.descricao || '-')}</td>
                <td>${esc(u.data_implementacao || '-')}</td>
                <td><button class="btn btn-secondary btn-sm" data-p3-update-read="${u.id}">Marcar como lida</button></td>
              </tr>
            `).join('') || '<tr><td colspan="5" style="text-align:center;color:var(--text-light);padding:24px">Nenhuma atualização publicada.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>`;
}

export async function renderPrompt3AdminAtualizacoes() {
  let updates = [];
  try { updates = (await api.adminPlatform.listarAtualizacoes()).items || []; } catch {}

  setTimeout(() => {
    document.getElementById('btn-p3-update-add')?.addEventListener('click', async () => {
      const versao = document.getElementById('p3-upd-versao')?.value?.trim();
      const titulo = document.getElementById('p3-upd-titulo')?.value?.trim();
      const descricao = document.getElementById('p3-upd-desc')?.value?.trim();
      const dataImplementacao = document.getElementById('p3-upd-data')?.value;
      if (!versao || !titulo || !descricao || !dataImplementacao) {
        alert('Informe versão, título, descrição e data.');
        return;
      }
      try {
        await api.adminPlatform.publicarAtualizacao({ versao, titulo, descricao, data_implementacao: dataImplementacao });
        notify.success('Atualização publicada com sucesso.');
        refresh('sa-atualizacoes');
      } catch (e) {
        alert(e.message);
      }
    });
    document.querySelectorAll('[data-p3-update-delete]').forEach(btn => btn.addEventListener('click', async () => {
      if (!(await notify.confirm('Excluir este aviso de atualização?', { title: 'Excluir atualização', danger: true, confirmText: 'Excluir' }))) return;
      try {
        await api.adminPlatform.excluirAtualizacao(btn.dataset.p3UpdateDelete);
        notify.success('Aviso de atualização excluído.');
        refresh('sa-atualizacoes');
      } catch (e) {
        alert(e.message);
      }
    }));
  }, 50);

  return `
    <div class="page-header"><h2>Central de Atualizações</h2></div>
    <div class="card" style="margin-bottom:16px">
      <div class="form-row">
        <div class="field"><label>Versão</label><input id="p3-upd-versao" placeholder="Ex: 2.1.0"></div>
        <div class="field"><label>Título</label><input id="p3-upd-titulo" placeholder="Nova atualização"></div>
        <div class="field"><label>Data de implementação</label><input id="p3-upd-data" type="date"></div>
        <div class="field" style="grid-column:1/-1"><label>Descrição</label><textarea id="p3-upd-desc" rows="4" placeholder="O que mudou nesta versão"></textarea></div>
      </div>
      <button class="btn btn-primary" id="btn-p3-update-add">Publicar aviso</button>
    </div>
    <div class="card">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Versão</th><th>Título</th><th>Descrição</th><th>Implementação</th><th>Publicado em</th><th>Ações</th></tr></thead>
          <tbody>
            ${updates.map(u => `
              <tr>
                <td><strong>${esc(u.versao || '-')}</strong></td>
                <td>${esc(u.titulo || '-')}</td>
                <td>${esc(u.descricao || '-')}</td>
                <td>${esc(u.data_implementacao || '-')}</td>
                <td>${fmtDate(u.created_at)}</td>
                <td><button class="btn btn-danger btn-sm" data-p3-update-delete="${u.id}">Excluir</button></td>
              </tr>
            `).join('') || '<tr><td colspan="6" style="text-align:center;color:var(--text-light);padding:24px">Nenhum aviso publicado.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>`;
}

export async function renderPrompt3Saude() {
  const perfil = auth.getPerfil();
  const canCreate = ['aluno', 'responsavel'].includes(perfil);
  const canView = ['aluno', 'responsavel', 'coordenador', 'diretor', 'admin'].includes(perfil);
  const isGestor = ['coordenador', 'diretor', 'admin'].includes(perfil);

  if (perfil === 'professor') {
    return `<div class="page-header"><h2>Saúde</h2></div><div class="card"><p style="color:var(--text-light)">Professor não possui acesso a este módulo.</p></div>`;
  }

  let chamados = [];
  if (canView) {
    try { chamados = await api.saude.list(); } catch {}
  }

  setTimeout(() => {
    document.getElementById('btn-p3-saude-enviar')?.addEventListener('click', async () => {
      const categoria = document.getElementById('p3-saude-categoria')?.value || 'acolhimento';
      const descricao = document.getElementById('p3-saude-desc')?.value?.trim();
      if (!descricao || descricao.length < 10) {
        alert('Descreva brevemente o motivo do atendimento.');
        return;
      }
      try {
        await api.saude.create({ categoria, descricao });
        notify.success('Chamado enviado com sucesso.');
        refresh('saude');
      } catch (e) {
        alert(e.message);
      }
    });
    document.querySelectorAll('[data-p3-saude-save]').forEach(btn => btn.addEventListener('click', async () => {
      const chamadoId = btn.dataset.p3SaudeSave;
      const status = document.getElementById(`p3-saude-status-${chamadoId}`)?.value || 'pendente';
      try {
        await api.saude.update(chamadoId, { status });
        notify.success('Chamado atualizado com sucesso.');
        refresh('saude');
      } catch (e) {
        alert(e.message);
      }
    }));
  }, 50);

  const headers = isGestor
    ? '<th>Data</th><th>Protocolo</th><th>Solicitante</th><th>Turma</th><th>Categoria</th><th>Descrição</th><th>Status</th><th>Ações</th>'
    : '<th>Data</th><th>Protocolo</th><th>Categoria</th><th>Descrição</th><th>Status</th>';

  const statusOptions = (current) => Object.entries(SAUDE_STATUS_LABELS)
    .map(([value, label]) => `<option value="${value}" ${current === value ? 'selected' : ''}>${label}</option>`)
    .join('');

  const rows = chamados.map(c => isGestor
    ? `<tr>
        <td style="white-space:nowrap">${fmtDate(c.data)}</td>
        <td><strong>${esc(c.protocolo)}</strong></td>
        <td>${esc(c.solicitante_nome || '-')}${c.perfil_solicitante ? `<br><small style="color:var(--text-light)">${esc(c.perfil_solicitante)}</small>` : ''}</td>
        <td>${esc(c.turma || '-')}</td>
        <td>${esc(c.categoria)}</td>
        <td>${esc(c.descricao)}</td>
        <td>${statusBadge(c.status)}</td>
        <td>
          <select id="p3-saude-status-${c.id}" style="padding:6px 8px;border:1.5px solid var(--border);border-radius:8px;background:var(--bg);color:var(--text);font-size:0.9em;margin-bottom:6px">${statusOptions(c.status)}</select>
          <button class="btn btn-primary btn-sm" data-p3-saude-save="${c.id}">Salvar</button>
        </td>
      </tr>`
    : `<tr><td>${fmtDate(c.data)}</td><td><strong>${esc(c.protocolo)}</strong></td><td>${esc(c.categoria)}</td><td>${esc(c.descricao)}</td><td>${statusBadge(c.status)}</td></tr>`
  ).join('');

  return `
    <div class="page-header"><h2>Saúde</h2></div>
    ${canCreate ? `
      <div class="card" style="margin-bottom:16px">
        <div class="form-row">
          <div class="field"><label>Categoria</label><select id="p3-saude-categoria"><option value="acolhimento">Acolhimento</option><option value="emocional">Apoio emocional</option><option value="orientacao">Orientação</option><option value="urgencia">Urgência</option></select></div>
          <div class="field" style="grid-column:1/-1"><label>Descrição</label><textarea id="p3-saude-desc" rows="5" placeholder="Descreva o motivo do chamado"></textarea></div>
        </div>
        <button class="btn btn-primary" id="btn-p3-saude-enviar">Enviar chamado</button>
      </div>
    ` : ''}
    <div class="card">
      <div class="table-wrap">
        <table>
          <thead><tr>${headers}</tr></thead>
          <tbody>${rows || `<tr><td colspan="${isGestor ? 8 : 5}" style="text-align:center;color:var(--text-light);padding:24px">Nenhum chamado encontrado.</td></tr>`}</tbody>
        </table>
      </div>
    </div>`;
}

export async function renderPrompt3CaixaEntrada() {
  let data = { notificacoes: [] };
  try { data = await api.comunicados.notificacoes(); } catch {}
  // Desenha com o estado de leitura original (selo "Nova") e so depois marca
  // tudo como lido no servidor.
  const temNaoLidas = (data.notificacoes || []).some(item => !item.lida);

  setTimeout(() => {
    // Marca como lido em segundo plano: os cliques abaixo ficam ativos na hora,
    // sem esperar o servidor. O selo "Nova" continua visivel durante esta
    // visita; quando a pessoa sai da tela, ele vira "Lida" nos nos que o router
    // guarda em cache, para nao reaparecer ao voltar.
    if (temNaoLidas) {
      const badges = Array.from(document.querySelectorAll('[data-p3-inbox-badge="nova"]'));
      api.comunicados.marcarTodasLidas()
        .then(() => {
          window.dispatchEvent(new CustomEvent('atlas:notificacoes-atualizadas'));
          const marcarComoLidas = () => badges.forEach(el => {
            el.className = 'badge badge-gray';
            el.textContent = 'Lida';
            el.dataset.p3InboxBadge = 'lida';
          });
          // Detecta a saida da tela pela remocao dos nos (cobre navegacao
          // normal e a que reaproveita o cache do router, que nao emite evento).
          const container = document.getElementById('page-content');
          if (!container || !badges.length) return;
          const obs = new MutationObserver(() => {
            if (badges[0].isConnected) return;
            obs.disconnect();
            marcarComoLidas();
          });
          obs.observe(container, { childList: true });
        })
        .catch(() => {});
    }
    document.querySelectorAll('[data-p3-notif-link]').forEach(btn => btn.addEventListener('click', async () => {
      try { await api.comunicados.marcarLida(btn.dataset.p3NotifLink); } catch {}
      const target = btn.dataset.route || 'avisos';
      refresh(target);
    }));
    document.querySelectorAll('.btn-del-notificacao').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        try { await api.comunicados.apagarNotificacao(btn.dataset.id); } catch {}
        refresh('caixa-entrada');
      });
    });
    document.getElementById('btn-limpar-caixa-entrada')?.addEventListener('click', async () => {
      if (!(await notify.confirm('Apagar todo o histórico da caixa de entrada?', { title: 'Limpar caixa de entrada', danger: true, confirmText: 'Limpar' }))) return;
      try { await api.comunicados.apagarTodasNotificacoes(); } catch {}
      refresh('caixa-entrada');
    });
  }, 50);

  return `
    <div class="page-header" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">
      <h2>Caixa de Entrada</h2>
      ${data.notificacoes?.length ? '<button class="btn btn-secondary btn-sm" id="btn-limpar-caixa-entrada"><i class="ph ph-trash"></i> Limpar histórico</button>' : ''}
    </div>
    <div class="card">
      ${data.notificacoes?.length
        ? `<div style="display:grid;gap:10px">${data.notificacoes.map(item => `
            <div style="display:flex;gap:8px;align-items:stretch">
              <button class="btn btn-secondary" data-p3-notif-link="${item.id}" data-route="${String(item.link || '').replace(/^#/, '').split('#')[0] || 'avisos'}" style="text-align:left;display:block;padding:14px 16px;flex:1">
                <div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start">
                  <div>
                    <strong>${esc(item.titulo || '-')}</strong>
                    <div style="color:var(--text-light);margin-top:6px">${esc(item.mensagem || '-')}</div>
                    <div style="font-size:12px;color:var(--text-light);margin-top:6px">${fmtDate(item.created_at)}</div>
                  </div>
                  ${item.lida ? '<span class="badge badge-gray">Lida</span>' : '<span class="badge badge-red" data-p3-inbox-badge="nova">Nova</span>'}
                </div>
              </button>
              <button class="btn btn-sm btn-del-notificacao" data-id="${item.id}" style="background:#fee2e2;color:#dc2626;flex-shrink:0" title="Excluir notificação" aria-label="Excluir notificação"><i class="ph ph-trash"></i></button>
            </div>
          `).join('')}</div>`
        : '<p style="color:var(--text-light)">Nenhuma notificação por aqui.</p>'}
    </div>`;
}
