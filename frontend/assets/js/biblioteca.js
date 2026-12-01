import { api, resolveApiAssetUrl } from './api.js';
import { auth } from './auth.js';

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

let livrosCache = [];
let filtroLivrosSeq = 0;
let turmasCache = [];

function safeAssetUrl(value) {
  const raw = resolveApiAssetUrl(value);
  if (!raw) return '';
  try {
    const url = new URL(raw, window.location.origin);
    return ['http:', 'https:'].includes(url.protocol) ? url.href : '';
  } catch {
    return '';
  }
}

const hojeISO = () => localISO();
const prazoPadraoISO = () => {
  const data = new Date();
  data.setDate(data.getDate() + 14);
  return localISO(data);
};

function debounce(fn, wait = 300) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

async function carregarLivrosFiltrados(params = {}) {
  const seq = ++filtroLivrosSeq;
  try {
    const res = await api.biblioteca.livros(params);
    if (seq !== filtroLivrosSeq) return;
    livrosCache = res;
    renderLivros(res);
  } catch {}
}

export async function renderBiblioteca() {
  const perfil = auth.getPerfil();
  // Cadastro/edicao de livro e' restrito a coordenador e diretor (o backend
  // exige exatamente esses dois perfis em POST/PUT /biblioteca/livros).
  const podeGerenciar = ['coordenador', 'diretor'].includes(perfil);

  const [livros, emprestimos, turmas] = await Promise.all([
    api.biblioteca.livros().catch(() => []),
    api.biblioteca.emprestimos().catch(() => []),
    podeGerenciar ? api.coordenador.turmas().catch(() => []) : Promise.resolve([]),
  ]);

  livrosCache = livros;
  turmasCache = turmas;
  const podeEmprestar = podeGerenciar || perfil === 'aluno';

  setTimeout(() => {
    const buscarLivros = debounce((value) => {
      carregarLivrosFiltrados(value ? { busca: value } : {});
    });

    document.getElementById('biblio-busca')?.addEventListener('input', (e) => {
      buscarLivros(e.target.value.trim());
    });

    document.getElementById('biblio-filtro-disp')?.addEventListener('change', (e) => {
      const params = e.target.value !== '' ? { disponivel: e.target.value } : {};
      carregarLivrosFiltrados(params);
    });

    document.getElementById('btn-novo-livro')?.addEventListener('click', () => {
      document.getElementById('modal-livro')?.classList.add('open');
    });

    document.getElementById('btn-novo-emprestimo')?.addEventListener('click', () => {
      preencherLivrosEmprestimo(livrosCache);
      document.getElementById('modal-emprestimo')?.classList.add('open');
    });

    document.getElementById('modal-livro-close')?.addEventListener('click', () => {
      document.getElementById('modal-livro')?.classList.remove('open');
    });

    document.getElementById('modal-emprestimo-close')?.addEventListener('click', () => {
      document.getElementById('modal-emprestimo')?.classList.remove('open');
    });

    document.getElementById('livro-disponibilidade')?.addEventListener('change', (e) => {
      const turmaField = document.getElementById('livro-turma-field');
      if (turmaField) turmaField.style.display = e.target.value === 'especifica' ? '' : 'none';
    });

    document.getElementById('btn-salvar-livro')?.addEventListener('click', salvarLivro);
    document.getElementById('btn-salvar-emprestimo')?.addEventListener('click', salvarEmprestimo);

    renderLivros(livros);
    renderEmprestimos(emprestimos, podeGerenciar);
  }, 100);

  const totalLivros = livros.length;
  const totalExemplares = livros.reduce((t, l) => t + Number(l.quantidade_total || 0), 0);
  const disponiveis = livros.reduce((t, l) => t + Number(l.quantidade_disponivel || 0), 0);
  const ativos = emprestimos.filter(e => e.status === 'ativo').length;

  return `
    <div class="biblio-head">
      <div class="section-title" style="margin-bottom:0">BIBLIOTECA</div>
      ${podeEmprestar ? `
        <div class="biblio-actions">
          <button class="btn btn-secondary" id="btn-novo-emprestimo" type="button">
            <i class="ph ph-arrow-square-out"></i> ${podeGerenciar ? 'Emprestar' : 'Pegar emprestado'}
          </button>
          ${podeGerenciar ? `
          <button class="btn btn-primary" id="btn-novo-livro" type="button">
            <i class="ph ph-plus"></i> Cadastrar Livro
          </button>` : ''}
        </div>` : ''}
    </div>

    <div class="biblio-summary">
      <div><strong>${totalLivros}</strong><span>Livros no catálogo</span></div>
      <div><strong>${totalExemplares}</strong><span>Exemplares totais</span></div>
      <div><strong>${disponiveis}</strong><span>Disponíveis</span></div>
      <div><strong>${ativos}</strong><span>Emprestados</span></div>
    </div>

    <div class="biblio-toolbar">
      <input type="text" id="biblio-busca" placeholder="Buscar título ou autor...">
      <select id="biblio-filtro-disp">
        <option value="">Todos</option>
        <option value="true">Disponíveis</option>
        <option value="false">Indisponíveis</option>
      </select>
    </div>

    <div id="livros-grid" class="biblio-grid"></div>

    <div class="section-title" style="margin-top:24px">Empréstimos e devoluções</div>
    <div id="emprestimos-lista"></div>

    <div class="modal-overlay" id="modal-livro">
      <div class="modal">
        <div class="modal-header">
          <h3>Cadastrar Livro</h3>
          <button class="modal-close" id="modal-livro-close">x</button>
        </div>
        <div class="form-row">
          <div class="field" style="grid-column:1/-1">
            <label>Título *</label>
            <input type="text" id="livro-titulo" placeholder="Título do livro">
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Descrição</label>
            <textarea id="livro-descricao" rows="3" placeholder="Resumo/sinopse do livro"></textarea>
          </div>
          <div class="field">
            <label>Autor</label>
            <input type="text" id="livro-autor" placeholder="Nome do autor (opcional)">
          </div>
          <div class="field">
            <label>Categoria</label>
            <select id="livro-categoria">
              <option value="">Selecione</option>
              <option value="Matematica">Matemática</option>
              <option value="Portugues">Português</option>
              <option value="Ciencias">Ciências</option>
              <option value="Historia">História</option>
              <option>Literatura</option>
              <option value="Referencia">Referência</option>
              <option>Outros</option>
            </select>
          </div>
          <div class="field">
            <label>Quantidade</label>
            <input type="number" id="livro-qtd" value="1" min="1" max="99">
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Capa</label>
            <input type="file" id="livro-capa" accept="image/png,image/jpeg,image/webp">
            <small style="color:var(--text-light)">PNG, JPEG ou WEBP, até 5 MB.</small>
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Disponível para</label>
            <select id="livro-disponibilidade">
              <option value="todas" selected>Todas as turmas da escola</option>
              <option value="especifica">Uma turma específica</option>
            </select>
          </div>
          <div class="field" id="livro-turma-field" style="grid-column:1/-1;display:none">
            <label>Turma *</label>
            <select id="livro-turma">
              ${turmasCache.map(t => `<option value="${t.id}">${esc(t.nome)}${t.serie ? ' - ' + esc(t.serie) : ''}</option>`).join('') || '<option value="">Nenhuma turma cadastrada</option>'}
            </select>
          </div>
        </div>
        <button class="btn btn-primary" id="btn-salvar-livro" style="margin-top:12px;width:100%">Salvar</button>
      </div>
    </div>

    <div class="modal-overlay" id="modal-emprestimo">
      <div class="modal">
        <div class="modal-header">
          <h3>Emprestar Livro</h3>
          <button class="modal-close" id="modal-emprestimo-close">x</button>
        </div>
        <div class="form-row">
          <div class="field" style="grid-column:1/-1">
            <label>Livro *</label>
            <select id="emp-livro"></select>
          </div>
          ${podeGerenciar ? `<div class="field">
            <label>ID do aluno *</label>
            <input type="number" id="emp-aluno" min="1" placeholder="Ex.: 1">
          </div>` : ''}
          <div class="field">
            <label>Data do empréstimo *</label>
            <input type="date" id="emp-data" value="${hojeISO()}">
          </div>
          <div class="field">
            <label>Devolução prevista *</label>
            <input type="date" id="emp-prevista" value="${prazoPadraoISO()}">
          </div>
        </div>
        <button class="btn btn-primary" id="btn-salvar-emprestimo" style="margin-top:12px;width:100%">Registrar Empréstimo</button>
      </div>
    </div>`;
}

