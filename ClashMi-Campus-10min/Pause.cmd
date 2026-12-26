@echo off
cd /d "%APPDATA%\clashmi\clashmi\CampusMonitor" || exit /b 1
echo paused>disabled
echo Paused. A check already in progress may take a minute to finish.
pause
