import { api } from './api.js';
import { auth } from './auth.js';

const DIAS = ['Segunda-feira', 'Terca-feira', 'Quarta-feira', 'Quinta-feira', 'Sexta-feira'];
const AULAS = ['Aula 1', 'Aula 2', 'Aula 3', 'Aula 4', 'Aula 5', 'Aula 6', 'Aula 7'];
const HORARIOS = [
  '07:30 - 08:20', '08:20 - 09:10', '09:10 - 10:00',
  '10:20 - 11:10', '11:10 - 12:00', '12:00 - 12:50',
  '13:00 - 13:50',
];

function emptyGrade() {
  return Object.fromEntries(DIAS.map((_, di) => [di, AULAS.map(() => '')]));
}

function toGrade(rows) {
  const grade = emptyGrade();
  rows.forEach(row => {
    grade[row.dia_semana] = grade[row.dia_semana] || [];
    grade[row.dia_semana][row.aula] = row.disciplina || '';
  });
  return grade;
}

function fromInputs() {
  return [...document.querySelectorAll('.sched-input')].map(input => ({
    dia_semana: parseInt(input.dataset.dia, 10),
    aula: parseInt(input.dataset.aula, 10),
    horario: HORARIOS[parseInt(input.dataset.aula, 10)],
    disciplina: input.value.trim(),
  }));
}

export async function renderCronograma() {
  const canEdit = ['coordenador', 'diretor', 'admin'].includes(auth.getPerfil());
  const ano = new Date().getFullYear();
  const perfil = auth.getPerfil();
  const user = auth.user || {};
  const turmaVinculadaId = perfil === 'aluno'
    ? user.aluno_turma_id
    : perfil === 'responsavel'
      ? user.responsavel_aluno_turma_id
      : null;
  const turmaVinculadaNome = perfil === 'aluno'
    ? user.aluno_turma_nome
    : perfil === 'responsavel'
      ? user.responsavel_aluno_turma_nome
      : null;
  let turmas = [];
  if (turmaVinculadaId) {
    turmas = [{ id: turmaVinculadaId, nome: turmaVinculadaNome || 'Minha turma' }];
  } else {
    try { turmas = await api.admin.minhasTurmas(); } catch {}
  }

  setTimeout(async () => {
    document.getElementById('cronograma-turma')?.addEventListener('change', carregarCronograma);
    document.getElementById('btn-save-cronograma')?.addEventListener('click', salvarCronograma);
    if (turmas[0]) {
      document.getElementById('cronograma-turma').value = turmas[0].id;
      await carregarCronograma();
    }
  }, 50);

  return `
    <div class="section-title">CRONOGRAMA DE AULAS</div>
    <div class="card" style="margin-bottom:16px">
      <div class="form-row">
        <div class="field">
          <label>Turma</label>
          <select id="cronograma-turma">
            <option value="">Selecione...</option>
            ${turmas.map(t => `<option value="${t.id}">${t.nome}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>Ano Letivo</label>
          <input id="cronograma-ano" type="number" min="2020" max="2035" value="${ano}">
        </div>
        ${canEdit ? `<div class="field" style="display:flex;align-items:flex-end"><button class="btn btn-primary" id="btn-save-cronograma">Salvar cronograma</button></div>` : ''}
      </div>
    </div>
    <div id="cronograma-area">
      <p style="font-size:13px;color:var(--text-light)">${turmaVinculadaId || !['aluno', 'responsavel'].includes(perfil) ? 'Selecione a turma para carregar o cronograma.' : 'Nenhuma turma vinculada ao usuário.'}</p>
    </div>`;
}

async function carregarCronograma() {
  const area = document.getElementById('cronograma-area');
  const turmaId = parseInt(document.getElementById('cronograma-turma')?.value, 10);
  const ano = parseInt(document.getElementById('cronograma-ano')?.value, 10);
  const canEdit = ['coordenador', 'diretor', 'admin'].includes(auth.getPerfil());
  if (!area || !turmaId) return;

  area.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando...</div>';
  try {
    const rows = await api.cronograma.list({ ano_letivo: ano, turma_id: turmaId });
    const grade = toGrade(rows || []);
    area.innerHTML = `
      <p style="font-size:13px;color:var(--text-light);margin-bottom:14px">Cronograma específico da turma para o ano letivo ${ano}</p>
      <div class="schedule-grid">
        ${DIAS.map((dia, di) => `
          <div class="sched-col">
            <div class="sched-col-header">${dia}</div>
            ${AULAS.map((aula, ai) => {
              const disc = grade[di]?.[ai] || '';
              return `<div class="sched-cell ${disc ? 'has-aula' : ''}" title="${disc ? `${disc} - ${HORARIOS[ai]}` : HORARIOS[ai]}">
                ${canEdit
                  ? `<input class="sched-input" data-dia="${di}" data-aula="${ai}" value="${disc}" placeholder="${aula}" title="${HORARIOS[ai]}" style="width:100%;border:0;background:transparent;text-align:center;color:inherit;font-weight:700">`
                  : (disc || aula)}
              </div>`;
            }).join('')}
          </div>`).join('')}
      </div>`;
  } catch (e) {
    area.innerHTML = `<p style="color:#dc2626">Erro ao carregar: ${e.message}</p>`;
  }
}

async function salvarCronograma() {
  const btn = document.getElementById('btn-save-cronograma');
  const turmaId = parseInt(document.getElementById('cronograma-turma')?.value, 10);
  const ano = parseInt(document.getElementById('cronograma-ano')?.value, 10);
  if (!turmaId) {
    alert('Selecione uma turma.');
    return;
  }
  if (btn) {
    btn.disabled = true;
    btn.textContent = 'Salvando...';
  }
  try {
    await api.cronograma.save({ ano_letivo: ano, turma_id: turmaId, aulas: fromInputs() });
    if (btn) btn.textContent = 'Salvo';
  } catch (e) {
    alert(e.message);
    if (btn) btn.textContent = 'Erro ao salvar';
  } finally {
    setTimeout(() => {
      if (btn) {
        btn.disabled = false;
        btn.textContent = 'Salvar cronograma';
      }
    }, 1200);
  }
}
