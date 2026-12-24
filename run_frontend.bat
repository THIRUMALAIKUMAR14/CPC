@echo off
rem Start the React dashboard on http://localhost:5173
setlocal
cd /d "%~dp0frontend"
if not exist ".env" copy ".env.example" ".env" >nul
if not exist "node_modules" call npm install || exit /b 1
call npm run dev -- --port 5173 --strictPort %*
