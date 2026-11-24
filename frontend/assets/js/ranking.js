import { api } from './api.js';
import { auth } from './auth.js';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

export async function renderRanking() {
  const now = new Date();
  const mesAtual = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
  let turmas = [];

  try {
    if (['aluno', 'responsavel'].includes(auth.getPerfil())) {
      const me = await api.auth.me();
      const turmaId = me.aluno_turma_id || me.responsavel_aluno_turma_id;
      const turmaNome = me.aluno_turma_nome || me.responsavel_aluno_turma_nome || 'Minha turma';
      if (turmaId) turmas = [{ id: turmaId, nome: turmaNome }];
    } else {
      turmas = await api.admin.minhasTurmas();
    }
  } catch {}

  setTimeout(async () => {
    if (!turmas.length) {
      const area = document.getElementById('ranking-area');
      if (area) area.innerHTML = '<p style="color:var(--text-light);padding:20px">Nenhuma turma disponível para carregar o ranking.</p>';
    }
    if (turmas[0]) {
      document.getElementById('rank-turma').value = turmas[0].id;
      await loadRanking(turmas[0].id, mesAtual);
    }
    document.getElementById('btn-carregar-ranking')?.addEventListener('click', async () => {
      const tid = document.getElementById('rank-turma')?.value;
      const mes = document.getElementById('rank-mes')?.value;
      if (tid) await loadRanking(parseInt(tid, 10), mes);
    });
    document.getElementById('btn-recalcular')?.addEventListener('click', async () => {
      const tid = document.getElementById('rank-turma')?.value;
      const mes = document.getElementById('rank-mes')?.value;
      if (!tid) return;
      try {
        await api.ranking.recalcular(parseInt(tid, 10), mes);
        await loadRanking(parseInt(tid, 10), mes);
      } catch (e) {
        alert(e.message);
      }
    });
  }, 50);

  return `
    <div class="section-title">RANKING DA TURMA</div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:16px;align-items:flex-end">
      <div class="field" style="margin:0">
        <label>Turma</label>
        <select id="rank-turma" ${turmas.length <= 1 ? 'disabled' : ''}>
          ${turmas.map(t => `<option value="${t.id}">${t.nome}</option>`).join('')}
        </select>
      </div>
      <div class="field" style="margin:0">
        <label>Mês</label>
        <input type="month" id="rank-mes" value="${mesAtual}">
      </div>
      <button class="btn btn-primary" id="btn-carregar-ranking">Ver Ranking</button>
      ${['admin', 'coordenador', 'diretor'].includes(auth.getPerfil()) ? '<button class="btn btn-secondary" id="btn-recalcular">Recalcular</button>' : ''}
    </div>
    <div id="ranking-area">
      <div class="loading"><div class="spinner"></div> Carregando ranking...</div>
    </div>`;
}

async function loadRanking(turmaId, mes) {
  const area = document.getElementById('ranking-area');
  if (!area) return;
  area.innerHTML = '<div class="loading"><div class="spinner"></div></div>';

  try {
    const timeout = new Promise((_, reject) => {
      setTimeout(() => reject(new Error('Tempo limite excedido ao carregar ranking.')), 12000);
    });
    const data = await Promise.race([api.ranking.get(turmaId, mes), timeout]);
    const podeRecalcular = !!document.getElementById('btn-recalcular');
    if (!data.length) {
      area.innerHTML = podeRecalcular ? `
        <p style="color:var(--text-light);text-align:center;padding:20px">
          Nenhum dado de ranking para este mês.<br>
          <small>Use "Recalcular" para gerar o ranking com base em menos faltas e maior média.</small>
        </p>` : `
        <p style="color:var(--text-light);text-align:center;padding:20px">Ainda não há ranking neste mês.</p>`;
      return;
    }

    const destaques = ['trophy', 'medal', 'seal-check'];
    area.innerHTML = `
      <div class="ranking-list">
        ${data.map((r, i) => `
          <div class="ranking-item">
            <div class="rank-pos ${i === 0 ? 'gold' : i === 1 ? 'silver' : i === 2 ? 'bronze' : ''}">
              ${i < 3 ? `<i class="ph ph-${destaques[i]}"></i>` : `${r.posicao}°`}
            </div>
            <div class="rank-avatar">${r.nome ? r.nome[0].toUpperCase() : '?'}</div>
            <div class="rank-info">
              <div class="rank-name">${r.nome || 'Aluno ' + r.aluno_id}</div>
              <div class="rank-sub">Frequência: ${r.frequencia_percentual ?? '-'}% · Média: ${r.media_geral ?? '-'}</div>
            </div>
            <div class="rank-score">${r.media_geral ?? '-'}</div>
          </div>`).join('')}
      </div>`;
  } catch (e) {
    area.innerHTML = `<p style="color:var(--text-light);padding:20px">${esc(e.message || (document.getElementById('btn-recalcular') ? 'Nenhum ranking disponível. Clique em "Recalcular" para gerar.' : 'Ainda não há ranking neste mês.'))}</p>`;
  }
}
