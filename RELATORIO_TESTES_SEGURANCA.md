# RELATÓRIO — Auditoria defensiva e correções de segurança ATLAS

Data: 2026-06-15

## Escopo

Auditoria defensiva feita em cima do pacote corrigido do ATLAS. O objetivo foi procurar e corrigir riscos reais apontados anteriormente, sem reescrever o sistema inteiro e sem migrar para React.

Isto não é garantia de segurança 100%. É uma revisão defensiva estática + checagens de sintaxe. Testes reais com banco, usuários e deploy ainda precisam ser feitos no seu ambiente.

## Correções novas desta versão

### 1. Deploy/PWA/ícones

Arquivo alterado:

- `frontend/sw.js`

Correção:

- Cache atualizado para `atlas-v24`.
- Adicionado `/assets/js/icons.js` na lista de arquivos cacheados.

Motivo:

- No local os ícones funcionavam, mas no deploy o Service Worker podia servir cache antigo e não carregar o `icons.js` novo.

---

### 2. Uploads do mural deixaram de ser públicos

Arquivos alterados:

- `backend/main.py`
- `backend/routers/mural.py`

Correção:

- `mural` saiu da lista de uploads públicos.
- Arquivos de mural agora passam por endpoint autenticado.
- Acesso ao arquivo do mural valida escola e turma.
- Aluno/responsável não acessam arquivo de mural de outra turma.
- Professor só gerencia posts próprios.
- Coordenador/diretor só gerenciam posts da própria escola.

Motivo:

- Antes, `/uploads/mural/...` era público. Isso podia expor arquivos internos de uma turma.

---

### 3. Upload do mural agora valida arquivo

Arquivo alterado:

- `backend/routers/mural.py`

Correção:

- Limite de 8 MB.
- Extensões permitidas: `pdf`, `png`, `jpg`, `jpeg`, `webp`.
- MIME permitido validado.
- Magic bytes validados para PDF, PNG, JPEG e WEBP.

Motivo:

- Antes o mural aceitava upload pelo nome/extensão sem validação forte do conteúdo.

---

### 4. Tarefas ficaram mais restritas por professor/turma/disciplina

Arquivo alterado:

- `backend/routers/tarefas.py`

Correção:

- Professor só cria tarefa em disciplina vinculada a ele.
- Professor não lista/corrige entregas de tarefa de outro professor/disciplina.
- Professor não apaga tarefa fora do seu escopo.
- Aluno não entrega tarefa de outra turma.
- Coordenador/diretor continuam restritos à própria escola.

Motivo:

- Antes, algumas operações de tarefa eram protegidas por perfil, mas não por escopo real de turma/disciplina.

---

### 5. Documentos oficiais ficaram mais restritos

Arquivo alterado:

- `backend/routers/documentos.py`

Correção:

- Professor não lista/baixa documentos oficiais privados.
- Apenas admin, diretor, coordenador, aluno dono e responsável vinculado podem acessar documentos conforme regra.
- Profissional sem escola vinculada não recebe lista global por acidente.

Motivo:

- Documento/PDF é dado administrativo sensível. Professor não precisa baixar documento oficial do aluno por padrão.

---

### 6. XSS adicional em links sociais e mural

Arquivos alterados:

- `frontend/assets/js/app.js`
- `frontend/assets/js/mural.js`

Correção:

- Links sociais agora validam URL `http/https`.
- Label, URL, imagem e ícone passam por escape/sanitização simples antes de renderizar.
- URLs de anexos do mural passam por validação antes de virar `<a>` ou `<img>`.

Motivo:

- Reduz risco de phishing/XSS via link personalizado, imagem ou arquivo vindo do backend.

---

### 7. Script de auditoria estática adicionado

Arquivo novo:

- `tools/security_audit_static.py`

Função:

- Verifica padrões mínimos de segurança no código:
  - OpenAPI condicionado por `DEV_MODE`.
  - Ausência de `StaticFiles` direto para uploads sensíveis.
  - Uploads sensíveis privados.
  - Headers de segurança.
  - `icons.js` no Service Worker.
  - Escape HTML em módulos críticos.
  - Mass assignment mitigado.
  - Boletim/PDF usando helper de acesso.
  - Documentos privados bloqueando professor.

Para rodar:

```bash
python tools/security_audit_static.py
```

Resultado nesta versão:

```txt
17 OK, 0 WARN, 0 FAIL
```

## Validações feitas aqui

### Python

Comando executado:

```bash
python -m py_compile backend/config.py backend/main.py backend/utils/security.py backend/middleware/security.py backend/routers/*.py
```

Resultado:

```txt
OK
```

### JavaScript

Foi feita checagem de sintaxe dos arquivos em `frontend/assets/js` em ambiente temporário com `type: module`.

Resultado:

```txt
OK
```

### Auditoria estática

Comando executado:

```bash
python tools/security_audit_static.py
```

Resultado:

```txt
17 OK, 0 WARN, 0 FAIL
```

## Testes que você ainda precisa fazer no seu PC/deploy

Faça com usuários reais de teste:

1. Professor tentando acessar `/api/admin/alunos` deve receber 403.
2. Professor tentando baixar `/api/documentos/{id}/pdf` deve receber 403.
3. Aluno tentando baixar boletim de outro aluno deve receber 403.
4. Responsável tentando acessar aluno não vinculado deve receber 403.
5. Diretor/coordenador tentando acessar dado de outra escola deve receber 403.
6. Aluno tentando entregar tarefa de outra turma deve receber 403.
7. Professor tentando corrigir entrega de tarefa de outro professor deve receber 403.
8. Arquivo de mural de outra turma não deve abrir para aluno/responsável.
9. Comunicado/mural/tarefa com `<script>alert(1)</script>` deve aparecer como texto, sem executar.
10. Em produção com `DEV_MODE=False`, `/docs`, `/redoc` e `/openapi.json` não devem abrir.
11. No Netlify, confirmar que `/assets/js/icons.js` abre e que os ícones aparecem após limpar cache.

## Observações importantes

- O sistema ficou mais seguro, mas não existe “100% seguro”.
- Não foi feito pentest agressivo em produção.
- Não foi possível rodar o backend completo aqui porque o ambiente não tinha todas as dependências instaladas, como `python-jose`.
- Não envie `.env` com senha/token para GitHub.
- Em produção, use:

```env
DEV_MODE=False
COOKIE_SECURE=True
COOKIE_SAMESITE=none
FRONTEND_URL=https://atlaschoolhub.netlify.app
BACKEND_URL=https://SEU-BACKEND.onrender.com
ALLOWED_ORIGINS=https://atlaschoolhub.netlify.app
SECRET_KEY=uma_chave_forte_com_48+_caracteres
```

## Arquivos alterados nesta auditoria

- `backend/main.py`
- `backend/routers/documentos.py`
- `backend/routers/mural.py`
- `backend/routers/tarefas.py`
- `frontend/assets/js/app.js`
- `frontend/assets/js/mural.js`
- `frontend/sw.js`
- `tools/security_audit_static.py`
- `RELATORIO_TESTES_SEGURANCA.md`
