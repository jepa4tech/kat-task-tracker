@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
title KAT - Release New Version
set "REPO=jepa4tech/kat-task-tracker"
set "WORKFLOW=release.yml"

echo ==========================================================
echo   KAT Task Tracker - Release New Version
echo ==========================================================
echo  GitHub builds the Windows installer and the Mac disk image
echo  from the code on GitHub, tests both, and publishes them.
echo  Nothing is built on this PC.
echo.

rem ---------------------------------------------------------- 1. GitHub CLI (one time)
where gh >nul 2>nul
if errorlevel 1 (
  echo [Setup] Installing the GitHub command-line tool ^(one time^)...
  winget install --id GitHub.cli -e --silent --accept-source-agreements --accept-package-agreements
  set "PATH=!PATH!;%ProgramFiles%\GitHub CLI;%LOCALAPPDATA%\Programs\GitHub CLI"
)
where gh >nul 2>nul
if errorlevel 1 (
  echo.
  echo Could not find the GitHub command-line tool.
  echo Install it from https://cli.github.com , then double-click this file again.
  goto :fail
)

rem ---------------------------------------------------------- 2. Sign in (one time)
gh auth status >nul 2>nul
if errorlevel 1 (
  echo [Setup] Sign in to GitHub as jepa4tech. Copy the code it shows, press Enter,
  echo         and paste the code in the browser page that opens.
  gh auth login --hostname github.com --git-protocol https --web
  gh auth status >nul 2>nul
  if errorlevel 1 (
    echo Sign-in did not finish.
    goto :fail
  )
)

rem ---------------------------------------------------------- 3. Version number
set "LAST="
set "NEXT="
for /f "usebackq delims=" %%v in (`gh release view -R %REPO% --json tagName -q .tagName 2^>nul`) do set "LAST=%%v"
if defined LAST (
  set "LAST=!LAST:v=!"
  for /f "tokens=1-3 delims=." %%a in ("!LAST!") do (
    set /a PATCH=%%c+1
    set "NEXT=%%a.%%b.!PATCH!"
  )
  echo Latest release on GitHub: v!LAST!
) else (
  for /f "usebackq delims=" %%v in (`gh api repos/%REPO%/contents/VERSION -H "Accept: application/vnd.github.raw" 2^>nul`) do set "NEXT=%%v"
  if not defined NEXT set "NEXT=1.5.0"
  echo No releases yet - this will be the first one.
)
echo.
:ask_version
set "VERSION=!NEXT!"
set /p "VERSION=Version to release [!NEXT!]: "
set "VERSION=!VERSION: =!"
if "!VERSION!"=="" set "VERSION=!NEXT!"
if /i "!VERSION:~0,1!"=="v" set "VERSION=!VERSION:~1!"
rem (a pipe would run in a new cmd without delayed expansion, so check via a file)
> "%TEMP%\kat_version_check.txt" echo(!VERSION!
findstr /r "^[0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*$" "%TEMP%\kat_version_check.txt" >nul
if errorlevel 1 (
  echo   Please type a version like 1.5.1
  goto :ask_version
)
gh release view "v!VERSION!" -R %REPO% >nul 2>nul
if not errorlevel 1 (
  echo   v!VERSION! is already released. Choose a higher number.
  goto :ask_version
)

rem ---------------------------------------------------------- 4. What's new
set "NOTESFILE=%TEMP%\kat_release_notes.txt"
if exist "RELEASE_NOTES.txt" (
  copy /y "RELEASE_NOTES.txt" "!NOTESFILE!" >nul
  echo Using RELEASE_NOTES.txt as "What's new".
) else (
  set "NOTES="
  set /p "NOTES=What's new in this version (one line, optional): "
  > "!NOTESFILE!" echo(!NOTES!
)

rem ---------------------------------------------------------- 5. Confirm
echo.
echo Ready to build, test and publish KAT v!VERSION! for Windows and Mac.
set "OK="
set /p "OK=Type Y to continue: "
set "OK=!OK: =!"
if /i not "!OK!"=="Y" (
  echo Cancelled. Nothing was released.
  goto :end
)

rem ---------------------------------------------------------- 6. Start the GitHub build
set "BEFORE="
for /f "usebackq delims=" %%i in (`gh run list -R %REPO% --workflow %WORKFLOW% -L 1 --json databaseId -q ".[0].databaseId" 2^>nul`) do set "BEFORE=%%i"
if defined KAT_RELEASE_DRYRUN (
  echo [Dry run] Would start: gh workflow run %WORKFLOW% -f version=!VERSION! -f publish=true -F notes=@notes
  type "!NOTESFILE!"
  echo RELEASE-SCRIPT-DRYRUN-OK v!VERSION!
  goto :end
)
gh workflow run %WORKFLOW% -R %REPO% --ref main -f version=!VERSION! -f publish=true -F "notes=@!NOTESFILE!"
if errorlevel 1 (
  echo Could not start the build on GitHub.
  goto :fail
)
echo Build started. Looking it up...
set "RUN="
for /l %%n in (1,1,20) do (
  if not defined RUN (
    timeout /t 3 /nobreak >nul
    for /f "usebackq delims=" %%i in (`gh run list -R %REPO% --workflow %WORKFLOW% -L 1 --json databaseId -q ".[0].databaseId" 2^>nul`) do (
      if not "%%i"=="!BEFORE!" set "RUN=%%i"
    )
  )
)
if not defined RUN (
  echo The build started, but I could not find it. Watch it here:
  echo   https://github.com/%REPO%/actions
  start "" "https://github.com/%REPO%/actions"
  goto :end
)

rem ---------------------------------------------------------- 7. Follow it until done
echo.
echo Building and testing on GitHub. This usually takes 10-25 minutes
echo (Mac builds sometimes wait in a queue). You can close this window;
echo the release continues on GitHub.
echo   https://github.com/%REPO%/actions/runs/!RUN!
echo.
gh run watch !RUN! -R %REPO% --exit-status --interval 30
if errorlevel 1 (
  echo.
  echo ==========================================================
  echo   NOT RELEASED - a build or test step failed.
  echo   Details: https://github.com/%REPO%/actions/runs/!RUN!
  echo ==========================================================
  start "" "https://github.com/%REPO%/actions/runs/!RUN!"
  goto :fail
)

echo.
echo ==========================================================
echo   Released KAT v!VERSION!
echo   Download page: https://github.com/%REPO%/releases/latest
echo ==========================================================
if exist "RELEASE_NOTES.txt" ren "RELEASE_NOTES.txt" "RELEASE_NOTES_v!VERSION!.txt"
start "" "https://github.com/%REPO%/releases/tag/v!VERSION!"
goto :end

:fail
echo.
pause
exit /b 1

:end
echo.
pause
exit /b 0
