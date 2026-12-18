@rem © 2026 P. Procyk. All rights reserved.
@rem Proprietary and confidential intellectual property of P. Procyk.
@rem Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
@echo off
cd /d "%~dp0"
python -c "from backup_runtime import BackupRuntime; print(BackupRuntime().run_mode('verify'))"
if errorlevel 1 pause
