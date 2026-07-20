@echo off
cd /d "%~dp0"

:: Pythonw'yi (konsolsuz versiyon) tam yoluyla başlat
:: >nul 2>&1 komutu, çıktıları çöpe atarak konsol bağlantısını tamamen koparır
if exist venv\Scripts\pythonw.exe (
    start "" "venv\Scripts\pythonw.exe" main.py >nul 2>&1
) else (
    start "" pythonw main.py >nul 2>&1
)

:: CMD penceresini hemen kapat
exit
