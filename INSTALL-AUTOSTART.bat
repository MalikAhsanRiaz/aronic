@echo off
title ARONIC AI Autostart Install
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
> "%STARTUP%\START-ARONIC.bat" echo @echo off
>> "%STARTUP%\START-ARONIC.bat" echo title ARONIC AI
>> "%STARTUP%\START-ARONIC.bat" echo cd /d "%~dp0"
>> "%STARTUP%\START-ARONIC.bat" echo where ollama ^>nul 2^>nul ^&^& start "" /min ollama serve
>> "%STARTUP%\START-ARONIC.bat" echo timeout /t 3 /nobreak ^>nul
>> "%STARTUP%\START-ARONIC.bat" echo python aronic.py
echo.
echo Ho gaya. Ab laptop on hote hi ARONIC AI khud jaag jayega.
echo Note: is folder ko isi jagah rehne dena, warna autostart toot jayega.
echo Band karna ho to REMOVE-AUTOSTART.bat chalana.
pause
