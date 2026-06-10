// ── Rede Wi-Fi ────────────────────────────────────────────────────────────────
import { api } from './api.js';
import { auth } from './auth.js';

export function renderWifi() {
  return `
    <div class="section-title">Como conectar?</div>
    <div class="info-content">
      <p><strong>Como conectar ao Wi-Fi das escolas estaduais do Paraná</strong></p>
      <p>A rede Wi-Fi disponibilizada pela Secretaria da Educação do Paraná pode ser acessada por alunos e servidores utilizando as credenciais fornecidas pela própria SEED.</p>
      <p><strong>Passo a passo:</strong></p>
      <ol>
        <li>Abra as configurações de Wi-Fi do seu celular, tablet ou computador.</li>
        <li>Procure pela rede disponibilizada pela escola. O nome pode variar de acordo com a unidade, mas geralmente será informado pela equipe pedagógica ou pelos professores.</li>
        <li>Selecione a rede e aguarde a tela de autenticação.</li>
        <li>Insira seu usuário e senha institucional da SEED. Em muitos casos, os alunos utilizam os mesmos dados de acesso das plataformas educacionais do Paraná.</li>
        <li>Após a autenticação, aceite os termos de uso, caso sejam exibidos.</li>
        <li>Aguarde a confirmação da conexão. Quando o processo for concluído, o dispositivo terá acesso à internet conforme as políticas da rede escolar.</li>
      </ol>
      <p><strong>Caso ocorram problemas de acesso:</strong></p>
      <ul>
        <li>Verifique se o usuário e a senha estão corretos.</li>
        <li>Reinicie o Wi-Fi do dispositivo.</li>
        <li>Esqueça a rede e tente conectar novamente.</li>
        <li>Procure a equipe da escola para confirmar suas credenciais.</li>
        <li>Caso o problema persista, entre em contato com o suporte da SEED.</li>
      </ul>
      <p><strong>Importante:</strong> O acesso à rede escolar está sujeito às regras de uso da Secretaria da Educação e pode possuir restrições de conteúdo e horários de utilização.</p>
    </div>`;
}

// ── E-Mail ────────────────────────────────────────────────────────────────────
export function renderEmail() {
  return `
    <div class="section-title">E-MAIL INSTITUCIONAL</div>
    <div class="info-content">
      <p><strong>Acesso ao e-mail institucional da SEED-PR</strong></p>
      <p>Todos os alunos e servidores das escolas estaduais do Paraná possuem acesso ao e-mail institucional fornecido pela Secretaria da Educação.</p>
      <div style="display:flex;flex-wrap:wrap;gap:12px;margin:16px 0">
        <a href="https://mail.google.com" target="_blank" class="btn btn-primary" style="text-decoration:none;color:#fff;background:#1A3557">
          📧 Acessar Gmail Institucional
        </a>
        <a href="https://outlook.office.com" target="_blank" class="btn btn-secondary" style="text-decoration:none">
          📨 Acessar Outlook
        </a>
      </div>
      <p><strong>Formato do e-mail:</strong></p>
      <ul>
        <li>Alunos: <code style="background:#f1f5f9;padding:2px 6px;border-radius:4px">ra.numero@escola.pr.gov.br</code></li>
        <li>Professores: <code style="background:#f1f5f9;padding:2px 6px;border-radius:4px">nome.sobrenome@escola.pr.gov.br</code></li>
      </ul>
      <p style="margin-top:16px;color:var(--text-light);font-size:13px">
        Dificuldades com acesso? Entre em contato com o suporte:
        <a href="mailto:cgs.seed@seed.pr.gov.br">cgs.seed@seed.pr.gov.br</a>
      </p>
    </div>`;
}

