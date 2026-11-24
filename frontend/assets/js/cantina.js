import { auth } from './auth.js';
import { api } from './api.js';

const STORAGE_KEY = 'atlas_cantina_v1';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

const moeda = (valor) => Number(valor || 0).toLocaleString('pt-BR', {
  style: 'currency',
  currency: 'BRL',
});

let cantinaContext = null;
let produtosCache = [];

const usuarioKey = () => {
  const linkedAlunoId = cantinaContext?.responsavel_aluno_id || cantinaContext?.aluno_id;
  if (linkedAlunoId) return `aluno_${linkedAlunoId}`;
  return String(auth.getId() || auth.getNome() || 'visitante');
};

function loadState() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || {};
  } catch {
    return {};
  }
}

function saveState(state) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
}

function getConta(state, key = usuarioKey()) {
  if (!state[key]) {
    state[key] = {
      aluno: cantinaContext?.responsavel_aluno_nome || cantinaContext?.aluno_nome || (auth.getPerfil() === 'responsavel' ? 'Aluno vinculado' : auth.getNome()),
      saldo: 0,
      movimentos: [],
    };
  }
  const hasDemoCredit = state[key].movimentos?.some(m => m.tipo === 'Credito inicial' && Number(m.valor) === 24);
  if (hasDemoCredit) {
    state[key].movimentos = state[key].movimentos.filter(m => m.tipo !== 'Credito inicial');
    state[key].saldo = Math.max(0, Number(state[key].saldo || 0) - 24);
  }
  return state[key];
}

function registrarMovimento({ tipo, descricao, valor, aluno, metodo }) {
  const state = loadState();
  const conta = getConta(state);
  const numero = Number(valor);
  conta.aluno = aluno || conta.aluno || auth.getNome();
  conta.saldo = Math.max(0, Number(conta.saldo || 0) + numero);
  conta.movimentos.unshift({ tipo, descricao, valor: numero, metodo, data: new Date().toISOString() });
  conta.movimentos = conta.movimentos.slice(0, 8);
  saveState(state);
}

function renderCardapio(produtos) {
  if (!produtos.length) {
    return '<p class="cantina-muted">Nenhum produto cadastrado na cantina ainda.</p>';
  }
  const grupos = produtos.reduce((acc, item) => {
    const categoria = item.categoria || 'Outros';
    acc[categoria] = acc[categoria] || [];
    acc[categoria].push(item);
    return acc;
  }, {});

  return Object.entries(grupos).map(([categoria, itens]) => `
    <section class="cantina-menu-section">
      <div class="cantina-section-head">
        <h3>${esc(categoria)}</h3>
        <span>${itens.length} itens</span>
      </div>
      <div class="cantina-menu-grid">
        ${itens.map(item => `
          <article class="cantina-item">
            <div>
              <strong>${esc(item.nome)}</strong>
              ${item.descricao ? `<small>${esc(item.descricao)}</small>` : ''}
              ${item.quantidade_disponivel <= 0 ? '<small style="color:var(--danger,#c0392b)">Esgotado</small>' : ''}
            </div>
            <b>${moeda(item.valor)}</b>
          </article>
        `).join('')}
      </div>
    </section>
  `).join('');
}

function renderHistorico(conta) {
  if (!conta.movimentos?.length) {
    return '<p class="cantina-muted">Nenhum movimento registrado ainda.</p>';
  }

  return `
    <div class="cantina-history">
      ${conta.movimentos.map(m => `
        <div class="cantina-history-row">
          <div>
            <strong>${esc(m.tipo)}</strong>
            <span>${esc(m.descricao)}</span>
            ${m.metodo ? `<span>${esc(m.metodo)}</span>` : ''}
          </div>
          <b class="${m.valor >= 0 ? 'is-positive' : 'is-negative'}">${m.valor >= 0 ? '+' : ''}${moeda(m.valor)}</b>
        </div>
      `).join('')}
    </div>
  `;
}

