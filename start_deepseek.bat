@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv
  if errorlevel 1 goto :fail
)
.venv\Scripts\python.exe -c "import fastapi, uvicorn, pandas, numpy, scipy, httpx" >nul 2>&1
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 goto :fail
)
.venv\Scripts\python.exe start_deepseek.py
pause
goto :eof
:fail
echo Setup failed. Check Python 3.12 and network.
pause
