# ATLAS Agent Rules

Project: ATLAS

## Stack

* FastAPI
* MySQL
* HTML
* CSS
* JavaScript
* PWA
* Capacitor

## Objective

Maintain code that is simple, reusable, secure and performant.

## General Rules

* Reuse existing code before creating new code.
* Preserve current architecture.
* Do not modify existing APIs unless explicitly requested.
* Do not remove existing functionality.
* Avoid unnecessary external dependencies.
* Prioritize simple solutions.

## Setup obrigatorio (uma vez por maquina)

Antes de dar `git push`, rode uma vez:

    git config core.hooksPath .githooks

Isso ativa um pre-push hook que bloqueia o push se o backend tiver erro de
sintaxe ou variavel indefinida (NameError em runtime). Ja existe tambem um
CI (`.github/workflows/backend-check.yml`) que roda a mesma checagem no
GitHub a cada push/PR, como segunda camada de protecao.

## Context Economy

* Analyze only files required for the task.
* Never scan the entire repository unless explicitly requested.
* Do not open unrelated directories.
* For local fixes, use the smallest possible set of files.
* Before creating new files, verify whether a similar solution already exists.

## Responses

* Be concise.
* Do not explain basic concepts.
* Do not generate documentation unless requested.
* Do not generate README files unless requested.
* Do not generate examples unless requested.
* Do not generate tests unless requested.

## Backend

* Use FastAPI.
* Follow JWT authentication best practices.
* Use bcrypt for password hashing.
* Maintain MySQL compatibility.
* Avoid redundant database queries.

## Frontend

* Modern and responsive interface.
* Compatible with desktop and mobile.
* Compatible with dark mode.
* Prioritize accessibility.

## Security

* Follow LGPD principles.
* Validate all user input.
* Avoid exposing sensitive data.
* Log critical actions when appropriate.

## Database

* Prefer extending existing tables over creating new ones.
* Preserve backwards compatibility with existing school data.

## Frontend Reuse

* Reuse existing CSS classes and components whenever possible.

## Performance

* Avoid loading unnecessary data.
* Prefer pagination for admin lists.

## Expected Output

* Show only changed files.
* Show only relevant code snippets.
* Avoid rewriting entire files when unnecessary.

## Skill: Design Profissional

Use esta skill sempre que o usuário pedir redesign, melhoria visual, UI/UX, tela mais moderna, landing page, dashboard, sistema comercial, CSS profissional ou interface mais bonita.

Objetivo: transformar interfaces simples em interfaces com aparência profissional, comercial e confiável.

Regras principais:
- Priorize clareza, hierarquia visual e usabilidade.
- Não faça apenas “embelezamento”; melhore também estrutura, espaçamento, contraste e organização.
- Evite visual genérico demais.
- Use design limpo, moderno e coerente com produto SaaS.
- Mantenha responsividade para desktop e mobile.
- Preserve a identidade do projeto quando ela já existir.
- Não quebre funcionalidades existentes.
- Faça a menor alteração possível quando o projeto já tiver estrutura pronta.

Checklist obrigatório:
1. Melhorar tipografia.
2. Ajustar espaçamentos.
3. Criar hierarquia visual clara.
4. Melhorar botões, cards, tabelas, formulários e menus.
5. Usar cores com consistência.
6. Garantir contraste e legibilidade.
7. Melhorar estados de hover, foco, loading e vazio.
8. Deixar a interface com aparência vendável.

Para sistemas escolares/SaaS:
- Dashboard deve mostrar dados úteis imediatamente.
- Cards devem ter informações reais ou placeholders profissionais.
- Tabelas devem ser bem alinhadas e fáceis de ler.
- Formulários devem parecer confiáveis.
- Páginas vazias devem ter mensagem, contexto e ação.
- Login deve transmitir segurança e tecnologia.

Formato da resposta:
1. Liste rapidamente o que será melhorado.
2. Altere apenas os arquivos necessários.
3. Mostre os arquivos modificados.
4. Explique resumidamente o impacto visual.
5. Não invente funcionalidades fora do pedido.
