@echo off
cd /d "%~dp0"
python launcher.py --kiosk
if errorlevel 1 pause
