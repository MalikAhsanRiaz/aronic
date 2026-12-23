@echo off
title Aronic 3D
cd /d "%~dp0"
rem Aronic 3D Command Center (Ursina) - tasveer wala scene.
rem Pehle server background mein, phir 3D window. Card click par
rem browser mein asal Aronic view khulta hai. Web UI fallback waisi hi hai.
python -c "import ursina" 2>nul || python -m pip install -q ursina
start "Aronic Server" /min python aronic.py
timeout /t 3 /nobreak >nul
python aronic_3d.py
pause
