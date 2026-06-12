import { api } from './api.js';
import { auth } from './auth.js';

const labIcon = (tipo) => ({
  informatica: 'PC',
  notebooks: 'NB',
  tablets: 'TB',
  quadra: 'QD',
  ciencias: 'CI',
}[tipo] || 'ES');

export async function renderLaboratorios() {
  let labs = [];
  let loadError = '';
  try { labs = await api.laboratorios.list(); } catch (e) { loadError = e.message; }

  const isProfessor = ['professor', 'coordenador', 'diretor', 'admin'].includes(auth.getPerfil());
  const today = new Date().toISOString().split('T')[0];

  setTimeout(async () => {
    if (labs[0]) await loadReservas(labs[0].id, today);

    document.getElementById('lab-sel')?.addEventListener('change', async () => {
      const lid = document.getElementById('lab-sel')?.value;
      const data = document.getElementById('lab-data')?.value;
      if (lid) await loadReservas(parseInt(lid), data);
    });
    document.getElementById('lab-data')?.addEventListener('change', async () => {
      const lid = document.getElementById('lab-sel')?.value;
      const data = document.getElementById('lab-data')?.value;
      if (lid) await loadReservas(parseInt(lid), data);
    });
    document.getElementById('btn-nova-reserva')?.addEventListener('click', () => {
      document.getElementById('modal-reserva').classList.add('open');
    });
    document.getElementById('modal-reserva-close')?.addEventListener('click', () => {
      document.getElementById('modal-reserva').classList.remove('open');
    });
    document.getElementById('btn-salvar-reserva')?.addEventListener('click', salvarReserva);
  }, 100);

  return `
    <div class="section-title">ESPAÇOS RESERVÁVEIS</div>
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px;margin-bottom:20px">
      ${labs.map(l => `
        <div class="aviso-card" style="border-left-color:${l.tipo==='informatica'?'#3498db':l.tipo==='quadra'?'#f59e0b':'#27ae60'}">
          <div style="font-size:28px;margin-bottom:6px;font-weight:800;color:var(--primary)">${labIcon(l.tipo)}</div>
          <div class="aviso-title">${l.nome}</div>
          <div class="aviso-meta">${l.tipo} · Cap: ${l.capacidade || '-'} alunos</div>
          ${l.descricao ? `<div class="aviso-body">${l.descricao}</div>` : ''}
        </div>`).join('')}
    </div>

    <div class="section-title">RESERVAS</div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:14px;align-items:flex-end">
      <div class="field" style="margin:0">
        <label>Espaço</label>
        <select id="lab-sel">
          ${labs.map(l => `<option value="${l.id}">${l.nome}</option>`).join('')}
        </select>
      </div>
      <div class="field" style="margin:0">
        <label>Data</label>
        <input type="date" id="lab-data" value="${today}">
      </div>
      ${isProfessor ? '<button class="btn btn-primary" id="btn-nova-reserva">+ Nova Reserva</button>' : ''}
    </div>
    <div id="reservas-area">
      ${loadError
        ? `<p style="color:#dc2626;padding:12px">Nao foi possivel carregar laboratorios: ${loadError}</p>`
        : labs.length
          ? '<div class="loading"><div class="spinner"></div></div>'
          : '<p style="color:var(--text-light);padding:12px">Nenhum laboratorio cadastrado.</p>'}
    </div>

    <!-- Modal reserva -->
    <div class="modal-overlay" id="modal-reserva">
      <div class="modal">
        <div class="modal-header">
          <h3>Nova Reserva</h3>
          <button class="modal-close" id="modal-reserva-close"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <div class="form-row">
          <div class="field">
            <label>Espaço</label>
            <select id="res-lab">
              ${labs.map(l => `<option value="${l.id}">${l.nome}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label>Data</label>
            <input type="date" id="res-data" value="${today}">
          </div>
          <div class="field">
            <label>Início</label>
            <input type="time" id="res-inicio" value="07:30">
          </div>
          <div class="field">
            <label>Fim</label>
            <input type="time" id="res-fim" value="08:20">
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Objetivo</label>
            <textarea id="res-objetivo" rows="2" placeholder="Descreva o objetivo da aula..."></textarea>
          </div>
        </div>
        <div style="display:flex;gap:10px;margin-top:12px">
          <button class="btn btn-primary" id="btn-salvar-reserva">Confirmar Reserva</button>
          <button class="btn btn-secondary" onclick="document.getElementById('modal-reserva').classList.remove('open')">Cancelar</button>
        </div>
      </div>
    </div>`;
}

async function loadReservas(labId, data) {
  const area = document.getElementById('reservas-area');
  if (!area) return;
  area.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
  try {
    const reservas = await api.laboratorios.reservas({ laboratorio_id: labId, data });
    if (!reservas.length) {
      area.innerHTML = '<p style="color:var(--text-light);padding:12px">Nenhuma reserva para este dia.</p>';
      return;
    }
    area.innerHTML = `
      <div class="table-wrap">
        <table>
          <thead><tr><th>Horario</th><th>Solicitante</th><th>Perfil</th><th>Objetivo</th><th>Status</th><th>Acoes</th></tr></thead>
          <tbody>
            ${reservas.map(r => `
              <tr>
                <td>${r.horario_inicio} – ${r.horario_fim}</td>
                <td>${r.solicitante_nome || 'Usuario ' + r.professor_id}</td>
                <td>${r.solicitante_perfil || '-'}</td>
                <td>${r.objetivo || '-'}</td>
                <td><span class="badge ${r.status === 'confirmada' ? 'badge-green' : 'badge-red'}">${r.status}</span></td>
                <td>${r.status === 'confirmada' ? `<button class="btn btn-danger btn-sm btn-cancelar-reserva" data-id="${r.id}">Cancelar</button>` : '-'}</td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
    document.querySelectorAll('.btn-cancelar-reserva').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!confirm('Cancelar esta reserva?')) return;
        try {
          await api.laboratorios.cancelar(btn.dataset.id);
          await loadReservas(labId, data);
        } catch (e) {
          showToast('Erro: ' + e.message, 'error');
        }
      });
    });
  } catch {
    area.innerHTML = '<p style="color:var(--text-light)">Não foi possível carregar reservas.</p>';
  }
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
async function salvarReserva() {
  const labId = parseInt(document.getElementById('res-lab')?.value);
  const data = document.getElementById('res-data')?.value;
  const inicio = document.getElementById('res-inicio')?.value;
  const fim = document.getElementById('res-fim')?.value;
  const objetivo = document.getElementById('res-objetivo')?.value;
  if (!labId || !data || !inicio || !fim) { showToast('Preencha todos os campos obrigatórios.', 'warning'); return; }
  try {
    await api.laboratorios.reservar({ laboratorio_id: labId, data, horario_inicio: inicio, horario_fim: fim, objetivo });
    document.getElementById('modal-reserva').classList.remove('open');
    await loadReservas(labId, data);
  } catch (e) {
    showToast('Erro: ' + e.message, 'error');
  }
}
