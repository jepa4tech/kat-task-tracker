@echo off
cd /d "%~dp0"
echo ==========================================
echo KAT - Intoy Assistant Setup (Windows)
echo ==========================================
echo.
echo [1/2] Installing Python packages...
py -m pip install -r requirements.txt
echo.
echo [2/2] Installing Ollama (if needed) and the recommended AI model...
py kat_ollama.py setup
echo.
echo Setup complete.
echo Run RUN_KAT.bat
pause