function renderResponsavel(conta) {
  return `
    <div class="cantina-panel">
      <div class="cantina-balance">
        <span>Saldo de tickets</span>
        <strong>${moeda(conta.saldo)}</strong>
        <small>${esc(conta.aluno || 'Aluno vinculado')}</small>
      </div>
      <div class="cantina-form">
        <div class="field">
          <label for="cantina-aluno">Aluno</label>
          <input id="cantina-aluno" value="${esc(conta.aluno || 'Aluno vinculado')}" readonly aria-readonly="true">
        </div>
        <div class="field">
          <label for="cantina-valor">Pagamento do ticket</label>
          <input id="cantina-valor" type="number" min="1" max="100" step="0.50" value="10">
        </div>
        <div class="field">
          <label for="cantina-metodo">Forma de pagamento</label>
          <select id="cantina-metodo">
            <option value="pix">Pix</option>
            <option value="debito">Cartão de débito</option>
          </select>
        </div>
        <div class="field">
          <label for="cantina-comprovante">Comprovante / identificação</label>
          <input id="cantina-comprovante" type="file" accept="application/pdf,.pdf">
          <small class="field-hint">Envie o comprovante em PDF.</small>
        </div>
        <button class="btn btn-primary" id="cantina-add-credit" type="button">
          <i class="ph ph-ticket"></i> Confirmar pagamento
        </button>
      </div>
      <p class="cantina-note">O responsável deve pagar o ticket por Pix ou cartão de débito. Depois da confirmação, o valor vira saldo para emissão de tickets pelo aluno.</p>
      ${renderHistorico(conta)}
    </div>
  `;
}

function renderAluno(conta, produtos) {
  const opcoes = produtos.filter(i => i.valor <= Number(conta.saldo || 0) && Number(i.quantidade_disponivel) > 0);

  return `
    <div class="cantina-panel">
      <div class="cantina-balance">
          <span>Saldo de tickets</span>
        <strong>${moeda(conta.saldo)}</strong>
        <small>${esc(conta.aluno || auth.getNome())}</small>
      </div>
      <div class="cantina-form">
        <div class="field">
          <label for="cantina-ticket-item">Gerar ticket para retirada</label>
          <select id="cantina-ticket-item" ${opcoes.length ? '' : 'disabled'}>
            ${opcoes.length
              ? opcoes.map(i => `<option value="${esc(i.nome)}" data-valor="${i.valor}">${esc(i.nome)} - ${moeda(i.valor)}</option>`).join('')
              : '<option>Saldo insuficiente ou nenhum produto disponível</option>'}
          </select>
        </div>
        <button class="btn btn-success" id="cantina-use-ticket" type="button" ${opcoes.length ? '' : 'disabled'}>
          <i class="ph ph-receipt"></i> Emitir ticket
        </button>
      </div>
      <p class="cantina-note">O aluno só emite ticket quando houver saldo pago pelo responsável. Esta tela não realiza compra de alimento nem pagamento na cantina.</p>
      ${renderHistorico(conta)}
    </div>
  `;
}

