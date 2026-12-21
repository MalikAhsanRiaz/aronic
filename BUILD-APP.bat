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
rem Optional open-source voice detector: lag jaye to acha, na lage to
rem build nahi rukta - app browser wake word + Whisper VAD se chalegi.
python -m pip install -q silero-vad openwakeword
if errorlevel 1 echo Optional voice detector nahi laga, koi baat nahi - build jari hai.
rem pyautogui ke saathi package bhi lazmi hain, warna exe mein visual
rem kaam (search/type/click) khamoshi se fail ho jata hai
python -m pip install -U pygetwindow pymsgbox pytweening pyscreeze pyrect mouseinfo pyperclip
python -c "import pyautogui, pygetwindow; print('Visual hissa tayyar hai:', pyautogui.size())"
if errorlevel 1 (
    echo.
    echo Visual wala hissa nahi laga - app screen par kaam nahi karegi.
    pause
    exit /b 1
)
python -m PyInstaller --onefile --windowed --name ARONIC --add-data "index.html;." --add-data "aronic.ico;." --add-data "docs;docs" --icon aronic.ico --collect-all faster_whisper --collect-all ctranslate2 --collect-all pyautogui --collect-all pygetwindow --collect-all pymsgbox --collect-all pytweening --collect-all pyscreeze --collect-all pyrect --collect-all mouseinfo --hidden-import qrcode --hidden-import pyautogui --hidden-import pygetwindow desktop.py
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
