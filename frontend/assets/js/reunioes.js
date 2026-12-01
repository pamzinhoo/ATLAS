import { api } from './api.js';
import { auth } from './auth.js';
import { notify } from './notify.js';

// Escapa texto vindo do banco antes de ir para innerHTML (ex.: o motivo
// e digitado pelo responsavel e exibido ao professor).
function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

export async function renderReunioes() {
  const perfil = auth.getPerfil();
  if (perfil === 'professor') return renderProfessorReunioes();
  if (perfil === 'responsavel') return renderResponsavelReunioes();
  return renderAdminReunioes();
}

async function renderProfessorReunioes() {
  let slots = [];
  try { slots = await api.get('/reunioes/slots'); } catch {}

  setTimeout(() => {
    document.getElementById('btn-criar-slot')?.addEventListener('click', criarSlot);
    document.querySelectorAll('.btn-del-slot').forEach(btn => {
      btn.addEventListener('click', async () => {
        try {
          await api.del(`/reunioes/slots/${btn.dataset.id}`);
          window.atlasNav('reunioes');
        } catch (e) { alert(e.message); }
      });
    });
  }, 100);

  const agendados = slots.filter(s => !s.disponivel);
  const livres = slots.filter(s => s.disponivel);

  return `
    <div class="section-title">AGENDA DE REUNIÕES</div>
    <div class="card" style="margin-bottom:16px">
      <div class="form-row">
        <div class="field">
          <label>Data</label>
          <input id="slot-data" type="date">
        </div>
        <div class="field">
          <label>Horário</label>
          <input id="slot-horario" type="time" placeholder="08:00">
        </div>
        <div class="field" style="display:flex;align-items:flex-end">
          <button class="btn btn-primary" id="btn-criar-slot">+ Abrir Horário</button>
        </div>
      </div>
    </div>
    ${agendados.length > 0 ? `
    <div class="section-title" style="color:#dc2626">AGENDADOS (${agendados.length})</div>
    ${agendados.map(s => slotCard(s, true)).join('')}` : ''}
    <div class="section-title">HORÁRIOS DISPONÍVEIS (${livres.length})</div>
    ${livres.length === 0 ? '<p style="color:var(--text-light)">Nenhum horário livre.</p>' : ''}
    ${livres.map(s => slotCard(s, false)).join('')}`;
}

function slotCard(s, agendado) {
  const ag = s.agendamento;
  return `
    <div class="card" style="margin-bottom:10px;${agendado ? 'border-left:4px solid #dc2626' : ''}">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <div>
          <strong>${esc(s.data)} às ${esc(s.horario)}</strong>
          ${agendado && ag ? `
          <div style="font-size:13px;margin-top:4px">
            <span class="badge badge-green">${esc(ag.status)}</span>
            <span style="margin-left:8px">Responsável: <b>${esc(ag.responsavel_nome || '—')}</b></span>
            ${ag.aluno_nome ? `· Aluno: <b>${esc(ag.aluno_nome)}</b>` : ''}
          </div>
          ${ag.motivo ? `<p style="font-size:12px;color:var(--text-light);margin:4px 0 0">Motivo: ${esc(ag.motivo)}</p>` : ''}
          ` : '<span class="badge" style="background:#dcfce7;color:#16a34a">Disponível</span>'}
        </div>
        ${!agendado ? `<button class="btn btn-sm btn-del-slot" data-id="${esc(s.id)}" style="background:#fee2e2;color:#dc2626" title="Excluir horário" aria-label="Excluir horário"><i class="ph ph-trash"></i></button>` : ''}
      </div>
    </div>`;
}

async function criarSlot() {
  const data = document.getElementById('slot-data')?.value;
  const horario = document.getElementById('slot-horario')?.value;
  if (!data || !horario) return alert('Informe data e horário');
  try {
    await api.post(`/reunioes/slots?data=${data}&horario=${horario}`);
    window.atlasNav('reunioes');
  } catch (e) { alert(e.message); }
}

async function renderResponsavelReunioes() {
  let meus = [], slots = [];
  try {
    [meus, slots] = await Promise.all([
      api.get('/reunioes/meus-agendamentos'),
      api.get('/reunioes/slots?apenas_disponiveis=true'),
    ]);
  } catch {}

  setTimeout(() => {
    document.querySelectorAll('.btn-agendar').forEach(btn => {
      btn.addEventListener('click', async () => {
        const motivo = prompt('Motivo da reunião (opcional):');
        if (motivo === null) return; // "Cancelar" no prompt nao agenda
        try {
          await api.post(`/reunioes/agendar/${btn.dataset.id}?motivo=${encodeURIComponent(motivo || '')}`);
          alert('Reunião agendada com sucesso!');
          window.atlasNav('reunioes');
        } catch (e) { alert(e.message); }
      });
    });
    document.querySelectorAll('.btn-cancelar-ag').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!(await notify.confirm('Cancelar agendamento?', { title: 'Cancelar agendamento', danger: true, confirmText: 'Cancelar' }))) return;
        try {
          await api.put(`/reunioes/agendamentos/${btn.dataset.id}/cancelar`);
        } catch (e) { alert(e.message); return; }
        window.atlasNav('reunioes');
      });
    });
  }, 100);

  return `
    <div class="section-title">REUNIÕES COM PROFESSORES</div>
    ${meus.length > 0 ? `
    <div class="section-title" style="color:#1e40af">MEUS AGENDAMENTOS</div>
    ${meus.map(a => `
      <div class="card" style="margin-bottom:10px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <div>
            <strong>${esc(a.professor_nome || '—')}</strong>
            <div style="font-size:13px;color:var(--text-light)">${esc(a.data)} às ${esc(a.horario)}</div>
            ${a.motivo ? `<div style="font-size:12px;margin-top:4px">Motivo: ${esc(a.motivo)}</div>` : ''}
          </div>
          <div>
            <span class="badge ${a.status === 'confirmado' ? 'badge-green' : 'badge-red'}">${esc(a.status)}</span>
            ${a.status === 'confirmado'
              ? `<button class="btn btn-sm btn-cancelar-ag" data-id="${esc(a.id)}" style="background:#fee2e2;color:#dc2626;margin-left:8px">Cancelar</button>` : ''}
          </div>
        </div>
      </div>`).join('')}` : ''}
    <div class="section-title" style="margin-top:16px">HORÁRIOS DISPONÍVEIS</div>
    ${slots.length === 0 ? '<p style="color:var(--text-light)">Nenhum horário disponível no momento.</p>' : ''}
    ${slots.map(s => `
      <div class="card" style="margin-bottom:10px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <div>
            <strong>${esc(s.professor_nome || '—')}</strong>
            <div style="font-size:13px;color:var(--text-light)">${esc(s.data)} às ${esc(s.horario)}</div>
          </div>
          <button class="btn btn-primary btn-sm btn-agendar" data-id="${esc(s.id)}">Agendar</button>
        </div>
      </div>`).join('')}`;
}

async function renderAdminReunioes() {
  let slots = [];
  try { slots = await api.get('/reunioes/slots'); } catch {}
  const agendados = slots.filter(s => !s.disponivel);
  return `
    <div class="section-title">TODAS AS REUNIÕES</div>
    <p style="color:var(--text-light);margin-bottom:16px">Total agendado: <strong>${agendados.length}</strong></p>
    ${agendados.map(s => slotCard(s, true)).join('')}
    ${agendados.length === 0 ? '<p style="color:var(--text-light)">Nenhuma reunião agendada.</p>' : ''}`;
}
