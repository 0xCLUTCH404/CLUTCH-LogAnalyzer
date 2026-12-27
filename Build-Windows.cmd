@echo off
cd /d "%~dp0"
py -3 -m pip install pyinstaller==6.14.2 || exit /b 1
py -3 -m PyInstaller --clean --noconfirm --onefile --icon clutch.ico --windowed --name "CLUTCH-LogAnalyzer" desktop.py || exit /b 1
echo Built dist\CLUTCH-LogAnalyzer.exe
pause
