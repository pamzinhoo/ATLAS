import { api, getApiBase } from './api.js';
import { auth } from './auth.js';
import { notify } from './notify.js';

let _turmas = [];
let _professores = [];
let _turmaSelecionada = null;

function canManageTurmas() {
  const perfil = auth.getPerfil?.() || '';
  return perfil === 'diretor' || perfil === 'admin';
}

export async function renderCriarTurma() {
  if (!canManageTurmas()) {
    return `
      <div class="card">
        <div class="section-title">ACESSO NEGADO</div>
        <p style="color:var(--text-light)">Somente diretor ou admin podem criar turma.</p>
      </div>`;
  }

  setTimeout(() => {
    document.getElementById('btn-salvar-turma')?.addEventListener('click', async () => {
      const nome = document.getElementById('turma-nome')?.value?.trim();
      const serie = document.getElementById('turma-serie')?.value?.trim();
      const turno = document.getElementById('turma-turno')?.value;
      const ano_letivo = parseInt(document.getElementById('turma-ano')?.value) || new Date().getFullYear();
      const sala = document.getElementById('turma-sala')?.value?.trim() || null;

      if (!nome || !serie || !turno) {
        alert('Preencha nome, serie e turno da turma.');
        return;
      }

      try {
        const payload = { nome, serie, turno, ano_letivo, sala };
        try {
          await api.coordenador.criarTurma(payload);
        } catch (err) {
          if (!/Method Not Allowed|405|Acesso negado|Not Found|404/i.test(err.message)) throw err;
          await api.admin.criarTurma(payload);
        }
        alert('Turma criada com sucesso.');
        window.atlasNav?.('coord-professores');
      } catch (e) {
        alert(e.message);
      }
    });
  }, 100);

  const anoAtual = new Date().getFullYear();
  return `
    <div class="page-header" style="margin-bottom:16px">
      <h2 style="font-size:1.2em;font-weight:800">Criar turma</h2>
    </div>

    <div style="max-width:720px">
      <div class="section-title">Dados da turma</div>
      <div class="form-row">
        <div class="field">
          <label>Nome da turma *</label>
          <input id="turma-nome" placeholder="Ex: 2A, 9B, Terceirao A">
        </div>
        <div class="field">
          <label>Serie *</label>
          <input id="turma-serie" placeholder="Ex: 2 ano EM">
        </div>
        <div class="field">
          <label>Turno *</label>
          <select id="turma-turno">
            <option value="manha">Manha</option>
            <option value="tarde">Tarde</option>
            <option value="noite">Noite</option>
            <option value="integral">Integral</option>
          </select>
        </div>
        <div class="field">
          <label>Ano letivo</label>
          <input id="turma-ano" type="number" min="2020" max="2100" value="${anoAtual}">
        </div>
        <div class="field" style="grid-column:1/-1">
          <label>Sala</label>
          <input id="turma-sala" placeholder="Ex: Sala 12">
        </div>
      </div>
      <div style="display:flex;gap:10px;margin-top:16px">
        <button class="btn btn-primary" id="btn-salvar-turma" type="button">Salvar turma</button>
        <button class="btn btn-secondary" type="button" onclick="window.atlasNav?.('coord-professores')">Cancelar</button>
      </div>
    </div>`;
}

