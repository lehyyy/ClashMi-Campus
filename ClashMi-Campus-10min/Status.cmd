@echo off
chcp 65001 >nul
cd /d "%APPDATA%\clashmi\clashmi\CampusMonitor" || exit /b 1
if exist disabled (echo 已暂停) else (type heartbeat.txt)
echo.
echo 最近的检测记录
type status.txt
echo.
pause