// ── Contatos ──────────────────────────────────────────────────────────────────
export function renderContatos() {
  return `
    <div class="section-title">CONTATOS</div>
    <div class="contact-grid" style="margin-bottom:24px">
      <div class="contact-item">
        <strong>Ouvidoria da Educação:</strong>
        ouvidoria.seed@educacao.pr.gov.br
      </div>
      <div class="contact-item">
        <strong>Secretaria da escola:</strong>
        nomedaescola@gmail.com
      </div>
      <div class="contact-item">
        <strong>Suporte dos sistemas da SEED:</strong>
        cgs.seed@seed.pr.gov.br
      </div>
      <div class="contact-item">
        <strong>Coordenação pedagógica:</strong>
        nomedaescola@gmail.com
      </div>
      <div class="contact-item">
        <strong>Atendimento geral da Paraná Educação:</strong>
        atendimento@preduc.pr.gov.br
      </div>
      <div class="contact-item">
        <strong>NRE (Núcleo Regional de Educação):</strong>
        nre.regional@seed.pr.gov.br
      </div>
    </div>
    <div style="text-align:center;padding:16px 0;border-top:1px solid #e2e8f0">
      <span style="font-size:15px;font-weight:700">Precisa de outro contato? </span>
      <a href="https://www.educacao.pr.gov.br" target="_blank" style="color:var(--primary-light);font-weight:700;font-size:15px">Clique aqui</a>
    </div>`;
}

// ── Manual do Usuario ─────────────────────────────────────────────────────────
export function renderRedesSociais() {
  const links = auth.getSocialLinks() || {};
  const redes = [
    { key: 'instagram', label: 'Instagram', icon: 'instagram-logo', color: '#C13584' },
    { key: 'facebook', label: 'Facebook', icon: 'facebook-logo', color: '#1877F2' },
    { key: 'tiktok', label: 'TikTok', icon: 'tiktok-logo', color: '#111827' },
    { key: 'whatsapp', label: 'WhatsApp', icon: 'whatsapp-logo', color: '#22C55E' },
  ];
  const ativas = redes.filter(rede => links[rede.key]);

  return `
    <div class="section-title">REDES SOCIAIS</div>
    <div class="info-content" style="display:grid;gap:18px">
      <section style="background:linear-gradient(135deg,#eef4ff 0%,#f8fbff 100%);border:1px solid #d7e3f4;border-radius:18px;padding:22px">
        <h2 style="margin:0 0 8px;font-size:28px;color:var(--text)">Canais oficiais da escola</h2>
        <p style="margin:0;color:var(--text-light);line-height:1.7">Acesse os links configurados pela administracao para acompanhar avisos, noticias e comunicados da escola.</p>
      </section>
      ${ativas.length ? `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px">
          ${ativas.map(rede => `
            <a href="${links[rede.key]}" target="_blank" rel="noopener noreferrer"
              style="text-decoration:none;background:#fff;border:1px solid #e2e8f0;border-radius:18px;padding:18px;display:flex;align-items:center;gap:14px;box-shadow:0 4px 18px rgba(15,23,42,.06)">
              <div style="width:52px;height:52px;border-radius:16px;background:${rede.color};color:#fff;display:flex;align-items:center;justify-content:center;font-size:24px">
                <i class="ph ph-${rede.icon}"></i>
              </div>
              <div>
                <strong style="display:block;color:var(--text);font-size:17px">${rede.label}</strong>
                <span style="color:var(--text-light);font-size:13px">Abrir canal oficial</span>
              </div>
            </a>
          `).join('')}
        </div>
      ` : `
        <div class="contact-item">Nenhuma rede social foi configurada para esta escola no momento.</div>
      `}
    </div>`;
}