async function salvarLivro() {
  const titulo = document.getElementById('livro-titulo')?.value?.trim();
  const descricao = document.getElementById('livro-descricao')?.value?.trim();
  const autor = document.getElementById('livro-autor')?.value?.trim();
  const categoria = document.getElementById('livro-categoria')?.value;
  const qtd = parseInt(document.getElementById('livro-qtd')?.value) || 1;
  const disponibilidade = document.getElementById('livro-disponibilidade')?.value;
  const turmaId = document.getElementById('livro-turma')?.value;
  const capa = document.getElementById('livro-capa')?.files?.[0];
  if (!titulo) { alert('Preencha o título.'); return; }
  if (disponibilidade === 'especifica' && !turmaId) { alert('Selecione a turma.'); return; }

  const fd = new FormData();
  fd.append('titulo', titulo);
  if (descricao) fd.append('descricao', descricao);
  if (autor) fd.append('autor', autor);
  if (categoria) fd.append('categoria', categoria);
  fd.append('quantidade_total', String(qtd));
  if (disponibilidade === 'especifica' && turmaId) fd.append('turma_id', turmaId);
  if (capa) fd.append('capa', capa);

  try {
    await api.biblioteca.criarLivro(fd);
    document.getElementById('modal-livro')?.classList.remove('open');
    window.atlasNav?.('biblioteca', { forceRefresh: true });
  } catch (e) {
    alert(e.message);
  }
}

