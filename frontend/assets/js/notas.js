import { api, getApiBase } from './api.js';
import { auth } from './auth.js';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

const notasState = {
  alunos: [],
  disciplinas: [],
  notasMap: new Map(),
  turmaId: null,
  bimestre: null,
  ano: null,
};

export async function renderNotas() {
  const perfil = auth.getPerfil();
  if (['professor', 'coordenador', 'diretor', 'admin'].includes(perfil)) return renderLancarNotas();
  return renderVerNotas();
}

async function renderVerNotas() {
  let notas = [];
  try { notas = await api.notas.list({ ano_letivo: new Date().getFullYear() }); } catch {}

  const grouped = {};
  for (const n of notas) {
    const key = n.disciplina_id;
    if (!grouped[key]) grouped[key] = { discNome: n.disciplina_nome || `Disciplina ${n.disciplina_id}`, bimestres: {} };
    grouped[key].bimestres[n.bimestre] = n;
  }

  const primeiroNome = String(auth.user?.responsavel_aluno_nome || '').trim().split(/\s+/)[0];
  const titulo = auth.getPerfil() === 'responsavel'
    ? (primeiroNome ? `Notas de ${esc(primeiroNome)}` : 'Notas do aluno')
    : 'Minhas notas';

  return `
    <div class="section-title">${titulo}</div>
    <p style="margin-bottom:16px;font-size:13px;color:var(--text-light)">Ano letivo ${new Date().getFullYear()}</p>
    ${notas.length === 0 ? '<p style="color:var(--text-light)">Nenhuma nota lançada.</p>' : `
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Disciplina</th>
            <th>1° Bim</th><th>2° Bim</th><th>3° Bim</th><th>4° Bim</th>
            <th>Média Final</th><th>Situação</th>
          </tr>
        </thead>
        <tbody>
          ${Object.values(grouped).map(g => {
            const medias = [1, 2, 3, 4].map(b => g.bimestres[b]?.media).filter(v => v != null);
            const mf = medias.length ? (medias.reduce((a, v) => a + v, 0) / medias.length).toFixed(1) : '-';
            const aprovado = mf !== '-' && parseFloat(mf) >= 6;
            return `<tr>
              <td><strong>${esc(g.discNome)}</strong></td>
              ${[1, 2, 3, 4].map(b => {
                const bim = g.bimestres[b];
                return `<td>${bim ? `<span style="color:${(bim.media || 0) >= 6 ? '#16a34a' : '#dc2626'};font-weight:700">${bim.media ?? '-'}</span>` : '-'}</td>`;
              }).join('')}
              <td><strong style="color:${aprovado ? '#16a34a' : '#dc2626'}">${mf}</strong></td>
              <td>${mf !== '-' ? `<span class="badge ${aprovado ? 'badge-green' : 'badge-red'}">${aprovado ? 'Aprovado' : 'Recuperação'}</span>` : '-'}</td>
            </tr>`;
          }).join('')}
        </tbody>
      </table>
    </div>
    <div style="margin-top:16px">
      <button class="btn btn-primary" onclick="downloadBoletim()">Baixar Boletim PDF</button>
    </div>`}`;
}

