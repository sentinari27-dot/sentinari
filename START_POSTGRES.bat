@echo off
setlocal
cd /d "%~dp0"
if not exist ".env" (
    echo Missing .env. Copy .env.example to .env and set the PostgreSQL password.
    pause
    exit /b 1
)
docker compose -f docker-compose.pgvector-local.yml up -d --wait --wait-timeout 120 sentinari-pgvector
if errorlevel 1 (
    echo PostgreSQL with pgvector did not start. Check Docker Desktop and .env.
    pause
    exit /b 1
)
docker compose -f docker-compose.pgvector-local.yml ps
echo.
echo Local pgvector is available on 127.0.0.1:5433.
pause
