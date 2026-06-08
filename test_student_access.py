import requests
import json

response = requests.post('http://localhost:8000/api/auth/login', 
    json={'email': 'carlos.alves@escola.pr.gov.br', 'senha': 'aluno123'})

data = response.json()
print(json.dumps(data, indent=2))

user = data.get('user', {})
print(f"\nAccess Status: {user.get('access_status')}")
print(f"Responsavel Vinculado: {user.get('responsavel_vinculado')}")
print(f"Escola ID: {user.get('escola_id')}")
