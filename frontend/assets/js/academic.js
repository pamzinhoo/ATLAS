import { api } from './api.js';
import { auth } from './auth.js';

function canManageStructure() {
  const perfil = auth.getPerfil?.() || '';
  return perfil === 'diretor' || perfil === 'admin';
}

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}

function badge(text, tone = 'neutral') {
  const tones = {
    neutral: 'background:rgba(15,23,42,.08);color:var(--text)',
    danger: 'background:rgba(220,38,38,.12);color:#b91c1c',
    success: 'background:rgba(22,163,74,.12);color:#15803d',
    warning: 'background:rgba(245,158,11,.14);color:#b45309',
  };
  return `<span style="display:inline-flex;align-items:center;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:700;${tones[tone] || tones.neutral}">${esc(text)}</span>`;
}

function bindTurmasPage(turmas) {
  const busca = document.getElementById('turmas-busca');
  const turno = document.getElementById('turmas-turno');
  const serie = document.getElementById('turmas-serie');
  const cards = Array.from(document.querySelectorAll('[data-turma-card]'));

  const applyFilters = () => {
    const termo = (busca?.value || '').trim().toLowerCase();
    const turnoVal = turno?.value || '';
    const serieVal = serie?.value || '';

    cards.forEach(card => {
      const visible =
        (!termo || card.dataset.nome.includes(termo) || card.dataset.serie.includes(termo)) &&
        (!turnoVal || card.dataset.turno === turnoVal) &&
        (!serieVal || card.dataset.serieRaw === serieVal);
      card.style.display = visible ? '' : 'none';
    });
  };

  busca?.addEventListener('input', applyFilters);
  turno?.addEventListener('change', applyFilters);
  serie?.addEventListener('change', applyFilters);

  document.getElementById('btn-turma-criar')?.addEventListener('click', () => {
    window.atlasNav?.('coord-criar-turma');
  });

  document.querySelectorAll('[data-turma-gestao]').forEach(btn => {
    btn.addEventListener('click', () => window.atlasNav?.('coord-professores'));
  });
}

// Professor nao acessa /coordenador/turmas: monta os cards a partir das turmas
// e disciplinas dele (/admin/minhas-turmas e /admin/minhas-disciplinas).
async function loadTurmasProfessor() {
  const turmas = await api.admin.minhasTurmas();
  const lista = Array.isArray(turmas) ? turmas : [];
  const [contagens, disciplinas] = await Promise.all([
    Promise.all(lista.map(t => api.admin.alunosDaTurma(t.id).then(a => (Array.isArray(a) ? a.length : 0)).catch(() => null))),
    Promise.all(lista.map(t => api.admin.minhasDisciplinas(t.id).then(d => (Array.isArray(d) ? d : [])).catch(() => []))),
  ]);
  const nomeProfessor = auth.user?.nome || '';
  return lista.map((t, i) => ({
    ...t,
    quantidade_alunos: contagens[i],
    disciplinas: disciplinas[i].map(d => d.nome),
    professores: nomeProfessor ? [nomeProfessor] : [],
  }));
}

