@echo off
cd /d "%~dp0"
echo Purana ARONIC AI data saaf ho raha hai...
rmdir /s /q dist 2>nul
rmdir /s /q build 2>nul
rmdir /s /q __pycache__ 2>nul
del /q *.spec 2>nul
del /q "%USERPROFILE%\Desktop\ARONIC.exe" 2>nul
del /q "%USERPROFILE%\Desktop\ARONIC AI.lnk" 2>nul
del /q "%USERPROFILE%\Desktop\ARONIC AI.lnk" 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\ARONIC.lnk" 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\ARONIC.bat" 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\ARONIC.lnk" 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\ARONIC AI.lnk" 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\ARONIC AI.lnk" 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\START-ARONIC.bat" 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\ARONIC AI.lnk" 2>nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\ARONIC AI.lnk" 2>nul
echo Ho gaya. Ab BUILD-APP.bat chalao, phir INSTALL-APP.bat ma Y dabao.
pause
