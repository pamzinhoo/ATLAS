import { api } from './api.js';
import { auth } from './auth.js';
import { notify } from './notify.js';

const DIAS_SEMANA = ['D', 'S', 'T', 'Q', 'Q', 'S', 'S'];
const MESES = ['Janeiro', 'Fevereiro', 'Marco', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'];

// Texto e cor de evento vem do banco: escapar antes de ir para innerHTML.
function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function safeCor(cor) {
  return /^#[0-9a-fA-F]{3,8}$/.test(String(cor || '').trim()) ? String(cor).trim() : '#0053f0';
}

let currentDate = new Date();
let selectedDateKey = null;

export async function renderCalendário() {
  const perfil = auth.getPerfil();
  const canCreate = ['admin', 'diretor', 'coordenador', 'professor'].includes(perfil);
  const canAnnotate = perfil !== 'responsavel';
  const canDelete = ['admin', 'diretor', 'coordenador'].includes(perfil);
  const canTargetAll = ['admin', 'diretor', 'coordenador'].includes(perfil);
  let turmasDisponiveis = [];
  if (canCreate) {
    try { turmasDisponiveis = await api.calendario.turmasDisponiveis(); } catch {}
  }

  const html = `
    <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:16px">
      <div class="section-title" style="margin-bottom:0">CALENDÁRIO ESCOLAR</div>
      ${canCreate ? `<button class="btn btn-primary" id="btn-novo-evento" type="button">+ Novo Evento</button>` : ''}
    </div>
    <div class="cal-wrap">
      <div class="cal-main" id="cal-main"></div>
      <div class="cal-legend">
        <div style="font-size:12px;font-weight:700;margin-bottom:8px">LEGENDA</div>
        <div class="cal-legend-item"><div class="legend-color" style="background:#bfdbfe"></div><span>Continuidade das férias / Início aulas</span></div>
        <div class="cal-legend-item"><div class="legend-color" style="background:#fde68a"></div><span>Início e término das aulas</span></div>
        <div class="cal-legend-item"><div class="legend-color" style="background:#2e6ff2"></div><span>Início e término de trimestre</span></div>
        <div class="cal-legend-item"><div class="legend-color" style="background:#bbf7d0"></div><span>Estudo e Planejamento</span></div>
        <div class="cal-legend-item"><div class="legend-color" style="background:#0053f0"></div><span>Evento da escola</span></div>
        <div style="margin-top:10px;font-size:12px;font-weight:700;margin-bottom:8px">EVENTOS DO MES</div>
        <div id="cal-eventos-lista" style="display:flex;flex-direction:column;gap:8px"></div>
        ${canAnnotate ? `
          <div class="cal-anotacoes">
            <label id="cal-selected-date-label" for="cal-anotacoes-text">Anotação do dia</label>
            <textarea id="cal-anotacoes-text" maxlength="50" placeholder="Selecione um dia e escreva até 50 caracteres"></textarea>
            <div style="font-size:11px;color:var(--text-light);margin-top:6px"><span id="cal-anotacao-count">0</span>/50</div>
          </div>
        ` : ''}
      </div>
    </div>

    <div class="modal-overlay" id="modal-evento" style="display:none">
      <div class="modal" style="max-width:480px">
        <div class="modal-header">
          <h3>Novo Evento</h3>
          <button class="modal-close" id="modal-evento-close">X</button>
        </div>
        <div class="form-row">
          <div class="field" style="grid-column:1/-1">
            <label>Titulo *</label>
            <input type="text" id="ev-titulo" placeholder="Nome do evento">
          </div>
          <div class="field">
            <label>Tipo</label>
            <select id="ev-tipo">
              <option value="evento">Evento da escola</option>
              <option value="reuniao">Reuniao</option>
              <option value="feriado">Feriado</option>
              <option value="recesso">Recesso</option>
              <option value="planejamento">Planejamento</option>
              <option value="conselho">Conselho de Classe</option>
              <option value="trimestre">Trimestre</option>
              <option value="encerramento">Encerramento</option>
            </select>
          </div>
          <div class="field">
            <label>Cor</label>
            <input type="color" id="ev-cor" value="#0053f0">
          </div>
          <div class="field">
            <label>Data de início *</label>
            <input type="date" id="ev-data-inicio">
          </div>
          <div class="field">
            <label>Data de fim</label>
            <input type="date" id="ev-data-fim">
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Descricao</label>
            <input type="text" id="ev-descricao" placeholder="Detalhes do evento">
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Turmas alvo *</label>
            ${canTargetAll ? `<label style="display:flex;gap:8px;align-items:center;margin-bottom:8px"><input type="checkbox" id="ev-target-all"> Todas as turmas da escola</label>` : ''}
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;max-height:180px;overflow:auto;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--bg)">
              ${turmasDisponiveis.length
                ? turmasDisponiveis.map(turma => `<label style="display:flex;gap:8px;align-items:flex-start"><input type="checkbox" class="ev-turma-item" value="${turma.id}"><span>${turma.nome}${turma.serie ? ` · ${turma.serie}` : ''}${turma.turno ? ` · ${turma.turno}` : ''}</span></label>`).join('')
                : '<span style="color:var(--text-light)">Nenhuma turma disponivel.</span>'}
            </div>
          </div>
        </div>
        <div style="display:flex;gap:10px;margin-top:16px">
          <button class="btn btn-primary" id="btn-salvar-evento">Salvar Evento</button>
          <button class="btn btn-secondary" id="btn-cancelar-evento">Cancelar</button>
        </div>
      </div>
    </div>`;

  setTimeout(() => {
    renderMonth(canDelete);
    bindCalendarNotes(canAnnotate);

    document.getElementById('btn-sync-seed')?.addEventListener('click', async () => {
      const btn = document.getElementById('btn-sync-seed');
      btn.disabled = true;
      btn.textContent = 'Sincronizando...';
      try {
        const res = await api.calendario.syncSeed();
        btn.textContent = `Importados ${res.importados}`;
        setTimeout(() => renderMonth(canDelete), 300);
      } catch (e) {
        btn.textContent = `Erro: ${e.message}`;
        btn.disabled = false;
      }
    });

    document.getElementById('btn-novo-evento')?.addEventListener('click', () => {
      const modal = document.getElementById('modal-evento');
      if (modal) modal.style.display = 'flex';
      const y = currentDate.getFullYear();
      const m = String(currentDate.getMonth() + 1).padStart(2, '0');
      document.getElementById('ev-data-inicio').value = `${y}-${m}-01`;
    });

    document.getElementById('modal-evento-close')?.addEventListener('click', fecharModalEvento);
    document.getElementById('btn-cancelar-evento')?.addEventListener('click', fecharModalEvento);

    document.getElementById('ev-tipo')?.addEventListener('change', (e) => {
      const map = {
        evento: '#0053f0',
        reuniao: '#0053f0',
        feriado: '#e74c3c',
        recesso: '#f59e0b',
        trimestre: '#2e6ff2',
        planejamento: '#bbf7d0',
        encerramento: '#fde68a',
        conselho: '#94a3b8',
      };
      const sel = document.getElementById('ev-cor');
      if (sel && map[e.target.value]) sel.value = map[e.target.value];
    });

    document.getElementById('ev-target-all')?.addEventListener('change', (e) => {
      document.querySelectorAll('.ev-turma-item').forEach(input => {
        input.disabled = e.target.checked;
        if (e.target.checked) input.checked = false;
      });
    });

    document.getElementById('btn-salvar-evento')?.addEventListener('click', async () => {
      const titulo = document.getElementById('ev-titulo')?.value?.trim();
      const tipo = document.getElementById('ev-tipo')?.value;
      const cor = document.getElementById('ev-cor')?.value;
      const dataInicio = document.getElementById('ev-data-inicio')?.value;
      const dataFim = document.getElementById('ev-data-fim')?.value || null;
      const descricao = document.getElementById('ev-descricao')?.value?.trim() || null;
      const targetAll = !!document.getElementById('ev-target-all')?.checked;
      const turmaIds = [...document.querySelectorAll('.ev-turma-item:checked')].map(input => Number(input.value)).filter(Boolean);

      if (!titulo || !dataInicio) {
        alert('Preencha título e data de início.');
        return;
      }
      if (!targetAll && turmaIds.length === 0) {
        alert('Selecione ao menos uma turma.');
        return;
      }

      try {
        await api.calendario.create({ titulo, tipo, cor, data_inicio: dataInicio, data_fim: dataFim, descricao, turma_ids: turmaIds, target_all: targetAll });
        fecharModalEvento();
        await renderMonth(canDelete);
      } catch (e) {
        alert(e.message);
      }
    });
  }, 50);

  return html;
}

function bindCalendarNotes(canAnnotate) {
  if (!canAnnotate) return;
  const notes = document.getElementById('cal-anotacoes-text');
  const count = document.getElementById('cal-anotacao-count');
  if (!notes || !count) return;

  notes.addEventListener('input', () => {
    const key = selectedDateKey;
    const store = getCalendarNotesStore();
    const value = (notes.value || '').slice(0, 50);
    notes.value = value;
    count.textContent = value.length;
    if (!key) return;
    if (value) store[key] = value;
    else delete store[key];
    localStorage.setItem(calendarNotesStorageKey(), JSON.stringify(store));
    updateCalendarDayNotes();
  });
}

function fecharModalEvento() {
  const modal = document.getElementById('modal-evento');
  if (modal) modal.style.display = 'none';
  ['ev-titulo', 'ev-descricao', 'ev-data-inicio', 'ev-data-fim'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = '';
  });
  const targetAll = document.getElementById('ev-target-all');
  if (targetAll) targetAll.checked = false;
  document.querySelectorAll('.ev-turma-item').forEach(input => {
    input.checked = false;
    input.disabled = false;
  });
}

