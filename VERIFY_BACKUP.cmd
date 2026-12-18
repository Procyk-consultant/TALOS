@echo off
cd /d "%~dp0"
python -c "from backup_runtime import BackupRuntime; print(BackupRuntime().run_mode('verify'))"
if errorlevel 1 pause
