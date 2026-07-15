import { api } from './api.js';
import { auth } from './auth.js';

// Cardapio + checkout manual via Pix para alunos/responsaveis.
// Fluxo: o comprador monta o carrinho, confirma o pedido (fica "pendente"),
// paga a chave Pix da escola por fora do sistema (transferencia manual) e
// espera um coordenador/diretor confirmar o recebimento em /cantina/pedidos/{id}/confirmar.
// Nao ha integracao com gateway de pagamento - a confirmacao e sempre humana.

const ROUTE = 'cantina-checkout';

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

const moeda = (valor) => Number(valor || 0).toLocaleString('pt-BR', {
  style: 'currency',
  currency: 'BRL',
});

const PIX_TYPE_LABELS = {
  cpf: 'CPF',
  cnpj: 'CNPJ',
  email: 'E-mail',
  telefone: 'Telefone',
  aleatoria: 'Chave aleatoria',
};

const STATUS_LABELS = {
  pendente: 'Aguardando confirmacao',
  pago_confirmado: 'Pagamento confirmado',
  cancelado: 'Cancelado',
};

let produtosCache = [];
let pedidosCache = [];
let pixKeyCache = null;
// carrinho: Map<produto_id, quantidade>
let carrinho = new Map();

function resetCarrinho() {
  carrinho = new Map();
}

function totalCarrinho() {
  let total = 0;
  for (const [produtoId, qtd] of carrinho.entries()) {
    const produto = produtosCache.find(p => p.id === produtoId);
    if (produto) total += Number(produto.valor) * qtd;
  }
  return total;
}

function renderPixCard() {
  if (!pixKeyCache?.pix_key) {
    return `
      <div class="cantina-panel">
        <h3>Pagamento via Pix</h3>
        <p class="cantina-muted">A escola ainda nao cadastrou uma chave Pix para a cantina. Fale com a coordenacao.</p>
      </div>
    `;
  }
  const tipoLabel = PIX_TYPE_LABELS[pixKeyCache.pix_key_type] || pixKeyCache.pix_key_type || '';
  return `
    <div class="cantina-panel">
      <h3>Pagamento via Pix</h3>
      <p class="cantina-muted">Pague o valor do pedido usando a chave Pix abaixo. Depois de pagar, aguarde a confirmacao da coordenacao/direcao.</p>
      <div class="field">
        <label>${esc(tipoLabel)}</label>
        <div style="display:flex;gap:8px;align-items:center">
          <input id="cc-pix-key-value" type="text" value="${esc(pixKeyCache.pix_key)}" readonly aria-readonly="true" style="flex:1">
          <button class="btn btn-secondary btn-sm" id="cc-copy-pix" type="button">Copiar</button>
        </div>
      </div>
    </div>
  `;
}

function renderCardapio() {
  if (!produtosCache.length) {
    return '<p class="cantina-muted">Nenhum produto disponivel no momento.</p>';
  }
  const grupos = produtosCache.reduce((acc, item) => {
    const categoria = item.categoria || 'Outros';
    acc[categoria] = acc[categoria] || [];
    acc[categoria].push(item);
    return acc;
  }, {});

  return Object.entries(grupos).map(([categoria, itens]) => `
    <section class="cantina-menu-section">
      <div class="cantina-section-head">
        <h3>${esc(categoria)}</h3>
      </div>
      <div class="cantina-menu-grid">
        ${itens.map(item => {
          const esgotado = Number(item.quantidade_disponivel) <= 0;
          const qtdNoCarrinho = carrinho.get(item.id) || 0;
          return `
            <article class="cantina-item">
              <div>
                <strong>${esc(item.nome)}</strong>
                ${item.descricao ? `<small>${esc(item.descricao)}</small>` : ''}
                ${esgotado ? '<small style="color:var(--danger,#c0392b)">Esgotado</small>' : ''}
              </div>
              <div style="display:flex;align-items:center;gap:8px">
                <b>${moeda(item.valor)}</b>
                ${esgotado ? '' : `
                  <div style="display:flex;align-items:center;gap:6px">
                    <button class="btn btn-sm btn-secondary" data-cc-dec="${item.id}" type="button">-</button>
                    <span data-cc-qtd="${item.id}">${qtdNoCarrinho}</span>
                    <button class="btn btn-sm btn-secondary" data-cc-inc="${item.id}" type="button">+</button>
                  </div>
                `}
              </div>
            </article>
          `;
        }).join('')}
      </div>
    </section>
  `).join('');
}

function renderCarrinho() {
  const itensCarrinho = Array.from(carrinho.entries())
    .map(([produtoId, qtd]) => ({ produto: produtosCache.find(p => p.id === produtoId), qtd }))
    .filter(i => i.produto && i.qtd > 0);

  if (!itensCarrinho.length) {
    return `
      <div class="cantina-panel">
        <h3>Seu pedido</h3>
        <p class="cantina-muted">Adicione itens do cardapio para montar o pedido.</p>
      </div>
    `;
  }

  return `
    <div class="cantina-panel">
      <h3>Seu pedido</h3>
      <div class="cantina-history">
        ${itensCarrinho.map(({ produto, qtd }) => `
          <div class="cantina-history-row">
            <div>
              <strong>${esc(produto.nome)}</strong>
              <span>${qtd} x ${moeda(produto.valor)}</span>
            </div>
            <b>${moeda(produto.valor * qtd)}</b>
          </div>
        `).join('')}
      </div>
      <div class="cantina-balance" style="margin-top:12px">
        <span>Total</span>
        <strong>${moeda(totalCarrinho())}</strong>
      </div>
      <button class="btn btn-primary" id="cc-fazer-pedido" type="button" style="margin-top:12px;width:100%">
        Confirmar pedido
      </button>
      <p class="cantina-note">Ao confirmar, o pedido fica "aguardando confirmacao" ate voce pagar a chave Pix acima e a escola confirmar o recebimento.</p>
    </div>
  `;
}