async function renderMonth(canDelete = ['admin', 'diretor', 'coordenador'].includes(auth.getPerfil())) {
  const container = document.getElementById('cal-main');
  if (!container) return;

  const year = currentDate.getFullYear();
  const month = currentDate.getMonth();
  const mesStr = `${year}-${String(month + 1).padStart(2, '0')}`;
  const canAnnotate = auth.getPerfil() !== 'responsavel';

  let eventos = [];
  try { eventos = await api.calendario.list({ mes: mesStr }); } catch {}

  const eventMap = {};
  eventos.forEach(ev => {
    const day = ev.data_inicio.split('T')[0];
    if (!eventMap[day]) eventMap[day] = [];
    eventMap[day].push(ev);
  });

  const firstDay = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const today = new Date();
  const diasLetivos = daysInMonth - [...Array(daysInMonth)].filter((_, i) => {
    const d = new Date(year, month, i + 1).getDay();
    return d === 0 || d === 6;
  }).length - eventos.filter(ev => ev.tipo === 'feriado').length;

  container.innerHTML = `
    <div class="cal-nav">
      <button id="cal-prev" aria-label="Mês anterior"><i class="ph ph-caret-left"></i></button>
      <h3>${MESES[month]} <input id="cal-year-input" type="number" value="${year}" min="2020" max="2035" style="width:82px;margin-left:8px;padding:4px 6px;border:1px solid var(--border);border-radius:6px"></h3>
      <button id="cal-next" aria-label="Próximo mês"><i class="ph ph-caret-right"></i></button>
    </div>
    <div class="cal-grid">
      ${DIAS_SEMANA.map(d => `<div class="cal-day-header">${d}</div>`).join('')}
      ${[...Array(firstDay)].map(() => '<div class="cal-day other-month"></div>').join('')}
      ${[...Array(daysInMonth)].map((_, i) => {
        const day = i + 1;
        const dateKey = `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
        const isToday = today.getDate() === day && today.getMonth() === month && today.getFullYear() === year;
        const evs = eventMap[dateKey] || [];
        const note = getCalendarNotesStore()[dateKey] || '';
        return `
          <div class="cal-day ${isToday ? 'today' : ''}" data-date="${dateKey}" style="${selectedDateKey === dateKey ? 'outline:2px solid #0053f0' : ''}">
            <div>${day}</div>
            ${evs.slice(0, 3).map(ev => `<div class="event-dot" style="background:${safeCor(ev.cor)}" title="${esc(ev.titulo)}"></div>`).join('')}
            ${evs.length ? `<div style="margin-top:4px;font-size:10px;line-height:1.15;color:#123047">${esc(evs[0].titulo)}</div>` : ''}
            ${canAnnotate && note ? `<div data-day-note="1" style="margin-top:4px;font-size:10px;line-height:1.15;word-break:break-word;color:#123047;background:rgba(231,242,252,.82);border-radius:4px;padding:2px 3px;max-height:34px;overflow:hidden">${note}</div>` : ''}
          </div>`;
      }).join('')}
    </div>
    <div class="cal-dias-letivos">${diasLetivos} dias letivos</div>`;

  renderEventosDoMes(eventos, canDelete);

  document.getElementById('cal-prev')?.addEventListener('click', () => {
    currentDate = new Date(currentDate.getFullYear(), currentDate.getMonth() - 1, 1);
    renderMonth(canDelete);
  });
  document.getElementById('cal-next')?.addEventListener('click', () => {
    currentDate = new Date(currentDate.getFullYear(), currentDate.getMonth() + 1, 1);
    renderMonth(canDelete);
  });
  document.getElementById('cal-year-input')?.addEventListener('change', (e) => {
    const nextYear = parseInt(e.target.value, 10);
    if (!Number.isFinite(nextYear)) return;
    currentDate = new Date(nextYear, currentDate.getMonth(), 1);
    renderMonth(canDelete);
  });

  if (canAnnotate) {
    document.querySelectorAll('.cal-day[data-date]').forEach(day => {
      day.addEventListener('click', () => {
        selectedDateKey = day.dataset.date;
        syncSelectedDayInput();
        renderMonth(canDelete);
      });
    });
    if (!selectedDateKey) selectedDateKey = `${year}-${String(month + 1).padStart(2, '0')}-01`;
    syncSelectedDayInput();
  }
}

function renderEventosDoMes(eventos, canDelete = false) {
  const lista = document.getElementById('cal-eventos-lista');
  if (!lista) return;
  if (!eventos.length) {
    lista.innerHTML = '<p style="font-size:12px;color:var(--text-light)">Nenhum evento neste mes.</p>';
    return;
  }
  lista.innerHTML = eventos.map(ev => `
    <div style="display:flex;gap:8px;align-items:flex-start;background:var(--bg-card);border-radius:8px;padding:8px 10px;border:1px solid var(--border)">
      <div style="width:10px;height:10px;border-radius:999px;background:${safeCor(ev.cor)};margin-top:4px;flex-shrink:0"></div>
      <div style="min-width:0;flex:1">
        <div style="font-size:12px;font-weight:700;color:var(--text)">${esc(ev.titulo)}</div>
        <div style="font-size:11px;color:var(--text-light)">${formatEventDate(ev.data_inicio, ev.data_fim)}${ev.tipo ? ` · ${esc(tipoLabel(ev.tipo))}` : ''}</div>
        ${ev.descricao ? `<div style="font-size:11px;color:var(--text-light);margin-top:2px">${esc(ev.descricao)}</div>` : ''}
      </div>
      ${canDelete ? `<button class="btn-del-evento" data-id="${esc(ev.id)}" title="Apagar evento" style="width:24px;height:24px;border-radius:6px;background:#fee2e2;color:#dc2626;font-weight:900;flex-shrink:0">x</button>` : ''}
    </div>
  `).join('');
  lista.querySelectorAll('.btn-del-evento').forEach(btn => {
    btn.addEventListener('click', async () => {
      if (!(await notify.confirm('Apagar este evento do calendario?', { title: 'Apagar evento', danger: true, confirmText: 'Apagar' }))) return;
      try {
        await api.calendario.delete(btn.dataset.id);
        await renderMonth(canDelete);
      } catch (e) {
        alert(e.message);
      }
    });
  });
}

function formatEventDate(dataInicio, dataFim) {
  if (!dataInicio) return '-';
  const br = v => {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v || ''));
    return m ? `${m[3]}/${m[2]}/${m[1]}` : String(v || '');
  };
  if (!dataFim || dataFim === dataInicio) return br(dataInicio);
  return `${br(dataInicio)} até ${br(dataFim)}`;
}

const TIPO_EVENTO_LABEL = { reuniao: 'Reunião', feriado: 'Feriado', avaliacao: 'Avaliação', prova: 'Prova', evento: 'Evento', recesso: 'Recesso' };
function tipoLabel(tipo) {
  return TIPO_EVENTO_LABEL[String(tipo || '').toLowerCase()] || tipo;
}

function syncSelectedDayInput() {
  const label = document.getElementById('cal-selected-date-label');
  const input = document.getElementById('cal-anotacoes-text');
  const count = document.getElementById('cal-anotacao-count');
  if (!label || !input || !count) return;
  const store = getCalendarNotesStore();
  const value = selectedDateKey ? (store[selectedDateKey] || '') : '';
  const [ano, mes, dia] = String(selectedDateKey || '').split('-');
  const dataBr = ano && mes && dia ? `${dia}/${mes}/${ano}` : selectedDateKey;
  label.textContent = selectedDateKey ? `Anotação do dia ${dataBr}` : 'Anotação do dia';
  input.value = value;
  count.textContent = value.length;
}

function updateCalendarDayNotes() {
  document.querySelectorAll('.cal-day[data-date]').forEach(el => {
    const existing = el.querySelector('[data-day-note]');
    if (existing) existing.remove();
    const note = getCalendarNotesStore()[el.dataset.date];
    if (!note) return;
    const div = document.createElement('div');
    div.dataset.dayNote = '1';
    div.style.marginTop = '4px';
    div.style.fontSize = '10px';
    div.style.lineHeight = '1.15';
    div.style.wordBreak = 'break-word';
    div.style.color = '#123047';
    div.style.background = 'rgba(231,242,252,.82)';
    div.style.borderRadius = '4px';
    div.style.padding = '2px 3px';
    div.style.maxHeight = '34px';
    div.style.overflow = 'hidden';
    div.textContent = note;
    el.appendChild(div);
  });
}

function calendarNotesStorageKey() {
  return `atlas_cal_notes_${auth.getId() || 'anon'}`;
}

function getCalendarNotesStore() {
  try {
    return JSON.parse(localStorage.getItem(calendarNotesStorageKey()) || '{}');
  } catch {
    return {};
  }
}