async function salvarEmprestimo() {
  const livroId = parseInt(document.getElementById('emp-livro')?.value);
  const alunoId = parseInt(document.getElementById('emp-aluno')?.value);
  const dataEmprestimo = document.getElementById('emp-data')?.value;
  const dataPrevista = document.getElementById('emp-prevista')?.value;
  const podeGerenciar = ['coordenador', 'diretor'].includes(auth.getPerfil());
  if (!livroId || (podeGerenciar && !alunoId) || !dataEmprestimo || !dataPrevista) {
    alert(podeGerenciar ? 'Preencha livro, aluno e datas.' : 'Preencha livro e prazo de devolução.');
    return;
  }

  const body = {
    livro_id: livroId,
    data_emprestimo: dataEmprestimo,
    data_devolucao_prevista: dataPrevista,
  };
  if (podeGerenciar) body.aluno_id = alunoId;

  try {
    await api.biblioteca.emprestar(body);
    document.getElementById('modal-emprestimo')?.classList.remove('open');
    window.atlasNav?.('biblioteca', { forceRefresh: true });
  } catch (e) {
    alert(e.message);
  }
}

function preencherLivrosEmprestimo(livros) {
  const select = document.getElementById('emp-livro');
  if (!select) return;
  const disponiveis = livros.filter(l => Number(l.quantidade_disponivel || 0) > 0);
  select.innerHTML = disponiveis.length
    ? disponiveis.map(l => `<option value="${esc(l.id)}">${esc(l.titulo)} - ${esc(l.quantidade_disponivel)} disp.</option>`).join('')
    : '<option value="">Nenhum livro disponível</option>';
}

function renderLivros(livros) {
  const grid = document.getElementById('livros-grid');
  if (!grid) return;
  if (!livros.length) {
    grid.innerHTML = '<p style="color:var(--text-light);grid-column:1/-1">Nenhum livro encontrado.</p>';
    return;
  }
  grid.innerHTML = livros.map(l => {
    const capaUrl = safeAssetUrl(l.capa_url);
    const turma = turmasCache.find(t => t.id === l.turma_id);
    return `
    <article class="biblio-book">
      ${capaUrl
        ? `<div class="biblio-book-icon" style="padding:0;overflow:hidden"><img src="${capaUrl}" alt="Capa de ${esc(l.titulo)}" style="width:100%;height:100%;object-fit:cover" loading="lazy"></div>`
        : `<div class="biblio-book-icon"><i class="ph ph-book-open"></i></div>`}
      <div class="biblio-book-title">${esc(l.titulo)}</div>
      ${l.autor ? `<div class="biblio-book-author">${esc(l.autor)}</div>` : ''}
      ${l.descricao ? `<div class="biblio-book-desc" style="font-size:12px;color:var(--text-light)">${esc(l.descricao)}</div>` : ''}
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        ${l.categoria ? `<span class="badge badge-blue" style="font-size:11px">${esc(l.categoria)}</span>` : ''}
        <span class="badge badge-gray" style="font-size:11px">${l.turma_id ? `Turma: ${esc(turma?.nome || l.turma_id)}` : 'Todas as turmas'}</span>
      </div>
      <div class="biblio-book-stock">
        <span class="badge ${l.quantidade_disponivel > 0 ? 'badge-green' : 'badge-red'}">
          ${l.quantidade_disponivel > 0 ? `${esc(l.quantidade_disponivel)} disp.` : 'Indisponível'}
        </span>
        <span>${esc(l.quantidade_total)} total</span>
      </div>
    </article>`;
  }).join('');
}

function renderEmprestimos(emprestimos, podeGerenciar) {
  const lista = document.getElementById('emprestimos-lista');
  if (!lista) return;
  if (!emprestimos.length) {
    lista.innerHTML = '<p style="color:var(--text-light)">Nenhum empréstimo registrado.</p>';
    return;
  }

  lista.innerHTML = `
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>Livro</th><th>Aluno</th><th>Empréstimo</th><th>Prevista</th><th>Status</th><th>Ação</th></tr>
        </thead>
        <tbody>
          ${emprestimos.map(e => `
            <tr>
              <td>${esc(e.livro_id)}</td>
              <td>${esc(e.aluno_id)}</td>
              <td>${esc(e.data_emprestimo)}</td>
              <td>${esc(e.data_devolucao_prevista)}</td>
              <td><span class="badge ${e.status === 'ativo' ? 'badge-yellow' : 'badge-green'}">${esc(e.status)}</span></td>
              <td>
                ${podeGerenciar && e.status === 'ativo'
                  ? `<button class="btn btn-sm btn-success" onclick="window.biblioDevolver && window.biblioDevolver(${Number(e.id)})">Devolver</button>`
                  : esc(e.data_devolucao_real || '-')}
              </td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

window.biblioDevolver = async (id) => {
  const data = localISO();
  try {
    await api.biblioteca.devolver(id, data);
    window.atlasNav?.('biblioteca', { forceRefresh: true });
  } catch (e) {
    alert(e.message);
  }
};
