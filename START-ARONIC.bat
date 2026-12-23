@echo off
title ARONIC AI
cd /d "%~dp0"
python -c "import edge_tts" 2>nul || python -m pip install -q edge-tts
python -c "import faster_whisper, av; assert int(av.__version__.split(chr(46))[0])>=12" 2>nul || python -m pip install -q -U faster-whisper "av>=12"
python -c "import qrcode" 2>nul || python -m pip install -q qrcode
python -c "import pyautogui, pygetwindow, pyperclip; from PIL import Image" 2>nul || python -m pip install -q pyautogui pygetwindow pyperclip Pillow
python -c "import uiautomation, pywinauto" 2>nul || python -m pip install -q uiautomation pywinauto 2>nul
python -c "import psutil" 2>nul || python -m pip install -q psutil
rem --- Optional open-source voice detector (Silero VAD + openWakeWord) ---
rem Ye lazmi nahi hain. Na lagen to ARONIC AI browser wake word aur Whisper
rem ke apne VAD se waisa hi chalega. Silero ka download bara hai (torch),
rem is liye pehli dafa poochha jata hai, 8 second mein jawab na do to NAHI.
python -c "import silero_vad, openwakeword" 2>nul
if errorlevel 1 (
    if not exist ".voice-detector-choice" (
        echo.
        echo Optional: Silero VAD + openWakeWord lagaoon? Sunna aur behtar hoga,
        echo lekin download bara hai. Na lagao to bhi ARONIC AI pura chalega.
        choice /c YN /t 8 /d N /m "Lagaoon"
        if errorlevel 2 (
            echo Theek hai, baghair in ke chal raha hon. Dobara poochhna ho to
            echo .voice-detector-choice file hata dena.
            echo no> ".voice-detector-choice"
        ) else (
            echo yes> ".voice-detector-choice"
            python -m pip install -q silero-vad openwakeword
            if errorlevel 1 echo Optional package nahi lage, koi baat nahi - ARONIC AI chalega.
        )
    ) else (
        findstr /b "yes" ".voice-detector-choice" >nul && python -m pip install -q silero-vad openwakeword 2>nul
    )
)
where ollama >nul 2>nul && start "" /min ollama serve
timeout /t 3 /nobreak >nul
rem Mobile remote chahiye to: START-ARONIC.bat --lan
python aronic.py %*
pause
