@echo off
cd /d "%APPDATA%\clashmi\clashmi\CampusMonitor" || exit /b 1
if exist disabled del /q disabled
start "" "E:\anaconda3\pythonw.exe" "%CD%\Monitor.py" --start
