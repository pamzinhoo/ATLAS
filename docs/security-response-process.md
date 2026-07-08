# ATLAS — Processo de Resposta a Vulnerabilidades

Data: 2026-07-08

Este documento descreve como o ATLAS recebe, avalia e corrige relatos de
vulnerabilidade de segurança — tanto os encontrados internamente (auditorias
como `docs/security-audit.md`) quanto os reportados por terceiros (pesquisador
de segurança, escola cliente, competição, due diligence de investidor).

É um processo enxuto, pensado para o estágio atual do produto (equipe
pequena, um backend FastAPI, um Postgres gerenciado via Supabase). O objetivo
não é parecer uma política de uma empresa de 500 pessoas — é ser algo que a
equipe realmente segue.

## 1. Como reportar uma vulnerabilidade

- **Canal:** e-mail dedicado (recomendado: `seguranca@` ou `security@` no
  domínio do ATLAS, redirecionando para quem hoje toca o backend). Enquanto
  esse endereço não existe, usar o e-mail de contato principal do projeto com
  o assunto `[SEGURANÇA]`.
- **O que pedir para quem reporta:** passos para reproduzir, endpoint/rota
  afetada, perfil de usuário necessário, impacto que a pessoa acredita que
  existe. Não é obrigatório — um relato incompleto também deve ser aceito e
  investigado.
- **Divulgação responsável:** pedir para não testar em contas de escolas
  reais em produção (só em conta de teste/sandbox) e não publicar
  publicamente antes de haver correção ou de decorrido o prazo da seção 4.
- **security.txt:** adicionar `frontend/.well-known/security-txt` apontando
  para o canal de contato, quando o domínio de produção estiver definido.
  Formato padrão: [RFC 9116](https://www.rfc-editor.org/rfc/rfc9116).

## 2. Triagem inicial (até 2 dias úteis)

Quem recebe o relato deve, em até 2 dias úteis:

1. Confirmar recebimento para quem reportou.
2. Reproduzir o problema localmente (ambiente de dev, nunca em produção).
3. Classificar a severidade (seção 3).
4. Decidir se é preciso ação imediata em produção (ver seção 5) antes mesmo
   da correção definitiva — ex.: desativar temporariamente um endpoint,
   revogar sessões, girar uma credencial.

Se o relato vier de um pesquisador externo, confirmar recebimento é o que
evita que a pessoa "desista" e publique sem aviso.

## 3. Classificação de severidade

Usamos uma versão simplificada de CVSS, adaptada à realidade do ATLAS
(dado escolar de menor de idade, multi-tenant por escola):

| Severidade | Critério | Exemplos no ATLAS | Prazo de correção |
|---|---|---|---|
| **Crítica** | Acesso a dados de outra escola, escalonamento para `admin`/`diretor` sem autorização, bypass de autenticação, RCE, exfiltração em massa. | Bypass de `require_same_school`; falsificação de JWT; SQL injection. | Corrigir e implantar em até 24-48h. Considerar mitigação imediata (feature flag / desativar rota) enquanto o fix definitivo não sobe. |
| **Alta** | Acesso indevido a dados de outro usuário da mesma escola; escrita de dados fora do escopo do perfil; vazamento de PII (CPF, endereço, código de responsável) para perfil que não deveria ver. | Ver achados "alta" em `docs/security-audit.md`. | Até 7 dias corridos. |
| **Média** | Falha que exige múltiplos fatores para explorar, ou com impacto limitado (ex.: só afeta um fluxo específico, não vaza dado sensível, exige interação do usuário-alvo). | CSRF em rota de baixo impacto, rate limit ausente em endpoint não crítico. | Até 30 dias corridos, ou no próximo ciclo de release. |
| **Baixa** | Boas práticas, hardening, código morto que poderia virar risco no futuro. | Cabeçalho de segurança faltando, dependência desatualizada sem CVE conhecida. | Backlog normal. |

Dúvida na classificação: sempre classificar para cima (mais severo) até
confirmar o contrário — é mais barato corrigir rápido demais do que tarde
demais.

## 4. Prazo de divulgação coordenada

Para relatos externos: 90 dias corridos entre o recebimento do relato e uma
eventual divulgação pública por quem reportou, prorrogável de comum acordo se
a correção estiver em andamento visível. Isso segue o padrão de mercado
(Google Project Zero, HackerOne) adaptado para um produto pequeno.

## 5. Correção e mitigação

1. Criar branch dedicada (`fix/security-<resumo-curto>`), nunca commitar
   direto em `master`/produção.
2. Corrigir a causa raiz, não só o sintoma (ex.: não é "esconder o campo no
   frontend", é "não retornar o campo no backend para quem não pode ver").
3. Adicionar teste de regressão que falha sem a correção e passa com ela —
   ver `backend/tests/test_block_support_mode.py`,
   `tests/security/test_phase32_authorization_dynamic.py` como exemplos do
   padrão usado no projeto.
4. Rodar a suíte completa (`pytest backend/tests tests/security`) e o
   auditor estático (`python tools/security_audit_static.py`) antes de
   subir.
5. Se a vulnerabilidade permitiu acesso indevido a dados reais (não só
   teórico), avaliar se há indício de exploração em produção: checar
   `Auditoria` (tabela `auditoria`) por padrões anômalos no período em que a
   falha esteve ativa.
6. Se dado pessoal de aluno/responsável foi potencialmente exposto, avaliar
   obrigação de notificação sob a LGPD (art. 48) — controlador (a escola)
   deve ser informado; ANPD e titulares dependem da gravidade. Na dúvida,
   tratar como "sim, notificar".

## 6. Pós-correção

- Registrar o achado em `docs/security-audit.md` (mesmo padrão de tabela já
  usado): rota, risco, perfil afetado, impacto, severidade, recomendação,
  status.
- Se o relato veio de fora, avisar quem reportou que foi corrigido e, se
  aplicável, credita-lo publicamente (changelog, agradecimento — ATLAS não
  tem programa de bug bounty pago hoje, mas reconhecimento público é
  barato e de baixo custo).
- Revisar se o mesmo padrão de falha existe em outro lugar do código antes
  de fechar o item — ver a nota de "varredura por assinatura" em
  `docs/security-audit.md` ("Segunda rodada") como exemplo: um achado levou
  a encontrar o mesmo problema em 3 outros arquivos que a auditoria original
  não tinha coberto.

## 7. Segredos e credenciais expostas

Se o relato envolver segredo vazado (chave de API, `SECRET_KEY`, credencial
de banco):

1. Girar a credencial imediatamente (não esperar a correção de código).
2. `SECRET_KEY` girada invalida todo JWT existente — isso já força logout
   geral, que é o comportamento desejado nesse cenário.
3. Verificar histórico do git (`git log -p -- <arquivo>`) para confirmar se
   o segredo já foi commitado antes de ser removido — se sim, ele deve ser
   tratado como comprometido mesmo depois de removido do arquivo atual
   (reescrever histórico ou, mais simples, girar a credencial de qualquer
   forma).

## 8. Contato e responsável

Enquanto o ATLAS for operado por uma equipe pequena, a responsabilidade por
este processo é de quem mantém o backend em produção. Ao crescer o time,
nomear um responsável explícito por segurança (mesmo que a função seja
acumulada) e revisar este documento a cada trimestre.
