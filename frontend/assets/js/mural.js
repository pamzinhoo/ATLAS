import { api, resolveApiAssetUrl } from './api.js';
import { auth } from './auth.js';

export async function renderMural() {
  let posts = [];
  try { posts = await api.get('/mural/'); } catch {}

  const perfil = auth.getPerfil();
  const podeEditar = ['professor', 'coordenador', 'diretor', 'admin'].includes(perfil);

  setTimeout(() => {
    document.getElementById('btn-novo-post')?.addEventListener('click', () => {
      const form = document.getElementById('form-novo-post');
      form.style.display = form.style.display === 'none' ? 'block' : 'none';
    });
    document.getElementById('btn-salvar-post')?.addEventListener('click', salvarPost);
    document.querySelectorAll('.btn-del-post').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!confirm('Remover post?')) return;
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
  }, 100);

  const tipoIcone = {
    recado:   '<i class="fa-solid fa-thumbtack"></i>',
    destaque: '<i class="fa-solid fa-star"></i>',
    foto:     '<i class="fa-solid fa-camera"></i>',
    evento:   '<i class="fa-solid fa-calendar-days"></i>',
  };

  return `
    <div class="section-title">MURAL DA TURMA</div>
    ${podeEditar ? `
    <button class="btn btn-primary" id="btn-novo-post" style="margin-bottom:16px">+ Novo Post</button>
    <div id="form-novo-post" style="display:none" class="card" style="margin-bottom:16px">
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
      <button class="btn btn-success" id="btn-salvar-post"><i class="fa-solid fa-thumbtack"></i> Publicar</button>
    </div>` : ''}
    ${posts.length === 0 ? '<p style="color:var(--text-light)">Nenhum post no mural.</p>' : ''}
    <div style="display:flex;flex-direction:column;gap:12px">
      ${posts.map(p => {
        const icone = tipoIcone[p.tipo] || '<i class="fa-solid fa-thumbtack"></i>';
        const fixadoBadge = p.fixado ? '<span class="badge badge-green" style="font-size:10px"><i class="fa-solid fa-thumbtack"></i> Fixado</span>' : '';
        const arquivoUrl = resolveApiAssetUrl(p.arquivo_url);
        const imgEl = arquivoUrl && /\.(jpg|jpeg|png|gif|webp)(\?.*)?$/i.test(arquivoUrl)
          ? `<img src="${arquivoUrl}" style="max-width:100%;border-radius:8px;margin-top:10px" loading="lazy">`
          : (arquivoUrl ? `<a href="${arquivoUrl}" target="_blank" class="btn btn-secondary btn-sm" style="margin-top:8px"><i class="fa-solid fa-paperclip"></i> Anexo</a>` : '');
        return `
        <div class="card" style="${p.fixado ? 'border-left:4px solid var(--primary)' : ''}">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px">
            <div style="flex:1">
              <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">
                <span style="font-size:20px">${icone}</span>
                <strong>${p.titulo}</strong>
                ${fixadoBadge}
              </div>
              <p style="font-size:13px;margin:0;color:var(--text-light);white-space:pre-line">${p.conteudo}</p>
              ${imgEl}
              <div style="font-size:11px;color:var(--text-light);margin-top:8px">${p.created_at?.slice(0,10)}</div>
            </div>
            ${podeEditar ? `
            <div style="display:flex;flex-direction:column;gap:6px;flex-shrink:0">
              <button class="btn btn-secondary btn-sm btn-fixar-post" data-id="${p.id}"><i class="fa-solid fa-thumbtack"></i> ${p.fixado ? 'Desafixar' : 'Fixar'}</button>
              <button class="btn btn-sm btn-del-post" data-id="${p.id}" style="background:#fee2e2;color:#dc2626"><i class="fa-solid fa-trash"></i></button>
            </div>` : ''}
          </div>
        </div>`;
      }).join('')}
    </div>`;
}

async function salvarPost() {
  const titulo = document.getElementById('post-titulo')?.value;
  const conteudo = document.getElementById('post-conteudo')?.value;
  const tipo = document.getElementById('post-tipo')?.value;
  const fixado = document.getElementById('post-fixado')?.checked;
  const arquivo = document.getElementById('post-arquivo')?.files[0];
  if (!titulo || !conteudo) return showToast('Preencha título e conteúdo', 'warning');

  const fd = new FormData();
  fd.append('titulo', titulo);
  fd.append('conteudo', conteudo);
  fd.append('tipo', tipo);
  fd.append('fixado', fixado);
  if (arquivo) fd.append('arquivo', arquivo);

  try {
    await api.upload('/mural/', fd);
    window.atlasNav('mural');
  } catch (e) { showToast('Erro: ' + e.message, 'error'); }
}
