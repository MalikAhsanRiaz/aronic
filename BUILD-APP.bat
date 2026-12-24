@echo off
title ARONIC AI App Build
cd /d "%~dp0"
echo ARONIC.exe bana raha hon, thora waqt lagega...
echo.
python -m pip install -U pywebview pyinstaller edge-tts faster-whisper "av>=12" qrcode pyautogui psutil keyring
if errorlevel 1 (
    echo.
    echo Package install nahi hue. Internet aur Python check karo.
    pause
    exit /b 1
)
rem Optional voice detector (silero-vad + openwakeword) exe mein
rem NAHI dalta: torch ke saath exe bohat bari aur build sust ho
rem jata hai. Exe mein Whisper ka apna VAD + browser wake chalega;
rem detector chahiye to START-ARONIC.bat wala rasta istemal karo.
rem pyautogui ke saathi package bhi lazmi hain, warna exe mein visual
rem kaam (search/type/click) khamoshi se fail ho jata hai
python -m pip install -U pygetwindow pymsgbox pytweening pyscreeze pyrect mouseinfo pyperclip Pillow
rem Dekh kar click wala hissa (UI Automation + OCR) - optional hai,
rem na lage to bhi build nahi rukta, purana coordinate rasta chalega
python -m pip install -U uiautomation pywinauto pytesseract
if errorlevel 1 echo Optional dekh-kar-click package nahi lage, koi baat nahi - ARONIC AI chalega.
set UIA_FLAGS=
python -c "import uiautomation" 2>nul && set UIA_FLAGS=%UIA_FLAGS% --collect-all uiautomation --hidden-import uiautomation
python -c "import pywinauto" 2>nul && set UIA_FLAGS=%UIA_FLAGS% --collect-all pywinauto --hidden-import pywinauto
python -c "import pytesseract" 2>nul && set UIA_FLAGS=%UIA_FLAGS% --collect-all pytesseract --hidden-import pytesseract
python -c "import pyautogui, pygetwindow, pyperclip; from PIL import Image; print('Visual hissa tayyar hai:', pyautogui.size())"
if errorlevel 1 (
    echo.
    echo Visual wala hissa nahi laga - app screen par kaam nahi karegi.
    pause
    exit /b 1
)
python -c "from aronic_core.planner import build_plan; p=build_plan('Chrome kholo aur YouTube par motivational videos search karo'); assert len(p.steps)>=2, p; print('ARONIC AI core tayyar hai:', len(p.steps), 'steps')"
if errorlevel 1 (
    echo.
    echo ARONIC AI core import nahi hua. aronic_core folder check karo.
    pause
    exit /b 1
)
findstr /c:"2026-12-24-agent24" index.html >nul
if errorlevel 1 (
    echo index.html purana hai, build marker nahi mila. Nayi zip dobara extract karo.
    pause
    exit /b 1
)
python -m PyInstaller --onefile --windowed --name ARONIC --clean --noconfirm --add-data "index.html;." --add-data "ui-settings.css;." --add-data "ui-settings.js;." --add-data "aronic.ico;." --add-data "docs;docs" --add-data "plugins;plugins" --add-data "marketplace;marketplace" --icon aronic.ico --collect-all faster_whisper --collect-all ctranslate2 --collect-all pyautogui --collect-all pygetwindow --collect-all pymsgbox --collect-all pytweening --collect-all pyscreeze --collect-all pyrect --collect-all mouseinfo --collect-all pyperclip --collect-all PIL --collect-all edge_tts --exclude-module silero_vad --exclude-module openwakeword --exclude-module torch --collect-submodules aronic_core --collect-all keyring --hidden-import keyring --hidden-import keyring.backends.Windows --hidden-import win32ctypes.core --hidden-import qrcode --hidden-import edge_tts --hidden-import psutil --hidden-import webview --hidden-import pyautogui --hidden-import pygetwindow --hidden-import pyperclip --hidden-import PIL.Image --hidden-import pyscreeze --hidden-import pymsgbox --hidden-import pytweening --hidden-import pyrect --hidden-import mouseinfo %UIA_FLAGS% desktop.py
if not exist "dist\ARONIC.exe" (
    echo.
    echo Build fail ho gaya, upar wala error dekho.
    pause
    exit /b 1
)
rem Exe ke ANDAR visual hissa hai ya nahi, ye bhi pakka karo - pehle
rem sirf build walay Python mein check hota tha, bundle se hissa
rem ghayab ho to WhatsApp/YouTube wala kaam khamoshi se fail hota tha
"dist\ARONIC.exe" --check-ui
if errorlevel 1 (
    echo Exe ke andar purani UI hai. BUILD-APP.bat dobara chalao.
    pause
    exit /b 1
)
"dist\ARONIC.exe" --check-visual
if errorlevel 1 (
    echo.
    echo Exe ban gayi lekin visual hissa andar nahi gaya.
    echo BUILD-APP.bat dobara chalao, phir bhi na ho to screenshot bhejo.
    pause
    exit /b 1
)
echo.
echo Ho gaya. Tumhari app tayyar hai: dist\ARONIC.exe
echo Ab INSTALL-APP.bat chalao, app Desktop aur Start Menu mein lag jayegi.
pause
