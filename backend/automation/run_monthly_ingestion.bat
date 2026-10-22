@echo off
setlocal

cd /d "%~dp0.."

echo Starting MedTek monthly data ingestion...

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Python environment not found.
    exit /b 1
)

".venv\Scripts\python.exe" "automation\monthly_ingestion.py"

if errorlevel 1 (
    echo ERROR: Monthly ingestion failed.
    exit /b 1
)

echo Monthly ingestion completed successfully.
exit /b 0
