import { api } from './api.js';
import { auth } from './auth.js';

export async function renderDiario() {
  let turmas = [];
  try { turmas = await api.coordenador.turmas(); }
  catch {
    try { turmas = await api.admin.turmas(); } catch {}
  }

  setTimeout(() => {
    document.getElementById('btn-carregar-diario')?.addEventListener('click', carregarDiario);
    document.getElementById('btn-salvar-diario')?.addEventListener('click', salvarDiario);
    document.getElementById('btn-pdf-diario')?.addEventListener('click', baixarDiarioPdf);
  }, 50);

  return `
    <div class="section-title">DIÁRIO DE CLASSE</div>
    <div class="card" style="margin-bottom:16px">
      <div class="form-row">
        <div class="field">
          <label>Turma</label>
          <select id="diario-turma" onchange="carregarDiscsDiario(this.value)">
            <option value="">Selecione...</option>
            ${turmas.map(t => `<option value="${t.id}">${t.nome}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>Disciplina</label>
          <select id="diario-disc"><option value="">Selecione a turma primeiro</option></select>
        </div>
        <div class="field">
          <label>Data</label>
          <input id="diario-data" type="date" value="${new Date().toISOString().slice(0, 10)}">
        </div>
        <div class="field">
          <label>N° da Aula</label>
          <input id="diario-aula-num" type="number" min="1" max="12" placeholder="1">
        </div>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap">
        <button class="btn btn-secondary" id="btn-carregar-diario">Carregar Registros</button>
        <button class="btn btn-primary" id="btn-pdf-diario">Baixar PDF</button>
      </div>
    </div>
    <div id="diario-form" class="card" style="display:none;margin-bottom:16px">
      <div class="field">
        <label>Conteúdo Ministrado *</label>
        <textarea id="diario-conteudo" rows="4" placeholder="Descreva o conteúdo da aula..."></textarea>
      </div>
      <div class="field">
        <label>Observações</label>
        <textarea id="diario-obs" rows="2" placeholder="Comportamento, ausências, recados..."></textarea>
      </div>
      <button class="btn btn-success" id="btn-salvar-diario">Salvar Registro</button>
    </div>
    <div id="diario-historico"></div>`;
}

window.carregarDiscsDiario = async function(turmaId) {
  if (!turmaId) return;
  const sel = document.getElementById('diario-disc');
  try {
    let discs = [];
    try {
      discs = await api.coordenador.disciplinas(turmaId);
    } catch {
      discs = await api.admin.disciplinas(turmaId);
    }
    sel.innerHTML = `<option value="">Selecione...</option>${discs.map(d => `<option value="${d.id}">${d.nome}</option>`).join('')}`;
  } catch {
    sel.innerHTML = '<option value="">Erro ao carregar</option>';
  }
};

async function carregarDiario() {
  const turmaId = document.getElementById('diario-turma')?.value;
  const discId = document.getElementById('diario-disc')?.value;
  const data = document.getElementById('diario-data')?.value;
  const aulaNum = document.getElementById('diario-aula-num')?.value;
  if (!turmaId || !discId || !data) return showToast('Preencha turma, disciplina e data.', 'warning');

  const hist = document.getElementById('diario-historico');
  const form = document.getElementById('diario-form');
  hist.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando...</div>';

  try {
    const sameDayUrl = `/diario/?turma_id=${turmaId}&disciplina_id=${discId}&data_inicio=${data}&data_fim=${data}${aulaNum ? `&aula_numero=${aulaNum}` : ''}`;
    const entradasDia = await api.get(sameDayUrl);
    const atual = entradasDia[0];

    document.getElementById('diario-conteudo').value = atual?.conteudo_ministrado || '';
    document.getElementById('diario-obs').value = atual?.observacoes || '';
    if (atual?.aula_numero) document.getElementById('diario-aula-num').value = atual.aula_numero;

    const saveBtn = document.getElementById('btn-salvar-diario');
    if (atual) saveBtn.dataset.editId = atual.id;
    else delete saveBtn.dataset.editId;

    form.style.display = 'block';

    const todos = await api.get(`/diario/?turma_id=${turmaId}&disciplina_id=${discId}`);
    hist.innerHTML = `
      <div class="section-title" style="margin-top:16px">HISTÓRICO</div>
      ${todos.length === 0 ? '<p style="color:var(--text-light)">Nenhum registro.</p>' : ''}
      <div class="table-wrap">
        <table>
          <thead><tr><th>Data</th><th>Aula</th><th>Autor</th><th>Conteúdo</th><th>Obs.</th></tr></thead>
          <tbody>
            ${todos.map(e => `<tr>
              <td>${e.data}</td>
              <td>${e.aula_numero || '-'}</td>
              <td>${e.autor_nome || '-'}</td>
              <td>${e.conteudo_ministrado}</td>
              <td style="font-size:12px;color:var(--text-light)">${e.observacoes || '-'}</td>
            </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
  } catch (e) {
    hist.innerHTML = `<p style="color:#dc2626">Erro: ${e.message}</p>`;
  }
}

async function salvarDiario() {
  const turmaId = document.getElementById('diario-turma')?.value;
  const discId = document.getElementById('diario-disc')?.value;
  const data = document.getElementById('diario-data')?.value;
  const conteudo = document.getElementById('diario-conteudo')?.value?.trim();
  const obs = document.getElementById('diario-obs')?.value?.trim();
  const aulaNum = document.getElementById('diario-aula-num')?.value;
  const editId = document.getElementById('btn-salvar-diario')?.dataset.editId;

  if (!conteudo) return showToast('Informe o conteúdo ministrado.', 'warning');

  try {
    if (editId) {
      await api.put(`/diario/${editId}?conteudo_ministrado=${encodeURIComponent(conteudo)}&observacoes=${encodeURIComponent(obs || '')}&aula_numero=${aulaNum || ''}`);
    } else {
      await api.post(`/diario/?data=${data}&disciplina_id=${discId}&turma_id=${turmaId}&conteudo_ministrado=${encodeURIComponent(conteudo)}&observacoes=${encodeURIComponent(obs || '')}&aula_numero=${aulaNum || ''}`);
    }
    await carregarDiario();
  } catch (e) {
    showToast('Erro: ' + e.message, 'error');
  }
}

async function baixarDiarioPdf() {
  const turmaId = document.getElementById('diario-turma')?.value;
  const discId = document.getElementById('diario-disc')?.value;
  const data = document.getElementById('diario-data')?.value;
  if (!turmaId) return showToast('Selecione uma turma.', 'warning');

  const token = localStorage.getItem('atlas_token') || sessionStorage.getItem('atlas_token');
  const base = (window.ATLAS_CONFIG?.apiUrl) || 'http://localhost:8000/api';
  if (!token) return showToast('Sessao expirada. Faca login novamente.');

  try {
    const href = `${base}/diario/pdf?turma_id=${turmaId}${discId ? `&disciplina_id=${discId}` : ''}${data ? `&data_inicio=${data}&data_fim=${data}` : ''}&token=${encodeURIComponent(token)}`;
    const a = document.createElement('a');
    a.href = href;
    a.download = `diario_turma_${turmaId}.pdf`;
    a.target = '_blank';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  } catch (e) {
    showToast('Erro: ' + e.message, 'error');
  }
}
