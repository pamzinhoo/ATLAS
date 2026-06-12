import { api } from './api.js';

export async function renderRisco() {
  let turmas = [];
  let risco = [];
  try {
    [turmas, risco] = await Promise.all([api.admin.turmas(), api.get('/analytics/risco-reprovacao')]);
  } catch {}

  setTimeout(() => {
    document.getElementById('filtro-turma-risco')?.addEventListener('change', async (e) => {
      const tid = e.target.value;
      const area = document.getElementById('tabela-risco');
      if (!area) return;
      area.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
      try {
        const url = tid ? `/analytics/risco-reprovacao?turma_id=${tid}` : '/analytics/risco-reprovacao';
        const dados = await api.get(url);
        area.innerHTML = buildTabelaRisco(dados);
      } catch (e) { area.innerHTML = `<p style="color:#dc2626">Erro: ${e.message}</p>`; }
    });
    document.getElementById('btn-ver-desempenho')?.addEventListener('click', async () => {
      const tid = document.getElementById('filtro-turma-risco')?.value;
      if (!tid) return showToast('Selecione uma turma', 'warning');
      await carregarDesempenho(tid);
    });
  }, 100);

  const alto = risco.filter(a => a.nivel_risco === 'alto');
  const medio = risco.filter(a => a.nivel_risco === 'medio');
  const ok = risco.filter(a => a.nivel_risco === 'ok');

  return `
    <div class="section-title">DASHBOARD DE RISCO DE REPROVAÇÃO</div>
    <div class="dash-grid" style="margin-bottom:20px">
      <div class="dash-card" style="border-top:4px solid #dc2626">
        <div class="dc-icon" style="color:#dc2626"><i class="fa-solid fa-triangle-exclamation"></i></div>
        <div class="dc-value" style="color:#dc2626">${alto.length}</div>
        <div class="dc-label">Risco Alto</div>
      </div>
      <div class="dash-card" style="border-top:4px solid #f59e0b">
        <div class="dc-icon" style="color:#f59e0b">~</div>
        <div class="dc-value" style="color:#f59e0b">${medio.length}</div>
        <div class="dc-label">Risco Médio</div>
      </div>
      <div class="dash-card" style="border-top:4px solid #16a34a">
        <div class="dc-icon" style="color:#16a34a"><i class="fa-solid fa-check"></i></div>
        <div class="dc-value" style="color:#16a34a">${ok.length}</div>
        <div class="dc-label">Situação Normal</div>
      </div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="form-row">
        <div class="field">
          <label>Filtrar por Turma</label>
          <select id="filtro-turma-risco">
            <option value="">Todas as turmas</option>
            ${turmas.map(t => `<option value="${t.id}">${t.nome}</option>`).join('')}
          </select>
        </div>
        <div class="field" style="display:flex;align-items:flex-end">
          <button class="btn btn-secondary" id="btn-ver-desempenho"><i class="fa-solid fa-chart-bar"></i> Relatório de Desempenho</button>
        </div>
      </div>
    </div>

    <div id="tabela-risco">${buildTabelaRisco(risco)}</div>
    <div id="area-desempenho"></div>`;
}

function buildTabelaRisco(dados) {
  if (dados.length === 0) return '<p style="color:#16a34a"><i class="fa-solid fa-check"></i> Nenhum aluno em risco.</p>';

  const emRisco = dados.filter(a => a.nivel_risco !== 'ok');
  const normal = dados.filter(a => a.nivel_risco === 'ok');

  const linhas = (lista, showOk) => lista.map(a => `
    <tr>
      <td><strong>${a.aluno_nome}</strong><div style="font-size:11px;color:var(--text-light)">${a.matricula || ''}</div></td>
      <td>${a.turma || '—'}</td>
      <td style="text-align:center;font-weight:700;color:${a.media_geral!=null?(a.media_geral<6?'#dc2626':a.media_geral<7?'#f59e0b':'#16a34a'):'#94a3b8'}">${a.media_geral ?? '—'}</td>
      <td style="text-align:center;color:${a.frequencia_percentual!=null?(a.frequencia_percentual<75?'#dc2626':'#16a34a'):'#94a3b8'}">${a.frequencia_percentual != null ? a.frequencia_percentual + '%' : '—'}</td>
      <td>
        <span class="badge ${a.nivel_risco==='alto'?'badge-red':a.nivel_risco==='medio'?'badge-mid':'badge-green'}">
          ${a.nivel_risco==='alto'?'<i class="fa-solid fa-triangle-exclamation"></i> Alto':a.nivel_risco==='medio'?'Médio':'<i class="fa-solid fa-check"></i> Normal'}
        </span>
        ${a.motivos?.length ? `<div style="font-size:11px;color:var(--text-light);margin-top:2px">${a.motivos.join(' · ')}</div>` : ''}
      </td>
    </tr>`).join('');

  return `
    <div class="table-wrap">
      <table>
        <thead><tr><th>Aluno</th><th>Turma</th><th>Média Geral</th><th>Frequência</th><th>Risco</th></tr></thead>
        <tbody>
          ${linhas(emRisco)}
          ${normal.length > 0 ? `<tr><td colspan="5" style="background:var(--bg);font-size:12px;color:var(--text-light);padding:8px">${normal.length} aluno(s) sem risco detectado</td></tr>` : ''}
        </tbody>
      </table>
    </div>`;
}

async function carregarDesempenho(turmaId) {
  const area = document.getElementById('area-desempenho');
  if (!area) return;
  area.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
  try {
    const rel = await api.get(`/analytics/desempenho-turma/${turmaId}`);
    area.innerHTML = `
      <div class="section-title" style="margin-top:20px">DESEMPENHO — ${rel.turma} (${rel.total_alunos} alunos)</div>
      <p style="color:var(--text-light);margin-bottom:16px">Média geral da turma: <strong>${rel.media_geral_turma ?? '—'}</strong></p>
      ${rel.disciplinas.map(d => {
        const max = 10;
        const barras = [1,2,3,4].map(b => {
          const m = d[`bim${b}_media`];
          const tot = d[`bim${b}_total`];
          if (m == null) return '';
          const pct = (m / max * 100).toFixed(0);
          const cor = m >= 7 ? '#16a34a' : m >= 6 ? '#f59e0b' : '#dc2626';
          return `
            <div style="flex:1;min-width:0">
              <div style="font-size:10px;color:var(--text-light);text-align:center;margin-bottom:2px">${b}°Bim</div>
              <div style="background:#e2e8f0;border-radius:4px;height:60px;position:relative;overflow:hidden">
                <div style="position:absolute;bottom:0;left:0;right:0;background:${cor};height:${pct}%;border-radius:4px;transition:height .4s"></div>
              </div>
              <div style="font-size:11px;text-align:center;margin-top:2px;font-weight:700;color:${cor}">${m}</div>
              <div style="font-size:10px;text-align:center;color:var(--text-light)">${d[`bim${b}_aprovados`]}/${tot}</div>
            </div>`;
        }).join('');
        return `
          <div class="card" style="margin-bottom:12px">
            <div style="font-weight:700;margin-bottom:10px">${d.disciplina}</div>
            <div style="display:flex;gap:12px;align-items:flex-end">
              ${barras || '<p style="color:var(--text-light);font-size:12px">Sem notas lançadas</p>'}
            </div>
          </div>`;
      }).join('')}`;
  } catch (e) { area.innerHTML = `<p style="color:#dc2626">Erro: ${e.message}</p>`; }
}
