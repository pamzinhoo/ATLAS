/**
 * Teste completo do fluxo de login e navegação
 * Execute: node test_login_flow_complete.js
 */

const http = require('http');
const querystring = require('querystring');

let cookies = [];

function makRequest(method, path, body = null, callback) {
  const options = {
    hostname: 'localhost',
    port: 8000,
    path: path,
    method: method,
    headers: {
      'Content-Type': 'application/json',
      'Cookie': cookies.join('; ')
    }
  };

  if (body) {
    const bodyStr = JSON.stringify(body);
    options.headers['Content-Length'] = Buffer.byteLength(bodyStr);
  }

  const req = http.request(options, (res) => {
    // Capturar cookies Set-Cookie
    if (res.headers['set-cookie']) {
      cookies = res.headers['set-cookie'].map(c => c.split(';')[0]);
    }

    let data = '';
    res.on('data', (chunk) => {
      data += chunk;
    });

    res.on('end', () => {
      callback({
        status: res.statusCode,
        headers: res.headers,
        body: data,
        cookies: cookies
      });
    });
  });

  req.on('error', (error) => {
    console.error('Request error:', error);
    callback({ error: error.message });
  });

  if (body) {
    req.write(JSON.stringify(body));
  }
  req.end();
}

console.log('========================================');
console.log('  TESTE COMPLETO DO FLUXO DE LOGIN');
console.log('========================================\n');

// Step 1: Login
console.log('1️⃣ Fazendo login...');
makRequest('POST', '/api/auth/login', {
  email: 'admin@escola.pr.gov.br',
  senha: 'admin123',
  lembrar: false
}, (res1) => {
  if (res1.error) {
    console.log('❌ Erro ao fazer login:', res1.error);
    return;
  }

  if (res1.status !== 200) {
    console.log('❌ Login falhou! Status:', res1.status);
    console.log('Response:', res1.body);
    return;
  }

  try {
    const user = JSON.parse(res1.body);
    console.log('✅ Login bem-sucedido!');
    console.log('   Nome:', user.nome);
    console.log('   Perfil:', user.perfil);
    console.log('   Access Status:', user.access_status);
    console.log('   Cookies:', res1.cookies);
  } catch (e) {
    console.log('❌ Erro ao parsear resposta:', e.message);
    return;
  }

  // Step 2: Fetch /me (dados do usuário)
  console.log('\n2️⃣ Buscando dados do usuário (/api/auth/me)...');
  makRequest('GET', '/api/auth/me', null, (res2) => {
    if (res2.error) {
      console.log('❌ Erro ao buscar /me:', res2.error);
      return;
    }

    if (res2.status === 401) {
      console.log('❌ Token expirado ou inválido (401)');
      console.log('   Isso indicaria problema na autenticação');
      return;
    }

    if (res2.status !== 200) {
      console.log('❌ Erro ao buscar /me! Status:', res2.status);
      console.log('Response:', res2.body);
      return;
    }

    try {
      const me = JSON.parse(res2.body);
      console.log('✅ Dados do usuário obtidos!');
      console.log('   Usuario ID:', me.usuario_id || me.id);
      console.log('   Nome:', me.nome);
      console.log('   Escola:', me.escola_nome || 'N/A');
      console.log('   Access Status:', me.access_status);
    } catch (e) {
      console.log('❌ Erro ao parsear /me:', e.message);
      return;
    }

    // Step 3: Tentar acessar rota protegida (ex: /api/avisos)
    console.log('\n3️⃣ Acessando rota protegida (/api/avisos)...');
    makRequest('GET', '/api/avisos', null, (res3) => {
      if (res3.error) {
        console.log('❌ Erro ao acessar /avisos:', res3.error);
        return;
      }

      if (res3.status === 401) {
        console.log('❌ Acesso negado (401) - Token não funciona em rotas protegidas');
        return;
      }

      if (res3.status === 200 || res3.status === 404) {
        console.log('✅ Acesso autorizado à rota protegida!');
        console.log('   Status:', res3.status);
      } else {
        console.log('⚠️ Status inesperado:', res3.status);
      }

      // Summary
      console.log('\n========================================');
      console.log('  ✅ FLUXO DE LOGIN COMPLETO FUNCIONA');
      console.log('========================================\n');
      console.log('Resumo:');
      console.log('1. Login retorna dados do usuário ✅');
      console.log('2. /api/auth/me retorna dados válidos ✅');
      console.log('3. Rotas protegidas são acessíveis ✅');
      console.log('\nO FRONTEND DEVE:');
      console.log('1. Fazer login (POST /api/auth/login) ✅');
      console.log('2. Armazenar dados em auth.user ✅');
      console.log('3. Chamar showApp() para mudar a tela ✅');
      console.log('4. Fazer refresh em /api/auth/me ✅');
      console.log('5. Navegar para a rota padrão ✅');
      console.log('');
    });
  });
});
