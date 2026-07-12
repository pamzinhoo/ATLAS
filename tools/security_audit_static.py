"""Auditoria estática defensiva simples para o ATLAS.
Não faz pentest nem chamadas externas; apenas procura padrões de risco no código.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
checks = []

def read(rel):
    return (ROOT / rel).read_text(encoding='utf-8', errors='ignore')

def ok(name, detail=''):
    checks.append(('OK', name, detail))

def warn(name, detail=''):
    checks.append(('WARN', name, detail))

def fail(name, detail=''):
    checks.append(('FAIL', name, detail))

main = read('backend/main.py')
if 'openapi_url="/openapi.json" if _debug_docs_enabled else None' in main:
    ok('OpenAPI condicionado por DEV_MODE')
else:
    fail('OpenAPI condicionado por DEV_MODE', 'backend/main.py')

if 'StaticFiles' in main:
    fail('StaticFiles direto encontrado', 'Remover StaticFiles para uploads sensíveis')
else:
    ok('Sem StaticFiles direto para uploads')

if 'PUBLIC_UPLOAD_DIRS = {"fotos"}' in main and '"mural"' in re.search(r'PRIVATE_UPLOAD_DIRS = \{([^}]+)\}', main).group(1):
    ok('Uploads sensíveis privados', 'mural/comunicados/documentos/tarefas/justificativas não ficam públicos')
else:
    warn('Uploads sensíveis privados', 'Revisar PUBLIC_UPLOAD_DIRS/PRIVATE_UPLOAD_DIRS')

config = read('backend/config.py')
if 'SECRET_KEY deve ser definido fora do codigo em producao' in config and 'DATABASE_URL de producao deve apontar' in config:
    ok('Guards de produção no config')
else:
    warn('Guards de produção no config')

sw = read('frontend/sw.js')
if re.search(r"const CACHE = 'atlas-v\d+'", sw) and "'/assets/js/icons.js'" in sw:
    ok('Service Worker atualizado para deploy dos ícones')
else:
    fail('Service Worker atualizado para deploy dos ícones')

headers = read('frontend/_headers')
for h in ['Content-Security-Policy', 'X-Frame-Options', 'X-Content-Type-Options', 'Referrer-Policy', 'Permissions-Policy']:
    (ok if h in headers else fail)(f'Header {h}')

for rel in ['frontend/assets/js/comunicados.js', 'frontend/assets/js/tarefas.js', 'frontend/assets/js/documentos.js', 'frontend/assets/js/mural.js']:
    text = read(rel)
    if 'function esc(' in text:
        ok(f'escape HTML em {rel}')
    else:
        warn(f'escape HTML em {rel}')

admin = read('backend/routers/admin.py')
if 'class AlunoUpdateRestrito' in admin and 'body: AlunoUpdateRestrito' in admin:
    ok('Mass assignment de aluno mitigado')
else:
    fail('Mass assignment de aluno mitigado')

notas = read('backend/routers/notas.py')
if 'def _ensure_boletim_access' in notas and 'current_user: Usuario = Depends(get_current_user)' in notas:
    ok('Boletim/PDF usa usuário autenticado e helper de acesso')
else:
    fail('Boletim/PDF usa usuário autenticado e helper de acesso')

docs = read('backend/routers/documentos.py')
if 'Professor não baixa documento privado' in docs or 'Professor nao baixa documento privado' in docs:
    ok('Documentos privados bloqueiam professor')
else:
    warn('Documentos privados bloqueiam professor')

print('# Resultado da auditoria estática ATLAS')
for status, name, detail in checks:
    line = f'- [{status}] {name}'
    if detail:
        line += f' — {detail}'
    print(line)

fail_count = sum(1 for s,_,__ in checks if s == 'FAIL')
warn_count = sum(1 for s,_,__ in checks if s == 'WARN')
print(f'\nResumo: {len(checks)-fail_count-warn_count} OK, {warn_count} WARN, {fail_count} FAIL')
raise SystemExit(1 if fail_count else 0)
