import { api } from './api.js';

export async function renderAnalyticsDashboard() {
  let dados = null;
  let erro = null;
  try {
    dados = await api.analytics.dashboardGeral();
  } catch (e) {
    erro = e.message;
  }

  if (erro) {
    return `
      <div class="section-title">DASHBOARD GERAL DA ESCOLA</div>
      <p style="color:#dc2626">Erro ao carregar: ${erro}</p>`;
  }

  return `
    <div class="section-title">DASHBOARD GERAL DA ESCOLA</div>
    ${buildDashboardGeral(dados)}`;
}

function corFrequencia(pct) {
  if (pct == null) return '#94a3b8';
  return pct < 75 ? '#dc2626' : pct < 90 ? '#f59e0b' : '#16a34a';
}

function corMedia(media) {
  if (media == null) return '#94a3b8';
  return media < 6 ? '#dc2626' : media < 7 ? '#f59e0b' : '#16a34a';
}

function buildDashboardGeral(dados) {
  const totais = dados.totais || {};

  const cards = `
    <div class="dash-grid" style="margin-bottom:20px">
      <div class="dash-card" style="border-top:4px solid #2563eb">
        <div class="dc-icon" style="color:#2563eb"><i class="ph ph-chalkboard-teacher"></i></div>
        <div class="dc-value" style="color:#2563eb">${totais.turmas_ativas ?? '—'}</div>
        <div class="dc-label">Turmas Ativas</div>
      </div>
      <div class="dash-card" style="border-top:4px solid #7c3aed">
        <div class="dc-icon" style="color:#7c3aed"><i class="ph ph-graduation-cap"></i></div>
        <div class="dc-value" style="color:#7c3aed">${totais.alunos_ativos ?? '—'}</div>
        <div class="dc-label">Alunos Ativos</div>
      </div>
      <div class="dash-card" style="border-top:4px solid #0891b2">
        <div class="dc-icon" style="color:#0891b2"><i class="ph ph-chalkboard"></i></div>
        <div class="dc-value" style="color:#0891b2">${totais.professores_ativos ?? '—'}</div>
        <div class="dc-label">Professores Ativos</div>
      </div>
      <div class="dash-card" style="border-top:4px solid ${corFrequencia(dados.frequencia_media_percentual)}">
        <div class="dc-icon" style="color:${corFrequencia(dados.frequencia_media_percentual)}"><i class="ph ph-calendar-check"></i></div>
        <div class="dc-value" style="color:${corFrequencia(dados.frequencia_media_percentual)}">${dados.frequencia_media_percentual != null ? dados.frequencia_media_percentual + '%' : '—'}</div>
        <div class="dc-label">Frequência Média</div>
      </div>
      <div class="dash-card" style="border-top:4px solid ${corMedia(dados.media_geral_notas)}">
        <div class="dc-icon" style="color:${corMedia(dados.media_geral_notas)}"><i class="ph ph-chart-line"></i></div>
        <div class="dc-value" style="color:${corMedia(dados.media_geral_notas)}">${dados.media_geral_notas ?? '—'}</div>
        <div class="dc-label">Média Geral (Notas)</div>
      </div>
      <div class="dash-card" style="border-top:4px solid #f59e0b">
        <div class="dc-icon" style="color:#f59e0b"><i class="ph ph-megaphone"></i></div>
        <div class="dc-value" style="color:#f59e0b">${totais.comunicados_ultimos_30_dias ?? '—'}</div>
        <div class="dc-label">Comunicados (30 dias)</div>
      </div>
    </div>`;

  const porTurma = dados.por_turma || [];
  const linhas = porTurma.map(t => `
    <tr>
      <td><strong>${t.turma_nome}</strong></td>
      <td>${t.serie || '—'}</td>
      <td style="text-align:center">${t.total_alunos}</td>
      <td style="text-align:center;color:${corFrequencia(t.frequencia_percentual)}">${t.frequencia_percentual != null ? t.frequencia_percentual + '%' : '—'}</td>
      <td style="text-align:center;font-weight:700;color:${corMedia(t.media_geral)}">${t.media_geral ?? '—'}</td>
    </tr>`).join('');

  const tabela = porTurma.length
    ? `
      <div class="table-wrap">
        <table>
          <thead><tr><th>Turma</th><th>Série</th><th>Alunos</th><th>Frequência</th><th>Média Geral</th></tr></thead>
          <tbody>${linhas}</tbody>
        </table>
      </div>`
    : '<p style="color:var(--text-light)">Nenhuma turma ativa encontrada.</p>';

  return `
    ${cards}
    <div class="section-title" style="margin-top:8px">DESEMPENHO POR TURMA — ${dados.ano_letivo}</div>
    ${tabela}`;
}
