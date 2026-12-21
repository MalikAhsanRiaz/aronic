@echo off
title ARONIC AI
cd /d "%~dp0"
python -c "import edge_tts" 2>nul || python -m pip install -q edge-tts
python -c "import faster_whisper" 2>nul || python -m pip install -q faster-whisper
python -c "import qrcode" 2>nul || python -m pip install -q qrcode
python -c "import pyautogui" 2>nul || python -m pip install -q pyautogui
python -c "import psutil" 2>nul || python -m pip install -q psutil
start "" /min ollama serve
timeout /t 3 /nobreak >nul
rem Mobile remote chahiye to: START-ARONIC.bat --lan
python aronic.py %*
pause
