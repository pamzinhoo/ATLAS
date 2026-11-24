import { api, getApiBase } from './api.js';
import { auth } from './auth.js';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

export async function renderDocumentos() {
  const perfil = auth.getPerfil();
  if (['coordenador', 'diretor', 'admin'].includes(perfil)) return renderGestãoDocumentos();
  return renderMeusDocumentos();
}

async function renderMeusDocumentos() {
  let docs = [];
  try { docs = await api.get('/documentos/'); } catch {}

  const TIPOS = [
    { value: 'declaracao_matricula', label: 'Declaração de Matrícula' },
    { value: 'historico_parcial', label: 'Histórico Escolar Parcial' },
    { value: 'atestado_frequencia', label: 'Atestado de Frequência' },
  ];

  setTimeout(() => {
    document.querySelectorAll('.btn-solicitar').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (btn.dataset.busy === '1') return;
        btn.dataset.busy = '1';
        btn.disabled = true;
        btn.textContent = 'Solicitando...';
        try {
          await api.post(`/documentos/solicitar?tipo=${btn.dataset.tipo}`);
          window.atlasNav('documentos');
        } catch (e) {
          alert(e.message);
          btn.dataset.busy = '0';
          btn.disabled = false;
          btn.textContent = 'Solicitar';
        }
      });
    });
    document.querySelectorAll('.btn-baixar-doc').forEach(btn => {
      btn.addEventListener('click', () => baixarDocumento(btn.dataset.id, btn.dataset.tipo));
    });
  }, 50);

  const primeiroNome = String(auth.user?.responsavel_aluno_nome || '').trim().split(/\s+/)[0];
  const titulo = auth.getPerfil() === 'responsavel'
    ? (primeiroNome ? `Documentos de ${esc(primeiroNome)}` : 'Documentos do aluno')
    : 'Meus documentos';

  return `
    <div class="section-title">${titulo}</div>
    <div class="section-title" style="font-size:12px;margin-bottom:8px">SOLICITAR NOVO</div>
    <div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:20px">
      ${TIPOS.map(t => `<button class="btn btn-primary btn-solicitar" data-tipo="${t.value}">${t.label}</button>`).join('')}
    </div>
    <div class="section-title">DOCUMENTOS EMITIDOS</div>
    ${docs.length === 0 ? '<p style="color:var(--text-light)">Nenhum documento solicitado ainda.</p>' : ''}
    ${docs.map(d => `
      <div class="card" style="margin-bottom:10px;display:flex;justify-content:space-between;align-items:center">
        <div>
          <strong>${esc(d.titulo)}</strong>
          <div style="font-size:12px;color:var(--text-light)">
            ${d.assinado
              ? `<span class="badge badge-green">Assinado em ${esc(d.data_assinatura)}</span>`
              : '<span class="badge badge-mid">Aguardando assinatura</span>'}
          </div>
          <div style="font-size:11px;color:var(--text-light)">Solicitado em ${esc(d.created_at?.slice(0, 10))}</div>
        </div>
        ${d.assinado ? `<button class="btn btn-primary btn-sm btn-baixar-doc" data-id="${esc(d.id)}" data-tipo="${esc(d.tipo)}">PDF</button>` : ''}
      </div>`).join('')}`;
}

async function renderGestãoDocumentos() {
  let docs = [];
  try { docs = await api.get('/documentos/'); } catch {}

  setTimeout(() => {
    document.querySelectorAll('.btn-assinar-doc').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (btn.dataset.busy === '1') return;
        btn.dataset.busy = '1';
        const docId = btn.dataset.id;
        const fileInput = document.getElementById(`doc-anexo-${docId}`);
        const fd = new FormData();
        if (fileInput?.files?.[0]) fd.append('arquivo', fileInput.files[0]);
        btn.disabled = true;
        btn.textContent = 'Assinando...';
        try {
          await api.upload(`/documentos/${docId}/assinar`, fd);
          window.atlasNav('documentos');
        } catch (e) {
          alert(e.message);
          btn.dataset.busy = '0';
          btn.disabled = false;
          btn.textContent = 'Assinar';
        }
      });
    });
    document.querySelectorAll('.btn-baixar-doc').forEach(btn => {
      btn.addEventListener('click', () => baixarDocumento(btn.dataset.id, btn.dataset.tipo));
    });
  }, 50);

  const pendentes = docs.filter(d => !d.assinado);
  const assinados = docs.filter(d => d.assinado);

  return `
    <div class="section-title">GESTÃO DE DOCUMENTOS</div>
    <div class="dash-grid" style="margin-bottom:16px">
      <div class="dash-card"><div class="dc-value">${docs.length}</div><div class="dc-label">Total</div></div>
      <div class="dash-card"><div class="dc-value" style="color:#f59e0b">${pendentes.length}</div><div class="dc-label">Pendentes</div></div>
      <div class="dash-card"><div class="dc-value" style="color:#16a34a">${assinados.length}</div><div class="dc-label">Assinados</div></div>
    </div>
    ${pendentes.length > 0 ? `
      <div class="section-title" style="color:#f59e0b">PENDENTES DE ASSINATURA</div>
      ${pendentes.map(d => docCard(d, true, true)).join('')}
    ` : ''}
    <div class="section-title" style="margin-top:16px">DOCUMENTOS ASSINADOS</div>
    ${assinados.length === 0 ? '<p style="color:var(--text-light)">Nenhum documento assinado.</p>' : ''}
    ${assinados.map(d => docCard(d, false, true)).join('')}`;
}

function docCard(d, pendente, mostrarSolicitante) {
  return `
    <div class="card" style="margin-bottom:10px">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
        <div>
          <strong>${esc(d.titulo)}</strong>
          ${mostrarSolicitante ? `<div style="font-size:12px;color:var(--text)">Solicitante: <strong>${esc(d.aluno_nome || 'Não identificado')}</strong>${d.aluno_turma_nome ? ` · ${esc(d.aluno_turma_nome)}` : ''}</div>` : ''}
          <div style="font-size:11px;color:var(--text-light)">Solicitado em ${esc(d.created_at?.slice(0, 10))}</div>
          ${d.assinado ? `<span class="badge badge-green" style="font-size:10px">Assinado ${esc(d.data_assinatura)}</span>` : ''}
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          ${pendente ? `
            <input id="doc-anexo-${esc(d.id)}" type="file" accept="application/pdf" style="max-width:220px">
            <button class="btn btn-success btn-sm btn-assinar-doc" data-id="${esc(d.id)}">Assinar</button>
          ` : `<button class="btn btn-primary btn-sm btn-baixar-doc" data-id="${esc(d.id)}" data-tipo="${esc(d.tipo)}">PDF</button>`}
        </div>
      </div>
    </div>`;
}

async function baixarDocumento(docId, tipo) {
  const base = getApiBase();
  try {
    let res = await fetch(`${base}/documentos/${docId}/pdf`, {
      credentials: 'include',
    });
    if (res.status === 401) {
      await api.auth.me();
      res = await fetch(`${base}/documentos/${docId}/pdf`, {
        credentials: 'include',
      });
    }
    if (!res.ok) throw new Error('Erro ao gerar PDF');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${tipo || 'documento'}.pdf`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  } catch (e) {
    alert('Erro: ' + e.message);
  }
}
