@echo off
rem Starts SecureFDR: sets up what is missing, then runs the API and the website.
rem The Python environment lives in your user folder because deep project paths can exceed Windows' limit.
setlocal
set "VENV=%USERPROFILE%\.securefdr-venv"
set "PATH=%ProgramFiles%\nodejs;%PATH%"
cd /d "%~dp0"
where node >nul 2>nul || (echo Node.js is missing. Install it from https://nodejs.org & goto failed)
if not exist "%VENV%\Scripts\python.exe" (
  echo Creating the Python environment...
  python -m venv "%VENV%" || goto failed
)
"%VENV%\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r backend\requirements-dev.txt || goto failed
rem Creates .env, or adds a secret that a newer version needs. Existing values stay as they are.
"%VENV%\Scripts\python.exe" backend\scripts\generate_env.py || goto failed
if not exist frontend\node_modules (
  echo Installing the website packages...
  pushd frontend & call npm ci --no-fund --no-audit & popd
)
if not exist frontend\node_modules goto failed
"%VENV%\Scripts\python.exe" backend\scripts\run.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo SecureFDR did not start. The message above says why.
if not defined SECUREFDR_NO_BROWSER pause
exit /b 1