export function renderManual() {
  const acessos = [
    { icon: 'bell', titulo: 'Avisos e comunicados', texto: 'Leia recados da escola, avisos da turma e informacoes importantes enviadas pela equipe.' },
    { icon: 'check-square', titulo: 'Frequencia', texto: 'Consulte presencas, faltas e acompanhe justificativas conforme o seu perfil.' },
    { icon: 'notebook', titulo: 'Notas e tarefas', texto: 'Veja notas, acompanhe entregas e mantenha a rotina academica organizada.' },
    { icon: 'calendar', titulo: 'Calendario', texto: 'Confira eventos, provas, reunioes, datas letivas e cronogramas.' },
    { icon: 'books', titulo: 'Biblioteca e documentos', texto: 'Acesse emprestimos, materiais institucionais e arquivos escolares.' },
    { icon: 'robot', titulo: 'ATLAS AI e recursos', texto: 'Use o assistente do sistema e outros servicos complementares da plataforma.' },
  ];

  const perfis = [
    { nome: 'Aluno', desc: 'Consulta notas, tarefas, mural, frequencia, calendario, ranking, saude e recursos escolares.' },
    { nome: 'Responsavel', desc: 'Acompanha o desempenho do estudante, justificativas, reunioes, comunicados e documentos.' },
    { nome: 'Professor', desc: 'Registra frequencia, lanca notas, publica tarefas, usa diario, mural, laboratorios e reunioes.' },
    { nome: 'Coordenacao e direcao', desc: 'Gerenciam turmas, documentos, justificativas, cronogramas, analytics e acompanhamento escolar.' },
  ];

  const passos = [
    'Entre com seu e-mail institucional e sua senha do ATLAS.',
    'Use o menu lateral para abrir os modulos disponiveis no seu perfil.',
    'No topo da tela, acompanhe notificacoes, perfil e configuracoes.',
    'Dentro de cada area, utilize os botoes de acao para consultar, cadastrar, editar ou enviar informacoes.',
  ];

  return `
    <div class="section-title">MANUAL DO USUARIO</div>
    <div class="info-content" style="display:grid;gap:18px">
      <section style="background:linear-gradient(135deg,#eef4ff 0%,#f8fbff 100%);border:1px solid #d7e3f4;border-radius:18px;padding:22px">
        <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px">
          <div style="max-width:760px">
            <p style="margin:0 0 8px;font-size:12px;letter-spacing:.08em;font-weight:800;color:var(--primary);text-transform:uppercase">Guia geral da plataforma</p>
            <h2 style="margin:0 0 10px;font-size:30px;color:var(--text)">Como usar o ATLAS no dia a dia</h2>
            <p style="margin:0;color:var(--text-light);line-height:1.7">Este manual explica as principais areas do sistema, o fluxo basico de uso e onde encontrar cada funcionalidade. O objetivo e facilitar a navegacao para alunos, responsaveis, professores e equipe gestora.</p>
          </div>
          <div style="display:grid;gap:8px;min-width:220px">
            <button class="btn btn-primary" type="button" onclick="window.atlasNav && window.atlasNav('avisos')">
              <i class="ph ph-house"></i> Ir para a pagina inicial
            </button>
            <button class="btn btn-secondary" type="button" onclick="window.atlasNav && window.atlasNav('sobre')">
              <i class="ph ph-info"></i> Conhecer o ATLAS
            </button>
          </div>
        </div>
      </section>

      <section>
        <h3 style="margin:0 0 12px;color:var(--text)">Primeiros passos</h3>
        <div class="contact-grid">
          ${passos.map((passo, index) => `
            <div class="contact-item" style="display:flex;gap:12px;align-items:flex-start">
              <div style="min-width:32px;height:32px;border-radius:50%;background:var(--primary);color:#fff;font-weight:800;display:flex;align-items:center;justify-content:center">${index + 1}</div>
              <div style="line-height:1.6">${passo}</div>
            </div>
          `).join('')}
        </div>
      </section>

      <section>
        <h3 style="margin:0 0 12px;color:var(--text)">O que voce encontra no sistema</h3>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px">
          ${acessos.map(item => `
            <div style="background:var(--bg-card);border:1px solid #e2e8f0;border-radius:16px;padding:18px;box-shadow:0 2px 10px rgba(15,23,42,.05)">
              <div style="width:44px;height:44px;border-radius:12px;background:#eaf1fb;color:var(--primary);display:flex;align-items:center;justify-content:center;font-size:22px;margin-bottom:12px">
                <i class="ph ph-${item.icon}"></i>
              </div>
              <strong style="display:block;font-size:16px;color:var(--text);margin-bottom:8px">${item.titulo}</strong>
              <span style="color:var(--text-light);line-height:1.6">${item.texto}</span>
            </div>
          `).join('')}
        </div>
      </section>

      <section>
        <h3 style="margin:0 0 12px;color:var(--text)">Funcionalidades por perfil</h3>
        <div style="display:grid;gap:12px">
          ${perfis.map(perfil => `
            <div class="aviso-card" style="margin:0">
              <div class="aviso-title">${perfil.nome}</div>
              <div class="aviso-body">${perfil.desc}</div>
            </div>
          `).join('')}
        </div>
      </section>

      <section>
        <h3 style="margin:0 0 12px;color:var(--text)">Orientacoes de uso</h3>
        <div class="contact-grid">
          <div class="contact-item"><strong>Mantenha seus dados atualizados:</strong><br>Revise informacoes pessoais, documentos e vinculos para evitar falhas em comunicacao e acesso.</div>
          <div class="contact-item"><strong>Acompanhe as notificacoes:</strong><br>O sino e a caixa de entrada ajudam a nao perder avisos, reunioes, prazos e mudancas na rotina escolar.</div>
          <div class="contact-item"><strong>Use cada modulo conforme seu perfil:</strong><br>Algumas areas aparecem apenas para determinados usuarios, como diario, analytics e administracao.</div>
          <div class="contact-item"><strong>Saia com seguranca:</strong><br>Ao usar dispositivos compartilhados, finalize a sessao no menu lateral para proteger os dados da conta.</div>
        </div>
      </section>

      <section style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:16px;padding:20px">
        <h3 style="margin:0 0 10px;color:var(--text)">Se precisar de ajuda</h3>
        <p style="margin:0 0 12px;color:var(--text-light);line-height:1.7">Se alguma informacao nao aparecer corretamente, confirme se voce entrou com o perfil certo e tente acessar novamente a area desejada. Em caso de duvidas operacionais, consulte a pagina de contatos ou fale com a secretaria, coordenacao ou suporte tecnico da escola.</p>
        <div style="display:flex;flex-wrap:wrap;gap:10px">
          <button class="btn btn-secondary" type="button" onclick="window.atlasNav && window.atlasNav('contatos')">
            <i class="ph ph-phone"></i> Abrir contatos
          </button>
          <button class="btn btn-secondary" type="button" onclick="window.atlasNav && window.atlasNav('funcoes')">
            <i class="ph ph-squares-four"></i> Ver recursos do ATLAS
          </button>
        </div>
      </section>
    </div>`;
}

