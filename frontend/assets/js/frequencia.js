import { api } from './api.js';
import { auth } from './auth.js';

// "YYYY-MM-DD" lido como data LOCAL (new Date(str) le como UTC e, no Brasil,
// mostra o dia anterior).
function parseLocalDate(value) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value || '').slice(0, 10));
  if (m && String(value).length <= 10) return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return new Date(value);
}

// Data local em YYYY-MM-DD. toISOString() usa UTC e, no Brasil, vira o dia
// seguinte depois das 21h.
function localISO(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

export async function renderFrequência() {
  const perfil = auth.getPerfil();
  if (window.atlasCurrentRoute === 'fazer-justificativa') return renderEnviarJustificativaEscola();
  if (window.atlasCurrentRoute === 'justificativas') return renderJustificativas();
  if (['professor', 'coordenador', 'diretor', 'admin'].includes(perfil)) return renderRegistrarFrequência();
  return renderVerFrequência();
}

function nomeAlunoVinculado() {
  const nome = String(auth.user?.responsavel_aluno_nome || '').trim().split(/\s+/)[0];
  return nome || '';
}

async function renderVerFrequência() {
  let freq = { total: 0, presentes: 0, faltas: 0, percentual: 100 };
  let registros = [];
  const alunoId = auth.user?.aluno_id || auth.user?.responsavel_aluno_id;
  try {
    if (alunoId) freq = await api.frequencia.percentual(alunoId);
    registros = await api.frequencia.list();
  } catch {}

  const cor = freq.percentual >= 75 ? 'green' : freq.percentual >= 60 ? 'mid' : 'low';
  const semAulas = !Number(freq.total) && !registros.length;
  const nomeAluno = nomeAlunoVinculado();
  const titulo = auth.getPerfil() === 'responsavel'
    ? (nomeAluno ? `Frequência de ${esc(nomeAluno)}` : 'Frequência do aluno')
    : 'Minha frequência';

  return `
    <div class="section-title">${titulo}</div>
    <div class="dash-grid" style="margin-bottom:20px">
      <div class="dash-card">
        <div class="dc-icon"><i class="ph ph-chart-bar"></i></div>
        <div class="dc-value" style="color:${semAulas ? 'var(--text-light)' : freq.percentual>=75?'#16a34a':'#dc2626'}">${semAulas ? '—' : `${freq.percentual}%`}</div>
        <div class="dc-label">Percentual</div>
      </div>
      <div class="dash-card">
        <div class="dc-icon"><i class="ph ph-check-circle"></i></div>
        <div class="dc-value">${freq.presentes}</div>
        <div class="dc-label">Presenças</div>
      </div>
      <div class="dash-card">
        <div class="dc-icon"><i class="ph ph-x-circle"></i></div>
        <div class="dc-value" style="color:#dc2626">${freq.faltas}</div>
        <div class="dc-label">Faltas</div>
      </div>
    </div>
    ${semAulas ? '<p style="color:var(--text-light);margin-bottom:20px">Sem aulas registradas ainda.</p>' : `
    <div style="display:flex;align-items:center;gap:12px;margin-bottom:20px">
      <span style="font-size:13px;font-weight:600;min-width:80px">${freq.percentual}%</span>
      <div class="freq-bar-wrap" style="flex:1">
        <div class="freq-bar ${cor}" style="width:${freq.percentual}%"></div>
      </div>
      <span style="font-size:12px;color:var(--text-light)">${freq.percentual >= 75 ? '<i class="ph ph-check-circle"></i> Regular' : '<i class="ph ph-warning-circle"></i> Abaixo do mínimo'}</span>
    </div>`}
    ${registros.length ? `
    <div class="section-title">Histórico</div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Data</th><th>Disciplina</th><th>Situação</th></tr></thead>
        <tbody>
          ${registros.slice(0,20).map(r => `
            <tr>
              <td>${formatDate(r.data)}</td>
              <td>${esc(r.disciplina_nome || `Disciplina ${r.disciplina_id}`)}</td>
              <td><span class="badge ${r.presente?'badge-green':'badge-red'}">${r.presente?'Presente':'Falta'}</span></td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>` : ''}`;
}

async function renderRegistrarFrequência() {
  let turmas = [];
  try { turmas = await api.admin.minhasTurmas(); } catch {}

  setTimeout(() => {
    document.getElementById('btn-carregar-freq')?.addEventListener('click', carregarAlunosFreq);
  }, 100);

  return `
    <div class="section-title">REGISTRAR FREQUÊNCIA</div>
    <div style="margin-bottom:16px" class="form-row">
      <div class="field">
        <label>Turma</label>
        <select id="freq-turma">
          <option value="">Selecione...</option>
          ${turmas.map(t => `<option value="${t.id}">${t.nome}</option>`).join('')}
        </select>
      </div>
      <div class="field">
        <label>Data</label>
        <input type="date" id="freq-data" value="${localISO()}">
      </div>
      <div class="field" style="align-self:flex-end">
        <button class="btn btn-primary" id="btn-carregar-freq">Carregar Alunos</button>
      </div>
    </div>
    <div id="freq-table-area"></div>`;
}

async function carregarAlunosFreq() {
  const turmaId = document.getElementById('freq-turma')?.value;
  const data = document.getElementById('freq-data')?.value;
  const area = document.getElementById('freq-table-area');
  if (!turmaId || !area) return;

  area.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
  try {
    const [turmaAlunos, discs] = await Promise.all([
      api.admin.alunosDaTurma(turmaId),
      api.admin.minhasDisciplinas(turmaId),
    ]);
    if (!turmaAlunos.length) { area.innerHTML = '<p>Nenhum aluno nesta turma.</p>'; return; }

    area.innerHTML = `
      <div class="field" style="margin-bottom:12px">
        <label>Disciplina</label>
        <select id="freq-disc">
          ${discs.map(d => `<option value="${d.id}">${d.nome}</option>`).join('')}
        </select>
      </div>
      <div style="display:flex;gap:10px;margin-bottom:12px">
        <button class="btn btn-success btn-sm" id="btn-todos-presentes"><i class="ph ph-check-circle"></i> Todos Presentes</button>
        <button class="btn btn-danger btn-sm" id="btn-todos-falta"><i class="ph ph-x-circle"></i> Todos Falta</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Aluno</th><th>Presença</th><th>Observação</th></tr></thead>
          <tbody>
            ${turmaAlunos.map(a => `
              <tr data-aluno="${a.id}">
                <td>${a.usuario?.nome || 'Aluno ' + a.id}</td>
                <td>
                  <label style="display:flex;align-items:center;gap:8px;cursor:pointer">
                    <input type="checkbox" class="freq-check" checked style="width:18px;height:18px;accent-color:var(--primary)">
                    <span class="freq-status-label">Presente</span>
                  </label>
                </td>
                <td><input type="text" class="freq-obs" placeholder="Observação" style="width:180px;padding:4px 8px;border:1px solid #e2e8f0;border-radius:6px;font-size:13px"></td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
      <div style="margin-top:14px">
        <button class="btn btn-primary" id="btn-salvar-freq"><i class="ph ph-floppy-disk"></i> Salvar Frequência</button>
      </div>`;

    area.querySelectorAll('.freq-check').forEach(cb => {
      cb.addEventListener('change', () => {
        cb.closest('tr').querySelector('.freq-status-label').textContent = cb.checked ? 'Presente' : 'Falta';
      });
    });
    document.getElementById('btn-todos-presentes')?.addEventListener('click', () => {
      area.querySelectorAll('.freq-check').forEach(cb => { cb.checked = true; cb.dispatchEvent(new Event('change')); });
    });
    document.getElementById('btn-todos-falta')?.addEventListener('click', () => {
      area.querySelectorAll('.freq-check').forEach(cb => { cb.checked = false; cb.dispatchEvent(new Event('change')); });
    });
    document.getElementById('btn-salvar-freq')?.addEventListener('click', () => salvarFrequência(turmaAlunos, data));
  } catch (e) {
    area.innerHTML = `<p style="color:#dc2626">Erro: ${e.message}</p>`;
  }
}

async function salvarFrequência(alunos, data) {
  const discId = document.getElementById('freq-disc')?.value;
  const rows = document.querySelectorAll('#freq-table-area tbody tr');
  const registros = [];
  rows.forEach(tr => {
    registros.push({
      aluno_id: parseInt(tr.dataset.aluno),
      presente: tr.querySelector('.freq-check')?.checked ?? true,
      observacao: tr.querySelector('.freq-obs')?.value || null,
    });
  });
  const btn = document.getElementById('btn-salvar-freq');
    if (btn) { btn.disabled = true; btn.textContent = 'Salvando...'; }
  try {
    const res = await api.frequencia.batch({ disciplina_id: parseInt(discId), data, registros });
    const offline = res?.offline;
    if (btn) {
      btn.innerHTML = offline
        ? '<i class="ph ph-cloud-arrow-up"></i> Salvo offline — sincronizará quando online'
        : '<i class="ph ph-check-circle"></i> Salvo!';
      btn.classList.replace('btn-primary', 'btn-success');
      setTimeout(() => {
        if (btn) {
          btn.innerHTML = '<i class="ph ph-floppy-disk"></i> Salvar Frequência';
          btn.classList.replace('btn-success', 'btn-primary');
          btn.disabled = false;
        }
      }, offline ? 4000 : 2000);
    }
    if (offline && 'serviceWorker' in navigator && 'SyncManager' in window) {
      const reg = await navigator.serviceWorker.ready;
      await reg.sync.register('sync-frequencia');
    }
  } catch (e) {
    if (btn) { btn.disabled = false; btn.innerHTML = '<i class="ph ph-floppy-disk"></i> Salvar Frequência'; }
    alert('Erro ao salvar: ' + e.message);
  }
}

async function renderJustificativas() {
  const perfil = auth.getPerfil();
  if (['coordenador', 'diretor', 'admin'].includes(perfil)) return renderAdministracaoJustificativas();
  if (perfil === 'professor') return renderEnviarJustificativaEscola();
  if (perfil === 'responsavel') return renderEnviarJustificativaResponsavel();

  return `
    <div class="section-title">JUSTIFICATIVAS</div>
    <p style="color:var(--text-light)">Justificativas de falta devem ser enviadas pelo responsável vinculado ou por um professor.</p>`;
}

async function renderAdministracaoJustificativas() {
  let justs = [];
  try { justs = await api.frequencia.justificativas(); } catch {}

  setTimeout(() => {
    document.querySelectorAll('.btn-aprovar, .btn-rejeitar').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.dataset.id;
        const status = btn.classList.contains('btn-aprovar') ? 'aprovada' : 'rejeitada';
        try {
          await api.frequencia.avaliarJustificativa(id, status);
          const row = btn.closest('tr');
          row.style.background = status === 'aprovada' ? '#dcfce7' : '#fee2e2';
          row.querySelector('[data-status-cell]').innerHTML = `<span class="badge ${status === 'aprovada' ? 'badge-green' : 'badge-red'}">${status}</span>`;
          row.querySelector('td:last-child').innerHTML = 'Avaliada';
        } catch (e) { alert(e.message); }
      });
    });
  }, 100);

  return `
    <div class="section-title">LOG DE JUSTIFICATIVAS</div>
    ${justs.length === 0 ? '<p style="color:var(--text-light)">Nenhuma justificativa enviada.</p>' : `
    <div class="table-wrap">
      <table>
        <thead><tr><th>Aluno</th><th>Descrição</th><th>Status</th><th>Data</th><th>Ações</th></tr></thead>
        <tbody>
          ${justs.map(j => `
            <tr>
              <td>Aluno ${j.aluno_id}</td>
              <td>${escapeHtml(j.descricao)}</td>
              <td data-status-cell><span class="badge ${j.status === 'aprovada' ? 'badge-green' : j.status === 'rejeitada' ? 'badge-red' : 'badge-yellow'}">${j.status}</span></td>
              <td>${formatDate(j.created_at)}</td>
              <td>
                ${j.status === 'pendente' ? `
                  <button class="btn btn-success btn-sm btn-aprovar" data-id="${j.id}">Aprovar</button>
                  <button class="btn btn-danger btn-sm btn-rejeitar" data-id="${j.id}" style="margin-left:6px">Rejeitar</button>
                ` : 'Avaliada'}
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`}`;
}

async function renderEnviarJustificativaEscola() {
  let alunos = [];
  if (auth.getPerfil() === 'professor') {
    // Professor nao tem acesso a lista geral da escola (/admin/alunos -> 403):
    // usa os alunos das turmas em que leciona.
    try {
      const turmas = await api.admin.minhasTurmas();
      const listas = await Promise.all(turmas.map(t => api.admin.alunosDaTurma(t.id).catch(() => [])));
      const vistos = new Set();
      alunos = listas.flat().filter(a => !vistos.has(a.id) && vistos.add(a.id));
    } catch {}
  } else {
    try { alunos = await api.admin.alunos(); } catch {}
  }

  setTimeout(() => {
    document.getElementById('btn-criar-justificativa')?.addEventListener('click', async () => {
      const alunoId = parseInt(document.getElementById('just-aluno')?.value, 10);
      const descricao = document.getElementById('just-descricao')?.value?.trim();
      if (!alunoId || !descricao) {
        alert('Selecione o aluno e descreva a justificativa.');
        return;
      }
      try {
        await api.frequencia.criarJustificativa({ aluno_id: alunoId, descricao });
        alert('Justificativa enviada. A coordenação ou a direção vai avaliá-la.');
        window.atlasNav?.('justificativas');
      } catch (e) { alert(e.message); }
    });
  }, 100);

  return `
    <div class="section-title">ENVIAR JUSTIFICATIVA</div>
    <div style="margin-bottom:16px;padding:14px;border:1px solid var(--border);border-radius:8px;background:var(--bg)">
      <div class="form-row">
        <div class="field">
          <label>Aluno</label>
          <select id="just-aluno">
            <option value="">Selecione...</option>
            ${alunos.map(a => `<option value="${esc(a.id)}">${esc(a.usuario?.nome || 'Aluno ' + a.id)}</option>`).join('')}
          </select>
        </div>
        <div class="field" style="grid-column:1/-1">
          <label>Justificativa</label>
          <textarea id="just-descricao" rows="2" placeholder="Descreva o motivo da falta..."></textarea>
        </div>
      </div>
      <button class="btn btn-primary" id="btn-criar-justificativa">Registrar justificativa</button>
    </div>
    <p style="color:var(--text-light);font-size:13px">A coordenação ou a direção vai avaliar a justificativa.</p>`;
}

async function renderEnviarJustificativaResponsavel() {
  let justs = [];
  let faltas = [];
  const ano = new Date().getFullYear();
  [justs, faltas] = await Promise.all([
    api.frequencia.justificativas().catch(() => []),
    api.frequencia.list({ data_inicio: `${ano}-01-01` }).catch(() => []),
  ]);
  justs = Array.isArray(justs) ? justs : [];
  // Faltas que ainda podem ser justificadas: sem justificativa pendente/aprovada.
  const jaEnviadas = new Set(justs.filter(j => j.status !== 'rejeitada' && j.frequencia_id).map(j => j.frequencia_id));
  faltas = (Array.isArray(faltas) ? faltas : [])
    .filter(f => f.presente === false && !jaEnviadas.has(f.id))
    .sort((a, b) => String(b.data).localeCompare(String(a.data)));
  // O painel do responsavel pode pedir uma falta especifica ("Justificar").
  const pedida = Number(window.__atlasJustificarFalta) || null;
  window.__atlasJustificarFalta = null;

  setTimeout(() => {
    const sel = document.getElementById('just-falta');
    const dataWrap = document.getElementById('just-data-wrap');
    const sync = () => { if (dataWrap) dataWrap.hidden = sel?.value !== 'outra'; };
    sel?.addEventListener('change', sync);
    sync();
    document.getElementById('btn-criar-justificativa')?.addEventListener('click', async () => {
      const descricao = document.getElementById('just-descricao')?.value?.trim();
      const escolha = sel?.value || 'outra';
      const dataFalta = document.getElementById('just-data')?.value;
      if (!escolha || (escolha === 'outra' && !dataFalta) || !descricao) {
        alert('Escolha a falta e escreva o motivo.');
        return;
      }
      try {
        if (escolha === 'outra') {
          await api.frequencia.criarJustificativa({ descricao: `Data da falta: ${formatDate(dataFalta)}\n${descricao}` });
        } else {
          const f = faltas.find(x => String(x.id) === escolha);
          await api.frequencia.criarJustificativa({
            frequencia_id: Number(escolha),
            descricao: `Data da falta: ${formatDate(f?.data)}${f?.disciplina_nome ? ` (${f.disciplina_nome})` : ''}\n${descricao}`,
          });
        }
        alert('Justificativa enviada. A coordenação ou a direção vai avaliá-la.');
        window.atlasNav?.('justificativas', { forceRefresh: true });
      } catch (e) { alert(e.message); }
    });
  }, 100);

  const nomeAluno = esc(auth.user?.responsavel_aluno_nome || '');
  const opcoes = faltas.map(f => `<option value="${esc(f.id)}"${f.id === pedida ? ' selected' : ''}>${esc(formatDate(f.data))}${f.disciplina_nome ? ` · ${esc(f.disciplina_nome)}` : ''}</option>`).join('');
  return `
    <div class="section-title">ENVIAR JUSTIFICATIVA</div>
    <div style="margin-bottom:16px;padding:14px;border:1px solid var(--border);border-radius:8px;background:var(--bg)">
      <p style="margin:0 0 12px;font-size:14px"><i class="ph ph-student" aria-hidden="true"></i> Aluno: <strong>${nomeAluno || 'aluno vinculado'}</strong></p>
      <div class="field" style="margin-bottom:12px">
        <label for="just-falta">Qual falta você quer justificar?</label>
        <select id="just-falta">
          ${opcoes || ''}
          <option value="outra"${opcoes ? '' : ' selected'}>Outra data (não está na lista)</option>
        </select>
      </div>
      <div class="field" id="just-data-wrap" style="margin-bottom:12px">
        <label for="just-data">Data da falta</label>
        <input type="date" id="just-data" value="${localISO()}">
      </div>
      <div class="field">
        <label for="just-descricao">Motivo da falta</label>
        <textarea id="just-descricao" rows="3" placeholder="Ex.: consulta médica, doença, problema de transporte..."></textarea>
      </div>
      <button class="btn btn-primary" id="btn-criar-justificativa">Enviar justificativa</button>
    </div>
    <div class="section-title">${nomeAluno ? `Histórico de ${nomeAluno}` : 'Histórico'}</div>
    ${justs.length === 0 ? '<p style="color:var(--text-light)">Nenhuma justificativa enviada.</p>' : `
    <div class="table-wrap">
      <table>
        <thead><tr><th>Descrição</th><th>Status</th><th>Data</th></tr></thead>
        <tbody>
          ${justs.map(j => `
            <tr>
              <td>${escapeHtml(j.descricao)}</td>
              <td><span class="badge ${j.status === 'aprovada' ? 'badge-green' : j.status === 'rejeitada' ? 'badge-red' : 'badge-yellow'}">${j.status}</span></td>
              <td>${formatDate(j.created_at)}</td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`}`;
}

function formatDate(dateStr) {
  if (!dateStr) return '-';
  const d = parseLocalDate(dateStr);
  if (isNaN(d)) return dateStr;
  return d.toLocaleDateString('pt-BR');
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}
