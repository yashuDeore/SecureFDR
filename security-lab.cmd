@echo off
rem Opens the practice tool for testing the security of your own running SecureFDR.
cd /d "%~dp0backend"
"%USERPROFILE%\.securefdr-venv\Scripts\python.exe" scripts\lab.py
pause
