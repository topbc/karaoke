@echo off
chcp 65001 >nul
echo ============================================
echo   TOP.SARAWUT - Create Share ZIP Package
echo ============================================
echo.

if not exist "dist\TOP.SARAWUT\TOP.SARAWUT.exe" (
    echo [INFO] dist\TOP.SARAWUT\TOP.SARAWUT.exe not found. Running build.bat first...
    call build.bat
    if errorlevel 1 (
        echo [ERROR] Build failed!
        pause
        exit /b 1
    )
)

echo [1/2] Preparing package files...
set "STAGE=build\share_stage"
if exist "%STAGE%" rmdir /s /q "%STAGE%"
mkdir "%STAGE%\TOP.SARAWUT"

xcopy /e /i /y /q "dist\TOP.SARAWUT" "%STAGE%\TOP.SARAWUT\" >nul
copy /y "README.txt" "%STAGE%\TOP.SARAWUT\" >nul
copy /y "THIRD_PARTY_NOTICES.txt" "%STAGE%\TOP.SARAWUT\" >nul

echo [2/2] Creating dist\TOP.SARAWUT-Karaoke.zip...
if exist "dist\TOP.SARAWUT-Karaoke.zip" del /f /q "dist\TOP.SARAWUT-Karaoke.zip"
powershell -NoProfile -Command "Compress-Archive -Path '%STAGE%\TOP.SARAWUT' -DestinationPath 'dist\TOP.SARAWUT-Karaoke.zip' -Force"
if errorlevel 1 (
    echo [ERROR] Failed to create ZIP!
    pause
    exit /b 1
)

rmdir /s /q "%STAGE%"

echo.
echo ============================================
echo   PACKAGE READY!
echo   Output: dist\TOP.SARAWUT-Karaoke.zip
echo   Upload this ZIP to Google Drive and share
echo   the link with friends on Facebook!
echo ============================================
pause
