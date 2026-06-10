import { auth } from './auth.js';
import { api } from './api.js';

const STORAGE_KEY = 'atlas_cantina_v1';

const MENU_ITEMS = [
  { categoria: 'Cardapio semanal', nome: 'Esfiha de carne', dia: 'Segunda', valor: 8.00, destaque: true },
  { categoria: 'Cardapio semanal', nome: 'Esfiha de frango', dia: 'Terca', valor: 8.00, destaque: true },
  { categoria: 'Cardapio semanal', nome: 'Hamburgao com cheddar', dia: 'Quarta', valor: 8.00, destaque: true },
  { categoria: 'Cardapio semanal', nome: 'Salgado de presunto, queijo e catupiry', dia: 'Quinta', valor: 8.00, destaque: true },
  { categoria: 'Cardapio semanal', nome: 'Mini pizza', dia: 'Sexta', valor: 6.00, destaque: true },
  { categoria: 'Salgados e lanches', nome: 'Salgados', valor: 6.00 },
  { categoria: 'Salgados e lanches', nome: 'Pao de queijo', valor: 5.00 },
  { categoria: 'Salgados e lanches', nome: 'Batata chips', valor: 3.00 },
  { categoria: 'Doces', nome: 'Pacoca grande', valor: 3.00 },
  { categoria: 'Doces', nome: 'Pacoca pequena', valor: 2.00 },
  { categoria: 'Doces', nome: 'Gomet', valor: 3.00 },
  { categoria: 'Doces', nome: 'Moranguete', valor: 2.00 },
  { categoria: 'Bebidas', nome: 'Suco em garrafa', valor: 3.00 },
  { categoria: 'Bebidas', nome: 'Suco no copo', valor: 1.00 },
  { categoria: 'Salgados e lanches', nome: 'Chips', valor: 3.00 },
  { categoria: 'Doces', nome: 'Pipoca doce Tabonzinho', valor: 4.00 },
  { categoria: 'Doces', nome: 'Biscoito', valor: 2.50 },
  { categoria: 'Bebidas', nome: 'Toddynho', valor: 3.00 },
];

const moeda = (valor) => Number(valor || 0).toLocaleString('pt-BR', {
  style: 'currency',
  currency: 'BRL',
});

let cantinaContext = null;
let pixConfig = null;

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

