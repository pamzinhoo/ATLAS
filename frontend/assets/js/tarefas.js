import { api, resolveApiAssetUrl } from './api.js';
import { auth } from './auth.js';
import { notify } from './notify.js';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

function safeFileUrl(value) {
  const raw = resolveApiAssetUrl(value);
  if (!raw) return '';
  try {
    const url = new URL(raw, window.location.origin);
    if (!['http:', 'https:'].includes(url.protocol)) return '';
    return url.href;
  } catch {
    return '';
  }
}

function fmtPrazo(value) {
  const m = String(value ?? '').match(/^(\d{4})-(\d{2})-(\d{2})/);
  return m ? `${m[3]}/${m[2]}/${m[1]}` : String(value ?? '');
}

const SUBTITULO_STYLE = 'font-size:16px;font-weight:700;color:var(--text);margin:20px 0 10px';

function jsString(value) {
  return JSON.stringify(String(value ?? ''));
}

export async function renderTarefas() {
  const perfil = auth.getPerfil();
  if (['professor', 'coordenador', 'diretor', 'admin'].includes(perfil)) return renderGerenciarTarefas();
  return renderVerTarefas();
}

async function renderVerTarefas() {
  let tarefas = [];
  try { tarefas = await api.get('/tarefas/'); } catch {}

  const pendentes = tarefas.filter(t => !t.entrega);
  const entregues = tarefas.filter(t => t.entrega);

  return `
    <div class="section-title">MINHAS TAREFAS</div>
    ${tarefas.length === 0 ? `
    <div class="card" style="text-align:center;padding:28px 16px">
      <i class="ph ph-clipboard-text" aria-hidden="true" style="font-size:32px;color:var(--text-light)"></i>
      <p style="margin:8px 0 0;font-weight:600">Nenhuma tarefa publicada ainda.</p>
      <p style="margin:4px 0 0;font-size:13px;color:var(--text-light)">Quando um professor publicar uma tarefa, ela aparecerá aqui com o prazo de entrega.</p>
    </div>` : `
    <div class="dash-grid" style="margin-bottom:20px">
      <div class="dash-card"><div class="dc-value">${tarefas.length}</div><div class="dc-label">Total</div></div>
      <div class="dash-card"><div class="dc-value" style="color:#dc2626">${pendentes.length}</div><div class="dc-label">Pendentes</div></div>
      <div class="dash-card"><div class="dc-value" style="color:#16a34a">${entregues.length}</div><div class="dc-label">Entregues</div></div>
    </div>`}
    ${pendentes.length > 0 ? `<div class="section-title" style="color:#dc2626">PENDENTES</div>${pendentes.map(t => cardTarefa(t, false)).join('')}` : ''}
    ${entregues.length > 0 ? `<div class="section-title" style="margin-top:16px">ENTREGUES</div>${entregues.map(t => cardTarefa(t, true)).join('')}` : ''}
    <div id="modal-entrega" style="display:none" class="modal-overlay">
      <div class="modal" style="max-width:480px">
        <div class="modal-header"><h3>Entregar Tarefa</h3><button class="btn" onclick="document.getElementById('modal-entrega').style.display='none'">X</button></div>
        <div id="modal-entrega-body"></div>
      </div>
    </div>`;
}

