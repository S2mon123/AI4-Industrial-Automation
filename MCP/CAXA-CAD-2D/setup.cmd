@echo off
cd /d "%~dp0"
python -c "import sys, tkinter; assert sys.version_info[:2]==(3,12)" || goto fail
python -m venv .venv || goto fail
".venv\Scripts\python.exe" -m pip install --only-binary=:all: -r requirements.txt || goto fail
".venv\Scripts\python.exe" tests\check.py || goto fail
".venv\Scripts\python.exe" tests\extra.py || goto fail
".venv\Scripts\python.exe" tests\release.py || goto fail
".venv\Scripts\python.exe" tests\assembly_test.py || goto fail
".venv\Scripts\python.exe" bootstrap.py || goto fail
call Launch.cmd
exit /b
:fail
echo Setup failed. Requires Python 3.12 x64 with tkinter.
pause
exit /b 1
