@echo off
cd /d "%~dp0"
py kat_task_tracker.py
if errorlevel 1 (
  echo.
  echo KAT closed with an error. Check intoy_debug.log if present.
  pause
)
