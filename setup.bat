@echo off
rem One-time setup: backend venv (Python 3.10/3.11) + packages, and frontend npm packages.
rem Usage: setup.bat [path\to\python.exe]   (defaults to "py -3.11", then "py -3.10")
setlocal
cd /d "%~dp0"

set "PY=%~1"
if "%PY%"=="" (
  py -3.11 --version >nul 2>&1 && set "PY=py -3.11"
)
if "%PY%"=="" (
  py -3.10 --version >nul 2>&1 && set "PY=py -3.10"
)
if "%PY%"=="" (
  echo Python 3.10 or 3.11 is required ^(PaddlePaddle 2.6.2 has no wheels for 3.12+^).
  echo Install it, or pass its path: setup.bat C:\path\to\python.exe
  exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo Creating backend\.venv with %PY% ...
  %PY% -m venv backend\.venv || exit /b 1
)
set "VPY=backend\.venv\Scripts\python.exe"
"%VPY%" -m pip install --upgrade pip setuptools wheel || exit /b 1
"%VPY%" -m pip install -r backend\requirements.txt || exit /b 1
rem paddleocr pulls extra OpenCV builds; keep exactly one (headless)
"%VPY%" -m pip uninstall -y opencv-python opencv-contrib-python opencv-python-headless
"%VPY%" -m pip install --no-deps opencv-python-headless==4.11.0.86 || exit /b 1
rem optional extras: failures here do not stop the app
"%VPY%" -m pip install reportlab==5.0.1 pyzbar==0.1.9 google-genai==2.25.0
"%VPY%" -m pip install protobuf==3.20.2
if not exist "backend\.env" copy "backend\.env.example" "backend\.env" >nul

pushd frontend
if not exist ".env" copy ".env.example" ".env" >nul
call npm install || (popd & exit /b 1)
popd

echo.
echo Setup complete. Start the app with run_backend.bat and run_frontend.bat
