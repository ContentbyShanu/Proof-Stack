@echo off
setlocal
cd /d "%~dp0"
set PYTHON=py -3.12
%PYTHON% --version >nul 2>&1
if errorlevel 1 (
  echo Python 3.12 is required. Install it and run this file again.
  pause
  exit /b 2
)
if not exist .venv\Scripts\python.exe %PYTHON% -m venv .venv
.venv\Scripts\python.exe -c "import flet,flet_cli,flet_web,flet_desktop,fastapi,networkx,reportlab" >nul 2>&1
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Dependency installation failed. Check internet and Python version.
    pause
    exit /b 3
  )
)
.venv\Scripts\python.exe -m pytest -q
if errorlevel 1 (
  echo Tests failed. See the errors above.
  pause
  exit /b 4
)
.venv\Scripts\flet.exe run --web app/main.py
pause
