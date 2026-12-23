@echo off
title ARONIC AI App Install
cd /d "%~dp0"
if not exist "dist\ARONIC.exe" (
    echo Pehle BUILD-APP.bat chalao, app abhi bani nahi hai.
    pause
    exit /b 1
)
taskkill /IM ARONIC.exe /F >nul 2>nul
timeout /t 2 /nobreak >nul
copy /y "dist\ARONIC.exe" "%USERPROFILE%\Desktop\ARONIC.exe" >nul
if errorlevel 1 (
    echo Desktop par copy nahi hua. ARONIC AI agar chal raha hai to band karke dobara try karo.
    pause
    exit /b 1
)
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(\"$env:APPDATA\Microsoft\Windows\Start Menu\Programs\ARONIC AI.lnk\"); $s.TargetPath=\"$env:USERPROFILE\Desktop\ARONIC.exe\"; $s.WorkingDirectory=\"$env:USERPROFILE\Desktop\"; $s.IconLocation=\"$env:USERPROFILE\Desktop\ARONIC.exe\"; $s.Save()"
if errorlevel 1 echo Start Menu shortcut nahi bana, Desktop wali app phir bhi chalegi.
echo.
rem Pakka karo Desktop par NAYI exe gayi hai, purani nahi reh gayi
for /f %%H in ('certutil -hashfile "dist\ARONIC.exe" SHA256 ^| findstr /r /v "hash CertUtil"') do set NEWHASH=%%H
for /f %%H in ('certutil -hashfile "%USERPROFILE%\Desktop\ARONIC.exe" SHA256 ^| findstr /r /v "hash CertUtil"') do set DESKHASH=%%H
if not "%NEWHASH%"=="%DESKHASH%" (
    echo Desktop par purani app reh gayi hai. ARONIC band karke INSTALL-APP.bat dobara chalao.
    pause
    exit /b 1
)
echo Nayi app pakki lag gayi. Screen ke neeche dayein taraf build number dikhega.
echo ARONIC AI Desktop aur Start Menu mein lag gaya.
set /p AUTO="Laptop on hote hi ARONIC AI khud khule? (Y/N) "
if /i "%AUTO%"=="Y" (
    powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(\"$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\ARONIC AI.lnk\"); $s.TargetPath=\"$env:USERPROFILE\Desktop\ARONIC.exe\"; $s.WorkingDirectory=\"$env:USERPROFILE\Desktop\"; $s.Save()"
    echo Autostart lag gaya. Band karna ho to Startup folder se ARONIC AI shortcut hata dena.
)
echo.
echo Ab Desktop par ARONIC AI par double click karo, apni window mein khulega.
pause
