@echo off
chcp 65001 >nul
echo ============================================
echo   TOP.SARAWUT Karaoke Build (--onedir)
echo ============================================
echo.

echo [1/2] Installing / checking dependencies...
py -3.13 -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Dependency installation failed!
    pause
    exit /b 1
)

echo.
echo [2/2] Building TOP.SARAWUT (--onedir for fast startup with libmpv)...
py -3.13 -m PyInstaller --noconfirm --clean ^
    --onedir ^
    --windowed ^
    --name "TOP.SARAWUT" ^
    --icon "assets\app_icon.ico" ^
    --add-data "assets;assets" ^
    --add-binary "mpv\libmpv-2.dll;mpv" ^
    --collect-all customtkinter ^
    --hidden-import mpv ^
    --hidden-import yt_dlp ^
    --hidden-import qrcode ^
    --hidden-import PIL._tkinter_finder ^
    main.py

if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller build failed!
    pause
    exit /b 1
)

echo.
echo ============================================
echo   BUILD SUCCESSFUL!
echo   Output: dist\TOP.SARAWUT\TOP.SARAWUT.exe
echo   Note: libmpv-2.dll is bundled in the folder.
echo         No separate VLC installation required!
echo ============================================
pause