export async function renderResponsaveisVinculados() {
  let rows = [];
  try { rows = await api.admin.responsaveisVinculados(); } catch {}

  return `
    <div class="section-title">RESPONSAVEIS VINCULADOS</div>
    ${rows.length === 0 ? '<p style="color:var(--text-light)">Nenhum responsavel vinculado a aluno.</p>' : `
    <div class="table-wrap">
      <table>
        <thead><tr><th>Responsavel</th><th>E-mail</th><th>Aluno vinculado</th><th>Matricula</th><th>Codigo</th></tr></thead>
        <tbody>
          ${rows.map(r => `
            <tr>
              <td><strong>${escapeHtml(r.responsavel_nome)}</strong></td>
              <td>${escapeHtml(r.responsavel_email)}</td>
              <td>${r.aluno_nome ? escapeHtml(r.aluno_nome) : '<span style="color:var(--text-light)">Sem aluno vinculado</span>'}</td>
              <td>${escapeHtml(r.aluno_matricula || '-')}</td>
              <td><code style="background:var(--bg);padding:2px 6px;border-radius:4px">${escapeHtml(r.codigo_responsavel || '-')}</code></td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`}`;
}

export async function renderDiretorProfissionais() {
  if ((auth.getPerfil?.() || '') !== 'diretor') {
    return `
      <div class="card">
        <div class="section-title">ACESSO NEGADO</div>
        <p style="color:var(--text-light)">Somente o diretor pode adicionar coordenadores e professores.</p>
      </div>`;
  }

  let profissionais = [];
  try { profissionais = await api.admin.profissionais(); } catch {}

  setTimeout(() => {
    document.getElementById('btn-diretor-criar-profissional')?.addEventListener('click', async () => {
      const body = {
        nome: document.getElementById('diretor-prof-nome')?.value?.trim(),
        email: document.getElementById('diretor-prof-email')?.value?.trim(),
        senha: document.getElementById('diretor-prof-senha')?.value || '',
        perfil: document.getElementById('diretor-prof-perfil')?.value || 'coordenador',
      };
      if (!body.nome || !body.email || !body.senha) {
        alert('Preencha nome, e-mail e senha.');
        return;
      }
      try {
        await api.admin.criarProfissional(body);
        alert('Profissional criado com sucesso.');
        window.atlasNav?.('diretor-profissionais');
      } catch (e) {
        alert(e.message);
      }
    });

    document.querySelectorAll('.btn-desativar-prof').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id   = parseInt(btn.dataset.id, 10);
        const nome = btn.dataset.nome || 'este profissional';
        const perfil = btn.dataset.perfil === 'coordenador' ? 'Coordenador' : 'Professor';
        if (!(await notify.confirm(`Desativar ${perfil} "${nome}"?\n\nO usuário perderá o acesso ao sistema. Esta ação pode ser revertida pelo administrador.`, { title: `Desativar ${perfil.toLowerCase()}`, danger: true, confirmText: 'Desativar' }))) return;
        try {
          await api.admin.deletarProfessor(id);
          alert(`${perfil} "${nome}" desativado com sucesso.`);
          window.atlasNav?.('diretor-profissionais');
        } catch (e) {
          alert(e.message);
        }
      });
    });
  }, 100);

  const escolaNome = auth.getEscolaNome?.() || 'sua escola';
  return `
    <div class="page-header" style="margin-bottom:16px">
      <h2 style="font-size:1.2em;font-weight:800">Adicionar profissionais</h2>
    </div>

    <div style="display:grid;grid-template-columns:minmax(320px,420px) 1fr;gap:16px;align-items:start">
      <div class="card">
        <div class="section-title" style="margin-bottom:12px">NOVO ACESSO</div>
        <p style="color:var(--text-light);line-height:1.6;margin-bottom:16px">
          O diretor cria o acesso do coordenador ou professor e o usuario ja entra vinculado a <strong>${escapeHtml(escolaNome)}</strong>.
        </p>
        <div class="form-row" style="grid-template-columns:1fr">
          <div class="field">
            <label>Perfil *</label>
            <select id="diretor-prof-perfil">
              <option value="coordenador">Coordenador</option>
              <option value="professor">Professor</option>
            </select>
          </div>
          <div class="field">
            <label>Nome *</label>
            <input id="diretor-prof-nome" type="text" maxlength="200" placeholder="Nome completo">
          </div>
          <div class="field">
            <label>E-mail institucional *</label>
            <input id="diretor-prof-email" type="email" maxlength="200" placeholder="nome@escola.pr.gov.br">
          </div>
          <div class="field">
            <label>Senha *</label>
            <input id="diretor-prof-senha" type="password" placeholder="Minimo 6 caracteres">
          </div>
        </div>
        <button class="btn btn-primary" id="btn-diretor-criar-profissional" type="button" style="width:100%;margin-top:14px">Criar acesso</button>
      </div>

      <div class="card">
        <div class="section-title" style="margin-bottom:12px">PROFISSIONAIS DA ESCOLA</div>
        ${profissionais.length === 0 ? '<p style="color:var(--text-light)">Nenhum coordenador ou professor cadastrado por esta escola ainda.</p>' : `
          <div class="table-wrap">
            <table>
              <thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Status</th><th>Criado em</th><th>Ações</th></tr></thead>
              <tbody>
                ${profissionais.map(p => `
                  <tr>
                    <td><strong>${escapeHtml(p.nome)}</strong></td>
                    <td>${escapeHtml(p.email)}</td>
                    <td>${p.perfil === 'coordenador' ? 'Coordenador' : 'Professor'}</td>
                    <td><span class="badge ${p.ativo ? 'badge-green' : 'badge-red'}">${p.ativo ? 'Ativo' : 'Inativo'}</span></td>
                    <td>${p.created_at ? new Date(p.created_at).toLocaleString('pt-BR') : '-'}</td>
                    <td>
                      ${p.ativo ? `<button class="btn btn-danger btn-sm btn-desativar-prof"
                        data-id="${p.id}" data-nome="${escapeHtml(p.nome)}" data-perfil="${escapeHtml(p.perfil)}">
                        <i class="ph ph-user-minus"></i> Desativar
                      </button>` : '<span style="color:var(--text-light);font-size:0.85em">Inativo</span>'}
                    </td>
                  </tr>`).join('')}
              </tbody>
            </table>
          </div>`}
      </div>
    </div>`;
}

async function baixarBoletimAntesDeMudar(alunoId, nome) {
  const ano = new Date().getFullYear();
  try {
    const base = getApiBase();
    const res = await fetch(`${base}/notas/boletim/${alunoId}/pdf?ano_letivo=${ano}`, {
      credentials: 'include',
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Erro ao gerar PDF' }));
      throw new Error(err.detail || 'Erro ao gerar PDF');
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `boletim_${(nome || 'aluno').replace(/\s+/g, '_')}_${ano}.pdf`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  } catch (e) {
    alert('Erro ao baixar boletim: ' + e.message);
  }
}

export async function renderDesignarAluno() {
  const [alunos, turmas] = await Promise.all([
    api.coordenador.alunos(),
    api.coordenador.turmas(),
  ]);

  setTimeout(() => {
    const filtro = document.getElementById('designar-aluno-busca');
    const selectAluno = document.getElementById('designar-aluno-id');
    const info = document.getElementById('designar-aluno-atual');
    const renderAlunoOptions = (lista, selectedId = '') => {
      selectAluno.innerHTML = `
        <option value="">${lista.length ? 'Selecione...' : 'Nenhum aluno encontrado'}</option>
        ${lista.map(a => `
          <option value="${escapeHtml(a.id)}" data-turma-nome="${escapeHtml(a.turma_nome || '')}" ${String(a.id) === String(selectedId) ? 'selected' : ''}>
            ${escapeHtml(a.nome)}${a.turma_nome ? ` - ${escapeHtml(a.turma_nome)}` : ' - Sem turma'}
          </option>`).join('')}`;
    };
    const updateAlunoInfo = () => {
      const opt = selectAluno.selectedOptions[0];
      const turmaAtual = opt?.dataset.turmaNome || 'Sem turma';
      if (info) info.textContent = opt?.value ? `Turma atual: ${turmaAtual}` : '';
    };
    const syncFiltro = () => {
      const termo = filtro?.value?.trim().toLowerCase() || '';
      const filtrados = termo
        ? alunos.filter(a => (a.nome || '').toLowerCase().includes(termo))
        : alunos;
      const selectedId = filtrados.length === 1 ? filtrados[0].id : '';
      renderAlunoOptions(filtrados, selectedId);
      updateAlunoInfo();
    };
    const btnDesativar = document.getElementById('btn-desativar-aluno');
    const btnBoletim = document.getElementById('btn-boletim-antes-mudar');

    const syncBtnDesativar = () => {
      if (btnDesativar) btnDesativar.style.display = selectAluno?.value ? 'inline-flex' : 'none';
      if (btnBoletim) btnBoletim.style.display = selectAluno?.value ? 'inline-flex' : 'none';
    };

    filtro?.addEventListener('input', () => { syncFiltro(); syncBtnDesativar(); });
    selectAluno?.addEventListener('change', () => { updateAlunoInfo(); syncBtnDesativar(); });

    btnBoletim?.addEventListener('click', async () => {
      const alunoId = parseInt(selectAluno?.value, 10);
      if (!alunoId) return;
      const nome = selectAluno.selectedOptions[0]?.text?.split(' - ')[0]?.trim() || 'aluno';
      btnBoletim.disabled = true;
      btnBoletim.textContent = 'Gerando PDF...';
      try { await baixarBoletimAntesDeMudar(alunoId, nome); }
      finally {
        btnBoletim.disabled = false;
        btnBoletim.innerHTML = '<i class="ph ph-file-pdf"></i> Baixar boletim antes de mudar';
      }
    });

    document.getElementById('btn-designar-aluno')?.addEventListener('click', async () => {
      const alunoId = parseInt(selectAluno?.value, 10);
      const turmaId = parseInt(document.getElementById('designar-turma-id')?.value, 10);
      if (!alunoId || !turmaId) {
        alert('Escolha o aluno e a turma.');
        return;
      }
      try {
        await api.coordenador.designarAluno(alunoId, turmaId);
        alert('Aluno designado para a turma.');
        window.atlasNav?.('designar-aluno');
      } catch (e) {
        alert(e.message);
      }
    });

    btnDesativar?.addEventListener('click', async () => {
      const alunoId = parseInt(selectAluno?.value, 10);
      if (!alunoId) return;
      const nome = selectAluno.selectedOptions[0]?.text?.split(' - ')[0]?.trim() || 'este aluno';
      if (!(await notify.confirm(`Desativar "${nome}"?\n\nO aluno perderá o acesso ao sistema. Esta ação pode ser revertida pelo administrador.`, { title: 'Desativar aluno', danger: true, confirmText: 'Desativar' }))) return;
      try {
        await api.admin.deletarAluno(alunoId);
        alert(`Aluno "${nome}" desativado com sucesso.`);
        window.atlasNav?.('designar-aluno');
      } catch (e) {
        alert(e.message);
      }
    });
  }, 100);

  return `
    <div class="section-title">DESIGNAR ALUNO</div>
    <div style="max-width:760px">
      <div class="form-row">
        <div class="field" style="grid-column:1/-1">
          <label>Buscar aluno por nome</label>
          <input id="designar-aluno-busca" placeholder="Digite o nome do aluno...">
        </div>
        <div class="field" style="grid-column:1/-1">
          <label>Aluno</label>
          <select id="designar-aluno-id">
            <option value="">Selecione...</option>
            ${alunos.map(a => `
              <option value="${escapeHtml(a.id)}" data-nome="${escapeHtml((a.nome || '').toLowerCase())}" data-turma-nome="${escapeHtml(a.turma_nome || '')}">
                ${escapeHtml(a.nome)}${a.turma_nome ? ` - ${escapeHtml(a.turma_nome)}` : ' - Sem turma'}
              </option>`).join('')}
          </select>
          <div id="designar-aluno-atual" style="font-size:12px;color:var(--text-light);margin-top:6px"></div>
        </div>
        <div class="field" style="grid-column:1/-1">
          <label>Turma</label>
          <select id="designar-turma-id">
            <option value="">Selecione...</option>
            ${turmas.map(t => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.nome)} - ${escapeHtml(t.serie)} - ${escapeHtml(t.turno)}</option>`).join('')}
          </select>
        </div>
      </div>
      <div style="display:flex;gap:10px;margin-top:14px;align-items:center;flex-wrap:wrap">
        <button class="btn btn-primary" id="btn-designar-aluno" type="button">Salvar turma do aluno</button>
        <button class="btn btn-secondary btn-sm" id="btn-boletim-antes-mudar" type="button" style="display:none">
          <i class="ph ph-file-pdf"></i> Baixar boletim antes de mudar
        </button>
        <button class="btn btn-danger btn-sm" id="btn-desativar-aluno" type="button" style="display:none">
          <i class="ph ph-user-minus"></i> Desativar aluno
        </button>
      </div>
    </div>`;
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}

export async function renderCoordenador() {
  try {
    [_turmas, _professores] = await Promise.all([
      api.coordenador.turmas(),
      api.coordenador.professores(),
    ]);
  } catch {}

  const turmaSel = _turmaSelecionada
    ? _turmas.find(t => t.id === _turmaSelecionada)
    : null;

  setTimeout(() => {
    // Clique em card de turma
    document.querySelectorAll('.coord-turma-card').forEach(card => {
      card.addEventListener('click', async () => {
        _turmaSelecionada = parseInt(card.dataset.id);
        await renderDisciplinas(_turmaSelecionada);
        document.querySelectorAll('.coord-turma-card').forEach(c => c.classList.remove('active'));
        card.classList.add('active');
      });
    });
    document.querySelectorAll('.btn-del-turma').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const turmaId = parseInt(btn.dataset.id, 10);
        const turmaNome = btn.dataset.nome || 'esta turma';
        if (!(await notify.confirm(`Apagar a turma "${turmaNome}"?\n\nTodas as disciplinas vinculadas a ela também serão removidas.`, { title: 'Apagar turma', danger: true, confirmText: 'Apagar' }))) return;
        // Exclusao de turma so existe nesta tela: exige digitar o nome para
        // evitar apagar por engano.
        const digitado = window.prompt(`Esta ação não pode ser desfeita.\nPara confirmar, digite o nome da turma: ${turmaNome}`);
        if (digitado === null) return;
        if (digitado.trim().toLowerCase() !== String(btn.dataset.nome || '').trim().toLowerCase()) {
          notify.warning('O nome digitado não confere. A turma não foi apagada.');
          return;
        }
        try {
          await api.coordenador.deletarTurma(turmaId);
        } catch (err) {
          if (!/Method Not Allowed|405|Not Found|404/i.test(err.message)) {
            alert(err.message);
            return;
          }
          try {
            await api.admin.deletarTurma(turmaId);
          } catch (e2) {
            alert(e2.message);
            return;
          }
        }
        if (_turmaSelecionada === turmaId) _turmaSelecionada = null;
        window.atlasNav?.('coord-professores');
      });
    });

    // Se já havia turma selecionada, recarrega disciplinas
    if (_turmaSelecionada) {
      renderDisciplinas(_turmaSelecionada);
      document.querySelector(`.coord-turma-card[data-id="${_turmaSelecionada}"]`)?.classList.add('active');
    }

    // Nova disciplina
    document.getElementById('btn-nova-disc')?.addEventListener('click', () => {
      document.getElementById('modal-disc').style.display = 'flex';
    });
    document.getElementById('modal-disc-close')?.addEventListener('click', fecharModalDisc);
    document.getElementById('btn-cancelar-disc')?.addEventListener('click', fecharModalDisc);
    document.getElementById('btn-salvar-disc')?.addEventListener('click', salvarDisciplina);
  }, 100);

  return `
    <div class="page-header" style="margin-bottom:16px">
      <h2 style="font-size:1.2em;font-weight:800"><i class="ph ph-chalkboard-teacher"></i> Gestão de Professores por Turma</h2>
    </div>

    <div style="display:grid;grid-template-columns:220px 1fr;gap:16px;align-items:start">

      <!-- Lista de turmas -->
      <div class="card" style="padding:12px">
        <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--text-light);margin-bottom:10px">Turmas</div>
        ${_turmas.length === 0
          ? `<p style="font-size:13px;color:var(--text-light);padding:8px 0">Nenhuma turma cadastrada.</p>`
          : _turmas.map(t => `
            <div class="coord-turma-card${_turmaSelecionada === t.id ? ' active' : ''}"
                 data-id="${t.id}"
                 style="padding:10px 12px;border-radius:8px;cursor:pointer;margin-bottom:6px;
                        border:1.5px solid ${_turmaSelecionada === t.id ? '#4A90D9' : 'var(--border)'};transition:all .15s;
                        background:${_turmaSelecionada === t.id ? '#e8f2ff' : 'var(--bg)'};
                        color:var(--text);box-shadow:${_turmaSelecionada === t.id ? 'inset 4px 0 0 var(--primary), 0 4px 12px rgba(26,53,87,.12)' : 'none'}">
              <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px">
                <div>
                  <div style="font-weight:800;font-size:13px">${escapeHtml(t.nome)}</div>
                  <div style="font-size:11px;color:var(--text-light)">${escapeHtml(t.serie)} · ${escapeHtml(t.turno)}</div>
                </div>
                ${canManageTurmas() ? `
                <button type="button" class="btn-del-turma" data-id="${escapeHtml(t.id)}" data-nome="${escapeHtml(t.nome)}" title="Apagar turma ${escapeHtml(t.nome)}" aria-label="Apagar turma ${escapeHtml(t.nome)}"
                  style="width:26px;height:26px;flex-shrink:0;display:inline-flex;align-items:center;justify-content:center;border:none;border-radius:6px;background:#fee2e2;color:#dc2626;cursor:pointer"><i class="ph ph-trash" style="font-size:14px"></i></button>
                ` : ''}
              </div>
            </div>`).join('')}
      </div>

      <!-- Painel de disciplinas -->
      <div id="coord-disc-painel" class="card" style="min-height:200px">
        <div style="text-align:center;padding:40px;color:var(--text-light)">
          <i class="ph ph-arrow-left" style="font-size:32px;opacity:.3;display:block;margin-bottom:8px"></i>
          <p style="font-size:14px">Selecione uma turma para gerenciar os professores</p>
        </div>
      </div>
    </div>

    <!-- Modal nova disciplina -->
    <div class="modal-overlay" id="modal-disc" style="display:none">
      <div class="modal" style="max-width:440px">
        <div class="modal-header">
          <h3>Nova Disciplina</h3>
          <button class="modal-close" id="modal-disc-close">✕</button>
        </div>
        <div class="form-row">
          <div class="field" style="grid-column:1/-1">
            <label>Nome da disciplina *</label>
            <input type="text" id="disc-nome" placeholder="Ex: Matemática, Português...">
          </div>
          <div class="field" style="grid-column:1/-1">
            <label>Professor (opcional)</label>
            <select id="disc-prof">
              <option value="">— Sem professor atribuído —</option>
              ${_professores.map(p => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.nome)}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label>Carga horária (h/semana)</label>
            <input type="number" id="disc-ch" min="1" max="20" value="2">
          </div>
        </div>
        <div style="display:flex;gap:10px;margin-top:16px">
          <button class="btn btn-primary" id="btn-salvar-disc">Salvar</button>
          <button class="btn btn-secondary" id="btn-cancelar-disc">Cancelar</button>
        </div>
      </div>
    </div>`;
}

