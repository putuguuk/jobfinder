@echo off
title JobFinder dashboard
cd /d "%~dp0"
call "tools\setup.bat" || exit /b 1
".venv\Scripts\python.exe" -m jobfinder.web
if errorlevel 1 pause
