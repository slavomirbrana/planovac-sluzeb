@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 --version >nul 2>&1 && (py -3 src\main.py & goto konec)
python --version >nul 2>&1 && (python src\main.py & goto konec)
echo Python nebyl nalezen. Nainstaluj Python 3.8 nebo novejsi.
:konec
pause