function cardTarefa(t, entregue) {
  const podeEntregar = auth.getPerfil() === 'aluno';
  const prazoInfo = t.prazo ? `<span style="font-size:11px;color:var(--text-light)">Prazo: ${esc(fmtPrazo(t.prazo))}</span>` : '';
  const notaInfo = t.entrega?.corrigido
    ? `<span class="badge badge-green">Nota: ${esc(t.entrega.nota)}</span>`
    : (t.entrega ? `<span class="badge badge-mid">Aguardando correção</span>` : '');
  const feedbackInfo = t.entrega?.feedback
    ? `<div style="margin-top:6px;padding:8px;background:var(--bg);border-radius:6px;font-size:12px"><b>Feedback:</b> ${esc(t.entrega.feedback)}</div>` : '';
  const btnEntregar = !entregue && podeEntregar
    ? `<button class="btn btn-primary btn-sm" onclick="abrirModalEntrega(${Number(t.id) || 0}, ${esc(jsString(t.titulo))})">Entregar</button>` : '';

  return `
    <div class="card" style="margin-bottom:12px">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px">
        <div>
          <strong>${esc(t.titulo)}</strong>
          <div style="font-size:12px;color:var(--text-light);margin-top:2px">${esc(t.disciplina || `Disciplina ${t.disciplina_id}`)}</div>
          ${t.descricao ? `<p style="font-size:13px;margin:6px 0 0">${esc(t.descricao)}</p>` : ''}
          ${prazoInfo}
          ${feedbackInfo}
        </div>
        <div style="display:flex;flex-direction:column;align-items:flex-end;gap:6px;flex-shrink:0">
          ${notaInfo}
          ${btnEntregar}
          ${safeFileUrl(t.arquivo_url) ? `<a href="${esc(safeFileUrl(t.arquivo_url))}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm">Anexo</a>` : ''}
        </div>
      </div>
    </div>`;
}

