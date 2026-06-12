import { api } from './api.js';
import { auth } from './auth.js';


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
  return `<div class="section-title" style="margin-top:10px">LINKS DO PLANO ${pacote.plano ? '(' + pacote.plano + ')' : ''}</div><div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px">${items.map(([label,url,icon]) => `<a class="btn btn-secondary" href="${url}" target="_blank" rel="noopener">${icon ? `<img src="${icon}" style="width:18px;height:18px;object-fit:contain;margin-right:6px;vertical-align:middle">` : ''}${label}</a>`).join('')}</div>`;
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

async function renderAlunoDash(nome) {
  let freq = { percentual: 0, total: 0, faltas: 0 };
  let notas = [];
  let conquistas = [];
  let tarefas = [];
  try {
    [freq, notas, conquistas, tarefas] = await Promise.all([
      api.frequencia.percentual(auth.getId()),
      api.notas.list({ ano_letivo: new Date().getFullYear() }),
      api.get('/conquistas/'),
      api.get('/tarefas/'),
    ]);
  } catch {}

  const medias = notas.filter(n => n.media != null).map(n => n.media);
  const mediaGeral = medias.length ? (medias.reduce((a,b) => a+b,0) / medias.length).toFixed(1) : '-';
  const tarefasPendentes = tarefas.filter(t => !t.entrega).length;

  const badgesHtml = conquistas.length > 0 ? `
    <div class="section-title" style="margin-top:8px">CONQUISTAS</div>
    <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px">
      ${conquistas.map(c => `
        <div title="${c.descricao}" style="background:var(--bg);border:1px solid var(--primary);border-radius:12px;padding:6px 12px;font-size:13px;cursor:default">
          ${c.icone} <strong>${c.titulo}</strong>
        </div>`).join('')}
    </div>` : '';

  const discMap = {};
  for (const n of notas) {
    const key = n.disciplina_id;
    if (!discMap[key]) discMap[key] = { disc_id: key, bimestres: {} };
    discMap[key].bimestres[n.bimestre] = n;
  }

  return `
    <div class="section-title">MEU PAINEL</div>
    <p style="margin-bottom:16px;color:var(--text-light)">Olá, <strong>${nome}</strong>! Bem-vindo ao ATLAS.</p>
    <div class="dash-grid">
      <div class="dash-card" onclick="window.atlasNav('notas')">
        <div class="dc-icon"><i class="fa-solid fa-chart-bar"></i></div>
        <div class="dc-value">${mediaGeral}</div>
        <div class="dc-label">Média Geral</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('frequencia')">
        <div class="dc-icon"><i class="fa-solid fa-circle-check" style="color:#16a34a"></i></div>
        <div class="dc-value" style="color:${freq.percentual>=75?'#16a34a':'#dc2626'}">${freq.percentual}%</div>
        <div class="dc-label">Frequência</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('frequencia')">
        <div class="dc-icon"><i class="fa-solid fa-circle-xmark" style="color:#dc2626"></i></div>
        <div class="dc-value" style="color:#dc2626">${freq.faltas}</div>
        <div class="dc-label">Faltas</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('tarefas')">
        <div class="dc-icon"><i class="fa-solid fa-clipboard-list"></i></div>
        <div class="dc-value" style="color:${tarefasPendentes>0?'#f59e0b':'#16a34a'}">${tarefasPendentes}</div>
        <div class="dc-label">Tarefas Pendentes</div>
      </div>
    </div>
    ${renderPlanLinks('dashboard_aluno')}
    ${badgesHtml}
    ${notas.length ? `
    <div class="section-title" style="margin-top:8px">MINHAS NOTAS</div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Disciplina</th><th>1° Bim</th><th>2° Bim</th><th>3° Bim</th><th>4° Bim</th><th>Situação</th></tr></thead>
        <tbody>
          ${Object.values(discMap).map(d => {
            const medias2 = [1,2,3,4].map(b => d.bimestres[b]?.media).filter(v=>v!=null);
            const mf = medias2.length ? (medias2.reduce((a,v)=>a+v,0)/medias2.length).toFixed(1) : '-';
            const ok = mf !== '-' && parseFloat(mf) >= 6;
            return `<tr>
              <td><b>Disciplina ${d.disc_id}</b></td>
              ${[1,2,3,4].map(b => {
                const bim = d.bimestres[b];
                return `<td>${bim?.media != null ? `<span style="color:${bim.media>=6?'#16a34a':'#dc2626'};font-weight:700">${bim.media}</span>` : '—'}</td>`;
              }).join('')}
              <td><span class="badge ${ok?'badge-green':'badge-red'}">${ok?'Aprovado':'Recuperação'}</span></td>
            </tr>`;
          }).join('')}
        </tbody>
      </table>
    </div>` : ''}`;
}