// ── Sobre ─────────────────────────────────────────────────────────────────────
export function renderSobre() {
  const equipe = [
    { inicial: 'L', nome: 'Lucas Dantas', papel: 'Ajudante Geral', cor: '#2E6DA4' },
    { inicial: 'G', nome: 'Gabriel Silva', papel: 'Design Geral', cor: '#2E6DA4' },
    { inicial: 'A', nome: 'Arthur Satoshi', papel: 'QA / Front-End', cor: '#2E6DA4' },
    { inicial: 'E', nome: 'Elias Gabriel', papel: 'Full-Stack', cor: '#2E6DA4' },
    { inicial: 'J', nome: 'João Maccagnan', papel: 'Full-Stack', cor: '#2E6DA4' },
    { inicial: 'J', nome: 'Júlio Resende', papel: 'Orientador', cor: '#e67e22' },
  ];

  return `
    <div class="section-title">SOBRE O ATLAS</div>
    <div class="info-content" style="margin-bottom:24px">
      <p>O <strong>ATLAS</strong> (Ambiente Tecnológico de Logística Acadêmica e Serviços) é uma plataforma escolar completa desenvolvida para centralizar toda a gestão educacional em um único ambiente moderno, intuitivo e acessível.</p>
      <p>Ele conecta aluno, responsável, professor, coordenação e direção em fluxos do dia a dia: avisos, notas, presença, justificativas, calendário, biblioteca, cantina, reservas de espaços e comunicação escolar.</p>
      <p>O objetivo é reduzir informação espalhada, dar mais visibilidade para a rotina da escola e manter cada perfil vendo apenas o que precisa para agir com rapidez.</p>
      <p style="margin-top:8px">Versão <strong>2.0</strong> — ${new Date().getFullYear()}</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:12px">
        <span class="badge badge-blue">PWA</span>
        <span class="badge badge-blue">FastAPI</span>
        <span class="badge badge-blue">SQLite</span>
        <span class="badge badge-green">WCAG 2.1 AA</span>
        <span class="badge badge-green">VLibras</span>
      </div>
    </div>

    <div class="section-title">EQUIPE</div>
    <div style="display:flex;flex-wrap:wrap;gap:14px;margin-top:8px">
      ${equipe.map(m => `
        <div style="background:var(--bg-card);border-radius:14px;padding:20px 16px;width:150px;text-align:center;box-shadow:0 2px 8px rgba(0,0,0,.08)">
          <div style="width:52px;height:52px;border-radius:50%;background:${m.cor};color:#fff;font-size:22px;font-weight:800;display:flex;align-items:center;justify-content:center;margin:0 auto 10px">${m.inicial}</div>
          <div style="font-weight:700;font-size:14px;color:var(--text)">${m.nome}</div>
          <div style="font-size:12px;color:var(--text-light);margin-top:2px">${m.papel}</div>
        </div>`).join('')}
    </div>`;
}

