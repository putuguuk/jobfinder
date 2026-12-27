@echo off
title JobFinder - Claude
cd /d "%~dp0"
call "tools\setup.bat" || exit /b 1

REM Start the dashboard in its own window if it isn't running yet.
powershell -NoProfile -Command "try { (New-Object Net.Sockets.TcpClient('127.0.0.1',8765)).Close(); exit 0 } catch { exit 1 }" >nul 2>nul
if errorlevel 1 start "JobFinder dashboard" /min cmd /c ""%~dp0Start JobFinder.bat""

where claude >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Claude Code is not installed yet. See HANDOFF.md / README.md, step 1.
  start "" https://claude.com/claude-code
  pause
  exit /b 1
)
echo.
echo  Talk to Claude below. Try: "What's on my dashboard?" or "Find me jobs."
echo.
claude
