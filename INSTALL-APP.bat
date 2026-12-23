@echo off
title Aroni AI App Install
cd /d "%~dp0"
if not exist "dist\ARONIC.exe" (
    echo Pehle BUILD-APP.bat chalao, app abhi bani nahi hai.
    pause
    exit /b 1
)
copy /y "dist\ARONIC.exe" "%USERPROFILE%\Desktop\ARONIC.exe" >nul
if errorlevel 1 (
    echo Desktop par copy nahi hua. Aroni AI agar chal raha hai to band karke dobara try karo.
    pause
    exit /b 1
)
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(\"$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Aroni AI.lnk\"); $s.TargetPath=\"$env:USERPROFILE\Desktop\ARONIC.exe\"; $s.WorkingDirectory=\"$env:USERPROFILE\Desktop\"; $s.IconLocation=\"$env:USERPROFILE\Desktop\ARONIC.exe\"; $s.Save()"
if errorlevel 1 echo Start Menu shortcut nahi bana, Desktop wali app phir bhi chalegi.
echo.
echo Aroni AI Desktop aur Start Menu mein lag gaya.
set /p AUTO="Laptop on hote hi Aroni AI khud khule? (Y/N) "
if /i "%AUTO%"=="Y" (
    powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(\"$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\Aroni AI.lnk\"); $s.TargetPath=\"$env:USERPROFILE\Desktop\ARONIC.exe\"; $s.WorkingDirectory=\"$env:USERPROFILE\Desktop\"; $s.Save()"
    echo Autostart lag gaya. Band karna ho to Startup folder se Aroni AI shortcut hata dena.
)
echo.
echo Ab Desktop par Aroni AI par double click karo, apni window mein khulega.
pause
