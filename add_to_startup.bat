@echo off
:: Bikin shortcut di Startup folder biar Lyrics Everywhere jalan otomatis pas Windows nyala
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "SCRIPT=%~dp0lyrics_everywhere.py"
set "SHORTCUT=%STARTUP%\LyricsEverywhere.bat"

echo @echo off > "%SHORTCUT%"
echo cd /d "%~dp0" >> "%SHORTCUT%"
echo start /min pythonw "%SCRIPT%" >> "%SHORTCUT%"

echo.
echo [OK] Lyrics Everywhere akan jalan otomatis pas Windows start!
echo Shortcut: %SHORTCUT%
echo.
echo Mau hapus? Delete file di: %STARTUP%
pause
