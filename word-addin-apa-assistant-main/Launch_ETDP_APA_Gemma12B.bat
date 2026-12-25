@echo off
setlocal

rem Personal launcher for the Word APA 7 add-in with local Gemma 4:12B.
rem The PowerShell script sets ETDP_ENABLE_LOCAL_PROVIDER=1 and ETDP_GEMMA_VARIANT=12B.

cd /d "%~dp0"
echo Stopping any previous ETDP APA server...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_word_apa_assistant.ps1" >nul 2>&1

echo Starting ETDP APA with Gemma 4:12B and opening Word...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_word_apa_assistant.ps1" -SideloadDesktop

if errorlevel 1 (
    echo.
    echo The launcher reported an error. Check the messages above and the server log.
    pause
)

endlocal
