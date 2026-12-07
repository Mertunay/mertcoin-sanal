@echo off
cd /d "%~dp0"
chcp 65001 >nul
where py >nul 2>nul && (py -3 bot.py & goto :eof)
where python >nul 2>nul && (python bot.py & goto :eof)
echo Python 3 yok. https://www.python.org/downloads/
echo Kurulumda Add python.exe to PATH kutusunu isaretle.
pause