async function renderLancarNotas() {
  let turmas = [];
  try { turmas = await api.admin.minhasTurmas(); } catch {}

  const html = `
    <div class="section-title">LANÇAR NOTAS</div>
    <div class="card" style="margin-bottom:16px">
      <div class="form-row">
        <div class="field">
          <label>Turma</label>
          <select id="notas-turma">
            <option value="">Selecione...</option>
            ${turmas.map(t => `<option value="${t.id}">${t.nome}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>Bimestre</label>
          <select id="notas-bimestre">
            <option value="1">1° Bimestre</option>
            <option value="2">2° Bimestre</option>
            <option value="3">3° Bimestre</option>
            <option value="4">4° Bimestre</option>
          </select>
        </div>
        <div class="field">
          <label>Ano Letivo</label>
          <input type="number" id="notas-ano" value="${new Date().getFullYear()}" min="2020" max="2035">
        </div>
      </div>
      <button class="btn btn-primary" id="btn-carregar-notas">Carregar Alunos</button>
    </div>
    <div id="notas-table-area"></div>`;

  setTimeout(() => {
    document.getElementById('btn-carregar-notas')?.addEventListener('click', carregarAlunosParaNota);
  }, 50);

  return html;
}

async function carregarAlunosParaNota() {
  const turmaId = parseInt(document.getElementById('notas-turma')?.value, 10);
  const bimestre = parseInt(document.getElementById('notas-bimestre')?.value, 10);
  const ano = parseInt(document.getElementById('notas-ano')?.value, 10);
  const area = document.getElementById('notas-table-area');
  if (!turmaId || !area) return;

  area.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando...</div>';
  try {
    const [alunos, disciplinas, notas] = await Promise.all([
      api.admin.alunosDaTurma(turmaId),
      api.admin.minhasDisciplinas(turmaId),
      api.notas.list({ bimestre, ano_letivo: ano }),
    ]);

    notasState.alunos = alunos;
    notasState.disciplinas = disciplinas;
    notasState.turmaId = turmaId;
    notasState.bimestre = bimestre;
    notasState.ano = ano;
    notasState.notasMap = new Map(
      notas.map(n => [notaKey(n.aluno_id, n.disciplina_id, n.bimestre), n])
    );

    if (!notasState.alunos.length) {
      area.innerHTML = '<p>Nenhum aluno nesta turma.</p>';
      return;
    }
    if (!disciplinas.length) {
      area.innerHTML = '<p>Nenhuma disciplina nesta turma.</p>';
      return;
    }

    area.innerHTML = `
      <div class="field" style="margin-bottom:12px">
        <label>Disciplina</label>
        <select id="notas-disc">
          ${disciplinas.map(d => `<option value="${d.id}">${d.nome}</option>`).join('')}
        </select>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Aluno</th><th>Nota 1</th><th>Nota 2</th><th>Recuperação 1</th><th>Recuperação 2</th><th>Observação</th><th></th></tr>
          </thead>
          <tbody>
            ${notasState.alunos.map(a => `
              <tr data-aluno="${a.id}">
                <td>${a.usuario?.nome || 'Aluno ' + a.id}</td>
                <td><input type="number" class="nota-n1" min="0" max="10" step="0.1" style="width:70px;padding:4px 8px;border:1px solid #e2e8f0;border-radius:6px"></td>
                <td><input type="number" class="nota-n2" min="0" max="10" step="0.1" style="width:70px;padding:4px 8px;border:1px solid #e2e8f0;border-radius:6px"></td>
                <td><input type="number" class="nota-rec" min="0" max="10" step="0.1" style="width:70px;padding:4px 8px;border:1px solid #e2e8f0;border-radius:6px"></td>
                <td><input type="number" class="nota-rec2" min="0" max="10" step="0.1" style="width:70px;padding:4px 8px;border:1px solid #e2e8f0;border-radius:6px"></td>
                <td><input type="text" class="nota-obs" maxlength="255" placeholder="Opcional" style="width:150px;padding:4px 8px;border:1px solid #e2e8f0;border-radius:6px"></td>
                <td><button class="btn btn-primary btn-sm btn-salvar-nota">Salvar</button></td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
      <div style="margin-top:12px">
        <button class="btn btn-success" id="btn-salvar-todas">Salvar Todas</button>
      </div>`;

    document.getElementById('notas-disc')?.addEventListener('change', preencherNotasExistentes);
    area.querySelectorAll('.btn-salvar-nota').forEach(btn => {
      btn.addEventListener('click', async () => {
        await salvarNota(btn.closest('tr'));
      });
    });
    document.getElementById('btn-salvar-todas')?.addEventListener('click', async () => {
      const rows = [...area.querySelectorAll('tbody tr')];
      for (const tr of rows) await salvarNota(tr);
    });
    preencherNotasExistentes();
  } catch (e) {
    area.innerHTML = `<p style="color:#dc2626">Erro: ${e.message}</p>`;
  }
}

function preencherNotasExistentes() {
  const discId = parseInt(document.getElementById('notas-disc')?.value, 10);
  if (!discId) return;
  document.querySelectorAll('#notas-table-area tbody tr').forEach(tr => {
    const alunoId = parseInt(tr.dataset.aluno, 10);
    const nota = notasState.notasMap.get(notaKey(alunoId, discId, notasState.bimestre));
    tr.querySelector('.nota-n1').value = nota?.nota_1 ?? '';
    tr.querySelector('.nota-n2').value = nota?.nota_2 ?? '';
    tr.querySelector('.nota-rec').value = nota?.nota_recuperacao ?? '';
    tr.querySelector('.nota-rec2').value = nota?.nota_recuperacao_2 ?? '';
    tr.querySelector('.nota-obs').value = nota?.observacao ?? '';
  });
}

async function salvarNota(tr) {
  const alunoId = parseInt(tr.dataset.aluno, 10);
  const discId = parseInt(document.getElementById('notas-disc')?.value, 10);
  const n1 = numberOrNull(tr.querySelector('.nota-n1')?.value);
  const n2 = numberOrNull(tr.querySelector('.nota-n2')?.value);
  const rec = numberOrNull(tr.querySelector('.nota-rec')?.value);
  const rec2 = numberOrNull(tr.querySelector('.nota-rec2')?.value);
  const obs = (tr.querySelector('.nota-obs')?.value || '').trim() || null;

  if (n1 == null && n2 == null && rec == null && rec2 == null && !obs) return;

  // NotaUpdate (PUT) so aceita estes 5 campos - nao pode reenviar aluno_id/
  // disciplina_id/bimestre/ano_letivo, senao o backend rejeita (extra=forbid).
  const camposEditaveis = { nota_1: n1, nota_2: n2, nota_recuperacao: rec, nota_recuperacao_2: rec2, observacao: obs };

  try {
    const existing = notasState.notasMap.get(notaKey(alunoId, discId, notasState.bimestre));
    const saved = existing
      ? await api.notas.update(existing.id, camposEditaveis)
      : await api.notas.create({
          aluno_id: alunoId, disciplina_id: discId, bimestre: notasState.bimestre,
          ano_letivo: notasState.ano, ...camposEditaveis,
        });
    notasState.notasMap.set(notaKey(alunoId, discId, notasState.bimestre), saved);
    tr.style.background = '#dcfce7';
    setTimeout(() => { tr.style.background = ''; }, 1200);
  } catch (e) {
    tr.style.background = '#fee2e2';
    setTimeout(() => { tr.style.background = ''; }, 1200);
    alert(`Erro ao salvar nota: ${e.message}`);
  }
}

function numberOrNull(value) {
  if (value == null || value === '') return null;
  const parsed = parseFloat(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function notaKey(alunoId, disciplinaId, bimestre) {
  return `${alunoId}:${disciplinaId}:${bimestre}`;
}

window.downloadBoletim = async function() {
  const btn = document.querySelector('button[onclick="downloadBoletim()"]');
  if (btn) {
    btn.disabled = true;
    btn.textContent = 'Gerando PDF...';
  }

  try {
    const me = await api.auth.me();
    const alunoId = me.aluno_id || me.responsavel_aluno_id;
    if (!alunoId) throw new Error('Aluno não encontrado para este perfil.');

    const ano = new Date().getFullYear();
    const base = getApiBase();
    let res = await fetch(`${base}/notas/boletim/${alunoId}/pdf?ano_letivo=${ano}`, {
      credentials: 'include',
    });
    if (res.status === 401) {
      await api.auth.me();
      res = await fetch(`${base}/notas/boletim/${alunoId}/pdf?ano_letivo=${ano}`, {
        credentials: 'include',
      });
    }

    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Erro ao gerar PDF' }));
      throw new Error(err.detail || 'Erro ao gerar PDF');
    }

    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `boletim_${ano}.pdf`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  } catch (e) {
    alert('Erro ao baixar boletim: ' + e.message);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = 'Baixar Boletim PDF';
    }
  }
};
