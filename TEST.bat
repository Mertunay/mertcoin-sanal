@echo off
cd /d "%~dp0"
chcp 65001 >nul
where py >nul 2>nul && (py -3 test_cekirdek.py & goto :eof)
where python >nul 2>nul && (python test_cekirdek.py & goto :eof)
echo Python 3 yok.
pause