// ── Notícias ──────────────────────────────────────────────────────────────────
export function renderNoticias() {
  return `
    <div class="section-title">NOTÍCIAS</div>
    <div class="info-content">
      <p style="color:var(--text-light);font-size:13px;margin-bottom:16px">Últimas notícias da Secretaria da Educação do Paraná</p>
      ${[
        { titulo: 'SEED lança novo portal educacional', data: '03/06/2026', resumo: 'A Secretaria da Educação disponibilizou novas ferramentas digitais para professores e alunos.' },
        { titulo: 'Rematrícula 2027: prazo encerra em junho', data: '01/06/2026', resumo: 'Alunos devem realizar a rematrícula para o ano letivo 2027 até 30 de junho de 2026.' },
        { titulo: 'Resultado do ENEM 2025 disponível', data: '28/05/2026', resumo: 'Os resultados do Exame Nacional do Ensino Médio 2025 já estão disponíveis no site do INEP.' },
      ].map(n => `
        <div class="aviso-card">
          <div class="aviso-title">${n.titulo}</div>
          <div class="aviso-meta">${n.data}</div>
          <div class="aviso-body">${n.resumo}</div>
        </div>`).join('')}
    </div>`;
}

// ── Funções ───────────────────────────────────────────────────────────────────
function renderFuncoesOld() {
  const funcs = [
    { icon: 'notebook',       label: 'Lançar Notas',   route: 'notas' },
    { icon: 'check-square',   label: 'Frequência',     route: 'frequencia' },
    { icon: 'chat-circle',    label: 'Chat da Turma',  route: 'chat' },
    { icon: 'books',          label: 'Biblioteca',     route: 'biblioteca' },
    { icon: 'calendar',       label: 'Calendário',     route: 'calendario' },
    { icon: 'trophy',         label: 'Ranking',        route: 'ranking' },
    { icon: 'robot',          label: 'ATLAS AI',       route: 'atlas-ai' },
    { icon: 'flask',          label: 'Laboratórios',   route: 'laboratorios' },
  ];
  return `
    <div class="section-title">FUNÇÕES DO ATLAS</div>
    <div class="dash-grid">
      ${funcs.map(f => `
        <div class="dash-card" style="cursor:pointer" onclick="window.atlasNav && window.atlasNav('${f.route}')">
          <i class="ph ph-${f.icon}" style="font-size:28px;color:var(--primary)"></i>
          <div class="dc-label" style="color:#1e293b;font-weight:600">${f.label}</div>
        </div>`).join('')}
    </div>`;
}

