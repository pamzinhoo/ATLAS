import requests
import json
import os

api_url = os.environ.get('ATLAS_E2E_API_URL')
email = os.environ.get('ATLAS_E2E_EMAIL')
senha = os.environ.get('ATLAS_E2E_PASSWORD')

if not api_url or not email or not senha:
    raise SystemExit('Credenciais E2E não configuradas.')

response = requests.post(f'{api_url.rstrip("/")}/auth/login', 
    json={'email': email, 'senha': senha})

data = response.json()
print(json.dumps(data, indent=2))

user = data.get('user', {})
print(f"\nAccess Status: {user.get('access_status')}")
print(f"Responsavel Vinculado: {user.get('responsavel_vinculado')}")
print(f"Escola ID: {user.get('escola_id')}")
