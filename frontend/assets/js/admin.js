import { api } from './api.js';

export async function renderAdminEntrada() {
  let escolas = [];
  try { escolas = await api.adminPlatform.escolas(); } catch {}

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
        Acesse uma escola existente para ver e gerenciar diretores, coordenadores, professores, alunos e responsaveis.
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
    case 'sa-usuarios': return renderSaUsuarios();
    case 'sa-auditoria': return renderSaAuditoria();
    case 'sa-sistema': return renderSaSistema();
    case 'sa-financeiro': return renderSaModule('Financeiro', [
      'Receita mensal e anual', 'Receita por plano e por escola', 'Historico de pagamentos', 'Escolas inadimplentes',
    ]);
    case 'sa-planos': return renderSaModule('Gestao de Planos', [
      'Starter, Pro e Premium', 'Valor, limites e recursos', 'Criacao de novos planos',
    ]);
    case 'sa-suporte': return renderSaModule('Suporte', [
      'Tickets por escola', 'Categoria, prioridade, status e responsavel', 'Responder, encaminhar, fechar e reabrir',
    ]);
    case 'sa-comunicacao': return renderSaModule('Comunicacao Global', [
      'Comunicados', 'Notificacoes internas', 'E-mails e push notifications', 'Envio para uma, varias ou todas as escolas',
    ]);
    case 'sa-analytics': return renderSaModule('Analytics Educacional', [
      'Medias por escola', 'Frequencia, aprovacao e evasao', 'Uso de biblioteca, laboratorios, cantina e modulos',
    ]);
    case 'sa-modulos': return renderSaModule('Gestao de Modulos', [
      'Atlas AI, Biblioteca, Cantina, Patrimonio e Saude', 'Reservas, Laboratorios, Documentos e Ranking', 'Configuracao individual por escola',
    ]);
    case 'sa-flags': return renderSaModule('Feature Flags', [
      'Recursos beta', 'Novos modulos', 'Funcionalidades premium', 'Ativacao gradual por escola',
    ]);
    case 'sa-ai': return renderSaModule('Atlas AI', [
      'Total de perguntas', 'Consumo por escola e global', 'Limites de uso', 'Bloquear ou liberar acesso',
    ]);
    case 'sa-backups': return renderSaModule('Backups', [
      'Backup manual', 'Backup automatico', 'Download, restauracao e historico',
    ]);
    case 'sa-atualizacoes': return renderSaModule('Central de Atualizacoes', [
      'Historico de versoes', 'Novidades e correcoes', 'Atualizacoes programadas', 'Changelogs globais',
    ]);
    case 'sa-modo-suporte': return renderSaModule('Modo Suporte', [
      'Entrar como diretor, coordenador, professor ou aluno', 'Uso restrito ao admin da plataforma', 'Todas as acoes devem ser auditadas',
    ]);
    default: return renderSaDashboard();
  }
}

