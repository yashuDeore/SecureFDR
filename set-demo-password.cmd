@echo off
rem Lets you choose one password for all demo accounts and unlocks them.
cd /d "%~dp0backend"
"%USERPROFILE%\.securefdr-venv\Scripts\python.exe" -m app.cli demo-password
