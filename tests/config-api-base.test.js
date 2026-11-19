const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const script = fs.readFileSync('frontend/config.js', 'utf8');

function loadConfig(locationOrigin, apiUrl) {
  const context = {
    window: {
      location: {
        origin: locationOrigin,
        hostname: new URL(locationOrigin).hostname,
        protocol: new URL(locationOrigin).protocol,
      },
      ATLAS_API_URL: apiUrl,
    },
    // config.js le overrides do localStorage e de <meta>; no vm nao existe DOM.
    localStorage: { getItem: () => null },
    document: { querySelector: () => null },
  };
  vm.runInNewContext(script, context);
  return context.window.ATLAS_CONFIG.apiUrl;
}

test('usa a mesma origem fora de localhost', () => {
  // Producao usa caminho relativo (/api), proxiado pelo _redirects do Netlify
  // ate o backend: mantem o cookie de sessao como primeira parte.
  assert.equal(loadConfig('https://atlas.escola.pr.gov.br'), '/api');
});

test('usa backend local no ambiente local', () => {
  assert.equal(loadConfig('http://localhost:3000'), 'http://localhost:8000/api');
});

test('respeita override explicito da API', () => {
  assert.equal(loadConfig('https://atlas.escola.pr.gov.br', 'https://api.externa.com/api'), 'https://api.externa.com/api');
});
