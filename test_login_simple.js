/**
 * Teste simples do fluxo de login
 * Execute: node test_login_simple.js
 */

const http = require('http');

// Fazer requisição POST de login
function testLogin() {
  const loginData = JSON.stringify({
    email: 'admin@escola.pr.gov.br',
    senha: 'admin123',
    lembrar: false
  });

  const options = {
    hostname: 'localhost',
    port: 8000,
    path: '/api/auth/login',
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Content-Length': Buffer.byteLength(loginData)
    }
  };

  const req = http.request(options, (res) => {
    let data = '';

    res.on('data', (chunk) => {
      data += chunk;
    });

    res.on('end', () => {
      console.log('Status:', res.statusCode);
      console.log('Response:', data);

      if (res.statusCode === 200) {
        try {
          const response = JSON.parse(data);
          console.log('\n✅ Login successful!');
          console.log('User:', response.nome);
          console.log('Perfil:', response.perfil);
          console.log('Usuario ID:', response.usuario_id);
          console.log('Access Status:', response.access_status);
        } catch (e) {
          console.log('Error parsing response:', e);
        }
      } else {
        console.log('\n❌ Login failed!');
      }
    });
  });

  req.on('error', (error) => {
    console.error('Request error:', error);
  });

  req.write(loginData);
  req.end();
}

console.log('Testing login endpoint...\n');
testLogin();
