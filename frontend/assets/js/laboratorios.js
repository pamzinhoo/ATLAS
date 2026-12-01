import { api } from './api.js';
import { auth } from './auth.js';
import { notify } from './notify.js';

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

const labIcon = (tipo) => ({
  informatica: 'cpu',
  notebooks: 'cpu',
  tablets: 'cpu',
  quadra: 'trophy',
  ciencias: 'flask',
}[tipo] || 'calendar-check');

const LAB_TIPO_LABEL = {
  informatica: 'Informática',
  notebooks: 'Notebooks',
  tablets: 'Tablets',
  quadra: 'Quadra',
  ciencias: 'Ciências',
};

const PERFIL_LABEL = {
  professor: 'Professor', coordenador: 'Coordenação', diretor: 'Direção', admin: 'Admin', aluno: 'Aluno', responsavel: 'Responsável',
};

export async function renderLaboratorios() {
  const isProfessor = ['professor', 'coordenador', 'diretor', 'admin'].includes(auth.getPerfil());
  const today = localISO();

  setTimeout(() => initLaboratorios(today), 0);

  return `
    <div class="section-title">ESPAÇOS RESERVÁVEIS</div>
    <div id="labs-list" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px;margin-bottom:20px">
      <div class="loading"><div class="spinner"></div> Carregando espaços...</div>
    </div>

    <div class="section-title">RESERVAS</div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:14px;align-items:flex-end">
      <div class="field" style="margin:0">
        <label>Espaço</label>
        <select id="lab-sel" disabled><option value="">Carregando...</option></select>
      </div>
      <div class="field" style="margin:0">
        <label>Data</label>
        <input type="date" id="lab-data" value="${today}">
      </div>
      ${isProfessor ? '<button class="btn btn-primary" id="btn-nova-reserva">+ Nova Reserva</button>' : ''}
    </div>
    <div id="reservas-area">
      <p style="color:var(--text-light);padding:12px">Selecione um espaço para ver as reservas.</p>
    </div>

    <div class="modal-overlay" id="modal-reserva">
      <div class="modal">
        <div class="modal-header">
          <h3>Nova Reserva</h3>
          <button class="modal-close" id="modal-reserva-close">×</button>
        </div>
        <div class="form-row">
          <div class="field">
            <label>Espaço</label>
            <select id="res-lab"></select>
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

async function initLaboratorios(today) {
  const list = document.getElementById('labs-list');
  const sel = document.getElementById('lab-sel');
  const resSel = document.getElementById('res-lab');
  const reservasArea = document.getElementById('reservas-area');

  sel?.addEventListener('change', async () => {
    const lid = sel.value;
    const data = document.getElementById('lab-data')?.value;
    if (lid) await loadReservas(parseInt(lid), data);
  });
  document.getElementById('lab-data')?.addEventListener('change', async () => {
    const lid = sel?.value;
    const data = document.getElementById('lab-data')?.value;
    if (lid) await loadReservas(parseInt(lid), data);
  });
  document.getElementById('btn-nova-reserva')?.addEventListener('click', () => {
    document.getElementById('modal-reserva')?.classList.add('open');
  });
  document.getElementById('modal-reserva-close')?.addEventListener('click', () => {
    document.getElementById('modal-reserva')?.classList.remove('open');
  });
  document.getElementById('btn-salvar-reserva')?.addEventListener('click', salvarReserva);

  try {
    const labs = await api.laboratorios.list();
    if (!labs.length) {
      if (list) list.innerHTML = '<p style="color:var(--text-light);padding:12px">Nenhum laboratório cadastrado.</p>';
      if (sel) sel.innerHTML = '<option value="">Nenhum laboratório</option>';
      if (resSel) resSel.innerHTML = '';
      return;
    }

    if (list) {
      list.innerHTML = labs.map(l => `
        <div class="aviso-card" style="border-left-color:${l.tipo === 'informatica' ? '#3498db' : l.tipo === 'quadra' ? '#f59e0b' : '#27ae60'}">
          <div style="font-size:28px;margin-bottom:6px;color:var(--primary)"><i class="ph ph-${labIcon(l.tipo)}" aria-hidden="true"></i></div>
          <div class="aviso-title">${esc(l.nome)}</div>
          <div class="aviso-meta">${LAB_TIPO_LABEL[l.tipo] ? `${esc(LAB_TIPO_LABEL[l.tipo])} · ` : ''}Capacidade: ${esc(l.capacidade || '-')} alunos</div>
          ${l.descricao ? `<div class="aviso-body">${esc(l.descricao)}</div>` : ''}
        </div>`).join('');
    }

    const options = labs.map(l => `<option value="${esc(l.id)}">${esc(l.nome)}</option>`).join('');
    if (sel) {
      sel.innerHTML = options;
      sel.disabled = false;
    }
    if (resSel) resSel.innerHTML = options;
    await loadReservas(labs[0].id, today);
  } catch (e) {
    if (list) list.innerHTML = `<p style="color:#dc2626;padding:12px">Não foi possível carregar laboratórios: ${esc(e.message || 'tente novamente')}</p>`;
    if (reservasArea) reservasArea.innerHTML = '<p style="color:var(--text-light);padding:12px">As reservas aparecerão quando os laboratórios forem carregados.</p>';
    if (sel) sel.innerHTML = '<option value="">Erro ao carregar</option>';
  }
}

async function loadReservas(labId, data) {
  const area = document.getElementById('reservas-area');
  if (!area) return;
  area.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando reservas...</div>';
  try {
    const reservas = await api.laboratorios.reservas({ laboratorio_id: labId, data });
    if (!reservas.length) {
      area.innerHTML = '<p style="color:var(--text-light);padding:12px">Nenhuma reserva para este dia.</p>';
      return;
    }
    area.innerHTML = `
      <div class="table-wrap">
        <table>
          <thead><tr><th>Horário</th><th>Solicitante</th><th>Perfil</th><th>Objetivo</th><th>Status</th><th>Ações</th></tr></thead>
          <tbody>
            ${reservas.map(r => `
              <tr>
                <td>${esc(r.horario_inicio)} - ${esc(r.horario_fim)}</td>
                <td>${esc(r.solicitante_nome || 'Usuário ' + r.professor_id)}</td>
                <td>${esc(PERFIL_LABEL[r.solicitante_perfil] || r.solicitante_perfil || '-')}</td>
                <td>${esc(r.objetivo || '-')}</td>
                <td><span class="badge ${r.status === 'confirmada' ? 'badge-green' : 'badge-red'}">${esc(r.status)}</span></td>
                <td>${r.status === 'confirmada' ? `<button class="btn btn-danger btn-sm btn-cancelar-reserva" data-id="${esc(r.id)}">Cancelar</button>` : '-'}</td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
    document.querySelectorAll('.btn-cancelar-reserva').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!(await notify.confirm('Cancelar esta reserva?', { title: 'Cancelar reserva', danger: true, confirmText: 'Cancelar reserva' }))) return;
        try {
          await api.laboratorios.cancelar(btn.dataset.id);
          await loadReservas(labId, data);
        } catch (e) {
          alert('Erro: ' + e.message);
        }
      });
    });
  } catch (e) {
    area.innerHTML = `<p style="color:var(--text-light)">Não foi possível carregar reservas: ${esc(e.message || 'tente novamente')}</p>`;
  }
}

async function salvarReserva() {
  const labId = parseInt(document.getElementById('res-lab')?.value);
  const data = document.getElementById('res-data')?.value;
  const inicio = document.getElementById('res-inicio')?.value;
  const fim = document.getElementById('res-fim')?.value;
  const objetivo = document.getElementById('res-objetivo')?.value;
  if (!labId || !data || !inicio || !fim) { alert('Preencha todos os campos obrigatórios.'); return; }
  try {
    await api.laboratorios.reservar({ laboratorio_id: labId, data, horario_inicio: inicio, horario_fim: fim, objetivo });
    document.getElementById('modal-reserva')?.classList.remove('open');
    await loadReservas(labId, data);
  } catch (e) {
    alert('Erro: ' + e.message);
  }
}