// ── Plataformas ───────────────────────────────────────────────────────────────
export function renderFuncoes() {
  const drawers = [
    {
      icon: 'books',
      label: 'Biblioteca',
      route: 'biblioteca',
      desc: 'Gestao do acervo escolar, emprestimos e devolucoes.',
      itens: ['Catalogo de livros', 'Emprestar livros', 'Quantidade de livros', 'Devolucao'],
    },
    {
      icon: 'storefront',
      label: 'Cantina',
      route: 'cantina',
      desc: 'Cardapio e controle de tickets pagos pelo responsavel.',
      itens: ['Cardapio da cantina', 'Pagamento de tickets', 'Saldo do aluno', 'Historico de tickets'],
    },
  ];
  const atalhos = [
    { icon: 'notebook',       label: 'Lancar Notas',   route: 'notas' },
    { icon: 'check-square',   label: 'Frequencia',     route: 'frequencia' },
    { icon: 'chat-circle',    label: 'Chat da Turma',  route: 'chat' },
    { icon: 'calendar',       label: 'Calendario',     route: 'calendario' },
    { icon: 'trophy',         label: 'Ranking',        route: 'ranking' },
    { icon: 'robot',          label: 'ATLAS AI',       route: 'atlas-ai' },
    { icon: 'flask',          label: 'Laboratorios',   route: 'laboratorios' },
  ];

  return `
    <div class="section-title">FUNCOES DO ATLAS</div>
    <div class="func-drawers">
      ${drawers.map((f, index) => `
        <details class="func-drawer" ${index === 0 ? 'open' : ''}>
          <summary>
            <span class="func-drawer-icon"><i class="ph ph-${f.icon}"></i></span>
            <span>
              <strong>${f.label}</strong>
              <small>${f.desc}</small>
            </span>
            <i class="ph ph-caret-down func-drawer-arrow"></i>
          </summary>
          <div class="func-drawer-body">
            <div class="func-feature-grid">
              ${f.itens.map(item => `
                <div class="func-feature">
                  <i class="ph ph-check-circle"></i>
                  <span>${item}</span>
                </div>
              `).join('')}
            </div>
            <button class="btn btn-primary" type="button" onclick="window.atlasNav && window.atlasNav('${f.route}')">
              <i class="ph ph-arrow-right"></i> Abrir ${f.label}
            </button>
          </div>
        </details>
      `).join('')}
    </div>

    <div class="section-title" style="margin-top:22px">OUTRAS FUNCOES</div>
    <div class="dash-grid">
      ${atalhos.map(f => `
        <div class="dash-card" style="cursor:pointer" onclick="window.atlasNav && window.atlasNav('${f.route}')">
          <i class="ph ph-${f.icon}" style="font-size:28px;color:var(--primary)"></i>
          <div class="dc-label" style="color:#1e293b;font-weight:600">${f.label}</div>
        </div>`).join('')}
    </div>`;
}

