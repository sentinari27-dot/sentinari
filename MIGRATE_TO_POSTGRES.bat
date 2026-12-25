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
docker compose -f docker-compose.pgvector-local.yml up -d --wait --wait-timeout 120 sentinari-pgvector
if errorlevel 1 (
    echo Could not start the local PostgreSQL container.
    pause
    exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
    echo Python environment not found at .venv\Scripts\python.exe
    pause
    exit /b 1
)
echo.
echo Source SQLite is read-only during migration and will remain in place.
echo The migration stops if the target vector dimension is incompatible.
echo This imports documents, chunks, stored embeddings and pattern records.
echo.
".venv\Scripts\python.exe" scripts\migrate_sqlite_to_pgvector.py --sqlite data\sentinari.db --vector-dim 1024
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" echo Migration stopped or failed. Review the message above; SQLite is unchanged.
pause
exit /b %RESULT%