async function renderProfDash(nome) {
  let tarefasPendentes = 0;
  try {
    const tarefas = await api.get('/tarefas/');
    const pendentes = [];
    for (const t of tarefas) {
      const entregas = await api.get(`/tarefas/${t.id}/entregas`).catch(() => []);
      pendentes.push(...entregas.filter(e => !e.corrigido));
    }
    tarefasPendentes = pendentes.length;
  } catch {}

  return `
    <div class="section-title">PAINEL DO PROFESSOR</div>
    <p style="margin-bottom:16px;color:var(--text-light)">Bem-vindo, <strong>${nome}</strong>!</p>
    ${renderPlanLinks(auth.getPerfil() === 'diretor' ? 'dashboard_diretor' : 'dashboard_coordenador')}
    <div class="dash-grid">
      <div class="dash-card" onclick="window.atlasNav('notas')">
        <div class="dc-icon"><i class="fa-solid fa-pen-to-square"></i></div>
        <div class="dc-value">→</div>
        <div class="dc-label">Lançar Notas</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('frequencia')">
        <div class="dc-icon"><i class="fa-solid fa-circle-check" style="color:#16a34a"></i></div>
        <div class="dc-value">→</div>
        <div class="dc-label">Registrar Frequência</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('tarefas')">
        <div class="dc-icon"><i class="fa-solid fa-clipboard-list"></i></div>
        <div class="dc-value" style="color:${tarefasPendentes>0?'#f59e0b':'#16a34a'}">${tarefasPendentes || '→'}</div>
        <div class="dc-label">Entregas p/ Corrigir</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('diario')">
        <div class="dc-icon"><i class="fa-solid fa-book-open"></i></div>
        <div class="dc-value">→</div>
        <div class="dc-label">Diário de Classe</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('mural')">
        <div class="dc-icon"><i class="fa-solid fa-thumbtack"></i></div>
        <div class="dc-value">→</div>
        <div class="dc-label">Mural da Turma</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('reunioes')">
        <div class="dc-icon"><i class="fa-solid fa-calendar-days"></i></div>
        <div class="dc-value">→</div>
        <div class="dc-label">Reuniões</div>
      </div>
    </div>`;
}

async function renderCoordDash(nome) {
  let risco = [];
  try { risco = await api.get('/analytics/risco-reprovacao'); } catch {}

  const em_risco = risco.filter(a => a.nivel_risco !== 'ok');
  const alto = risco.filter(a => a.nivel_risco === 'alto');
  const medio = risco.filter(a => a.nivel_risco === 'medio');

  const tabelaRisco = em_risco.slice(0, 8).map(a => `
    <tr>
      <td><strong>${a.aluno_nome}</strong></td>
      <td>${a.turma || '—'}</td>
      <td>${a.media_geral ?? '—'}</td>
      <td>${a.frequencia_percentual != null ? a.frequencia_percentual + '%' : '—'}</td>
      <td><span class="badge ${a.nivel_risco === 'alto' ? 'badge-red' : 'badge-mid'}">${a.nivel_risco === 'alto' ? '<i class="fa-solid fa-triangle-exclamation"></i> Alto' : 'Médio'}</span></td>
    </tr>`).join('');

  return `
    <div class="section-title">PAINEL DA COORDENAÇÃO</div>
    <p style="margin-bottom:16px;color:var(--text-light)">Bem-vindo(a), <strong>${nome}</strong>!</p>
    ${renderPlanLinks(auth.getPerfil() === 'diretor' ? 'dashboard_diretor' : 'dashboard_coordenador')}
    <div class="dash-grid">
      <div class="dash-card" style="cursor:pointer" onclick="window.atlasNav('risco')">
        <div class="dc-icon" style="color:#dc2626"><i class="fa-solid fa-triangle-exclamation"></i></div>
        <div class="dc-value" style="color:#dc2626">${alto.length}</div>
        <div class="dc-label">Risco Alto</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('risco')">
        <div class="dc-icon" style="color:#f59e0b">~</div>
        <div class="dc-value" style="color:#f59e0b">${medio.length}</div>
        <div class="dc-label">Risco Médio</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('diario-relatorio')">
        <div class="dc-icon"><i class="fa-solid fa-book-open"></i></div>
        <div class="dc-value">→</div>
        <div class="dc-label">Diário de Classe</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('documentos')">
        <div class="dc-icon"><i class="fa-solid fa-file-lines"></i></div>
        <div class="dc-value">→</div>
        <div class="dc-label">Documentos</div>
      </div>
    </div>
    ${em_risco.length > 0 ? `
    <div class="section-title" style="margin-top:8px;color:#dc2626">ALUNOS EM RISCO DE REPROVAÇÃO</div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Aluno</th><th>Turma</th><th>Média</th><th>Frequência</th><th>Risco</th></tr></thead>
        <tbody>${tabelaRisco}</tbody>
      </table>
    </div>
    <button class="btn btn-primary" style="margin-top:10px" onclick="window.atlasNav('risco')">Ver todos (${em_risco.length})</button>
    ` : '<p style="color:#16a34a;margin-top:16px"><i class="fa-solid fa-check"></i> Nenhum aluno em risco detectado.</p>'}`;
}

