@echo off
REM Makes sure Python and the app's private environment (.venv) are ready.
REM Called by "Start JobFinder.bat" and "Open Claude.bat". Safe to run any time.
cd /d "%~dp0.."

if exist ".venv\Scripts\python.exe" goto :deps

where py >nul 2>nul
if %errorlevel%==0 (set "PYLAUNCH=py -3") else (
  where python >nul 2>nul
  if errorlevel 1 goto :nopython
  set "PYLAUNCH=python"
)
echo.
echo  First-time setup: preparing JobFinder (this takes a minute or two)...
%PYLAUNCH% -m venv .venv || goto :fail

:deps
REM Re-install only when pyproject.toml changed since the last install.
set "STAMP=.venv\.installed"
if exist "%STAMP%" (
  for %%A in (pyproject.toml) do set "SRC=%%~tA"
  set /p INSTALLED=<"%STAMP%"
)
if exist "%STAMP%" if "%INSTALLED%"=="%SRC%" goto :ok
echo  Installing components...
".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -e ".[dev]" || goto :fail
for %%A in (pyproject.toml) do echo %%~tA>"%STAMP%"

:ok
if not exist data mkdir data
if not exist jobs mkdir jobs
if not exist inbox mkdir inbox
exit /b 0

:nopython
echo.
echo  Python is not installed on this computer.
echo  A download page will open. Install Python 3.12 and TICK the box
echo  "Add python.exe to PATH" on the first screen, then run this again.
start "" https://www.python.org/downloads/windows/
pause
exit /b 1

:fail
echo.
echo  Setup failed. Take a screenshot of this window and send it for help,
echo  or open Claude in this folder and ask it to fix the setup.
pause
exit /b 1