const PERFIL_LABEL = {
  diretor: 'Diretor',
  coordenador: 'Coordenador',
  professor: 'Professor',
  aluno: 'Aluno',
  responsavel: 'Responsavel',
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

function card(icon, val, label) {
  return `
    <div class="dash-card" style="cursor:default">
      <div class="dc-icon">${icon}</div>
      <div class="dc-value">${esc(val ?? '-')}</div>
      <div class="dc-label">${esc(label)}</div>
    </div>`;
}

function renderSaModule(title, items) {
  return `
    <div class="page-header"><h2>${esc(title)}</h2></div>
    <div class="card" style="max-width:900px">
      <div class="section-title" style="margin-bottom:14px">Modulo Admin</div>
      <div style="display:grid;gap:10px">
        ${items.map(item => `<div style="padding:12px 14px;border:1px solid var(--border);border-radius:10px;background:var(--bg)">${esc(item)}</div>`).join('')}
      </div>
      <p style="margin-top:14px;color:var(--text-light);line-height:1.6">
        Area reservada ao admin da plataforma. Acoes criticas devem permanecer protegidas no backend e registradas em auditoria antes da integracao operacional.
      </p>
    </div>`;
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
    <div class="field" style="grid-column:1/-1"><label>Chave PIX da Cantina</label><input type="text" id="${prefix}-pix" value="${esc(values.pix_chave)}" maxlength="200" placeholder="CNPJ, e-mail, telefone ou chave aleatoria"></div>
    <div class="field">
      <label>Plano</label>
      <select id="${prefix}-plano">
        <option value="basico" ${values.plano === 'basico' ? 'selected' : ''}>Basico</option>
        <option value="premium" ${values.plano === 'premium' ? 'selected' : ''}>Premium</option>
        <option value="enterprise" ${values.plano === 'enterprise' ? 'selected' : ''}>Enterprise</option>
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
    pix_chave: g('pix'),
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
  try { m = await api.adminPlatform.dashboard(); } catch {}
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
      ${card('LOG', m.acoes_hoje ?? 0, 'Acoes Hoje')}
    </div>

    <div class="card" style="margin-bottom:20px">
      <div class="section-title" style="margin-bottom:14px">Escolas</div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Escola</th><th>Diretor/Coordenador</th><th>Status</th><th>Ultimo login</th><th>Ultimo logout</th></tr></thead>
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
          <thead><tr><th>Escola</th><th>Diretor/Coordenador</th><th>Acao</th><th>Data/Hora</th><th>IP</th></tr></thead>
          <tbody id="sa-recent-tbody"><tr><td colspan="5" style="text-align:center;color:var(--text-light);padding:20px">Carregando...</td></tr></tbody>
        </table>
      </div>
    </div>`;
}

async function renderSaEscolas() {
  let escolas = [];
  try { escolas = await api.adminPlatform.escolas(); } catch {}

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
      if (!body.nome) { alert('Nome da escola e obrigatorio.'); return; }
      try {
        await api.adminPlatform.criarEscola(body);
        reRender(await renderSaEscolas());
      } catch (e) { alert(e.message); }
    });
    document.querySelectorAll('.btn-sa-ver').forEach(btn => btn.addEventListener('click', async () => {
      reRender('<div class="loading"><div class="spinner"></div> Carregando escola...</div>');
      reRender(await renderSaEscolaDetalhe(btn.dataset.id));
      bindEscolaDetalhe();
    }));
    document.querySelectorAll('.btn-sa-tog-esc').forEach(btn => btn.addEventListener('click', async () => {
      if (!confirm(`Alterar status de "${btn.dataset.nome}"?`)) return;
      try { await api.adminPlatform.toggleEscola(btn.dataset.id); reRender(await renderSaEscolas()); }
      catch (e) { alert(e.message); }
    }));
  }, 100);

  return `
    <div class="page-header"><h2>Gestao de Escolas</h2></div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:16px">
      ${filterInput('sa-esc-filtro')}
      <button class="btn btn-primary" id="btn-sa-nova-escola" style="margin-left:auto">+ Nova Escola</button>
    </div>
    <div class="card">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Nome</th><th>Diretor</th><th>Contato</th><th>Plano</th><th>Pacotes</th><th>Usuarios</th><th>Status</th><th>Acoes</th></tr></thead>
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
  try { e = await api.adminPlatform.escola(id); } catch {}
  const m = e.metricas || {};
  const users = e.usuarios || [];
  return `
    <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:20px">
      <button class="btn btn-secondary btn-sm" id="btn-voltar-escolas">Voltar</button>
      <h2 style="font-size:1.29em;font-weight:800;color:var(--text);margin:0">${esc(e.nome || '-')}</h2>
      <span class="badge ${e.ativo ? 'badge-green' : 'badge-red'}">${e.ativo ? 'Ativa' : 'Inativa'}</span>
      ${(e.pacotes || []).includes(PACOTE_REDES_SOCIAIS) ? '<span class="badge badge-blue">Pacote Redes Sociais</span>' : ''}
    </div>
    <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(120px,1fr));margin-bottom:20px">
      ${card('USR', m.total_usuarios, 'Usuarios')}
      ${card('ALU', m.total_alunos, 'Alunos')}
      ${card('PROF', m.total_professores, 'Professores')}
      ${card('DIR', e.diretor_nome || '-', 'Diretor/Coord.')}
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
        <div class="section-title" style="margin-bottom:14px">Novo Usuario nesta Escola</div>
        <div class="form-row" style="grid-template-columns:1fr">
          <div class="field"><label>Nome *</label><input type="text" id="det-u-nome" maxlength="200" placeholder="Nome completo"></div>
          <div class="field"><label>E-mail *</label><input type="email" id="det-u-email" maxlength="200" placeholder="email@escola.pr.gov.br"></div>
          <div class="field"><label>Senha *</label><input type="password" id="det-u-senha" placeholder="Minimo 6 caracteres"></div>
          <div class="field"><label>Perfil</label><select id="det-u-perfil">
            <option value="diretor">Diretor</option>
            <option value="coordenador">Coordenador</option>
            <option value="professor">Professor</option>
            <option value="aluno">Aluno</option>
            <option value="responsavel">Responsavel</option>
          </select></div>
        </div>
        <button class="btn btn-success" id="btn-det-criar-user" data-escola="${e.id}" style="width:100%;margin-top:10px">Criar Usuario</button>
      </div>
    </div>
    <div class="card">
      <div class="section-title" style="margin-bottom:14px">Usuarios desta Escola (${users.length})</div>
      <div class="table-wrap"><table>
        <thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Status</th><th>Criado em</th><th>Acoes</th></tr></thead>
        <tbody>${users.map(u => userRow(u, false, {}, true, e.id)).join('') || '<tr><td colspan="6" style="text-align:center;color:var(--text-light);padding:24px">Nenhum usuario nesta escola</td></tr>'}</tbody>
      </table></div>
    </div>`;
}

function bindEscolaDetalhe() {
  setTimeout(() => {
    bindMasks();
    bindPacoteFields();
    document.getElementById('btn-voltar-escolas')?.addEventListener('click', async () => reRender(await renderSaEscolas()));
    document.getElementById('btn-det-salvar')?.addEventListener('click', async function () {
      try { await api.adminPlatform.atualizarEscola(this.dataset.id, readEscolaPayload('det', false)); alert('Escola atualizada.'); }
      catch (e) { alert(e.message); }
    });
    document.getElementById('btn-det-toggle')?.addEventListener('click', async function () {
      if (!confirm('Deseja alterar o status desta escola?')) return;
      try { await api.adminPlatform.toggleEscola(this.dataset.id); reRender(await renderSaEscolaDetalhe(this.dataset.id)); bindEscolaDetalhe(); }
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
      try { await api.adminPlatform.criarUsuario(body); reRender(await renderSaEscolaDetalhe(escola_id)); bindEscolaDetalhe(); }
      catch (e) { alert(e.message); }
    });
    bindUserButtons(document);
  }, 100);
}

async function renderSaUsuarios() {
  let escolas = [], usuarios = [];
  try { [escolas, usuarios] = await Promise.all([api.adminPlatform.escolas(), api.adminPlatform.usuarios()]); } catch {}
  const escolaOpts = escolas.map(e => `<option value="${e.id}">${esc(e.nome)}</option>`).join('');

  setTimeout(() => {
    const doFilter = async () => {
      const p = {};
      const q = document.getElementById('sa-u-busca')?.value || '';
      const escola = document.getElementById('sa-u-escola')?.value || '';
      const perfil = document.getElementById('sa-u-perfil-fil')?.value || '';
      if (q) p.q = q;
      if (escola) p.escola_id = escola;
      if (perfil) p.perfil = perfil;
      try { renderUsersTable(await api.adminPlatform.usuarios(p), escolas); } catch {}
    };
    ['sa-u-busca', 'sa-u-escola', 'sa-u-perfil-fil'].forEach(id => document.getElementById(id)?.addEventListener('input', doFilter));
    document.getElementById('sa-u-escola')?.addEventListener('change', doFilter);
    document.getElementById('sa-u-perfil-fil')?.addEventListener('change', doFilter);
    document.getElementById('btn-sa-novo-user')?.addEventListener('click', () => document.getElementById('modal-sa-user')?.classList.add('open'));
    document.getElementById('modal-sa-user-close')?.addEventListener('click', () => document.getElementById('modal-sa-user')?.classList.remove('open'));
    document.getElementById('btn-sa-salvar-user')?.addEventListener('click', async () => {
      const body = {
        nome: document.getElementById('sa-u-nome')?.value?.trim(),
        email: document.getElementById('sa-u-email')?.value?.trim(),
        senha: document.getElementById('sa-u-senha-new')?.value || '',
        perfil: document.getElementById('sa-u-perfil-new')?.value,
        escola_id: parseInt(document.getElementById('sa-u-escola-new')?.value, 10) || null,
      };
      if (!body.nome || !body.email || !body.senha) { alert('Preencha nome, e-mail e senha.'); return; }
      try { await api.adminPlatform.criarUsuario(body); document.getElementById('modal-sa-user')?.classList.remove('open'); renderUsersTable(await api.adminPlatform.usuarios(), escolas); }
      catch (e) { alert(e.message); }
    });
    renderUsersTable(usuarios, escolas);
  }, 100);

  return `
    <div class="page-header"><h2>Gestao de Usuarios</h2></div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:14px">
      ${filterInput('sa-u-busca')}
      <select id="sa-u-escola" style="${selStyle()}"><option value="">Todas as escolas</option>${escolaOpts}</select>
      <select id="sa-u-perfil-fil" style="${selStyle()}">
        <option value="">Todos os perfis</option>
        <option value="diretor">Diretor</option>
        <option value="coordenador">Coordenador</option>
        <option value="professor">Professor</option>
        <option value="aluno">Aluno</option>
        <option value="responsavel">Responsavel</option>
      </select>
      <button class="btn btn-primary" id="btn-sa-novo-user" style="margin-left:auto">+ Novo Usuario</button>
    </div>
    <div class="card" id="sa-users-wrap"><div class="loading"><div class="spinner"></div> Carregando...</div></div>
    <div class="modal-overlay" id="modal-sa-user">
      <div class="modal" style="max-width:500px">
        <div class="modal-header"><h3>Novo Usuario</h3><button class="modal-close" id="modal-sa-user-close">x</button></div>
        <div class="form-row">
          <div class="field" style="grid-column:1/-1"><label>Nome completo *</label><input type="text" id="sa-u-nome" maxlength="200"></div>
          <div class="field"><label>E-mail *</label><input type="email" id="sa-u-email" maxlength="200" placeholder="email@escola.pr.gov.br"></div>
          <div class="field"><label>Senha *</label><input type="password" id="sa-u-senha-new" placeholder="Minimo 6 caracteres"></div>
          <div class="field"><label>Perfil *</label><select id="sa-u-perfil-new"><option value="diretor">Diretor</option><option value="coordenador">Coordenador</option><option value="professor">Professor</option></select></div>
          <div class="field"><label>Escola</label><select id="sa-u-escola-new"><option value="">Sem escola vinculada</option>${escolaOpts}</select></div>
        </div>
        <button class="btn btn-primary" id="btn-sa-salvar-user" style="margin-top:14px;width:100%">Criar Usuario</button>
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
      <thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Escola</th><th>Status</th><th>Criado em</th><th>Acoes</th></tr></thead>
      <tbody>${usuarios.map(u => userRow(u, true, escolaMap)).join('') || '<tr><td colspan="7" style="text-align:center;color:var(--text-light);padding:30px">Nenhum usuario encontrado</td></tr>'}</tbody>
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
      try { await api.adminPlatform.toggleUsuario(btn.dataset.id); reRender(await renderSaUsuarios()); }
      catch (e) { alert(e.message); }
    });
  });
  root.querySelectorAll('.btn-uu-rm-school').forEach(btn => {
    btn.addEventListener('click', async () => {
      if (!confirm(`Tirar "${btn.dataset.nome}" desta escola?`)) return;
      try {
        await api.adminPlatform.atribuirEscola(btn.dataset.id, null);
        reRender(await renderSaEscolaDetalhe(btn.dataset.escola));
        bindEscolaDetalhe();
      } catch (e) { alert(e.message); }
    });
  });
}

async function renderSaAuditoria() {
  let escolas = [], logs = [];
  try { [escolas, logs] = await Promise.all([api.adminPlatform.escolas(), api.adminPlatform.auditoria({ limit: 100 })]); } catch {}
  setTimeout(() => {
    const doFilter = async () => {
      const p = { limit: document.getElementById('sa-aud-limit')?.value || 100 };
      const escola = document.getElementById('sa-aud-escola')?.value || '';
      const acao = document.getElementById('sa-aud-acao')?.value || '';
      if (escola) p.escola_id = escola;
      if (acao) p.acao = acao;
      try { renderAuditTable(await api.adminPlatform.auditoria(p)); } catch {}
    };
    ['sa-aud-escola', 'sa-aud-acao', 'sa-aud-limit'].forEach(id => document.getElementById(id)?.addEventListener('change', doFilter));
    document.getElementById('btn-aud-refresh')?.addEventListener('click', doFilter);
    renderAuditTable(logs);
  }, 100);
  return `
    <div class="page-header"><h2>Auditoria de Diretores/Coordenadores</h2></div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:14px">
      <select id="sa-aud-escola" style="${selStyle()}"><option value="">Todas as escolas</option>${escolas.map(e => `<option value="${e.id}">${esc(e.nome)}</option>`).join('')}</select>
      <select id="sa-aud-acao" style="${selStyle()}"><option value="">Todas as acoes</option><option value="login">Login</option><option value="logout">Logout</option><option value="login_google">Login Google</option></select>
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
      <thead><tr><th>Data/Hora</th><th>Escola</th><th>Diretor/Coordenador</th><th>Acao</th><th>IP</th></tr></thead>
      <tbody>${logs.map(l => `
        <tr>
          <td style="font-size:0.8em;white-space:nowrap">${fmtDate(l.created_at)}</td>
          <td>${esc(l.escola_nome || 'Sem escola vinculada')}</td>
          <td><strong>${esc(l.usuario_nome || '-')}</strong></td>
          <td><span class="badge ${badge[l.acao] || 'badge-blue'}">${esc(l.acao)}</span></td>
          <td style="font-size:0.8em;color:var(--text-light)">${esc(l.ip || '-')}</td>
        </tr>`).join('') || '<tr><td colspan="5" style="text-align:center;color:var(--text-light);padding:30px">Nenhum registro encontrado</td></tr>'}</tbody>
    </table></div>
    <div style="font-size:0.86em;color:var(--text-light);margin-top:8px;text-align:right">${logs.length} registro(s)</div>`;
}

async function renderSaSistema() {
  let s = {};
  try { s = await api.adminPlatform.sistema(); } catch {}
  const tab = s.tabelas || {};
  const resumo = s.resumo || {};
  setTimeout(() => {
    document.getElementById('btn-reset-test-data')?.addEventListener('click', async () => {
      if (!confirm('Isto apaga o banco inteiro e deixa apenas os logins de teste. Continuar?')) return;
      try { await api.adminPlatform.resetTestData(); alert('Banco limpo. Faca login novamente se necessario.'); }
      catch (e) { alert(e.message); }
    });
  }, 100);
  return `
    <div class="page-header"><h2>Sistema DEV</h2></div>
    <div class="dash-grid" style="grid-template-columns:repeat(auto-fill,minmax(130px,1fr));margin-bottom:20px">
      ${card('API', 'ONLINE', 'Status API')}
      ${card('ESC', resumo.escolas_cadastradas, 'Escolas')}
      ${card('DIR', resumo.diretores, 'Diretores')}
      ${card('COORD', resumo.coordenadores, 'Coordenadores')}
      ${card('ALU', resumo.alunos, 'Alunos')}
      ${card('PROF', resumo.professores, 'Professores')}
      ${card('USR', resumo.usuarios_visiveis, 'Usuarios')}
    </div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">
      <div class="card">
        <div class="section-title" style="margin-bottom:14px">Contagem por Tabela</div>
        <div class="table-wrap"><table>
          <thead><tr><th>Tabela</th><th style="text-align:right">Registros</th></tr></thead>
          <tbody>${Object.entries(tab).map(([k, v]) => `<tr><td>${esc(k)}</td><td style="text-align:right;font-weight:700">${Number(v).toLocaleString('pt-BR')}</td></tr>`).join('')}</tbody>
        </table></div>
      </div>
      <div class="card">
        <div class="section-title" style="margin-bottom:14px">Gerenciamento DEV</div>
        <div style="font-size:0.93em;line-height:2;color:var(--text)">
          <div>Timestamp UTC: <strong>${s.timestamp ? esc(s.timestamp.replace('T', ' ').slice(0, 19)) : '-'}</strong></div>
          <div>Engine: <strong>${esc((s.db_engine || 'mysql').toUpperCase())}</strong></div>
          <div>Banco: <strong>${esc(s.db_name || 'atlas_database')}</strong></div>
          <div>Versao: <strong>ATLAS ${esc(s.versao || '-')}</strong></div>
        </div>
        <div style="margin-top:16px;padding:14px;background:var(--bg);border-radius:10px;border:1px solid var(--border)">
          <div style="font-size:0.86em;font-weight:700;color:var(--text-light);margin-bottom:8px">Acesso Restrito</div>
          <div style="font-size:0.86em;color:var(--text-light);line-height:1.7">Painel exclusivo para desenvolvedores. O perfil admin nao aparece nas listagens de usuarios.</div>
        </div>
        <button class="btn btn-danger" id="btn-reset-test-data" style="width:100%;margin-top:16px">Limpar banco e recriar logins de teste</button>
      </div>
    </div>`;
}
/**🕯️

               ╭─────────────╮
        ╭────╯  ✦            ✦ ╰────╮
       ╭──╯                                 ╰──╮

          🕯️ │      ╲      ▲      ╱       │ 🕯️
              │       ╲    ╱ ╲    ╱        │
              │        ╲ ╱     ╲ ╱         │
             │         ╳ Satosh ╳          │
              │        ╱ ╲     ╱ ╲         │
              │       ╱    ╲ ╱    ╲        │

         🕯️ │      ╱      ▼      ╲       │ 🕯️

       ╰──╮                                 ╭──╯
          ╰────╮   ✦      ✦   ╭────╯
                   ╰───────────╯

                   */      