export async function renderSaude() {
  const perfil = auth.getPerfil();
  const isAluno = perfil === 'aluno';
  const isGestor = ['coordenador', 'diretor', 'admin'].includes(perfil);
  let chamados = [];
  let agendamentos = [];
  let alunos = [];
  if (isGestor) {
    try { chamados = await api.saude.chamadosPsicologo(); } catch {}
    try { agendamentos = await api.saude.agendamentosPsicologo(); } catch {}
    try { alunos = await api.admin.alunos(); } catch {}
  } else if (isAluno) {
    try { agendamentos = await api.saude.agendamentosPsicologo(); } catch {}
  }

  if (isAluno) {
    setTimeout(() => {
      document.getElementById('btn-enviar-chamado-psicologo')?.addEventListener('click', async () => {
        const btn = document.getElementById('btn-enviar-chamado-psicologo');
        const msg = document.getElementById('psicologo-mensagem')?.value?.trim();
        if (!msg || msg.length < 10) {
          alert('Descreva brevemente o motivo do atendimento.');
          return;
        }
        btn.disabled = true;
        btn.textContent = 'Enviando...';
        try {
          await api.saude.criarChamadoPsicologo(msg);
          alert('Chamado enviado para a equipe escolar.');
          window.atlasNav?.('saude');
        } catch (e) {
          alert(e.message);
          btn.disabled = false;
          btn.textContent = 'Solicitar atendimento';
        }
      });
    }, 50);
  }
  if (isGestor) {
    setTimeout(() => {
      document.getElementById('btn-criar-agendamento-psicologo')?.addEventListener('click', async () => {
        const body = {
          aluno_id: parseInt(document.getElementById('psico-aluno')?.value, 10),
          data: document.getElementById('psico-data')?.value,
          horario: document.getElementById('psico-horario')?.value,
          profissional: document.getElementById('psico-profissional')?.value?.trim(),
          observacoes: document.getElementById('psico-observacoes')?.value?.trim(),
        };
        if (!body.aluno_id || !body.data || !body.horario || !body.profissional) {
          alert('Preencha aluno, data, horario e profissional.');
          return;
        }
        try {
          await api.saude.criarAgendamentoPsicologo(body);
          alert('Agendamento criado.');
          window.atlasNav?.('saude');
        } catch (e) { alert(e.message); }
      });
    }, 50);
  }

  const infoCards = `
    <div class="dash-grid" style="margin-top:16px">
      <div class="dash-card">
        <i class="ph ph-heartbeat" style="font-size:28px;color:var(--primary)"></i>
        <div class="dc-label" style="color:#1e293b;font-weight:700">Acolhimento</div>
      </div>
      <div class="dash-card">
        <i class="ph ph-chats-circle" style="font-size:28px;color:var(--primary)"></i>
        <div class="dc-label" style="color:#1e293b;font-weight:700">Orientacao</div>
      </div>
      <div class="dash-card">
        <i class="ph ph-lock-key" style="font-size:28px;color:var(--primary)"></i>
        <div class="dc-label" style="color:#1e293b;font-weight:700">Sigilo escolar</div>
      </div>
    </div>`;

  return `
    <div class="section-title">SAUDE E APOIO</div>
    <div class="info-content">
      ${isGestor ? `
        <div class="section-title" style="margin-bottom:12px">LOG DE CHAMADOS DE PSICOLOGO</div>
        <div class="card" style="margin-bottom:20px">
          ${chamados.length === 0
            ? '<p style="color:var(--text-light);padding:8px 0">Nenhum chamado de psicologo registrado ainda.</p>'
            : `<div class="table-wrap">
                <table>
                  <thead><tr><th>Data</th><th>Aluno</th><th>Turma</th><th>Mensagem</th><th>Status</th></tr></thead>
                  <tbody>
                    ${chamados.map(c => `
                      <tr>
                        <td style="white-space:nowrap;font-size:12px">${formatSaudeDate(c.created_at)}</td>
                        <td><strong>${escapeStatic(c.aluno_nome || '-')}</strong></td>
                        <td>${escapeStatic(c.turma || '-')}</td>
                        <td>${escapeStatic(c.mensagem || '-')}</td>
                        <td><span class="badge badge-yellow">${escapeStatic(c.status || 'pendente')}</span></td>
                      </tr>
                    `).join('')}
                  </tbody>
                </table>
              </div>`
          }
        </div>
        <div class="section-title" style="margin-bottom:12px">AGENDAR ATENDIMENTO</div>
        <div class="card" style="margin-bottom:20px">
          <div class="form-row">
            <div class="field"><label>Aluno</label><select id="psico-aluno">${alunos.map(a => `<option value="${a.id}">${escapeStatic(a.usuario?.nome || a.matricula)}</option>`).join('')}</select></div>
            <div class="field"><label>Data</label><input type="date" id="psico-data"></div>
            <div class="field"><label>Horario</label><input type="time" id="psico-horario"></div>
            <div class="field"><label>Profissional</label><input type="text" id="psico-profissional" maxlength="120"></div>
            <div class="field" style="grid-column:1/-1"><label>Observacoes</label><textarea id="psico-observacoes" rows="2" maxlength="500"></textarea></div>
          </div>
          <button class="btn btn-primary" id="btn-criar-agendamento-psicologo" type="button" ${alunos.length ? '' : 'disabled'}>Agendar atendimento</button>
        </div>
      ` : ''}
      <div class="section-title" style="margin-bottom:12px">AGENDAMENTOS</div>
      <div class="card" style="margin-bottom:20px">
        ${agendamentos.length === 0
          ? '<p style="color:var(--text-light);padding:8px 0">Nenhum atendimento agendado.</p>'
          : `<div class="table-wrap"><table>
              <thead><tr><th>Data</th><th>Horario</th><th>Aluno</th><th>Profissional</th><th>Status</th></tr></thead>
              <tbody>${agendamentos.map(a => `<tr>
                <td>${escapeStatic(a.data || '-')}</td>
                <td>${escapeStatic(a.horario || '-')}</td>
                <td>${escapeStatic(a.aluno_nome || '-')}</td>
                <td>${escapeStatic(a.profissional || '-')}</td>
                <td><span class="badge badge-green">${escapeStatic(a.status || 'agendado')}</span></td>
              </tr>`).join('')}</tbody>
            </table></div>`}
      </div>
      <div class="card" style="margin-bottom:16px;border-left:4px solid var(--primary)">
        <h3 style="margin-bottom:8px">Psicologo escolar</h3>
        <p>Espaco para solicitar acolhimento, acompanhamento emocional ou orientacao com a equipe responsavel.</p>
        ${isAluno ? `
          <div class="field" style="margin-top:14px">
            <label>Motivo do atendimento</label>
            <textarea id="psicologo-mensagem" rows="4" maxlength="500" placeholder="Escreva brevemente o que voce precisa falar com o psicologo escolar."></textarea>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin-top:14px">
            <button class="btn btn-primary" id="btn-enviar-chamado-psicologo" type="button">Solicitar atendimento</button>
            <button class="btn btn-secondary" type="button" onclick="window.atlasNav && window.atlasNav('contatos')">Ver contatos</button>
          </div>
        ` : `<p style="font-size:13px;color:var(--text-light);margin-top:10px">Os chamados solicitados pelos alunos aparecem no log acima.</p>`}
      </div>
      ${infoCards}
    </div>`;
}