function renderGerenciarProdutos(produtos) {
  return `
    <div class="cantina-panel">
      <div class="cantina-section-head" style="margin-bottom:12px">
        <h3>Gerenciar cardápio</h3>
        <button class="btn btn-primary btn-sm" id="cantina-novo-produto" type="button">
          <i class="ph ph-plus"></i> Novo produto
        </button>
      </div>
      ${produtos.length ? `
        <div class="table-wrap">
          <table>
            <thead><tr><th>Nome</th><th>Categoria</th><th>Valor</th><th>Qtd.</th><th>Ações</th></tr></thead>
            <tbody>
              ${produtos.map(p => `
                <tr>
                  <td><strong>${esc(p.nome)}</strong>${p.descricao ? `<br><small>${esc(p.descricao)}</small>` : ''}</td>
                  <td>${esc(p.categoria || 'Outros')}</td>
                  <td>${moeda(p.valor)}</td>
                  <td>${p.quantidade_disponivel}</td>
                  <td>
                    <button class="btn btn-sm btn-secondary" data-cantina-editar="${p.id}">Editar</button>
                    <button class="btn btn-sm btn-danger" data-cantina-remover="${p.id}">Remover</button>
                  </td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      ` : '<p class="cantina-muted">Nenhum produto cadastrado ainda. Clique em "Novo produto" para começar.</p>'}
    </div>

    <div class="modal-overlay" id="modal-cantina-produto">
      <div class="modal">
        <div class="modal-header">
          <h3 id="modal-cantina-titulo">Novo produto</h3>
          <button class="modal-close" id="modal-cantina-close">x</button>
        </div>
        <div class="form-row">
          <input type="hidden" id="cantina-produto-id">
          <div class="field" style="grid-column:1/-1">
            <label>Nome *</label>
            <input type="text" id="cantina-produto-nome" placeholder="Ex.: Suco de laranja">
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Descrição</label>
            <textarea id="cantina-produto-descricao" rows="2" placeholder="Ex.: Suco natural 300ml"></textarea>
          </div>
          <div class="field">
            <label>Categoria</label>
            <input type="text" id="cantina-produto-categoria" placeholder="Ex.: Bebidas, Doces, Salgados...">
          </div>
          <div class="field">
            <label>Valor (R$) *</label>
            <input type="number" id="cantina-produto-valor" min="0.01" max="1000" step="0.05" placeholder="Ex.: 4.50">
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Quantidade disponível *</label>
            <input type="number" id="cantina-produto-qtd" min="0" max="100000" step="1" value="0">
          </div>
        </div>
        <button class="btn btn-primary" id="btn-salvar-cantina-produto" style="margin-top:12px;width:100%">Salvar</button>
      </div>
    </div>
  `;
}

export async function renderCantina() {
  try { cantinaContext = await api.auth.me(); } catch { cantinaContext = null; }
  try { produtosCache = await api.cantina.produtos(); } catch { produtosCache = []; }

  const state = loadState();
  const conta = getConta(state);
  saveState(state);
  const perfil = auth.getPerfil();
  const podeGerenciar = ['coordenador', 'diretor'].includes(perfil);

  setTimeout(() => {
    document.getElementById('cantina-novo-produto')?.addEventListener('click', () => {
      abrirModalProduto();
    });
    document.getElementById('modal-cantina-close')?.addEventListener('click', () => {
      document.getElementById('modal-cantina-produto')?.classList.remove('open');
    });
    document.getElementById('btn-salvar-cantina-produto')?.addEventListener('click', salvarProduto);
    document.querySelectorAll('[data-cantina-editar]').forEach(btn => {
      btn.addEventListener('click', () => {
        const produto = produtosCache.find(p => String(p.id) === btn.dataset.cantinaEditar);
        if (produto) abrirModalProduto(produto);
      });
    });
    document.querySelectorAll('[data-cantina-remover]').forEach(btn => {
      btn.addEventListener('click', () => removerProduto(btn.dataset.cantinaRemover));
    });
  }, 100);

  let painelLateral;
  if (perfil === 'responsavel') {
    painelLateral = renderResponsavel(conta);
  } else if (perfil === 'aluno') {
    painelLateral = renderAluno(conta, produtosCache);
  } else if (podeGerenciar) {
    painelLateral = renderGerenciarProdutos(produtosCache);
  } else {
    painelLateral = '<div class="cantina-panel"><p class="cantina-muted">Cardápio da cantina.</p></div>';
  }

  return `
    <div class="cantina-page">
      <div class="cantina-hero">
        <div>
          <span class="cantina-kicker">Cantina</span>
          <h2>${podeGerenciar ? 'Cardápio e gestão da cantina' : 'Sistema de tickets e cardápio'}</h2>
          <p>${podeGerenciar
            ? 'Cadastre e atualize os produtos disponíveis na cantina. As alterações ficam visíveis para todos os alunos e responsáveis da escola.'
            : 'Responsáveis confirmam o pagamento de tickets para uso do aluno. A cantina no ATLAS funciona como cardápio e controle de tickets, sem venda direta de alimentos pelo sistema.'}</p>
        </div>
        <div class="cantina-legal">
          <i class="ph ph-shield-check"></i>
          <span>Pagamento apenas de ticket. Sem venda direta de alimento.</span>
        </div>
      </div>

      <div class="cantina-layout">
        <aside>${painelLateral}</aside>
        <main>${podeGerenciar ? `
          <div class="section-title" style="margin-bottom:12px">Cardápio atual (visão do aluno)</div>
          ${renderCardapio(produtosCache)}
        ` : renderCardapio(produtosCache)}</main>
      </div>
    </div>
  `;
}

function abrirModalProduto(produto = null) {
  document.getElementById('modal-cantina-titulo').textContent = produto ? 'Editar produto' : 'Novo produto';
  document.getElementById('cantina-produto-id').value = produto?.id || '';
  document.getElementById('cantina-produto-nome').value = produto?.nome || '';
  document.getElementById('cantina-produto-descricao').value = produto?.descricao || '';
  document.getElementById('cantina-produto-categoria').value = produto?.categoria || '';
  document.getElementById('cantina-produto-valor').value = produto?.valor ?? '';
  document.getElementById('cantina-produto-qtd').value = produto?.quantidade_disponivel ?? 0;
  document.getElementById('modal-cantina-produto')?.classList.add('open');
}

async function salvarProduto() {
  const id = document.getElementById('cantina-produto-id')?.value;
  const nome = document.getElementById('cantina-produto-nome')?.value?.trim();
  const descricao = document.getElementById('cantina-produto-descricao')?.value?.trim();
  const categoria = document.getElementById('cantina-produto-categoria')?.value?.trim();
  const valor = parseFloat(document.getElementById('cantina-produto-valor')?.value);
  const quantidade_disponivel = parseInt(document.getElementById('cantina-produto-qtd')?.value, 10);

  if (!nome) { alert('Informe o nome do produto.'); return; }
  if (!(valor > 0)) { alert('Informe um valor válido para o produto.'); return; }
  if (!(quantidade_disponivel >= 0)) { alert('Informe a quantidade disponível.'); return; }

  const body = { nome, descricao: descricao || null, categoria: categoria || null, valor, quantidade_disponivel };

  try {
    if (id) {
      await api.cantina.atualizarProduto(id, body);
    } else {
      await api.cantina.criarProduto(body);
    }
    document.getElementById('modal-cantina-produto')?.classList.remove('open');
    window.atlasNav?.('cantina', { forceRefresh: true });
  } catch (e) {
    alert(e.message);
  }
}

async function removerProduto(id) {
  if (!confirm('Remover este produto do cardápio da cantina?')) return;
  try {
    await api.cantina.removerProduto(id);
    window.atlasNav?.('cantina', { forceRefresh: true });
  } catch (e) {
    alert(e.message);
  }
}

window.addEventListener('atlas:page-loaded', (event) => {
  if (event.detail?.route !== 'cantina') return;

  document.getElementById('cantina-add-credit')?.addEventListener('click', () => {
    const aluno = cantinaContext?.responsavel_aluno_nome || document.getElementById('cantina-aluno')?.value?.trim() || 'Aluno vinculado';
    const valor = Number(document.getElementById('cantina-valor')?.value || 0);
    const metodo = document.getElementById('cantina-metodo')?.value;
    const comprovante = document.getElementById('cantina-comprovante')?.files?.[0];
    if (valor <= 0 || valor > 100) {
      alert('O pagamento deve ser entre R$ 1,00 e R$ 100,00.');
      return;
    }
    if (!metodo || !comprovante) {
      alert('Informe a forma de pagamento e envie o comprovante em PDF.');
      return;
    }
    const isPdf = comprovante.type === 'application/pdf' || comprovante.name.toLowerCase().endsWith('.pdf');
    if (!isPdf) {
      alert('O comprovante precisa ser um arquivo PDF.');
      return;
    }
    const metodoLabel = metodo === 'pix' ? 'Pix' : 'Cartão de débito';
    registrarMovimento({
      tipo: 'Pagamento confirmado',
      descricao: `Ticket pago para ${aluno} (${comprovante.name})`,
      valor,
      aluno,
      metodo: metodoLabel,
    });
    window.atlasNav?.('cantina');
  });

  document.getElementById('cantina-use-ticket')?.addEventListener('click', () => {
    const select = document.getElementById('cantina-ticket-item');
    const option = select?.selectedOptions?.[0];
    const valor = Number(option?.dataset?.valor || 0);
    if (!option || valor <= 0) return;
    registrarMovimento({
      tipo: 'Ticket emitido',
      descricao: option.value,
      valor: -valor,
      aluno: auth.getNome(),
    });
    window.atlasNav?.('cantina');
  });
});
