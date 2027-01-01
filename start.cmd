@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m src.live
if errorlevel 1 pause
