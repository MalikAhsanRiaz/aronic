@echo off
title ARONIC Autostart Install
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
copy /y "%~dp0START-ARONIC.bat" "%STARTUP%\START-ARONIC.bat"
echo.
echo Ho gaya. Ab laptop on hote hi ARONIC khud jaag jayega.
echo Band karna ho to REMOVE-AUTOSTART.bat chalana.
pause