function podeConfirmarPedidos() {
  const perfil = auth.user?.perfil;
  return perfil === 'coordenador' || perfil === 'diretor';
}

function renderMeusPedidos() {
  const staff = podeConfirmarPedidos();
  const titulo = staff ? 'Pedidos da cantina' : 'Meus pedidos';
  if (!pedidosCache.length) {
    return `
      <div class="cantina-panel">
        <h3>${esc(titulo)}</h3>
        <p class="cantina-muted">${staff ? 'Nenhum pedido registrado ainda.' : 'Voce ainda nao fez nenhum pedido.'}</p>
      </div>
    `;
  }
  return `
    <div class="cantina-panel">
      <h3>${esc(titulo)}</h3>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Itens</th><th>Total</th><th>Status</th>${staff ? '<th>Ação</th>' : ''}</tr></thead>
          <tbody>
            ${pedidosCache.map(p => `
              <tr>
                <td>${(p.itens || []).map(i => `${i.quantidade}x ${esc(i.nome)}`).join(', ')}</td>
                <td>${moeda(p.valor_total)}</td>
                <td>${esc(STATUS_LABELS[p.status] || p.status)}</td>
                ${staff ? `<td>${p.status === 'pendente' ? `<button class="btn btn-primary btn-sm" data-cc-confirmar="${p.id}" type="button">Confirmar pagamento</button>` : '-'}</td>` : ''}
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

export async function renderCantinaCheckout() {
  try { produtosCache = await api.cantina.produtos({ apenas_disponiveis: false }); } catch { produtosCache = []; }
  try { pixKeyCache = await api.cantina.pixKey(); } catch { pixKeyCache = null; }
  try { pedidosCache = await api.cantina.pedidos(); } catch { pedidosCache = []; }

  setTimeout(bindEvents, 0);

  return `
    <div class="cantina-page">
      <div class="cantina-hero">
        <div>
          <span class="cantina-kicker">Cantina</span>
          <h2>Fazer pedido</h2>
          <p>Escolha os itens, confirme o pedido e pague via Pix. A confirmacao do pagamento e feita manualmente pela coordenacao/direcao da escola.</p>
        </div>
      </div>

      <div class="cantina-layout">
        <aside>
          ${renderPixCard()}
          ${renderCarrinho()}
        </aside>
        <main>
          ${renderCardapio()}
          ${renderMeusPedidos()}
        </main>
      </div>
    </div>
  `;
}

function refresh() {
  window.atlasNav?.(ROUTE, { forceRefresh: true });
}

function bindEvents() {
  document.getElementById('cc-copy-pix')?.addEventListener('click', async () => {
    const input = document.getElementById('cc-pix-key-value');
    if (!input) return;
    try {
      await navigator.clipboard.writeText(input.value);
    } catch {
      input.select();
      document.execCommand?.('copy');
    }
  });

  document.querySelectorAll('[data-cc-inc]').forEach(btn => {
    btn.addEventListener('click', () => {
      const id = Number(btn.dataset.ccInc);
      const produto = produtosCache.find(p => p.id === id);
      const atual = carrinho.get(id) || 0;
      const limite = produto ? Number(produto.quantidade_disponivel) : 0;
      if (limite && atual >= limite) return;
      carrinho.set(id, atual + 1);
      refresh();
    });
  });

  document.querySelectorAll('[data-cc-dec]').forEach(btn => {
    btn.addEventListener('click', () => {
      const id = Number(btn.dataset.ccDec);
      const atual = carrinho.get(id) || 0;
      if (atual <= 1) {
        carrinho.delete(id);
      } else {
        carrinho.set(id, atual - 1);
      }
      refresh();
    });
  });

  document.querySelectorAll('[data-cc-confirmar]').forEach(btn => {
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        await api.cantina.confirmarPedido(btn.dataset.ccConfirmar);
        refresh();
      } catch (e) {
        alert(e.message);
        btn.disabled = false;
      }
    });
  });

  document.getElementById('cc-fazer-pedido')?.addEventListener('click', async () => {
    const itens = Array.from(carrinho.entries())
      .filter(([, qtd]) => qtd > 0)
      .map(([produto_id, quantidade]) => ({ produto_id, quantidade }));
    if (!itens.length) return;
    try {
      await api.cantina.criarPedido(itens);
      resetCarrinho();
      refresh();
    } catch (e) {
      alert(e.message);
    }
  });
}

window.addEventListener('atlas:page-loaded', (event) => {
  if (event.detail?.route !== ROUTE) return;
  bindEvents();
});
