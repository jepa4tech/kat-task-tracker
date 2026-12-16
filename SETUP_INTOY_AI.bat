@echo off
cd /d "%~dp0"
echo ==========================================
echo KAT V1.4 - Intoy Assistant Setup (Windows)
echo ==========================================
echo.
where ollama >nul 2>nul
if errorlevel 1 (
  echo Ollama is not installed or is not in PATH.
  echo Install Ollama for Windows first, then run this setup again.
  pause
  exit /b 1
)
echo [1/2] Preparing Intoy AI model...
ollama pull llama3.2:3b
echo.
echo [2/2] Installing Python packages...
py -m pip install -r requirements.txt
echo.
echo Setup complete.
echo Run RUN_KAT.bat
pause
