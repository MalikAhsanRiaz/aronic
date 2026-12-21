@echo off
title ARONIC AI
cd /d "%~dp0"
python -c "import edge_tts" 2>nul || python -m pip install -q edge-tts
python -c "import faster_whisper, av; assert int(av.__version__.split(chr(46))[0])>=12" 2>nul || python -m pip install -q -U faster-whisper "av>=12"
python -c "import qrcode" 2>nul || python -m pip install -q qrcode
python -c "import pyautogui" 2>nul || python -m pip install -q pyautogui
python -c "import psutil" 2>nul || python -m pip install -q psutil
start "" /min ollama serve
timeout /t 3 /nobreak >nul
rem Mobile remote chahiye to: START-ARONIC.bat --lan
python aronic.py %*
pause
