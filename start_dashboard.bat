@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo ========================================
echo  Crypto Hack Bot - Dashboard
echo ========================================
python web_dashboard.py --host 0.0.0.0
pause