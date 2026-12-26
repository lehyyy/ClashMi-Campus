@echo off
chcp 65001 >nul
"E:\anaconda3\python.exe" -X utf8 "%~dp0Campus.py"
if /i not "%~1"=="silent" pause
