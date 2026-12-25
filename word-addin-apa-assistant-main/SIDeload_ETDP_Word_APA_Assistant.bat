@echo off
setlocal EnableExtensions
title ETDP Word APA 7 Assistant - Desktop Sideload

REM Run this file from the extracted project folder (beside manifest.xml).
cd /d "%~dp0"

echo.
echo ============================================================
echo   ETDP Word 365 APA 7 Assistant - Desktop Sideload
echo ============================================================
echo.

if not exist "manifest.xml" (
  echo ERROR: manifest.xml was not found.
  echo Please place this BAT file in the extracted project folder,
  echo in the same folder as manifest.xml and package.json.
  echo.
  pause
  exit /b 1
)

if not exist "package.json" (
  echo ERROR: package.json was not found.
  pause
  exit /b 1
)

where node.exe >nul 2>nul
if errorlevel 1 (
  echo ERROR: Node.js was not found.
  echo Install the current Node.js LTS version, then run this BAT again.
  echo https://nodejs.org/
  echo.
  pause
  exit /b 1
)

where npm.cmd >nul 2>nul
if errorlevel 1 (
  echo ERROR: npm was not found. Reinstall Node.js with the npm option enabled.
  echo.
  pause
  exit /b 1
)

echo [1/4] Installing project dependencies if needed...
if not exist "node_modules\.bin\office-addin-debugging.cmd" (
  call npm.cmd install
  if errorlevel 1 goto :failed
) else (
  echo Office add-in dependencies already exist; skipping npm install.
)

echo.
echo [2/4] Installing/trusting the localhost development certificate...
call npm.cmd run certs
if errorlevel 1 (
  echo.
  echo Certificate setup did not complete.
  echo Follow any Windows trust prompt, then run this BAT again.
  goto :failed
)

echo.
echo [3/4] Validating the Office add-in manifest...
call npm.cmd run validate
if errorlevel 1 goto :failed

echo.
echo [4/4] Starting the add-in and sideloading it into Word Desktop...
echo Keep this window open while using the add-in.
echo The Office add-in tools should launch Word and register the manifest.
echo.
call npm.cmd run sideload:desktop
if errorlevel 1 (
  echo.
  echo The sideload command returned an error.
  echo Check that Word Desktop is installed and signed in.
  echo If port 3000 is already in use, close the other local server and retry.
  goto :failed
)

echo.
echo Sideload command finished.
echo If Word is open, look on the Home ribbon for "ETDP Research Tools"
echo and "Open APA Assistant". Keep this window open if the server is running here.
echo.
pause
exit /b 0

:failed
echo.
echo SETUP DID NOT COMPLETE. The error above should indicate the failing step.
echo No Windows execution-policy changes or administrator-wide settings were made.
echo.
pause
exit /b 1
