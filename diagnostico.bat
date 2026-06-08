@echo off
title ATLAS - Diagnostico
echo ==========================================
echo  DIAGNOSTICO DO AMBIENTE ATLAS
echo ==========================================
echo.

echo [1] Diretorio atual:
echo %~dp0
echo.

echo [2] Verificando venv na raiz:
if exist "%~dp0venv\Scripts\python.exe" (
    echo     ENCONTRADO: %~dp0venv\Scripts\python.exe
) else (
    echo     NAO encontrado em: %~dp0venv\Scripts\python.exe
)
echo.

echo [3] Verificando venv no backend:
if exist "%~dp0backend\venv\Scripts\python.exe" (
    echo     ENCONTRADO: %~dp0backend\venv\Scripts\python.exe
) else (
    echo     NAO encontrado em: %~dp0backend\venv\Scripts\python.exe
)
echo.

echo [4] Verificando Python no PATH:
where python 2>&1
echo.

echo [5] Versao do Python:
python --version 2>&1
echo.

echo [6] Arquivos na raiz do projeto:
dir "%~dp0" /b
echo.

echo [7] Arquivos no backend:
dir "%~dp0backend\" /b 2>&1
echo.

echo ==========================================
echo  Copie o resultado acima e compartilhe!
echo ==========================================
pause