async function renderDisciplinas(turmaId) {
  const painel = document.getElementById('coord-disc-painel');
  if (!painel) return;

  painel.innerHTML = '<div style="padding:20px;text-align:center"><div class="spinner"></div></div>';

  let disciplinas = [];
  try { disciplinas = await api.coordenador.disciplinas(turmaId); } catch {}

  const turma = _turmas.find(t => t.id === turmaId);

  painel.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px">
      <div style="font-size:1em;font-weight:800">${turma ? `${escapeHtml(turma.nome)} — ${escapeHtml(turma.serie)}` : 'Turma'}</div>
      <button class="btn btn-primary btn-sm" id="btn-nova-disc">+ Nova Disciplina</button>
    </div>

    ${disciplinas.length === 0
      ? `<p style="color:var(--text-light);font-size:13px;padding:16px 0">Nenhuma disciplina cadastrada para esta turma.</p>`
      : `<div class="table-wrap">
          <table>
            <thead>
              <tr><th>Disciplina</th><th>Professor atual</th><th style="text-align:center">C.H.</th><th>Ações</th></tr>
            </thead>
            <tbody>
              ${disciplinas.map(d => `
                <tr data-disc="${escapeHtml(d.id)}">
                  <td><strong>${escapeHtml(d.nome)}</strong></td>
                  <td>
                    <select class="prof-select" data-disc="${escapeHtml(d.id)}"
                      style="padding:6px 8px;border:1.5px solid var(--border);border-radius:6px;
                             background:var(--bg);color:var(--text);font-size:0.87em">
                      <option value="">— Sem professor —</option>
                      ${_professores.map(p =>
                        `<option value="${escapeHtml(p.id)}" ${d.professor_id === p.id ? 'selected' : ''}>${escapeHtml(p.nome)}</option>`
                      ).join('')}
                    </select>
                  </td>
                  <td style="text-align:center">${escapeHtml(d.carga_horaria || '—')}h</td>
                  <td>
                    <button class="btn btn-danger btn-sm btn-rm-disc" data-disc="${escapeHtml(d.id)}" title="Remover disciplina">✕</button>
                  </td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>`}`;

  // Bind: trocar professor via select
  painel.querySelectorAll('.prof-select').forEach(sel => {
    sel.addEventListener('change', async (e) => {
      const discId = parseInt(e.target.dataset.disc);
      const profId = e.target.value ? parseInt(e.target.value) : null;
      try {
        await api.coordenador.atribuirProfessor(discId, profId);
        sel.style.borderColor = '#22c55e';
        setTimeout(() => sel.style.borderColor = '', 1500);
      } catch (err) {
        alert(err.message);
        sel.style.borderColor = '#ef4444';
      }
    });
  });

  // Bind: remover disciplina
  painel.querySelectorAll('.btn-rm-disc').forEach(btn => {
    btn.addEventListener('click', async () => {
      const discId = parseInt(btn.dataset.disc);
      if (!(await notify.confirm('Remover esta disciplina?', { title: 'Remover disciplina', danger: true, confirmText: 'Remover' }))) return;
      try {
        await api.coordenador.removerDisciplina(discId);
        btn.closest('tr').remove();
      } catch (e) { alert(e.message); }
    });
  });

  // Re-bind botão nova disciplina
  document.getElementById('btn-nova-disc')?.addEventListener('click', () => {
    document.getElementById('modal-disc').style.display = 'flex';
  });
}

async function salvarDisciplina() {
  if (!_turmaSelecionada) { alert('Selecione uma turma primeiro.'); return; }
  const nome  = document.getElementById('disc-nome')?.value?.trim();
  const profId = document.getElementById('disc-prof')?.value ? parseInt(document.getElementById('disc-prof').value) : null;
  const ch    = parseInt(document.getElementById('disc-ch')?.value) || null;

  if (!nome) { alert('Informe o nome da disciplina.'); return; }

  try {
    await api.coordenador.criarDisciplina({
      nome,
      turma_id: _turmaSelecionada,
      professor_id: profId,
      carga_horaria: ch,
    });
    fecharModalDisc();
    await renderDisciplinas(_turmaSelecionada);
  } catch (e) { alert(e.message); }
}

function fecharModalDisc() {
  const modal = document.getElementById('modal-disc');
  if (modal) modal.style.display = 'none';
  const nome = document.getElementById('disc-nome');
  if (nome) nome.value = '';
}
