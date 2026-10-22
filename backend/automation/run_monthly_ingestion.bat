@echo off
setlocal

cd /d "%~dp0.."

echo Starting MedTek monthly data ingestion...

if not exist "logs" mkdir "logs"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd"') do set "RUN_DATE=%%i"
set "LOG_FILE=logs\monthly_ingestion_%RUN_DATE%.log"
echo [%DATE% %TIME%] Starting monthly data ingestion.>> "%LOG_FILE%"

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Python environment not found.
    echo [%DATE% %TIME%] ERROR: Python environment not found.>> "%LOG_FILE%"
    exit /b 1
)

".venv\Scripts\python.exe" "automation\monthly_ingestion.py" >> "%LOG_FILE%" 2>&1

if errorlevel 1 (
    echo ERROR: Monthly ingestion failed.
    echo [%DATE% %TIME%] ERROR: Monthly ingestion failed.>> "%LOG_FILE%"
    exit /b 1
)

echo Monthly ingestion completed successfully.
echo [%DATE% %TIME%] Monthly ingestion completed successfully.>> "%LOG_FILE%"
exit /b 0
