@echo off
setlocal
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\DocEcho\venv\Scripts\python.exe"
if not exist "%PY%" if exist "%LOCALAPPDATA%\DocuMind\venv\Scripts\python.exe" set "PY=%LOCALAPPDATA%\DocuMind\venv\Scripts\python.exe"
if not exist "%PY%" (
    py -3.12 -m venv "%LOCALAPPDATA%\DocEcho\venv" || goto fail
)
"%PY%" -c "from importlib.util import find_spec; assert all(find_spec(m) for m in 'fastapi uvicorn qdrant_client langgraph pypdfium2 rapidocr_onnxruntime openpyxl docx httpx PIL duckdb'.split())" 2>nul
if errorlevel 1 (
    "%PY%" -m ensurepip || goto fail
    "%PY%" -m pip install -r requirements.txt || goto fail
)
if /I "%~1"=="voice" (
    "%PY%" -m docecho.install_voice || goto fail
    pause
    exit /b 0
)
if /I "%~1"=="accounts" (
    "%PY%" -m docecho.accounts
    pause
    exit /b
)
if /I "%~1"=="policies" (
    "%PY%" -c "import os; from docecho.server import ROOT; folder=ROOT/'policies'; folder.mkdir(parents=True,exist_ok=True); os.startfile(folder)" || goto fail
    exit /b 0
)
"%PY%" run.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Unable to start DocEcho. Check the messages above.
pause
exit /b 1
