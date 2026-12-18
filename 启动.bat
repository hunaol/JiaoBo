@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo   正在启动值班排班系统...
echo.
python backend\app.py
pause
