@echo off
title ATLAS - Sistema Escolar
color 1F

echo.
echo  ================================================================
echo    ATLAS - Ambiente Tecnologico de Logistica Academica e Servicos
echo  ================================================================
echo.

:: Caminhos do projeto
set ROOT=%~dp0
set VENV_PYTHON=%ROOT%venv\Scripts\python.exe
set FRONTEND_DIR=%ROOT%frontend
set BACKEND_DIR=%ROOT%backend

if not exist "%VENV_PYTHON%" (
    echo [INFO] Venv nao encontrado. Criando ambiente virtual em: %ROOT%venv
    py -3 -m venv "%ROOT%venv" >nul 2>&1
    if errorlevel 1 (
        python -m venv "%ROOT%venv"
    )
)

if not exist "%VENV_PYTHON%" (
    echo [ERRO] Nao foi possivel criar o venv em: %VENV_PYTHON%
    echo Instale Python 3 e tente novamente.
    pause
    exit /b 1
)

echo [OK] Python: %VENV_PYTHON%
"%VENV_PYTHON%" --version

:: Liberar porta 3000 e 8000
echo [INFO] Liberando portas 3000 e 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":3000 " ^| findstr "LISTENING"') do (
    taskkill /PID %%a /F >nul 2>&1
)
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8000 " ^| findstr "LISTENING"') do (
    taskkill /PID %%a /F >nul 2>&1
)
echo [OK] Portas liberadas.

:: Ir para o backend
cd /d "%BACKEND_DIR%"

:: Instalar dependencias se necessario
if not exist ".deps_ok" (
    echo [INFO] Instalando dependencias...
    "%VENV_PYTHON%" -m pip install --upgrade pip -q
    "%VENV_PYTHON%" -m pip install -r requirements.txt -q
    if errorlevel 1 (
        echo [ERRO] Falha ao instalar dependencias.
        pause
        exit /b 1
    )
    echo instalado > .deps_ok
    echo [OK] Dependencias instaladas.
)

:: Garantir driver MySQL
"%VENV_PYTHON%" -c "import pymysql" >nul 2>&1
if errorlevel 1 (
    "%VENV_PYTHON%" -m pip install -r requirements.txt -q
)

:: Criar .env se nao existir
if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [AVISO] Arquivo .env criado a partir do .env.example
    )
)

:: Inicializar banco
echo [INFO] Inicializando banco...
"%VENV_PYTHON%" seed.py
if errorlevel 1 (
    echo [ERRO] Falha ao inicializar banco. Verifique o arquivo backend\.env
    pause
    exit /b 1
)

echo.
echo  ================================================================
echo   Backend:   http://localhost:8000
echo   Frontend:  http://localhost:3000
echo   API Docs:  http://localhost:8000/docs
echo  ================================================================
echo.
echo  Credenciais:
echo   admin@escola.pr.gov.br       / admin123
echo   coordenacao@escola.pr.gov.br / coord123
echo   joao.silva@escola.pr.gov.br  / prof123
echo   carlos.alves@escola.pr.gov.br / aluno123
echo   responsavel1@escola.pr.gov.br / resp123
echo  	diretor@escola.pr.gov.br / diretor123
echo.

:: Iniciar frontend em janela separada
start "ATLAS Frontend" cmd /k cd /d "%FRONTEND_DIR%" ^& "%VENV_PYTHON%" -m http.server 3000

:: Aguardar e abrir navegador
timeout /t 2 /nobreak >nul
start "" "http://localhost:3000"

:: Iniciar backend
"%VENV_PYTHON%" -m uvicorn main:app --reload --host 0.0.0.0 --port 8000

pause