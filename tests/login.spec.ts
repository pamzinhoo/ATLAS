import { test, expect } from '@playwright/test';

test.describe('Login Flow', () => {
  test.beforeEach(async ({ page }) => {
    // Limpar cookies e localStorage antes de cada teste
    await page.goto('http://localhost:3000');
    await page.evaluate(() => localStorage.clear());
    await page.evaluate(() => sessionStorage.clear());
  });

  test('should login with admin credentials and navigate to dashboard', async ({ page }) => {
    const email = process.env.ATLAS_E2E_EMAIL || '';
    const senha = process.env.ATLAS_E2E_PASSWORD || '';
    test.skip(!email || !senha, 'Credenciais E2E não configuradas.');

    // Navegar para a página de login
    await page.goto('http://localhost:3000');
    
    // Verificar que estamos na página de login
    await expect(page.locator('text=Bem-vindo de volta')).toBeVisible({ timeout: 5000 });
    
    // Preencher email
    await page.fill('#login-email', email);
    
    // Preencher senha
    await page.fill('#login-senha', senha);
    
    // Desmarcar "lembrar dispositivo"
    const lembrarCheckbox = await page.$('#login-lembrar');
    if (lembrarCheckbox) {
      await lembrarCheckbox.uncheck();
    }
    
    // Clica no botão de login
    await page.click('#btn-login-submit');
    
    // Aguardar a mudança de tela
    await page.waitForTimeout(2000);
    
    // Verificar se a tela de login foi removida (verificar se o app é visível)
    const loginPage = await page.$('#login-page');
    const loginPageVisible = await loginPage?.isVisible() || false;
    
    console.log('Login page still visible:', loginPageVisible);
    
    // Verificar se estamos vendo a tela do app
    const appElement = await page.$('#app');
    const appDisplay = await page.evaluate(() => {
      return window.getComputedStyle(document.getElementById('app')!).display;
    });
    
    console.log('App display:', appDisplay);
    
    // Verificar se existe conteúdo do app (sidebar ou header)
    const sidebar = await page.$('#sidebar');
    expect(sidebar).toBeTruthy();
    
    // Verificar se o nome do usuário foi carregado
    const userLabel = await page.textContent('#header-perfil-label');
    console.log('User label:', userLabel);
    expect(userLabel).not.toBe('LOGIN');
    
    console.log('✅ Login test passed!');
  });

  test('should show error with invalid credentials', async ({ page }) => {
    await page.goto('http://localhost:3000');
    
    // Preencher com credenciais inválidas
    await page.fill('#login-email', 'invalid@escola.pr.gov.br');
    await page.fill('#login-senha', 'wrongpassword');
    
    // Clica no botão de login
    await page.click('#btn-login-submit');
    
    // Aguardar mensagem de erro
    await page.waitForTimeout(1000);
    
    // Verificar se há mensagem de erro
    const errorDiv = await page.$('#login-error');
    const errorVisible = await errorDiv?.isVisible() || false;
    
    console.log('Error visible:', errorVisible);
    
    // Verificar se estamos ainda na página de login
    const loginPage = await page.$('#login-page');
    const isVisible = await loginPage?.isVisible() || false;
    
    expect(isVisible).toBe(true);
    expect(errorVisible).toBe(true);
    
    console.log('✅ Invalid credentials test passed!');
  });
});
