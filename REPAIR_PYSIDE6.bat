@echo off
cd /d "%~dp0"
echo ==============================================
echo KAT - Repair PySide6 (window toolkit)
echo ==============================================
echo.
py --version
echo.
echo [1/3] Removing the damaged PySide6 install...
py -m pip uninstall -y PySide6 PySide6_Essentials PySide6_Addons shiboken6
echo.
echo [2/3] Reinstalling PySide6 and the other KAT requirements...
py -m pip install --upgrade pip
py -m pip install --no-cache-dir --force-reinstall PySide6
py -m pip install -r requirements.txt
echo.
echo [3/3] Testing...
py -c "from PySide6.QtCore import QTimer; from PySide6.QtWidgets import QApplication; print(\"PySide6 OK - you can now open KAT with RUN_KAT.bat\")"
if errorlevel 1 (
  echo.
  echo PySide6 still cannot load. Install the Microsoft Visual C++ Redistributable x64:
  echo   https://aka.ms/vs/17/release/vc_redist.x64.exe
  echo Then restart the PC and run this file again.
  start "" "https://aka.ms/vs/17/release/vc_redist.x64.exe"
)
echo.
pause
