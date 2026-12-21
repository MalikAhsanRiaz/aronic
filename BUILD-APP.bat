@echo off
title ARONIC App Build
cd /d "%~dp0"
echo ARONIC.exe bana raha hon, thora waqt lagega...
echo.
python -m pip install -U pywebview pyinstaller edge-tts faster-whisper "av>=12" qrcode pyautogui psutil
if errorlevel 1 (
    echo.
    echo Package install nahi hue. Internet aur Python check karo.
    pause
    exit /b 1
)
python -m PyInstaller --onefile --windowed --name ARONIC --add-data "index.html;." --add-data "aronic.ico;." --icon aronic.ico --collect-all faster_whisper --collect-all ctranslate2 --hidden-import qrcode --hidden-import pyautogui desktop.py
if not exist "dist\ARONIC.exe" (
    echo.
    echo Build fail ho gaya, upar wala error dekho.
    pause
    exit /b 1
)
echo.
echo Ho gaya. Tumhari app tayyar hai: dist\ARONIC.exe
echo Ab INSTALL-APP.bat chalao, app Desktop aur Start Menu mein lag jayegi.
pause
