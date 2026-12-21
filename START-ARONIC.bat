@echo off
title ARONIC AI
cd /d "%~dp0"
python -c "import edge_tts" 2>nul || python -m pip install -q edge-tts
start "" /min ollama serve
timeout /t 3 /nobreak >nul
python aronic.py
pause
