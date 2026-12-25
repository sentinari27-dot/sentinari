@echo off
setlocal
cd /d "%~dp0"
if exist ".env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in (".env") do (
        if /i "%%A"=="DATABASE_URL" set "DATABASE_URL=%%B"
    )
)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" scripts\diagnose_retrieval.py
) else (
    py -3 scripts\diagnose_retrieval.py
)
echo.
pause
