@echo off
rem Start the FastAPI backend on http://localhost:8000
setlocal
cd /d "%~dp0backend"
if not exist ".venv\Scripts\python.exe" (
  echo backend\.venv not found. Run setup.bat first.
  exit /b 1
)
if not exist ".env" copy ".env.example" ".env" >nul
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 %*