export async function renderTurmas() {
  let turmas = [];
  const isProfessor = (auth.getPerfil?.() || '') === 'professor';
  try {
    turmas = isProfessor ? await loadTurmasProfessor() : await api.coordenador.turmas();
  } catch (e) {
    return `<div class="card"><div class="section-title">TURMAS</div><p style="color:#dc2626">${esc(e.message)}</p></div>`;
  }

  setTimeout(() => bindTurmasPage(turmas), 0);

  const series = [...new Set(turmas.map(t => t.serie).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  const podeGerir = canManageStructure();

  return `
    <div class="page-header" style="margin-bottom:18px">
      <div>
        <h2 style="font-size:1.45rem;font-weight:800;margin:0">Turmas</h2>
        <p style="margin:6px 0 0;color:var(--text-light)">${isProfessor ? 'Turmas em que você leciona, com disciplinas e quantidade de alunos.' : 'Estrutura academica da escola, sem trocar para cadastro de alunos ou painel de alertas.'}</p>
      </div>
      ${podeGerir ? `<button class="btn btn-primary" id="btn-turma-criar" type="button">Nova turma</button>` : ''}
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="form-row" style="grid-template-columns:2fr 1fr 1fr">
        <div class="field">
          <label>Buscar turma</label>
          <input id="turmas-busca" placeholder="Nome ou serie">
        </div>
        <div class="field">
          <label>Turno</label>
          <select id="turmas-turno">
            <option value="">Todos</option>
            <option value="manha">Manha</option>
            <option value="tarde">Tarde</option>
            <option value="noite">Noite</option>
            <option value="integral">Integral</option>
          </select>
        </div>
        <div class="field">
          <label>Serie</label>
          <select id="turmas-serie">
            <option value="">Todas</option>
            ${series.map(item => `<option value="${esc(item)}">${esc(item)}</option>`).join('')}
          </select>
        </div>
      </div>
    </div>

    ${turmas.length === 0 ? `
      <div class="card">
        <div class="section-title">SEM TURMAS</div>
        <p style="color:var(--text-light)">${isProfessor ? 'Você ainda não está vinculado a nenhuma turma. Fale com a coordenação.' : 'Nenhuma turma ativa encontrada para esta escola.'}</p>
      </div>
    ` : `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px">
        ${turmas.map(turma => `
          <section class="card" data-turma-card
            data-nome="${esc((turma.nome || '').toLowerCase())}"
            data-serie="${esc((turma.serie || '').toLowerCase())}"
            data-serieraw="${esc(turma.serie || '')}"
            data-turno="${esc(turma.turno || '')}"
            style="padding:0;overflow:hidden">
            <div style="padding:16px 18px 14px;border-bottom:1px solid var(--border);border-radius:0;background:transparent">
              <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px">
                <div>
                  <div style="font-size:1.05rem;font-weight:800">${esc(turma.nome)}</div>
                  <div style="font-size:13px;color:var(--text-light);margin-top:4px">${esc(turma.serie)} • ${esc(turma.turno)} • ${esc(String(turma.ano_letivo || '-'))}</div>
                </div>
                ${turma.quantidade_alunos === null ? '' : badge(`${turma.quantidade_alunos || 0} ${turma.quantidade_alunos === 1 ? 'aluno' : 'alunos'}`, 'success')}
              </div>
            </div>
            <div style="padding:18px">
              <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-bottom:16px">
                <div style="background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:12px">
                  <div style="font-size:11px;text-transform:uppercase;color:var(--text-light);font-weight:700">Sala</div>
                  <div style="font-weight:700;margin-top:4px">${esc(turma.sala || '-')}</div>
                </div>
                <div style="background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:12px">
                  <div style="font-size:11px;text-transform:uppercase;color:var(--text-light);font-weight:700">Disciplinas</div>
                  <div style="font-weight:700;margin-top:4px">${turma.disciplinas?.length || 0}</div>
                </div>
              </div>

              <div style="margin-bottom:14px">
                <div style="font-size:12px;font-weight:800;text-transform:uppercase;color:var(--text-light);margin-bottom:8px">Professores vinculados</div>
                <div style="display:flex;flex-wrap:wrap;gap:8px">
                  ${(turma.professores?.length ? turma.professores : ['Sem vinculo']).map(nome => badge(nome, nome === 'Sem vinculo' ? 'warning' : 'neutral')).join('')}
                </div>
              </div>

              <div style="margin-bottom:14px">
                <div style="font-size:12px;font-weight:800;text-transform:uppercase;color:var(--text-light);margin-bottom:8px">Disciplinas</div>
                <div style="display:flex;flex-wrap:wrap;gap:8px">
                  ${(turma.disciplinas?.length ? turma.disciplinas : ['Sem disciplinas']).map(nome => badge(nome, nome === 'Sem disciplinas' ? 'warning' : 'neutral')).join('')}
                </div>
              </div>

              <div>
                <div style="font-size:12px;font-weight:800;text-transform:uppercase;color:var(--text-light);margin-bottom:8px">Horarios e aulas</div>
                ${turma.horarios?.length ? `
                  <ul style="margin:0;padding-left:18px;color:var(--text);display:grid;gap:6px">
                    ${turma.horarios.slice(0, 5).map(item => `<li>${esc(item)}</li>`).join('')}
                  </ul>
                ` : `<p style="margin:0;color:var(--text-light)">Sem cronograma registrado.</p>`}
              </div>

              ${podeGerir ? `
                <div style="display:flex;justify-content:flex-end;margin-top:16px">
                  <button class="btn btn-secondary" data-turma-gestao type="button">Gerenciar estrutura</button>
                </div>
              ` : ''}
            </div>
          </section>
        `).join('')}
      </div>
    `}
  `;
}

function bindAlunosPage(alunos) {
  const busca = document.getElementById('alunos-busca');
  const turma = document.getElementById('alunos-turma');
  const cards = Array.from(document.querySelectorAll('[data-aluno-card]'));
  const detalhe = document.getElementById('aluno-detalhe');
  const podeTransferir = canManageStructure();

  const renderDetail = (id) => {
    const aluno = alunos.find(item => String(item.id) === String(id));
    if (!aluno || !detalhe) return;

    detalhe.innerHTML = `
      <div class="card" style="position:sticky;top:0">
        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:16px">
          <div>
            <h3 style="margin:0 0 6px;font-size:1.1rem">${esc(aluno.nome)}</h3>
            <div style="color:var(--text-light);font-size:13px">${esc(aluno.email || '-')}</div>
          </div>
          ${badge(aluno.vinculo_responsavel === 'vinculado' ? 'Responsavel vinculado' : 'Sem responsavel', aluno.vinculo_responsavel === 'vinculado' ? 'success' : 'danger')}
        </div>

        <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-bottom:16px">
          <div style="background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:12px">
            <div style="font-size:11px;text-transform:uppercase;color:var(--text-light);font-weight:700">Matricula</div>
            <div style="font-weight:700;margin-top:4px">${esc(aluno.matricula)}</div>
          </div>
          <div style="background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:12px">
            <div style="font-size:11px;text-transform:uppercase;color:var(--text-light);font-weight:700">Turma atual</div>
            <div style="font-weight:700;margin-top:4px">${esc(aluno.turma_nome || 'Sem turma')}</div>
          </div>
          <div style="background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:12px">
            <div style="font-size:11px;text-transform:uppercase;color:var(--text-light);font-weight:700">Frequencia geral</div>
            <div style="font-weight:700;margin-top:4px">${aluno.frequencia_geral != null ? `${esc(aluno.frequencia_geral)}%` : '-'}</div>
          </div>
          <div style="background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:12px">
            <div style="font-size:11px;text-transform:uppercase;color:var(--text-light);font-weight:700">Media geral</div>
            <div style="font-weight:700;margin-top:4px">${aluno.media_geral != null ? esc(aluno.media_geral) : '-'}</div>
          </div>
        </div>

        <div style="border-top:1px solid var(--border);padding-top:14px">
          <div style="font-size:12px;font-weight:800;text-transform:uppercase;color:var(--text-light);margin-bottom:8px">Responsavel vinculado</div>
          <div style="font-weight:700">${esc(aluno.responsavel_nome || 'Não vinculado')}</div>
          <div style="color:var(--text-light);font-size:13px;margin-top:4px">${esc(aluno.responsavel_email || 'Sem e-mail vinculado')}</div>
        </div>

        ${podeTransferir ? `
          <div style="display:flex;justify-content:flex-end;margin-top:18px">
            <button class="btn btn-secondary" id="btn-aluno-transferir" type="button">Transferir / designar turma</button>
          </div>
        ` : ''}
      </div>
    `;

    document.querySelectorAll('[data-aluno-card]').forEach(card => {
      card.style.borderColor = String(card.dataset.alunoCard) === String(id) ? 'var(--primary)' : 'var(--border)';
      card.style.boxShadow = String(card.dataset.alunoCard) === String(id) ? '0 12px 30px rgba(15,23,42,.08)' : 'none';
    });

    document.getElementById('btn-aluno-transferir')?.addEventListener('click', () => {
      window.atlasNav?.('designar-aluno');
    });
  };

  const applyFilters = () => {
    const termo = (busca?.value || '').trim().toLowerCase();
    const turmaVal = turma?.value || '';
    let firstVisible = null;

    cards.forEach(card => {
      const visible =
        (!termo || card.dataset.nome.includes(termo) || card.dataset.matricula.includes(termo)) &&
        (!turmaVal || card.dataset.turma === turmaVal);
      card.style.display = visible ? '' : 'none';
      if (visible && !firstVisible) firstVisible = card.dataset.alunoCard;
    });

    if (firstVisible) renderDetail(firstVisible);
  };

  busca?.addEventListener('input', applyFilters);
  turma?.addEventListener('change', applyFilters);
  cards.forEach(card => card.addEventListener('click', () => renderDetail(card.dataset.alunoCard)));
  if (cards[0]) renderDetail(cards[0].dataset.alunoCard);
}

export async function renderAlunos() {
  let alunos = [];
  try {
    alunos = await api.coordenador.alunos();
  } catch (e) {
    return `<div class="card"><div class="section-title">ALUNOS</div><p style="color:#dc2626">${esc(e.message)}</p></div>`;
  }

  setTimeout(() => bindAlunosPage(alunos), 0);
  const turmas = [...new Set(alunos.map(a => a.turma_nome).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  const podeTransferir = canManageStructure();

  return `
    <div class="page-header" style="margin-bottom:18px">
      <div>
        <h2 style="font-size:1.45rem;font-weight:800;margin:0">Alunos</h2>
        <p style="margin:6px 0 0;color:var(--text-light)">Consulta individual com ficha academica, sem virar tela de turmas ou painel de risco.</p>
      </div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="form-row" style="grid-template-columns:2fr 1fr">
        <div class="field">
          <label>Buscar por nome ou matricula</label>
          <input id="alunos-busca" placeholder="Nome do aluno ou matricula">
        </div>
        <div class="field">
          <label>Filtrar por turma</label>
          <select id="alunos-turma">
            <option value="">Todas</option>
            ${turmas.map(turma => `<option value="${esc(turma)}">${esc(turma)}</option>`).join('')}
          </select>
        </div>
      </div>
    </div>

    ${alunos.length === 0 ? `
      <div class="card">
        <div class="section-title">SEM ALUNOS</div>
        <p style="color:var(--text-light)">Nenhum aluno ativo encontrado para esta escola.</p>
      </div>
    ` : `
      <div style="display:grid;grid-template-columns:minmax(320px,1.1fr) minmax(340px,.9fr);gap:16px;align-items:start">
        <div style="display:grid;gap:12px">
          ${alunos.map(aluno => `
            <button type="button" class="card" data-aluno-card="${aluno.id}"
              data-nome="${esc((aluno.nome || '').toLowerCase())}"
              data-matricula="${esc((aluno.matricula || '').toLowerCase())}"
              data-turma="${esc(aluno.turma_nome || '')}"
              style="text-align:left;border:1px solid var(--border);transition:.18s">
              <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px">
                <div>
                  <div style="font-weight:800">${esc(aluno.nome)}</div>
                  <div style="font-size:13px;color:var(--text-light);margin-top:4px">${esc(aluno.turma_nome || 'Sem turma')} • Matricula ${esc(aluno.matricula)}</div>
                </div>
                ${badge(aluno.vinculo_responsavel === 'vinculado' ? 'OK' : 'Pendente', aluno.vinculo_responsavel === 'vinculado' ? 'success' : 'warning')}
              </div>
              <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px;color:var(--text-light);font-size:13px">
                <span>Freq: ${aluno.frequencia_geral != null ? `${esc(aluno.frequencia_geral)}%` : '-'}</span>
                <span>Media: ${aluno.media_geral != null ? esc(aluno.media_geral) : '-'}</span>
                <span>Responsável: ${esc(aluno.responsavel_nome || 'Não vinculado')}</span>
              </div>
            </button>
          `).join('')}
        </div>
        <div id="aluno-detalhe">
          <div class="card">
            <p style="margin:0;color:var(--text-light)">Selecione um aluno para abrir a ficha.</p>
          </div>
        </div>
      </div>
      ${!podeTransferir ? '' : '<div id="aluno-transfer-anchor" style="display:none"></div>'}
    `}
  `;
}

function bindCentralPage() {
  document.querySelectorAll('[data-central-go]').forEach(btn => {
    btn.addEventListener('click', () => {
      window.atlasNav?.(btn.dataset.centralGo);
    });
  });
  document.getElementById('central-turma-filter')?.addEventListener('change', async (e) => {
    const turmaId = e.target.value;
    const riscoArea = document.getElementById('central-alunos-risco');
    const atencaoArea = document.getElementById('central-alunos-atencao');
    if (riscoArea) riscoArea.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
    if (atencaoArea) atencaoArea.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
    try {
      const central = await api.coordenador.centralPedagogica(turmaId || null);
      if (riscoArea) riscoArea.innerHTML = renderAlunosRiscoList(central.alunos_em_risco);
      if (atencaoArea) atencaoArea.innerHTML = renderAlunosAtencaoList(central.alunos_em_atencao);
      const card = document.getElementById('central-card-alunos-risco');
      if (card) card.textContent = (central.cards || []).find(c => c.chave === 'alunos_risco')?.valor ?? central.alunos_em_risco.length;
    } catch (err) {
      if (riscoArea) riscoArea.innerHTML = `<div class="card"><p style="margin:0;color:#dc2626">${esc(err.message)}</p></div>`;
    }
  });
}

function renderSimpleList(items, emptyText, formatter) {
  if (!items?.length) {
    return `<div class="card"><p style="margin:0;color:var(--text-light)">${esc(emptyText)}</p></div>`;
  }
  return `
    <div style="display:grid;gap:10px">
      ${items.map(item => `
        <div class="card" style="padding:14px 16px">
          ${formatter(item)}
        </div>
      `).join('')}
    </div>
  `;
}

function renderAlunosRiscoList(items) {
  return renderSimpleList(items, 'Nenhum aluno em risco com base nos dados atuais.', (item) => `
    <div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start">
      <div>
        <div style="font-weight:800">${esc(item.nome)}</div>
        <div style="font-size:13px;color:var(--text-light);margin-top:4px">${esc(item.turma || 'Sem turma')}</div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px">
          ${badge(item.nivel_risco === 'alto' ? 'Risco alto' : 'Risco medio', item.nivel_risco === 'alto' ? 'danger' : 'warning')}
          ${(item.motivos || []).map(motivo => badge(motivo, 'neutral')).join('')}
        </div>
      </div>
      <div style="text-align:right;font-size:13px;color:var(--text-light)">
        <div>Freq: ${item.frequencia != null ? `${esc(item.frequencia)}%` : '-'}</div>
        <div>Media: ${item.media != null ? esc(item.media) : '-'}</div>
      </div>
    </div>
  `);
}

function renderAlunosAtencaoList(items) {
  return renderSimpleList(items, 'Nenhum aluno com faltas relevantes no momento.', (item) => `
    <div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start">
      <div>
        <div style="font-weight:800">${esc(item.nome)}</div>
        <div style="font-size:13px;color:var(--text-light);margin-top:4px">${esc(item.turma || 'Sem turma')}</div>
      </div>
      <div style="text-align:right;font-size:13px;color:var(--text-light)">
        <div style="font-weight:800;color:#b91c1c">${item.faltas} falta${item.faltas === 1 ? '' : 's'}</div>
        <div>Freq: ${item.frequencia != null ? `${esc(item.frequencia)}%` : '-'}</div>
      </div>
    </div>
  `);
}

export async function renderCentralPedagogica() {
  let central;
  try {
    central = await api.coordenador.centralPedagogica();
  } catch (e) {
    return `<div class="card"><div class="section-title">CENTRAL PEDAGOGICA</div><p style="color:#dc2626">${esc(e.message)}</p></div>`;
  }

  setTimeout(bindCentralPage, 0);

  return `
    <div class="page-header" style="margin-bottom:18px">
      <div>
        <h2 style="font-size:1.45rem;font-weight:800;margin:0">Central Pedagógica</h2>
        <p style="margin:6px 0 0;color:var(--text-light)">Painel de decisão com alertas, riscos e pendências. Não é cadastro.</p>
      </div>
    </div>

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-bottom:18px">
      ${(central.cards || []).map(card => `
        <section class="card" style="background:linear-gradient(180deg,rgba(15,23,42,.98),rgba(30,58,95,.94));color:#fff;min-height:142px">
          <div style="font-size:11px;text-transform:uppercase;letter-spacing:.08em;opacity:.8">${esc(card.titulo)}</div>
          <div style="font-size:2rem;font-weight:900;margin:10px 0 6px" ${card.chave === 'alunos_risco' ? 'id="central-card-alunos-risco"' : ''}>${esc(card.valor)}</div>
          <div style="font-size:13px;line-height:1.5;opacity:.88">${esc(card.descricao)}</div>
        </section>
      `).join('')}
    </div>

    <div style="display:grid;grid-template-columns:1.2fr .8fr;gap:16px;align-items:start">
      <div style="display:grid;gap:16px">
        <section>
          <div class="page-header" style="margin-bottom:10px;flex-wrap:wrap;gap:10px">
            <h3 style="margin:0;font-size:1rem">Alunos em risco</h3>
            <div style="display:flex;gap:8px;align-items:center">
              <select id="central-turma-filter" style="padding:7px 10px;border:1.5px solid var(--border);border-radius:8px;background:var(--bg);color:var(--text);font-size:0.85em">
                <option value="">Todas as turmas</option>
                ${(central.turmas || []).map(t => `<option value="${t.id}" ${central.turma_id === t.id ? 'selected' : ''}>${esc(t.nome)}</option>`).join('')}
              </select>
              <button class="btn btn-secondary btn-sm" data-central-go="alunos" type="button">Abrir alunos</button>
            </div>
          </div>
          <div id="central-alunos-risco">${renderAlunosRiscoList(central.alunos_em_risco)}</div>
        </section>

        <section>
          <div class="page-header" style="margin-bottom:10px"><h3 style="margin:0;font-size:1rem">Alunos em atenção</h3></div>
          <p style="margin:-4px 0 10px;font-size:12px;color:var(--text-light)">Alunos com mais faltas — pré-visualização para evitar evasão escolar.</p>
          <div id="central-alunos-atencao">${renderAlunosAtencaoList(central.alunos_em_atencao)}</div>
        </section>

        <section>
          <div class="page-header" style="margin-bottom:10px"><h3 style="margin:0;font-size:1rem">Professores com pendencias</h3><button class="btn btn-secondary btn-sm" data-central-go="turmas" type="button">Abrir turmas</button></div>
          ${renderSimpleList(central.professores_pendentes, 'Nenhuma pendencia docente encontrada.', (item) => `
            <div>
              <div style="font-weight:800">${esc(item.nome)}</div>
              <div style="font-size:13px;color:var(--text-light);margin-top:4px">${esc((item.disciplinas || []).join(', ') || 'Sem disciplinas')}</div>
              <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px">${(item.pendencias || []).map(p => badge(p, 'warning')).join('')}</div>
            </div>
          `)}
        </section>
      </div>

      <div style="display:grid;gap:16px">
        <section>
          <div class="page-header" style="margin-bottom:10px"><h3 style="margin:0;font-size:1rem">Justificativas pendentes</h3></div>
          ${renderSimpleList(central.justificativas_pendentes, 'Nenhuma justificativa aguardando analise.', (item) => `
            <div style="display:flex;justify-content:space-between;gap:10px">
              <div>
                <div style="font-weight:800">${esc(item.aluno)}</div>
                <div style="font-size:13px;color:var(--text-light);margin-top:4px">Status ${esc(item.status)}</div>
              </div>
              ${badge('Pendente', 'warning')}
            </div>
          `)}
        </section>

        <section>
          <div class="page-header" style="margin-bottom:10px"><h3 style="margin:0;font-size:1rem">Reservas aguardando aprovacao</h3></div>
          ${renderSimpleList(central.reservas_pendentes, 'Nenhuma reserva pendente.', (item) => `
            <div style="display:flex;justify-content:space-between;gap:10px">
              <div>
                <div style="font-weight:800">${esc(item.professor)}</div>
                <div style="font-size:13px;color:var(--text-light);margin-top:4px">${esc(item.data)} • ${esc(item.horario_inicio)} - ${esc(item.horario_fim)}</div>
              </div>
              ${badge(item.status, item.status === 'pendente' ? 'warning' : 'neutral')}
            </div>
          `)}
        </section>

        <section>
          <div class="page-header" style="margin-bottom:10px"><h3 style="margin:0;font-size:1rem">Responsáveis não vinculados</h3><button class="btn btn-secondary btn-sm" data-central-go="alunos" type="button">Revisar alunos</button></div>
          ${renderSimpleList(central.responsaveis_nao_vinculados, 'Todos os alunos listados possuem responsavel vinculado.', (item) => `
            <div style="display:flex;justify-content:space-between;gap:10px">
              <div>
                <div style="font-weight:800">${esc(item.nome)}</div>
                <div style="font-size:13px;color:var(--text-light);margin-top:4px">${esc(item.turma || 'Sem turma')} • Matricula ${esc(item.matricula)}</div>
              </div>
              ${badge('Sem vinculo', 'danger')}
            </div>
          `)}
        </section>
      </div>
    </div>
  `;
}
