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

export async function renderMural() {
  let posts = [];
  try { posts = await api.get('/mural/'); } catch {}

  const perfil = auth.getPerfil();
  const podeEditar = ['professor', 'coordenador', 'diretor', 'admin'].includes(perfil);
  const podeCriarAtividade = ['professor', 'coordenador', 'diretor'].includes(perfil);
  const ehAluno = perfil === 'aluno';
  const ehResponsavel = perfil === 'responsavel';
  const ehAlunoOuResponsavel = ehAluno || ehResponsavel;

  let atividades = [];
  try { atividades = await api.get('/atividades/'); } catch {}

  let minhasTurmas = [];
  if (podeCriarAtividade) {
    try { minhasTurmas = await api.get('/atividades/minhas-turmas'); } catch {}
  }

  setTimeout(() => {
    document.getElementById('btn-novo-post')?.addEventListener('click', () => {
      const form = document.getElementById('form-novo-post');
      form.style.display = form.style.display === 'none' ? 'block' : 'none';
      const formAtiv = document.getElementById('form-nova-atividade');
      if (formAtiv) formAtiv.style.display = 'none';
    });
    document.getElementById('post-tipo-escolha')?.addEventListener('change', (ev) => {
      const isAtividade = ev.target.value === 'atividade';
      document.getElementById('form-post-normal').style.display = isAtividade ? 'none' : 'block';
      document.getElementById('form-nova-atividade').style.display = isAtividade ? 'block' : 'none';
    });
    document.getElementById('btn-salvar-post')?.addEventListener('click', salvarPost);
    document.getElementById('btn-salvar-atividade')?.addEventListener('click', salvarAtividade);
    document.getElementById('ativ-destinatario')?.addEventListener('change', (ev) => {
      const isEspecifica = ev.target.value === 'especifica';
      const turmaSel = document.getElementById('ativ-turma-especifica');
      if (turmaSel) turmaSel.style.display = isEspecifica ? 'block' : 'none';
      document.getElementById('ativ-nota-boletim').style.display = isEspecifica ? 'flex' : 'none';
      document.getElementById('ativ-nota-boletim-hint').style.display = isEspecifica ? 'block' : 'none';
    });
    document.getElementById('ativ-descricao')?.addEventListener('input', (ev) => {
      const counter = document.getElementById('ativ-descricao-count');
      if (counter) counter.textContent = `${ev.target.value.length}/30`;
    });
    document.querySelectorAll('.btn-del-post').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!(await notify.confirm('Remover post?', { title: 'Remover post', danger: true, confirmText: 'Remover' }))) return;
        await api.del(`/mural/${btn.dataset.id}`);
        window.atlasNav('mural');
      });
    });
    document.querySelectorAll('.btn-fixar-post').forEach(btn => {
      btn.addEventListener('click', async () => {
        await api.put(`/mural/${btn.dataset.id}/fixar`);
        window.atlasNav('mural');
      });
    });
    document.querySelectorAll('.btn-ver-atividade').forEach(btn => {
      btn.addEventListener('click', () => verAtividade(btn.dataset.id));
    });
    document.querySelectorAll('.btn-del-atividade').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!(await notify.confirm('Remover atividade?', { title: 'Remover atividade', danger: true, confirmText: 'Remover' }))) return;
        await api.del(`/atividades/${btn.dataset.id}`);
        window.atlasNav('mural');
      });
    });
  }, 100);

  const tipoIcone = { recado: 'push-pin', destaque: 'star', foto: 'camera', evento: 'calendar' };

  return `
    <div class="section-title">MURAL DA TURMA</div>
    ${podeEditar ? `
    <button class="btn btn-primary" id="btn-novo-post" style="margin-bottom:16px">+ Novo Post</button>
    <div id="form-novo-post" style="display:none" class="card" style="margin-bottom:16px">
      ${podeCriarAtividade ? `
      <div class="field">
        <label>Tipo de post</label>
        <select id="post-tipo-escolha">
          <option value="normal">Post normal</option>
          <option value="atividade">Atividade</option>
        </select>
      </div>` : ''}
      <div id="form-post-normal">
        <div class="form-row">
          <div class="field">
            <label>Título</label>
            <input id="post-titulo" placeholder="Título do post">
          </div>
          <div class="field">
            <label>Tipo</label>
            <select id="post-tipo">
              <option value="recado">Recado</option>
              <option value="destaque">Destaque</option>
              <option value="evento">Evento</option>
              <option value="foto">Foto</option>
            </select>
          </div>
          <div class="field" style="display:flex;align-items:center;gap:8px;margin-top:20px">
            <input type="checkbox" id="post-fixado">
            <label for="post-fixado">Fixar no topo</label>
          </div>
        </div>
        <div class="field">
          <label>Conteúdo</label>
          <textarea id="post-conteudo" rows="4" placeholder="Escreva o conteúdo..."></textarea>
        </div>
        <div class="field">
          <label>Imagem / Arquivo (opcional)</label>
          <input id="post-arquivo" type="file" accept="image/*,.pdf">
        </div>
        <button class="btn btn-success" id="btn-salvar-post"><i class="ph ph-paper-plane-tilt"></i> Publicar</button>
      </div>
      ${podeCriarAtividade ? `
      <div id="form-nova-atividade" style="display:none">
        <div class="form-row">
          <div class="field">
            <label>Título</label>
            <input id="ativ-titulo" placeholder="Título da atividade">
          </div>
          <div class="field">
            <label>Link (opcional)</label>
            <input id="ativ-link" placeholder="https://...">
          </div>
        </div>
        <div class="field">
          <label>Descrição <span id="ativ-descricao-count" style="color:var(--text-light);font-weight:normal">0/30</span></label>
          <input id="ativ-descricao" maxlength="30" placeholder="Descrição curta (máx. 30 caracteres)">
        </div>
        <div class="form-row">
          <div class="field">
            <label>Destinatário</label>
            <select id="ativ-destinatario">
              <option value="todas">Todas as minhas turmas</option>
              <option value="especifica">Turma específica</option>
            </select>
          </div>
          <div class="field" id="ativ-turma-especifica" style="display:none">
            <label>Turma</label>
            <select id="ativ-turma" onchange="carregarDiscsAtividade(this.value)">
              <option value="">Selecione...</option>
              ${minhasTurmas.map(t => `<option value="${esc(t.id)}">${esc(t.nome)}</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="form-row" id="ativ-nota-boletim" style="display:none">
          <div class="field">
            <label>Disciplina (opcional)</label>
            <select id="ativ-disc"><option value="">Não lançar nota</option></select>
          </div>
          <div class="field">
            <label>Bimestre</label>
            <select id="ativ-bimestre">
              <option value="1">1° Bimestre</option>
              <option value="2">2° Bimestre</option>
              <option value="3">3° Bimestre</option>
              <option value="4">4° Bimestre</option>
            </select>
          </div>
          <div class="field">
            <label>Lançar nota em</label>
            <select id="ativ-slot-nota">
              <option value="">Soma na média (padrão)</option>
              <option value="nota_1">Substituir Nota 1</option>
              <option value="nota_2">Substituir Nota 2</option>
              <option value="nota_recuperacao">Substituir Recuperação 1</option>
              <option value="nota_recuperacao_2">Substituir Recuperação 2</option>
            </select>
          </div>
        </div>
        <p id="ativ-nota-boletim-hint" style="display:none;font-size:12px;color:var(--text-light);margin:4px 0 0">Se escolher uma disciplina, a nota da entrega avaliada entra na média do bimestre selecionado, no boletim do aluno. Se escolher "Lançar nota em", ela substitui o valor daquele campo em vez de somar na média.</p>
        <button class="btn btn-success" id="btn-salvar-atividade"><i class="ph ph-clipboard-text"></i> Publicar Atividade</button>
      </div>` : ''}
    </div>` : ''}
    ${atividades.length > 0 ? `
    <div class="section-title" style="margin-top:8px">ATIVIDADES</div>
    <div style="display:flex;flex-direction:column;gap:12px;margin-bottom:16px">
      ${atividades.map(a => cardAtividade(a, ehAlunoOuResponsavel, podeApagarAtividade(a, perfil))).join('')}
    </div>
    <div id="modal-atividade" style="display:none" class="modal-overlay">
      <div class="modal" style="max-width:560px">
        <div class="modal-header"><h3>Atividade</h3><button class="btn" onclick="document.getElementById('modal-atividade').style.display='none'">X</button></div>
        <div id="modal-atividade-body"></div>
      </div>
    </div>` : ''}
    ${posts.length === 0 ? '<p style="color:var(--text-light)">Nenhum post no mural.</p>' : ''}
    <div style="display:flex;flex-direction:column;gap:12px">
      ${posts.map(p => {
        const icone = tipoIcone[p.tipo] || 'push-pin';
        const fixadoBadge = p.fixado ? '<span class="badge badge-green" style="font-size:10px"><i class="ph ph-push-pin"></i> Fixado</span>' : '';
        const arquivoUrl = safeFileUrl(p.arquivo_url);
        const safeArquivoUrl = esc(arquivoUrl);
        const imgEl = arquivoUrl && /\.(jpg|jpeg|png|gif|webp)(\?.*)?$/i.test(arquivoUrl)
          ? `<img src="${safeArquivoUrl}" style="max-width:100%;border-radius:8px;margin-top:10px" loading="lazy">`
          : (arquivoUrl ? `<a href="${safeArquivoUrl}" target="_blank" class="btn btn-secondary btn-sm" style="margin-top:8px"><i class="ph ph-paperclip"></i> Anexo</a>` : '');
        return `
        <div class="card" style="${p.fixado ? 'border-left:4px solid var(--primary)' : ''}">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px">
            <div style="flex:1">
              <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">
                <span style="font-size:20px;color:var(--primary)"><i class="ph ph-${icone}"></i></span>
                <strong>${esc(p.titulo)}</strong>
                ${fixadoBadge}
              </div>
              <p style="font-size:13px;margin:0;color:var(--text-light);white-space:pre-line">${esc(p.conteudo)}</p>
              ${imgEl}
              <div style="font-size:11px;color:var(--text-light);margin-top:8px">${esc(p.created_at?.slice(0,10))}</div>
            </div>
            ${podeEditar ? `
            <div style="display:flex;flex-direction:column;gap:6px;flex-shrink:0">
              <button class="btn btn-secondary btn-sm btn-fixar-post" data-id="${esc(p.id)}"><i class="ph ph-push-pin"></i> ${p.fixado ? 'Desafixar' : 'Fixar'}</button>
              <button class="btn btn-sm btn-del-post" data-id="${esc(p.id)}" style="background:#fee2e2;color:#dc2626" title="Excluir post" aria-label="Excluir post"><i class="ph ph-trash"></i></button>
            </div>` : ''}
          </div>
        </div>`;
      }).join('')}
    </div>`;
}

const ATIVIDADE_ACCEPT = '.png,.jpg,.jpeg,.pdf,.mp3,.mp4';
const ATIVIDADE_MAX_ARQUIVOS = 5;

function podeApagarAtividade(a, perfil) {
  if (['coordenador', 'diretor', 'admin'].includes(perfil)) return true;
  return perfil === 'professor' && a.autor_id === auth.getId();
}

function cardAtividade(a, ehAlunoOuResponsavel, podeApagar) {
  const previewIcone = safeFileUrl(a.link_preview_icone_url);
  const linkPreview = a.link ? `
    <a href="${esc(a.link)}" target="_blank" rel="noopener noreferrer" style="display:flex;align-items:center;gap:8px;margin-top:8px;text-decoration:none;color:inherit;border:1px solid var(--border,#e2e8f0);border-radius:8px;padding:8px">
      ${previewIcone ? `<img src="${esc(previewIcone)}" style="width:20px;height:20px;object-fit:contain" onerror="this.style.display='none'">` : '<i class="ph ph-link"></i>'}
      <span style="font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(a.link_preview_titulo || a.link)}</span>
    </a>` : '';

  let statusBadge = '';
  if (ehAlunoOuResponsavel) {
    const status = a.entrega?.status;
    if (status === 'avaliado') statusBadge = `<span class="badge badge-green">Nota: ${esc(a.entrega.nota)}</span>`;
    else if (status === 'entregue') statusBadge = `<span class="badge badge-mid">Aguardando correção</span>`;
    else statusBadge = `<span class="badge">Pendente</span>`;
  }

  return `
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px">
        <div style="flex:1">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">
            <span style="font-size:20px;color:var(--primary)"><i class="ph ph-clipboard-text"></i></span>
            <strong>${esc(a.titulo)}</strong>
            ${statusBadge}
          </div>
          <p style="font-size:13px;margin:0;color:var(--text-light)">${esc(a.descricao)}</p>
          ${linkPreview}
          <div style="font-size:11px;color:var(--text-light);margin-top:8px">${esc(a.created_at?.slice(0,10))} ${a.disciplina_nome ? `· ${esc(a.disciplina_nome)} · ${a.bimestre}° Bimestre` : ''}</div>
        </div>
        <div style="flex-shrink:0;display:flex;flex-direction:column;gap:6px">
          <button class="btn btn-secondary btn-sm btn-ver-atividade" data-id="${esc(a.id)}">${ehAlunoOuResponsavel ? 'Ver' : 'Ver entregas'}</button>
          ${podeApagar ? `<button class="btn btn-sm btn-del-atividade" data-id="${esc(a.id)}" style="background:#fee2e2;color:#dc2626" title="Excluir atividade" aria-label="Excluir atividade"><i class="ph ph-trash"></i></button>` : ''}
        </div>
      </div>
    </div>`;
}

async function salvarAtividade() {
  const titulo = document.getElementById('ativ-titulo')?.value;
  const descricao = document.getElementById('ativ-descricao')?.value || '';
  const link = document.getElementById('ativ-link')?.value;
  const destinatario = document.getElementById('ativ-destinatario')?.value;
  const turmaId = document.getElementById('ativ-turma')?.value;
  const discId = document.getElementById('ativ-disc')?.value;
  const bimestre = document.getElementById('ativ-bimestre')?.value;
  const slotNota = document.getElementById('ativ-slot-nota')?.value;

  if (!titulo || !descricao) return alert('Preencha título e descrição');
  if (descricao.length > 30) return alert('Descrição deve ter no máximo 30 caracteres');
  if (destinatario === 'especifica' && !turmaId) return alert('Selecione uma turma');

  const fd = new FormData();
  fd.append('titulo', titulo);
  fd.append('descricao', descricao);
  if (link) fd.append('link', link);
  if (destinatario === 'todas') {
    fd.append('todas_turmas', 'true');
  } else {
    fd.append('turma_ids', turmaId);
    if (discId) {
      fd.append('disciplina_id', discId);
      fd.append('bimestre', bimestre);
      if (slotNota) fd.append('slot_nota', slotNota);
    }
  }

  try {
    await api.upload('/atividades/', fd);
    window.atlasNav('mural');
  } catch (e) { alert('Erro: ' + e.message); }
}

window.carregarDiscsAtividade = async function(turmaId) {
  const sel = document.getElementById('ativ-disc');
  if (!sel) return;
  if (!turmaId) { sel.innerHTML = '<option value="">Não lançar nota</option>'; return; }
  try {
    const discs = await api.admin.minhasDisciplinas(turmaId);
    sel.innerHTML = '<option value="">Não lançar nota</option>' +
      discs.map(d => `<option value="${esc(d.id)}">${esc(d.nome)}</option>`).join('');
  } catch {
    sel.innerHTML = '<option value="">Erro ao carregar disciplinas</option>';
  }
};

async function verAtividade(id) {
  const modal = document.getElementById('modal-atividade');
  const body = document.getElementById('modal-atividade-body');
  if (!modal || !body) return;
  body.innerHTML = '<div class="loading"><div class="spinner"></div> Carregando...</div>';
  modal.style.display = 'flex';

  let a;
  try { a = await api.get(`/atividades/${id}`); }
  catch (e) { body.innerHTML = `<p style="color:#dc2626">Erro: ${esc(e.message)}</p>`; return; }

  const perfil = auth.getPerfil();
  const ehAlunoOuResponsavel = perfil === 'aluno' || perfil === 'responsavel';
  body.innerHTML = `
    <p style="font-size:13px;color:var(--text-light)">${esc(a.descricao)}</p>
    ${ehAlunoOuResponsavel ? renderEnvioAluno(a, perfil === 'aluno') : renderEntregasStaff(a)}`;
}

function renderEnvioAluno(a, podeEnviar) {
  const entrega = a.entrega;
  const arquivosHtml = entrega?.arquivos?.length
    ? `<div style="display:flex;flex-direction:column;gap:6px;margin-top:8px">
        ${entrega.arquivos.map(f => `<a href="${esc(safeFileUrl(f.url))}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm"><i class="ph ph-paperclip"></i> ${esc(f.nome_original)}</a>`).join('')}
      </div>` : '';
  const notaInfo = entrega?.status === 'avaliado'
    ? `<div style="margin-top:8px"><span class="badge badge-green">Nota: ${esc(entrega.nota)}</span></div>` : '';

  const envioHtml = podeEnviar ? `
    <div class="field" style="margin-top:12px">
      <label>Enviar resposta (até ${ATIVIDADE_MAX_ARQUIVOS} arquivos — png, jpg, pdf, mp3, mp4)</label>
      <input id="ativ-entrega-arquivos" type="file" multiple accept="${ATIVIDADE_ACCEPT}">
    </div>
    <button class="btn btn-success" onclick="enviarEntregaAtividade(${Number(a.id) || 0})">Enviar</button>
    <div id="ativ-entrega-error" style="color:#dc2626;margin-top:8px"></div>` : '';

  return `
    ${notaInfo}
    ${arquivosHtml}
    ${envioHtml}`;
}

function renderEntregasStaff(a) {
  const entregas = a.entregas || [];
  if (entregas.length === 0) return '<p style="color:var(--text-light)">Nenhum aluno destinatário.</p>';
  return entregas.map(e => `
    <div class="card" style="margin-bottom:10px">
      <div style="display:flex;justify-content:space-between;align-items:flex-start">
        <div>
          <strong>${esc(e.aluno_nome || 'Aluno ' + e.aluno_id)}</strong>
          <div style="font-size:12px;color:var(--text-light)">${e.entregue_em ? 'Entregue em ' + esc(e.entregue_em.slice(0,10)) : 'Ainda não entregou'}</div>
          ${e.arquivos?.length ? `<div style="display:flex;flex-direction:column;gap:4px;margin-top:6px">
            ${e.arquivos.map(f => `<a href="${esc(safeFileUrl(f.url))}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm"><i class="ph ph-paperclip"></i> ${esc(f.nome_original)}</a>`).join('')}
          </div>` : ''}
        </div>
        <div style="flex-shrink:0">
          ${e.status === 'avaliado'
            ? `<span class="badge badge-green">Nota: ${esc(e.nota)}</span>`
            : (e.id ? `<div style="display:flex;gap:6px;align-items:center">
                <input type="number" min="0" max="10" step="0.5" placeholder="Nota" id="ativ-nota-${esc(e.id)}" style="width:70px;padding:4px 8px;border:1px solid #e2e8f0;border-radius:6px">
                <button class="btn btn-success btn-sm" onclick="avaliarEntregaAtividade(${Number(a.id) || 0},${Number(e.id) || 0})">Avaliar</button>
              </div>` : '<span class="badge">Pendente</span>')}
        </div>
      </div>
    </div>`).join('');
}

window.enviarEntregaAtividade = async function(atividadeId) {
  const input = document.getElementById('ativ-entrega-arquivos');
  const errEl = document.getElementById('ativ-entrega-error');
  const arquivos = input?.files ? Array.from(input.files) : [];
  if (arquivos.length === 0) {
    if (errEl) errEl.textContent = 'Selecione ao menos um arquivo.';
    return;
  }
  if (arquivos.length > ATIVIDADE_MAX_ARQUIVOS) {
    if (errEl) errEl.textContent = `Máximo de ${ATIVIDADE_MAX_ARQUIVOS} arquivos por envio.`;
    return;
  }

  const fd = new FormData();
  arquivos.forEach(f => fd.append('arquivos', f));

  try {
    await api.upload(`/atividades/${atividadeId}/entregas`, fd);
    document.getElementById('modal-atividade').style.display = 'none';
    window.atlasNav('mural');
  } catch (e) {
    if (errEl) errEl.textContent = e.message;
  }
};

window.avaliarEntregaAtividade = async function(atividadeId, entregaId) {
  const nota = parseFloat(document.getElementById(`ativ-nota-${entregaId}`)?.value);
  if (isNaN(nota)) return alert('Informe uma nota');
  try {
    const fd = new FormData();
    fd.append('nota', nota);
    await api.uploadPut(`/atividades/${atividadeId}/entregas/${entregaId}/avaliar`, fd);
    verAtividade(atividadeId);
  } catch (e) {
    alert('Erro: ' + e.message);
  }
};

async function salvarPost() {
  const titulo = document.getElementById('post-titulo')?.value;
  const conteudo = document.getElementById('post-conteudo')?.value;
  const tipo = document.getElementById('post-tipo')?.value;
  const fixado = document.getElementById('post-fixado')?.checked;
  const arquivo = document.getElementById('post-arquivo')?.files[0];
  if (!titulo || !conteudo) return alert('Preencha título e conteúdo');

  const fd = new FormData();
  fd.append('titulo', titulo);
  fd.append('conteudo', conteudo);
  fd.append('tipo', tipo);
  fd.append('fixado', fixado);
  if (arquivo) fd.append('arquivo', arquivo);

  try {
    await api.upload('/mural/', fd);
    window.atlasNav('mural');
  } catch (e) { alert('Erro: ' + e.message); }
}
