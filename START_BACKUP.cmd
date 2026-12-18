@rem © 2026 P. Procyk. All rights reserved.
@rem Proprietary and confidential intellectual property of P. Procyk.
@rem Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
@echo off
cd /d "%~dp0"
python backup_gui.py
if errorlevel 1 (
  echo.
  echo Backup app failed to start. Check that Python is installed.
  pause
)
