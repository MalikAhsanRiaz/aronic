@echo off
title ARONIC AI
cd /d "%~dp0"
start "" /min ollama serve
timeout /t 3 /nobreak >nul
python aronic.py
pause
