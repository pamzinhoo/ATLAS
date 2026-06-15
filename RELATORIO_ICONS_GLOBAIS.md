# Correção global dos ícones do ATLAS

## O que foi feito

Foi criada uma correção local para os ícones do frontend, sem depender do CDN externo do Phosphor Icons.

Antes, o sistema usava marcações como:

```html
<i class="ph ph-house"></i>
```

Quando o script externo não carregava, os ícones apareciam como quadrados ou sumiam.

Agora foi adicionado um renderizador local em:

```txt
frontend/assets/js/icons.js
```

Ele procura automaticamente elementos `i.ph.ph-*` e substitui por SVG local.

## Arquivos alterados

```txt
frontend/assets/js/icons.js
frontend/index.html
frontend/politica-privacidade.html
frontend/assets/css/main.css
```

## Cobertura

A correção cobre os ícones usados em:

- sidebar/menu lateral;
- tela de login;
- botões de senha;
- configurações;
- dashboard;
- comunicados;
- tarefas;
- documentos;
- frequência;
- mural;
- ranking;
- reuniões;
- risco/analytics;
- biblioteca;
- calendário;
- cantina;
- páginas estáticas;
- política de privacidade.

## Observação

O script externo do Phosphor pode continuar no HTML, mas o ATLAS agora não depende dele para renderizar os ícones principais.

Depois de substituir os arquivos, faça:

```txt
Ctrl + F5
```

Se estiver no Netlify, faça novo deploy.
