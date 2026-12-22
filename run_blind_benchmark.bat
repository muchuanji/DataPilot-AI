@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 echo Start DataPilot using start_deepseek.bat first.
 pause
 goto :eof
)
echo This will run 20 synthetic-data questions via the configured local server.
echo API usage will be billed by your provider.
set /p CONFIRM=Continue? Type Y: 
if /I not "%CONFIRM%"=="Y" goto :eof
.venv\Scripts\python.exe benchmark_v02.py --suite blind
pause
