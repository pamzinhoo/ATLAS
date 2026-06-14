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
  };
  vm.runInNewContext(script, context);
  return context.window.ATLAS_CONFIG.apiUrl;
}

test('usa a mesma origem fora de localhost', () => {
  assert.equal(loadConfig('https://atlas.escola.pr.gov.br'), 'https://atlas.escola.pr.gov.br/api');
});

test('usa backend local no ambiente local', () => {
  assert.equal(loadConfig('http://localhost:3000'), 'http://localhost:8000/api');
});

test('respeita override explicito da API', () => {
  assert.equal(loadConfig('https://atlas.escola.pr.gov.br', 'https://api.externa.com/api'), 'https://api.externa.com/api');
});
