@echo off
cd /d "%~dp0"
if not exist "chatgpt_full_archive\diagnostics" mkdir "chatgpt_full_archive\diagnostics"
python backup_gui.py --daily >> "chatgpt_full_archive\diagnostics\daily-console.log" 2>&1
exit /b %errorlevel%