async function renderRespDash(nome) {
  let me = null;
  let freq = { percentual: 0, faltas: 0, presentes: 0, total: 0 };
  let notas = [];
  let conquistas = [];
  let tarefas = [];

  try {
    [me, freq, notas, conquistas, tarefas] = await Promise.all([
      api.auth.me(),
      api.frequencia.percentual(auth.getId()),
      api.notas.list({ ano_letivo: new Date().getFullYear() }),
      api.get('/conquistas/'),
      api.get('/tarefas/'),
    ]);
  } catch {}

  const medias = notas.filter(n => n.media != null).map(n => n.media);
  const mediaGeral = medias.length ? (medias.reduce((a,b) => a+b,0) / medias.length).toFixed(1) : '-';
  const alunoNome = me?.aluno_nome || 'Filho(a)';
  const tarefasPendentes = tarefas.filter(t => !t.entrega).length;

  // Agrupa notas por disciplina e bimestre para histórico
  const discMap = {};
  for (const n of notas) {
    const k = n.disciplina_id;
    if (!discMap[k]) discMap[k] = { bimestres: {} };
    discMap[k].bimestres[n.bimestre] = n;
  }

  const badgesHtml = conquistas.length > 0 ? `
    <div class="section-title" style="margin-top:8px">CONQUISTAS DE ${alunoNome.split(' ')[0].toUpperCase()}</div>
    <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px">
      ${conquistas.map(c => `
        <div title="${c.descricao}" style="background:var(--bg);border:1px solid var(--primary);border-radius:12px;padding:6px 12px;font-size:13px">
          ${c.icone} <strong>${c.titulo}</strong>
        </div>`).join('')}
    </div>` : '';

  const freqBarCor = freq.percentual >= 75 ? '#16a34a' : '#dc2626';

  return `
    <div class="section-title">ACOMPANHAMENTO — ${alunoNome.toUpperCase()}</div>
    <p style="margin-bottom:16px;color:var(--text-light)">Bem-vindo(a), <strong>${nome}</strong>!</p>
    <div class="dash-grid">
      <div class="dash-card" onclick="window.atlasNav('notas')">
        <div class="dc-icon"><i class="fa-solid fa-chart-bar"></i></div>
        <div class="dc-value">${mediaGeral}</div>
        <div class="dc-label">Média Geral</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('frequencia')">
        <div class="dc-icon"><i class="fa-solid fa-circle-check" style="color:#16a34a"></i></div>
        <div class="dc-value" style="color:${freqBarCor}">${freq.percentual}%</div>
        <div class="dc-label">Frequência</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('frequencia')">
        <div class="dc-icon"><i class="fa-solid fa-circle-xmark" style="color:#dc2626"></i></div>
        <div class="dc-value" style="color:#dc2626">${freq.faltas}</div>
        <div class="dc-label">Faltas</div>
      </div>
      <div class="dash-card" onclick="window.atlasNav('tarefas')">
        <div class="dc-icon"><i class="fa-solid fa-clipboard-list"></i></div>
        <div class="dc-value" style="color:${tarefasPendentes>0?'#f59e0b':'#16a34a'}">${tarefasPendentes}</div>
        <div class="dc-label">Tarefas Pendentes</div>
      </div>
    </div>

    <div style="margin:16px 0">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
        <span style="font-size:13px;font-weight:600">Frequência</span>
        <span style="font-size:12px;color:var(--text-light)">${freq.presentes} de ${freq.total} aulas</span>
      </div>
      <div style="background:#e2e8f0;border-radius:100px;height:10px;overflow:hidden">
        <div style="background:${freqBarCor};width:${freq.percentual}%;height:100%;border-radius:100px;transition:width .4s"></div>
      </div>
      <div style="font-size:11px;color:${freqBarCor};margin-top:4px;font-weight:600">
        ${freq.percentual >= 75 ? '<i class="fa-solid fa-check"></i> Frequência regular' : '<i class="fa-solid fa-triangle-exclamation"></i> Abaixo do mínimo de 75%'}
      </div>
    </div>

    ${badgesHtml}

    ${Object.keys(discMap).length > 0 ? `
    <div class="section-title" style="margin-top:8px">DESEMPENHO POR DISCIPLINA</div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Disciplina</th><th>1° Bim</th><th>2° Bim</th><th>3° Bim</th><th>4° Bim</th><th>Situação</th></tr></thead>
        <tbody>
          ${Object.entries(discMap).map(([discId, d]) => {
            const ms = [1,2,3,4].map(b => d.bimestres[b]?.media).filter(v=>v!=null);
            const mf = ms.length ? (ms.reduce((a,v)=>a+v,0)/ms.length).toFixed(1) : '-';
            const ok = mf !== '-' && parseFloat(mf) >= 6;
            return `<tr>
              <td><b>Disciplina ${discId}</b></td>
              ${[1,2,3,4].map(b => {
                const bm = d.bimestres[b];
                return `<td>${bm?.media != null ? `<span style="color:${bm.media>=6?'#16a34a':'#dc2626'};font-weight:700">${bm.media}</span>` : '—'}</td>`;
              }).join('')}
              <td><span class="badge ${ok?'badge-green':'badge-red'}">${ok?'Aprovado':'Recuperação'}</span></td>
            </tr>`;
          }).join('')}
        </tbody>
      </table>
    </div>` : ''}
    <div style="display:flex;flex-wrap:wrap;gap:10px;margin-top:16px">
      <button class="btn btn-primary" onclick="window.atlasNav('reunioes')"><i class="fa-solid fa-calendar-days"></i> Agendar Reunião com Professor</button>
      <button class="btn btn-secondary" onclick="window.atlasNav('documentos')"><i class="fa-solid fa-file-lines"></i> Solicitar Documento</button>
    </div>`;
}

