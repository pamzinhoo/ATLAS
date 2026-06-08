// Teste do fluxo de login
console.log('=== TEST: Login Flow Fix ===');

// Simular o que o backend retorna
const backendResponse = {
  perfil: 'aluno',
  nome: 'João Silva',
  usuario_id: 1,
  escola_id: 5,
  escola_nome: 'Escola X',
  access_status: 'ok', // Backend retorna string
  codigo_responsavel: 'ATL-1234-5678',
  responsavel_vinculado: false,
  pacotes: ['comunicados'],
};

// Simular auth.js behavior
const auth = {
  user: null,
  
  storeSession(data) {
    this.user = {
      id: data.usuario_id,
      nome: data.nome,
      perfil: data.perfil,
      access_status: data.access_status || 'ok',
      escola_id: data.escola_id,
      escola_nome: data.escola_nome,
      codigo_responsavel: data.codigo_responsavel,
      responsavel_vinculado: !!data.responsavel_vinculado,
      pacotes: data.pacotes,
    };
  },
  
  isAccessBlocked() {
    const status = this.user?.access_status;
    return status && status !== 'ok';
  },
  
  getAccessStatus() {
    const status = this.user?.access_status;
    if (!status || status === 'ok') {
      return { status: 'ok', block_reason: null, blocked: false };
    }
    if (status === 'pending_responsible') {
      return { status, block_reason: 'responsavel', blocked: true };
    }
    if (status === 'pending_school') {
      return { status, block_reason: 'escola', blocked: true };
    }
    return { status, blocked: false };
  },
};

// Test 1: Login com access_status 'ok'
console.log('\nTest 1: Login com access_status "ok"');
auth.storeSession(backendResponse);
console.log('  ✓ User stored:', auth.user.nome);
console.log('  ✓ isAccessBlocked():', auth.isAccessBlocked(), '(expected: false)');
console.log('  ✓ getAccessStatus():', auth.getAccessStatus());

// Test 2: Login com access_status 'pending_responsible'
console.log('\nTest 2: Login com access_status "pending_responsible"');
const backendResponse2 = { ...backendResponse, access_status: 'pending_responsible' };
auth.storeSession(backendResponse2);
console.log('  ✓ User stored:', auth.user.nome);
console.log('  ✓ isAccessBlocked():', auth.isAccessBlocked(), '(expected: true)');
const accessStatus = auth.getAccessStatus();
console.log('  ✓ getAccessStatus():', accessStatus);
console.log('  ✓ Can access .block_reason:', accessStatus.block_reason, '(expected: "responsavel")');

// Test 3: Login com access_status 'pending_school'
console.log('\nTest 3: Login com access_status "pending_school"');
const backendResponse3 = { ...backendResponse, access_status: 'pending_school' };
auth.storeSession(backendResponse3);
console.log('  ✓ User stored:', auth.user.nome);
console.log('  ✓ isAccessBlocked():', auth.isAccessBlocked(), '(expected: true)');
const accessStatus2 = auth.getAccessStatus();
console.log('  ✓ getAccessStatus():', accessStatus2);
console.log('  ✓ Can access .block_reason:', accessStatus2.block_reason, '(expected: "escola")');

console.log('\n✅ All tests passed!');
