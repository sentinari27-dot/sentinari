@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not exist ".env" (
    echo Missing .env. Copy .env.example to .env and set the PostgreSQL password.
    pause
    exit /b 1
)
for /f "usebackq eol=# tokens=1,* delims==" %%A in (".env") do (
    if /i "%%A"=="DATABASE_URL" set "DATABASE_URL=%%B"
)
if not defined DATABASE_URL (
    echo DATABASE_URL is missing from .env.
    pause
    exit /b 1
)
call "%~dp0START_POSTGRES.bat"
if errorlevel 1 exit /b 1
call "%~dp0Sentinari-server\launch-all.bat"