async function renderAdminDash() {
  let met = { total_alunos: 0, total_professores: 0, total_turmas: 0, frequencia_media: 0 };
  try { met = await api.admin.metricas(); } catch {}

  return `
    <div class="section-title">PAINEL ADMINISTRATIVO</div>
    <div class="dash-grid">
      <div class="dash-card">
        <div class="dc-icon"><i class="fa-solid fa-graduation-cap"></i></div>
        <div class="dc-value">${met.total_alunos}</div>
        <div class="dc-label">Alunos</div>
      </div>
      <div class="dash-card">
        <div class="dc-icon"><i class="fa-solid fa-chalkboard-user"></i></div>
        <div class="dc-value">${met.total_professores}</div>
        <div class="dc-label">Professores</div>
      </div>
      <div class="dash-card">
        <div class="dc-icon"><i class="fa-solid fa-school"></i></div>
        <div class="dc-value">${met.total_turmas}</div>
        <div class="dc-label">Turmas Ativas</div>
      </div>
      <div class="dash-card">
        <div class="dc-icon"><i class="fa-solid fa-circle-check" style="color:#16a34a"></i></div>
        <div class="dc-value">${met.frequencia_media}%</div>
        <div class="dc-label">Freq. Média</div>
      </div>
      <div class="dash-card">
        <div class="dc-icon"><i class="fa-solid fa-user"></i></div>
        <div class="dc-value">${met.total_usuarios || '-'}</div>
        <div class="dc-label">Usuários</div>
      </div>
    </div>
    <div class="section-title" style="margin-top:8px">ACESSO RÁPIDO</div>
    <div style="display:flex;flex-wrap:wrap;gap:10px">
      <button class="btn btn-primary" onclick="document.querySelectorAll('[data-route=admin-alunos]')[0]?.click()"><i class="fa-solid fa-users"></i> Gerenciar Alunos</button>
      <button class="btn btn-primary" onclick="document.querySelectorAll('[data-route=admin-professores]')[0]?.click()"><i class="fa-solid fa-chalkboard-user"></i> Professores</button>
      <button class="btn btn-primary" onclick="document.querySelectorAll('[data-route=admin-turmas]')[0]?.click()"><i class="fa-solid fa-school"></i> Turmas</button>
      <button class="btn btn-secondary" onclick="document.querySelectorAll('[data-route=admin-auditoria]')[0]?.click()"><i class="fa-solid fa-clipboard-list"></i> Auditoria</button>
    </div>`;
}
