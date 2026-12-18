@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set PY=%LOCALAPPDATA%\Python\bin\python.exe
echo ===== %date% %time% >> run.log
"%PY%" collect.py >> run.log 2>&1 && "%PY%" report.py >> run.log 2>&1
echo exit=%errorlevel% >> run.log
