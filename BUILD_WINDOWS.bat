@echo off
setlocal
cd /d "%~dp0"
echo ==============================================
echo KAT V1.4 RC8 - TESTED WINDOWS BUILD
echo ==============================================
echo.
echo [1/3] Creating clean starter database and running V1.4 regression tests...
py MAKE_STARTER_DB.py
if errorlevel 1 (
  echo BUILD STOPPED: could not create the starter database.
  pause
  exit /b 1
)
py SELF_TEST_V14.py
if errorlevel 1 (
  echo.
  echo BUILD STOPPED: SELF_TEST_V14.py failed.
  pause
  exit /b 1
)
echo.
echo [2/3] Ensuring PyInstaller is installed...
py -m pip install pyinstaller
if errorlevel 1 (
  echo BUILD STOPPED: Could not install PyInstaller.
  pause
  exit /b 1
)
echo.
echo [3/3] Building KAT Task Tracker...
if exist build rmdir /s /q build
if exist "dist\KAT Task Tracker" rmdir /s /q "dist\KAT Task Tracker"
py -m PyInstaller --noconfirm --clean --windowed --onedir ^
  --name "KAT Task Tracker" ^
  --icon "assets\kat_icon.ico" ^
  --add-data "assets;assets" ^
  --add-data "starter_db\kat_tracker.db;." ^
  --add-data "intoy_tts_windows.ps1;." ^
  --add-data "intoy_wake_windows.ps1;." ^
  kat_task_tracker.py
if errorlevel 1 (
  echo.
  echo BUILD FAILED.
  pause
  exit /b 1
)
echo.
echo BUILD COMPLETE:
echo   dist\KAT Task Tracker\KAT Task Tracker.exe
echo.
pause