function renderCardapio() {
  const grupos = MENU_ITEMS.reduce((acc, item) => {
    acc[item.categoria] = acc[item.categoria] || [];
    acc[item.categoria].push(item);
    return acc;
  }, {});

  return Object.entries(grupos).map(([categoria, itens]) => `
    <section class="cantina-menu-section">
      <div class="cantina-section-head">
        <h3>${categoria}</h3>
        <span>${itens.length} itens</span>
      </div>
      <div class="cantina-menu-grid">
        ${itens.map(item => `
          <article class="cantina-item ${item.destaque ? 'is-highlight' : ''}">
            <div>
              ${item.dia ? `<span class="cantina-day">${item.dia}</span>` : ''}
              <strong>${item.nome}</strong>
              <small>${item.destaque ? 'Salgado do dia conforme cartaz' : 'Item da tabela da cantina'}</small>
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
            <strong>${m.tipo}</strong>
            <span>${m.descricao}</span>
            ${m.metodo ? `<span>${m.metodo}</span>` : ''}
          </div>
          <b class="${m.valor >= 0 ? 'is-positive' : 'is-negative'}">${m.valor >= 0 ? '+' : ''}${moeda(m.valor)}</b>
        </div>
      `).join('')}
    </div>
  `;
}

function renderResponsavel(conta) {
  const pixChave = pixConfig?.pix_chave || '';
  return `
    <div class="cantina-panel">
      <div class="cantina-balance">
        <span>Saldo de tickets</span>
        <strong>${moeda(conta.saldo)}</strong>
        <small>${conta.aluno || 'Aluno vinculado'}</small>
      </div>
      <div class="cantina-form">
        <div class="field">
          <label for="cantina-aluno">Aluno</label>
          <input id="cantina-aluno" value="${conta.aluno || 'Aluno vinculado'}" readonly aria-readonly="true">
        </div>
        <div class="field">
          <label for="cantina-valor">Pagamento do ticket</label>
          <input id="cantina-valor" type="number" min="1" max="100" step="0.50" value="10">
        </div>
        <div class="field">
          <label for="cantina-metodo">Forma de pagamento</label>
          <select id="cantina-metodo">
            <option value="pix" ${pixChave ? '' : 'disabled'}>Pix${pixChave ? '' : ' indisponivel'}</option>
            <option value="debito">Cartao de debito</option>
          </select>
        </div>
        <div id="cantina-pix-box" style="${pixChave ? '' : 'display:none'}">
          <div style="display:grid;grid-template-columns:88px 1fr;gap:12px;align-items:center;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--bg)">
            <div style="width:88px;height:88px;background:
              linear-gradient(90deg,#111 10px,transparent 10px 18px,#111 18px 28px,transparent 28px 38px,#111 38px 48px,transparent 48px 58px,#111 58px 68px,transparent 68px),
              linear-gradient(#111 10px,transparent 10px 18px,#111 18px 28px,transparent 28px 38px,#111 38px 48px,transparent 48px 58px,#111 58px 68px,transparent 68px);
              background-size:44px 44px;border:8px solid #fff;box-shadow:inset 0 0 0 2px #111"></div>
            <div>
              <strong>PIX da escola</strong>
              <small style="display:block;color:var(--text-light);word-break:break-all">${pixChave}</small>
            </div>
          </div>
        </div>
        <div class="field">
          <label for="cantina-comprovante">Comprovante / identificacao</label>
          <input id="cantina-comprovante" type="file" accept="application/pdf,.pdf">
          <small class="field-hint">Envie o comprovante em PDF.</small>
        </div>
        <button class="btn btn-primary" id="cantina-add-credit" type="button">
          <i class="ph ph-ticket"></i> Confirmar pagamento
        </button>
      </div>
      <p class="cantina-note">O responsavel deve pagar o ticket por Pix ou cartao de debito. Depois da confirmacao, o valor vira saldo para emissao de tickets pelo aluno.</p>
      ${renderHistorico(conta)}
    </div>
  `;
}

function renderAluno(conta) {
  const opcoes = MENU_ITEMS.filter(i => i.valor <= Number(conta.saldo || 0));

  return `
    <div class="cantina-panel">
      <div class="cantina-balance">
          <span>Saldo de tickets</span>
        <strong>${moeda(conta.saldo)}</strong>
        <small>${conta.aluno || auth.getNome()}</small>
      </div>
      <div class="cantina-form">
        <div class="field">
          <label for="cantina-ticket-item">Gerar ticket para retirada</label>
          <select id="cantina-ticket-item" ${opcoes.length ? '' : 'disabled'}>
            ${opcoes.length
              ? opcoes.map(i => `<option value="${i.nome}" data-valor="${i.valor}">${i.nome} - ${moeda(i.valor)}</option>`).join('')
              : '<option>Saldo insuficiente</option>'}
          </select>
        </div>
        <button class="btn btn-success" id="cantina-use-ticket" type="button" ${opcoes.length ? '' : 'disabled'}>
          <i class="ph ph-receipt"></i> Emitir ticket
        </button>
      </div>
      <p class="cantina-note">O aluno so emite ticket quando houver saldo pago pelo responsavel. Esta tela nao realiza compra de alimento nem pagamento na cantina.</p>
      ${renderHistorico(conta)}
    </div>
  `;
}

export async function renderCantina() {
  try { cantinaContext = await api.auth.me(); } catch { cantinaContext = null; }
  try { pixConfig = await api.cantina.pix(); } catch { pixConfig = null; }
  const state = loadState();
  const conta = getConta(state);
  saveState(state);
  const perfil = auth.getPerfil();

  return `
    <div class="cantina-page">
      <div class="cantina-hero">
        <div>
          <span class="cantina-kicker">Cantina do Colegio Adaile</span>
          <h2>Sistema de tickets e cardapio</h2>
          <p>Responsaveis confirmam o pagamento de tickets para uso do aluno. A cantina no ATLAS funciona como cardapio e controle de tickets, sem venda direta de alimentos pelo sistema.</p>
        </div>
        <div class="cantina-legal">
          <i class="ph ph-shield-check"></i>
          <span>Pagamento apenas de ticket. Sem venda direta de alimento.</span>
        </div>
      </div>

      <div class="cantina-layout">
        <aside>
          ${perfil === 'responsavel' ? renderResponsavel(conta) : renderAluno(conta)}
        </aside>
        <main>
          ${renderCardapio()}
        </main>
      </div>
    </div>
  `;
}

window.addEventListener('atlas:page-loaded', (event) => {
  if (event.detail?.route !== 'cantina') return;

  document.getElementById('cantina-add-credit')?.addEventListener('click', async () => {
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
    if (metodo === 'pix' && !pixConfig?.pix_chave) {
      alert('A escola ainda nao configurou a chave PIX da cantina.');
      return;
    }
    const metodoLabel = metodo === 'pix' ? 'Pix' : 'Cartao de debito';
    try {
      await api.cantina.registrarTransacao({ aluno, valor, metodo });
    } catch {}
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