async function renderGerenciarTarefas() {
  let tarefas = [];
  let turmas = [];
  try {
    [tarefas, turmas] = await Promise.all([api.get('/tarefas/'), api.admin.minhasTurmas()]);
  } catch {}

  setTimeout(() => {
    document.getElementById('btn-criar-tarefa')?.addEventListener('click', () => {
      const form = document.getElementById('form-nova-tarefa');
      form.style.display = form.style.display === 'none' ? 'block' : 'none';
    });
    document.getElementById('btn-salvar-tarefa')?.addEventListener('click', salvarTarefa);
    document.querySelectorAll('.btn-ver-entregas').forEach(btn => {
      btn.addEventListener('click', () => verEntregas(btn.dataset.id, btn.dataset.titulo));
    });
    document.querySelectorAll('.btn-del-tarefa').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!(await notify.confirm('Remover tarefa?', { title: 'Remover tarefa', danger: true, confirmText: 'Remover' }))) return;
        await api.del(`/tarefas/${btn.dataset.id}`);
        window.atlasNav('tarefas');
      });
    });
  }, 50);

  return `
    <button class="btn btn-primary" id="btn-criar-tarefa" style="margin-bottom:16px">+ Nova Tarefa</button>
    <div id="form-nova-tarefa" style="display:none" class="card" style="margin-bottom:16px">
      <div class="form-row">
        <div class="field">
          <label>Título</label>
          <input id="tar-titulo" placeholder="Título da tarefa">
        </div>
        <div class="field">
          <label>Turma</label>
          <select id="tar-turma" onchange="carregarDiscsTarefa(this.value)">
            <option value="">Selecione...</option>
            ${turmas.map(t => `<option value="${esc(t.id)}">${esc(t.nome)}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>Disciplina</label>
          <select id="tar-disc"><option value="">Selecione a turma primeiro</option></select>
        </div>
        <div class="field">
          <label>Prazo</label>
          <input id="tar-prazo" type="date">
        </div>
        <div class="field">
          <label>Pontuação Máxima</label>
          <input id="tar-pts" type="number" value="10" min="0" max="10" step="0.5">
        </div>
        <div class="field">
          <label>Bimestre</label>
          <select id="tar-bimestre">
            <option value="1">1° Bimestre</option>
            <option value="2">2° Bimestre</option>
            <option value="3">3° Bimestre</option>
            <option value="4">4° Bimestre</option>
          </select>
        </div>
        <div class="field">
          <label>Lançar nota em</label>
          <select id="tar-slot-nota">
            <option value="">Soma na média (padrão)</option>
            <option value="nota_1">Substituir Nota 1</option>
            <option value="nota_2">Substituir Nota 2</option>
            <option value="nota_recuperacao">Substituir Recuperação 1</option>
            <option value="nota_recuperacao_2">Substituir Recuperação 2</option>
          </select>
        </div>
      </div>
      <p style="font-size:12px;color:var(--text-light);margin:4px 0 0">A nota lançada nesta tarefa entra na média do bimestre selecionado, no boletim do aluno. Se escolher "Lançar nota em", ela substitui o valor daquele campo em vez de somar na média.</p>
      <div class="field">
        <label>Descrição</label>
        <textarea id="tar-desc" rows="3" placeholder="Instrução da tarefa..."></textarea>
      </div>
      <div class="field">
        <label>Arquivo (opcional)</label>
        <input id="tar-arquivo" type="file">
      </div>
      <button class="btn btn-success" id="btn-salvar-tarefa">Publicar Tarefa</button>
    </div>
    <h3 style="${SUBTITULO_STYLE}">Tarefas publicadas</h3>
    ${tarefas.length === 0 ? '<p style="color:var(--text-light)">Nenhuma tarefa publicada.</p>' : ''}
    ${tarefas.map(t => `
      <div class="card" style="margin-bottom:10px;display:flex;justify-content:space-between;align-items:center">
        <div>
          <strong>${esc(t.titulo)}</strong>
          <div style="font-size:12px;color:var(--text-light)">${esc(t.disciplina || '')} ${t.bimestre ? `· ${t.bimestre}° Bimestre` : ''} ${t.prazo ? '· Prazo: ' + esc(fmtPrazo(t.prazo)) : ''}</div>
        </div>
        <div style="display:flex;gap:8px">
          <button class="btn btn-secondary btn-sm btn-ver-entregas" data-id="${esc(t.id)}" data-titulo="${esc(t.titulo)}">Ver Entregas</button>
          <button class="btn btn-sm btn-del-tarefa" data-id="${esc(t.id)}" style="background:#fee2e2;color:#dc2626">Excluir</button>
        </div>
      </div>`).join('')}
    <div id="area-entregas"></div>`;
}

async function salvarTarefa() {
  const titulo = document.getElementById('tar-titulo')?.value;
  const discId = document.getElementById('tar-disc')?.value;
  const turmaId = document.getElementById('tar-turma')?.value;
  const prazo = document.getElementById('tar-prazo')?.value;
  const pts = document.getElementById('tar-pts')?.value;
  const bimestre = document.getElementById('tar-bimestre')?.value;
  const slotNota = document.getElementById('tar-slot-nota')?.value;
  const desc = document.getElementById('tar-desc')?.value;
  const arquivo = document.getElementById('tar-arquivo')?.files[0];
  if (!titulo || !discId || !turmaId) return alert('Preencha título, turma e disciplina');

  const fd = new FormData();
  fd.append('titulo', titulo);
  fd.append('disciplina_id', discId);
  fd.append('turma_id', turmaId);
  fd.append('bimestre', bimestre);
  if (slotNota) fd.append('slot_nota', slotNota);
  if (prazo) fd.append('prazo', prazo);
  if (pts) fd.append('pontuacao_max', pts);
  if (desc) fd.append('descricao', desc);
  if (arquivo) fd.append('arquivo', arquivo);

  try {
    await api.upload('/tarefas/', fd);
    window.atlasNav('tarefas');
  } catch (e) {
    alert('Erro: ' + e.message);
  }
}

async function verEntregas(tarefaId, titulo) {
  const area = document.getElementById('area-entregas');
  if (!area) return;
  area.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando...</div>';
  try {
    const entregas = await api.get(`/tarefas/${tarefaId}/entregas`);
    area.innerHTML = `
      <div class="section-title" style="margin-top:16px">ENTREGAS — ${esc(titulo)}</div>
      ${entregas.length === 0 ? '<p style="color:var(--text-light)">Nenhuma entrega ainda.</p>' : ''}
      ${entregas.map(e => `
        <div class="card" style="margin-bottom:10px">
          <div style="display:flex;justify-content:space-between;align-items:flex-start">
            <div>
              <strong>${esc(e.aluno_nome || 'Aluno ' + e.aluno_id)}</strong>
              <div style="font-size:12px;color:var(--text-light)">Entregue em ${esc(fmtPrazo(e.data_entrega?.slice(0, 10)))}</div>
              ${e.conteudo ? `<p style="font-size:13px;margin:6px 0 0">${esc(e.conteudo)}</p>` : ''}
              ${safeFileUrl(e.arquivo_url) ? `<a href="${esc(safeFileUrl(e.arquivo_url))}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm" style="margin-top:6px">Ver arquivo</a>` : ''}
            </div>
            <div style="flex-shrink:0">
              ${e.corrigido
                ? `<span class="badge badge-green">Nota: ${esc(e.nota)}</span>`
                : `<div style="display:flex;gap:6px;align-items:center">
                    <input type="number" min="0" max="10" step="0.5" placeholder="Nota" id="nota-${esc(e.id)}" style="width:70px;padding:4px 8px;border:1px solid #e2e8f0;border-radius:6px">
                    <input type="text" placeholder="Feedback" id="fb-${esc(e.id)}" style="width:160px;padding:4px 8px;border:1px solid #e2e8f0;border-radius:6px">
                    <button class="btn btn-success btn-sm" onclick="corrigirEntrega(${Number(tarefaId) || 0},${Number(e.id) || 0})">Corrigir</button>
                  </div>`}
            </div>
          </div>
        </div>`).join('')}`;
  } catch (e) {
    area.innerHTML = `<p style="color:#dc2626">Erro: ${esc(e.message)}</p>`;
  }
}

window.corrigirEntrega = async function(tarefaId, entregaId) {
  const nota = parseFloat(document.getElementById(`nota-${entregaId}`)?.value);
  const feedback = document.getElementById(`fb-${entregaId}`)?.value;
  if (isNaN(nota)) return alert('Informe uma nota');
  try {
    await api.put(`/tarefas/${tarefaId}/entregas/${entregaId}/corrigir?nota=${nota}&feedback=${encodeURIComponent(feedback || '')}`);
    verEntregas(tarefaId, '');
  } catch (e) {
    alert('Erro: ' + e.message);
  }
};

window.carregarDiscsTarefa = async function(turmaId) {
  if (!turmaId) return;
  const sel = document.getElementById('tar-disc');
  try {
    const discs = await api.admin.minhasDisciplinas(turmaId);
    sel.innerHTML = discs.map(d => `<option value="${esc(d.id)}">${esc(d.nome)}</option>`).join('');
  } catch {
    sel.innerHTML = '<option value="">Erro ao carregar</option>';
  }
};

window.abrirModalEntrega = function(tarefaId, titulo) {
  const modal = document.getElementById('modal-entrega');
  const body = document.getElementById('modal-entrega-body');
  if (!modal || !body) return;
  body.innerHTML = `
    <div style="margin-bottom:12px"><strong>${esc(titulo)}</strong></div>
    <div class="field">
      <label>Texto da entrega</label>
      <textarea id="entrega-conteudo" rows="4" placeholder="Escreva sua resposta..."></textarea>
    </div>
    <div class="field">
      <label>Arquivo (opcional)</label>
      <input id="entrega-arquivo" type="file">
    </div>
    <button class="btn btn-success" style="width:100%;margin-top:8px" onclick="enviarEntrega(${tarefaId})">Enviar</button>
    <div id="entrega-error" style="color:#dc2626;margin-top:8px"></div>`;
  modal.style.display = 'flex';
};

window.enviarEntrega = async function(tarefaId) {
  const conteudo = document.getElementById('entrega-conteudo')?.value;
  const arquivo = document.getElementById('entrega-arquivo')?.files[0];
  const errEl = document.getElementById('entrega-error');
  if (!conteudo && !arquivo) {
    if (errEl) errEl.textContent = 'Informe texto ou arquivo.';
    return;
  }

  const fd = new FormData();
  if (conteudo) fd.append('conteudo', conteudo);
  if (arquivo) fd.append('arquivo', arquivo);

  try {
    await api.upload(`/tarefas/${tarefaId}/entregar`, fd);
    document.getElementById('modal-entrega').style.display = 'none';
    window.atlasNav('tarefas');
  } catch (e) {
    if (errEl) errEl.textContent = e.message;
  }
};
