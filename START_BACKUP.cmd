@echo off
cd /d "%~dp0"
python backup_gui.py
if errorlevel 1 (
  echo.
  echo Backup app failed to start. Check that Python is installed.
  pause
)
