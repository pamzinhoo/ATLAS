@echo off
title ATLAS - Frontend
color 1F

set VENV_PYTHON=%~dp0backend\venv\Scripts\python.exe

if not exist "%VENV_PYTHON%" (
    set VENV_PYTHON=python
)

echo.
echo  Iniciando servidor frontend em http://localhost:3000
echo  Pressione Ctrl+C para parar.
echo.

start "" http://localhost:3000
"%VENV_PYTHON%" -m http.server 3000 --directory "%~dp0frontend"

pause
