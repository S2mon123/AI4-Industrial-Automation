@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
 start "" ".venv\Scripts\pythonw.exe" "desktop.py"
 exit /b
)
echo Run setup.cmd first.
pause
