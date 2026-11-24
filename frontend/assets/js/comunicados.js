import { api } from './api.js';
import { auth } from './auth.js';
import { notify } from './notify.js';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

function safeUrl(value) {
  const raw = String(value || '').trim();
  if (!raw) return '';
  try {
    const url = new URL(raw, window.location.origin);
    if (!['http:', 'https:'].includes(url.protocol)) return '';
    return url.href;
  } catch {
    return '';
  }
}

// Recarrega a rota atual (comunicados ou avisos) sem cache; o listener fica em app.js.
function reloadComunicados() {
  window.dispatchEvent(new CustomEvent('atlas:reload-page', { detail: { invalidate: ['avisos', 'comunicados'] } }));
}

export async function renderAvisos() {
  return renderComunicados({ somenteLeitura: true });
}

export async function renderComunicados(options = {}) {
  let coms = [];
  let loadError = '';
  try { coms = await api.comunicados.list(); } catch (e) { loadError = e.message || 'Falha ao carregar avisos.'; }

  const perfil = auth.getPerfil();
  const somenteLeitura = options.somenteLeitura === true;
  const podeEscrever = !somenteLeitura && ['professor', 'coordenador', 'diretor', 'admin'].includes(perfil);
  const isCoord = perfil === 'coordenador' || perfil === 'diretor' || perfil === 'admin';
  const podeSegmentarTurma = podeEscrever;

  setTimeout(() => {
    document.getElementById('btn-novo-comunicado')?.addEventListener('click', () => {
      document.getElementById('modal-comunicado').classList.add('open');
    });
    document.getElementById('modal-close-com')?.addEventListener('click', () => {
      document.getElementById('modal-comunicado').classList.remove('open');
    });

    // Mostrar/ocultar seletor de turma conforme segmento
    document.getElementById('com-segmento')?.addEventListener('change', async (e) => {
      const turmaWrap = document.getElementById('com-turma-wrap');
      if (!turmaWrap) return;
      if (e.target.value === 'turma') {
        turmaWrap.style.display = 'block';
        if (!document.getElementById('com-turma').options.length || document.getElementById('com-turma').options[0].value === '') {
          try {
            const turmas = await api.admin.minhasTurmas();
            const sel = document.getElementById('com-turma');
            sel.innerHTML = '<option value="">Selecione a turma/sala...</option>' +
              turmas.map(t => `<option value="${esc(t.id)}">${esc(t.nome)} — ${esc(t.serie)} (${esc(t.turno)})</option>`).join('');
          } catch {}
        }
      } else {
        turmaWrap.style.display = 'none';
      }
    });

    document.getElementById('btn-enviar-com')?.addEventListener('click', async () => {
      const titulo    = document.getElementById('com-titulo')?.value?.trim();
      const conteudo  = document.getElementById('com-conteudo')?.value?.trim();
      const segmento  = document.getElementById('com-segmento')?.value;
      const turma_id  = segmento === 'turma' ? parseInt(document.getElementById('com-turma')?.value) || null : null;

      if (!titulo || !conteudo) { alert('Preencha título e conteúdo.'); return; }
      if (segmento === 'turma' && !turma_id) { alert('Selecione a turma/sala.'); return; }

      try {
        await api.comunicados.create({ titulo, conteudo, segmento, turma_id });
        document.getElementById('modal-comunicado').classList.remove('open');
        notify.success('Comunicado publicado com sucesso.');
        reloadComunicados();
      } catch (e) { alert(e.message); }
    });

    document.querySelectorAll('.btn-del-comunicado').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const id = parseInt(btn.dataset.id);
        if (!id || !(await notify.confirm('Excluir este comunicado?', { title: 'Excluir comunicado', danger: true, confirmText: 'Excluir' }))) return;
        try {
          await api.comunicados.delete(id);
          notify.success('Comunicado excluído com sucesso.');
          reloadComunicados();
        } catch (err) {
          alert(err.message);
        }
      });
    });
  }, 100);

  return `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px">
      <div class="section-title" style="margin-bottom:0">${somenteLeitura ? 'AVISOS' : 'COMUNICADOS'}</div>
      ${podeEscrever ? '<button class="btn btn-primary" id="btn-novo-comunicado">+ Novo Comunicado</button>' : ''}
    </div>
    ${loadError ? `
      <div style="text-align:center;padding:40px 24px;color:var(--text-light)">
        <i class="ph ph-warning-circle" style="font-size:44px;opacity:.45;display:block;margin-bottom:12px"></i>
        <p style="font-size:15px;font-weight:700;color:var(--text)">Não foi possível carregar os ${somenteLeitura ? 'avisos' : 'comunicados'}</p>
        <p style="font-size:13px;margin-top:4px">${esc(loadError)}</p>
        <button class="btn btn-secondary btn-sm" style="margin-top:14px" onclick="window.dispatchEvent(new CustomEvent('atlas:reload-page', { detail: { invalidate: ['avisos', 'comunicados'] } }))">Tentar novamente</button>
      </div>` : coms.length === 0 ? `
      <div style="text-align:center;padding:48px 24px;color:var(--text-light)">
        <i class="ph ph-megaphone" style="font-size:48px;opacity:.3;display:block;margin-bottom:12px"></i>
        <p style="font-size:15px;font-weight:600">${somenteLeitura ? 'Nenhum aviso publicado' : 'Nenhum comunicado publicado'}</p>
        <p style="font-size:13px;margin-top:4px">${somenteLeitura ? 'Os avisos serão exibidos aqui quando publicados.' : (podeEscrever ? 'Use “+ Novo Comunicado” para enviar o primeiro.' : 'Os comunicados serão exibidos aqui quando publicados.')}</p>
      </div>` :
      coms.map(c => {
        const arquivoUrl = safeUrl(c.arquivo_url);
        return `
        <div class="aviso-card ${isCoord && !somenteLeitura ? 'can-delete' : ''} ${c.fixado ? 'fixado' : ''}">
          ${isCoord && !somenteLeitura ? `<button class="btn-del-comunicado" data-id="${esc(c.id)}" title="Excluir comunicado" aria-label="Excluir comunicado"><i class="ph ph-trash"></i></button>` : ''}
          ${c.fixado ? '<span class="badge badge-yellow" style="margin-bottom:6px"><i class="ph ph-push-pin"></i> Fixado</span>' : ''}
          <div class="aviso-title">${esc(c.titulo)}</div>
          <div class="aviso-meta">
            ${esc(segmentoLabel(c.segmento))} • ${esc(formatDate(c.created_at))}
          </div>
          <div class="aviso-body">${esc(c.conteudo)}</div>
          ${arquivoUrl ? `<a href="${esc(arquivoUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm" style="margin-top:8px"><i class="ph ph-paperclip"></i> Anexo</a>` : ''}
        </div>`;
      }).join('')}

    <!-- Modal novo comunicado -->
    <div class="modal-overlay" id="modal-comunicado">
      <div class="modal" style="max-width:520px">
        <div class="modal-header">
          <h3>Novo Comunicado</h3>
          <button class="modal-close" id="modal-close-com">✕</button>
        </div>
        <div class="form-row">
          <div class="field" style="grid-column:1/-1">
            <label>Título</label>
            <input type="text" id="com-titulo" placeholder="Título do comunicado">
          </div>
          <div class="field">
            <label>Destinatários</label>
            <select id="com-segmento">
              <option value="geral">Geral — para todos</option>
              ${podeSegmentarTurma ? `<option value="turma">Sala específica</option>` : ''}
              <option value="aluno">Alunos</option>
              <option value="professor">Professores</option>
              <option value="responsavel">Responsáveis</option>
            </select>
          </div>
        </div>

        <!-- Seletor de turma (visível só quando segmento = turma) -->
        <div class="field" id="com-turma-wrap" style="display:none;margin-bottom:10px">
          <label>Turma / Sala</label>
          <select id="com-turma">
            <option value="">Carregando turmas...</option>
          </select>
        </div>

        <div class="field">
          <label>Conteúdo</label>
          <textarea id="com-conteudo" rows="5" placeholder="Escreva o comunicado..." style="resize:vertical"></textarea>
        </div>
        <div style="display:flex;gap:10px;margin-top:16px">
          <button class="btn btn-primary" id="btn-enviar-com">Publicar</button>
          <button class="btn btn-secondary" onclick="document.getElementById('modal-comunicado').classList.remove('open')">Cancelar</button>
        </div>
      </div>
    </div>`;
}

function segmentoLabel(s) {
  const map = { geral: 'Geral', aluno: 'Alunos', professor: 'Professores', responsavel: 'Responsáveis', turma: 'Turma' };
  return map[s] || s;
}

function formatDate(d) {
  if (!d) return '';
  return new Date(d).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' });
}
