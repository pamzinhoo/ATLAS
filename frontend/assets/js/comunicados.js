import { api } from './api.js';
import { auth } from './auth.js';

export async function renderAvisos() {
  let inbox = { notificacoes: [], nao_lidas: 0 };
  try { inbox = await api.comunicados.notificacoes(); } catch {}
  setTimeout(() => {
    document.querySelectorAll('.btn-marcar-lida').forEach(btn => {
      btn.addEventListener('click', async () => {
        try {
          await api.comunicados.marcarLida(btn.dataset.id);
          window.atlasNav?.('avisos');
        } catch (e) { alert(e.message); }
      });
    });
  }, 100);
  const comunicados = await renderComunicados({ somenteLeitura: true });
  return `
    <div class="section-title">CAIXA DE ENTRADA</div>
    <div class="card" style="margin-bottom:16px">
      <div style="display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:10px">
        <strong>Notificacoes escolares</strong>
        <span class="badge ${inbox.nao_lidas ? 'badge-yellow' : 'badge-green'}">${inbox.nao_lidas || 0} nao lida(s)</span>
      </div>
      ${inbox.notificacoes?.length ? inbox.notificacoes.map(n => `
        <div style="display:flex;justify-content:space-between;gap:12px;align-items:center;padding:10px 0;border-top:1px solid var(--border)">
          <div>
            <strong>${escapeCom(n.titulo || 'Aviso')}</strong>
            <div style="font-size:13px;color:var(--text-light)">${escapeCom(n.mensagem || '')}</div>
            <div style="font-size:11px;color:var(--text-light)">${formatDate(n.created_at)}</div>
          </div>
          ${n.lida ? '<span class="badge badge-green">Lida</span>' : `<button class="btn btn-secondary btn-sm btn-marcar-lida" data-id="${n.id}">Marcar como lida</button>`}
        </div>
      `).join('') : '<p style="color:var(--text-light)">Nenhuma mensagem recebida.</p>'}
    </div>
    ${comunicados}`;
}

export async function renderComunicados(options = {}) {
  let coms = [];
  try { coms = await api.comunicados.list(); } catch {}

  const perfil = auth.getPerfil();
  const somenteLeitura = options.somenteLeitura === true;
  const podeEscrever = !somenteLeitura && ['professor', 'coordenador', 'diretor', 'admin'].includes(perfil);
  const isCoord = perfil === 'coordenador' || perfil === 'diretor' || perfil === 'admin';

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
            const turmas = await api.coordenador.turmas();
            const sel = document.getElementById('com-turma');
            sel.innerHTML = '<option value="">Selecione a turma/sala...</option>' +
              turmas.map(t => `<option value="${t.id}">${t.nome} — ${t.serie} (${t.turno})</option>`).join('');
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
        window.dispatchEvent(new CustomEvent('atlas:reload-page'));
      } catch (e) { alert(e.message); }
    });

    document.querySelectorAll('.btn-del-comunicado').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const id = parseInt(btn.dataset.id);
        if (!id || !confirm('Excluir este comunicado?')) return;
        try {
          await api.comunicados.delete(id);
          window.dispatchEvent(new CustomEvent('atlas:reload-page'));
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
    ${coms.length === 0 ? `
      <div style="text-align:center;padding:48px 24px;color:var(--text-light)">
        <i class="ph ph-megaphone" style="font-size:48px;opacity:.3;display:block;margin-bottom:12px"></i>
        <p style="font-size:15px;font-weight:600">Nenhum aviso publicado</p>
        <p style="font-size:13px;margin-top:4px">Os avisos serão exibidos aqui quando publicados.</p>
      </div>` :
      coms.map(c => `
        <div class="aviso-card ${isCoord && !somenteLeitura ? 'can-delete' : ''} ${c.fixado ? 'fixado' : ''}">
          ${isCoord && !somenteLeitura ? `<button class="btn-del-comunicado" data-id="${c.id}" title="Excluir comunicado" aria-label="Excluir comunicado"><i class="ph ph-trash"></i></button>` : ''}
          ${c.fixado ? '<span class="badge badge-yellow" style="margin-bottom:6px">📌 Fixado</span>' : ''}
          <div class="aviso-title">${c.titulo}</div>
          <div class="aviso-meta">
            ${segmentoLabel(c.segmento)} • ${formatDate(c.created_at)}
          </div>
          <div class="aviso-body">${c.conteudo}</div>
          ${c.arquivo_url ? `<a href="${c.arquivo_url}" target="_blank" class="btn btn-secondary btn-sm" style="margin-top:8px">📎 Anexo</a>` : ''}
        </div>`).join('')}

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
              <option value="geral">🌐 Geral — para todos</option>
              ${isCoord ? `<option value="turma">🏫 Sala específica</option>` : ''}
              <option value="aluno">🎓 Alunos</option>
              <option value="professor">👨‍🏫 Professores</option>
              <option value="responsavel">👪 Responsáveis</option>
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
  const map = { geral: '🌐 Geral', aluno: '🎓 Alunos', professor: '👨‍🏫 Professores', responsavel: '👪 Responsáveis', turma: '🏫 Turma' };
  return map[s] || s;
}

function escapeCom(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

function formatDate(d) {
  if (!d) return '';
  return new Date(d).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' });
}
