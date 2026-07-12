import { api } from './api.js';
import { auth } from './auth.js';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

let livrosCache = [];
let filtroLivrosSeq = 0;

const hojeISO = () => new Date().toISOString().slice(0, 10);
const prazoPadraoISO = () => {
  const data = new Date();
  data.setDate(data.getDate() + 14);
  return data.toISOString().slice(0, 10);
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
  const [livros, emprestimos] = await Promise.all([
    api.biblioteca.livros().catch(() => []),
    api.biblioteca.emprestimos().catch(() => []),
  ]);

  livrosCache = livros;
  const perfil = auth.getPerfil();
  const podeGerenciar = ['admin', 'coordenador'].includes(perfil);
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
      <div><strong>${totalLivros}</strong><span>Livros no catalogo</span></div>
      <div><strong>${totalExemplares}</strong><span>Exemplares totais</span></div>
      <div><strong>${disponiveis}</strong><span>Disponiveis</span></div>
      <div><strong>${ativos}</strong><span>Emprestados</span></div>
    </div>

    <div class="biblio-toolbar">
      <input type="text" id="biblio-busca" placeholder="Buscar titulo ou autor...">
      <select id="biblio-filtro-disp">
        <option value="">Todos</option>
        <option value="true">Disponiveis</option>
        <option value="false">Indisponiveis</option>
      </select>
    </div>

    <div id="livros-grid" class="biblio-grid"></div>

    <div class="section-title" style="margin-top:24px">EMPRESTIMOS E DEVOLUCOES</div>
    <div id="emprestimos-lista"></div>

    <div class="modal-overlay" id="modal-livro">
      <div class="modal">
        <div class="modal-header">
          <h3>Cadastrar Livro</h3>
          <button class="modal-close" id="modal-livro-close">x</button>
        </div>
        <div class="form-row">
          <div class="field" style="grid-column:1/-1">
            <label>Titulo *</label>
            <input type="text" id="livro-titulo" placeholder="Titulo do livro">
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Autor *</label>
            <input type="text" id="livro-autor" placeholder="Nome do autor">
          </div>
          <div class="field">
            <label>Categoria</label>
            <select id="livro-categoria">
              <option value="">Selecione</option>
              <option>Matematica</option>
              <option>Portugues</option>
              <option>Ciencias</option>
              <option>Historia</option>
              <option>Literatura</option>
              <option>Referencia</option>
              <option>Outros</option>
            </select>
          </div>
          <div class="field">
            <label>Quantidade</label>
            <input type="number" id="livro-qtd" value="1" min="1" max="99">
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
            <label>Data do emprestimo *</label>
            <input type="date" id="emp-data" value="${hojeISO()}">
          </div>
          <div class="field">
            <label>Devolucao prevista *</label>
            <input type="date" id="emp-prevista" value="${prazoPadraoISO()}">
          </div>
        </div>
        <button class="btn btn-primary" id="btn-salvar-emprestimo" style="margin-top:12px;width:100%">Registrar Emprestimo</button>
      </div>
    </div>`;
}

async function salvarLivro() {
  const titulo = document.getElementById('livro-titulo')?.value?.trim();
  const autor = document.getElementById('livro-autor')?.value?.trim();
  const categoria = document.getElementById('livro-categoria')?.value;
  const qtd = parseInt(document.getElementById('livro-qtd')?.value) || 1;
  if (!titulo || !autor) { alert('Preencha titulo e autor.'); return; }

  try {
    await api.biblioteca.criarLivro({ titulo, autor, categoria, quantidade_total: qtd });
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
  const podeGerenciar = ['admin', 'coordenador'].includes(auth.getPerfil());
  if (!livroId || (podeGerenciar && !alunoId) || !dataEmprestimo || !dataPrevista) {
    alert(podeGerenciar ? 'Preencha livro, aluno e datas.' : 'Preencha livro e prazo de devolucao.');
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
    : '<option value="">Nenhum livro disponivel</option>';
}

function renderLivros(livros) {
  const grid = document.getElementById('livros-grid');
  if (!grid) return;
  if (!livros.length) {
    grid.innerHTML = '<p style="color:var(--text-light);grid-column:1/-1">Nenhum livro encontrado.</p>';
    return;
  }
  grid.innerHTML = livros.map(l => `
    <article class="biblio-book">
      <div class="biblio-book-icon"><i class="ph ph-book-open"></i></div>
      <div class="biblio-book-title">${esc(l.titulo)}</div>
      <div class="biblio-book-author">${esc(l.autor)}</div>
      ${l.categoria ? `<span class="badge badge-blue" style="font-size:11px;align-self:flex-start">${esc(l.categoria)}</span>` : ''}
      <div class="biblio-book-stock">
        <span class="badge ${l.quantidade_disponivel > 0 ? 'badge-green' : 'badge-red'}">
          ${l.quantidade_disponivel > 0 ? `${esc(l.quantidade_disponivel)} disp.` : 'Indisponivel'}
        </span>
        <span>${esc(l.quantidade_total)} total</span>
      </div>
    </article>`).join('');
}

function renderEmprestimos(emprestimos, podeGerenciar) {
  const lista = document.getElementById('emprestimos-lista');
  if (!lista) return;
  if (!emprestimos.length) {
    lista.innerHTML = '<p style="color:var(--text-light)">Nenhum emprestimo registrado.</p>';
    return;
  }

  lista.innerHTML = `
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>Livro</th><th>Aluno</th><th>Emprestimo</th><th>Prevista</th><th>Status</th><th>Acao</th></tr>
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
  const data = new Date().toISOString().slice(0, 10);
  try {
    await api.biblioteca.devolver(id, data);
    window.atlasNav?.('biblioteca', { forceRefresh: true });
  } catch (e) {
    alert(e.message);
  }
};
