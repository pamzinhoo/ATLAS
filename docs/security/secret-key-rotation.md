# Rotação de SECRET_KEY

## Por que rotacionar

`SECRET_KEY` assina os JWTs de acesso/refresh. Se ela vazar (log, repositório,
backup exposto), qualquer um consegue forjar um token válido para qualquer
usuário, inclusive admin. Rotacionar periodicamente (ou imediatamente após
suspeita de vazamento) limita a janela de exploração.

## O que NÃO quebra mais

Antes desta mudança, trocar `SECRET_KEY` fazia duas coisas ruins ao mesmo
tempo: invalidava todas as sessões (JWT) *e* impedia decriptar os segredos
TOTP já cadastrados (a chave Fernet do TOTP era derivada da mesma
`SECRET_KEY`). Agora:

- TOTP usa `TOTP_ENCRYPTION_KEY` (variável separada). Rotacionar `SECRET_KEY`
  não afeta os segredos TOTP dos usuários.
- `decode_token` aceita `SECRET_KEY_PREVIOUS` como fallback durante a janela
  de rotação, então sessões ativas (refresh token de até 7 dias) não são
  todas derrubadas no instante do deploy.

## Passo a passo (o que você precisa fazer)

1. **Antes de tudo, gere a `TOTP_ENCRYPTION_KEY` uma única vez** (se ainda não
   existir), com `python -c "from secrets import token_urlsafe; print(token_urlsafe(48))"`.
   Configure essa variável no Render/ambiente de produção e faça deploy.
   Isso desacopla o TOTP da `SECRET_KEY` *antes* da primeira rotação — sem
   esse passo, girar `SECRET_KEY` depois vai quebrar o login TOTP de quem já
   tem MFA ativado.

2. **No dia da rotação de `SECRET_KEY`:**
   - Copie o valor atual de `SECRET_KEY` para `SECRET_KEY_PREVIOUS`.
   - Gere uma nova `SECRET_KEY` (mesmo comando acima, ≥48 caracteres).
   - Deploy com as duas variáveis definidas.
   - Tokens antigos (assinados com a chave anterior) continuam válidos até
     expirar naturalmente; tokens novos já saem assinados com a nova chave.

3. **Depois que o token de vida mais longa expirar** (hoje: refresh token
   comum = 7 dias; refresh de admin = 10 minutos), **remova
   `SECRET_KEY_PREVIOUS`** do ambiente e faça deploy de novo. Deixá-la
   configurada indefinidamente amplia a janela de ataque de uma chave antiga
   vazada.

4. Sessões de MFA pendente (janela de 5 minutos, cookie separado) e o estado
   do login Google/OIDC não têm fallback de chave anterior — são de vida tão
   curta que, no pior caso, o usuário só precisa clicar em "entrar" de novo
   durante a janela exata do deploy.

## Quando rotacionar

- Suspeita de vazamento: imediatamente, sem esperar janela de manutenção.
- Rotina: recomendado a cada 6–12 meses como boa prática, sem indício de
  incidente.
