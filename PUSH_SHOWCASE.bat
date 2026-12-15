@echo off
cd /d "D:\sentinari"
echo ===================================================
echo Pushing Sentinari to Bitbucket
echo 1. bitbucket - App repo (sentinari/sentinari2.0)
echo 2. showcase  - Static site (sentinari/sentinari.bitbucket.io)
echo ===================================================
echo.

echo [1/2] Pushing app to bitbucket...
git push bitbucket main
if errorlevel 1 (
    echo [ERROR] Push to sentinari/sentinari2.0 failed.
    pause
    exit /b 1
)
echo [SUCCESS] App pushed to https://bitbucket.org/sentinari/sentinari2.0

echo.
echo [2/2] Publishing showcase to the Bitbucket static site...
if "%BITBUCKET_SHOWCASE_URL%"=="" (
    echo [ERROR] BITBUCKET_SHOWCASE_URL is not set.
    echo Create the repo sentinari/sentinari.bitbucket.io in Bitbucket first.
    echo Then set BITBUCKET_SHOWCASE_URL to its clone URL with an access token.
    set "PUSH_FAILED=1"
    goto :done
)
python scripts\publish_bitbucket_showcase.py
if errorlevel 1 (
    echo [ERROR] Showcase publish failed.
    set "PUSH_FAILED=1"
) else (
    echo [SUCCESS] Showcase published to https://sentinari.bitbucket.io
)

:done
echo.
echo ===================================================
if "%PUSH_FAILED%"=="1" (
    echo FAILED: The app or the showcase was not updated.
    echo Check the message above, then rerun this script.
    echo ===================================================
    pause
    exit /b 1
) else (
    echo SUCCESS: App and showcase are synchronized on Bitbucket.
    echo ===================================================
    pause
    exit /b 0
)