function escapeStatic(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}

function formatSaudeDate(value) {
  if (!value) return '-';
  try {
    return new Date(value).toLocaleString('pt-BR');
  } catch {
    return String(value).slice(0, 16);
  }
}

export function renderPlataformas() {
  const plats = [
    { nome: 'Portal Dia a Dia Educação', url: 'https://www.educadores.diaadia.pr.gov.br', icon: 'globe', cor: '#2563eb', desc: 'Portal pedagógico da SEED-PR' },
    { nome: 'Inglês Paraná',             url: 'https://www.educacao.pr.gov.br/Ingles-Parana', icon: 'translate', cor: '#0f766e', desc: 'Plataforma de Língua Inglesa para alunos e professores' },
    { nome: 'Paraná Educação',           url: 'https://www.educacao.pr.gov.br',           icon: 'student', cor: '#7c3aed', desc: 'Site oficial da Secretaria da Educação' },
    { nome: 'SERE Web',                  url: 'https://www.sere.pr.gov.br',               icon: 'clipboard-text', cor: '#0891b2', desc: 'Sistema de Registros Escolares' },
    { nome: 'Google Classroom',          url: 'https://classroom.google.com',             icon: 'chalkboard-teacher', cor: '#16a34a', desc: 'Google Sala de Aula' },
    { nome: 'Khan Academy',              url: 'https://pt.khanacademy.org',               icon: 'pencil-ruler', cor: '#ea580c', desc: 'Plataforma gratuita de aprendizado' },
    { nome: 'ENEM e Vestibulares',       url: 'https://enem.inep.gov.br',                 icon: 'file-text', cor: '#dc2626', desc: 'Informações sobre ENEM e provas' },
  ];

  return `
    <div class="section-title">PLATAFORMAS EDUCACIONAIS</div>
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px;margin-top:8px">
      ${plats.map(p => `
        <a href="${p.url}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;display:block">
          <div style="
            background:#fff;
            border:1px solid #e8ecf2;
            border-radius:12px;
            padding:20px;
            cursor:pointer;
            transition:transform .18s, box-shadow .18s;
            display:flex;
            flex-direction:column;
            gap:10px;
          "
          onmouseover="this.style.transform='translateY(-3px)';this.style.boxShadow='0 8px 24px rgba(0,0,0,.1)'"
          onmouseout="this.style.transform='';this.style.boxShadow=''">
            <div style="
              width:42px;height:42px;border-radius:10px;
              background:${p.cor}18;
              display:flex;align-items:center;justify-content:center;
            ">
              <i class="ph ph-${p.icon}" style="font-size:22px;color:${p.cor}"></i>
            </div>
            <div style="font-size:14px;font-weight:700;color:#1e293b">${p.nome}</div>
            <div style="font-size:12px;color:#64748b;line-height:1.4">${p.desc}</div>
            <div style="font-size:12px;color:${p.cor};font-weight:600;display:flex;align-items:center;gap:4px;margin-top:2px">
              Acessar <i class="ph ph-arrow-right" style="font-size:12px"></i>
            </div>
          </div>
        </a>`).join('')}
    </div>`;
}
