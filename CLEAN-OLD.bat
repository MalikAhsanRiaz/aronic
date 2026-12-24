@echo off
cd /d "%~dp0"
echo Purana ARONIC AI data saaf ho raha hai...
rem Chalti hui purani app pehle band karo, warna Desktop wali
rem purani exe delete/copy nahi hoti aur purani screen khulti hai
taskkill /IM ARONIC.exe /F >nul 2>nul
timeout /t 2 /nobreak >nul
rem WebView2 ka HTTP cache saaf karo (purani UI wahi se ati thi).
rem Local Storage, settings.json aur credentials.vault ko
rem haath NAHI lagana - API key/model/settings reinstall par
rem bhi mehfooz rehte hain, sirf app ke Reset se saaf hote hain.
rmdir /s /q "%APPDATA%\ARONIC AI\webview\EBWebView\Default\Cache" 2>nul
rmdir /s /q "%APPDATA%\ARONIC AI\webview\EBWebView\Default\Code Cache" 2>nul
rmdir /s /q "%APPDATA%\ARONIC AI\webview\EBWebView\Default\GPUCache" 2>nul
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
