@echo off
rem Flexi: double-click to start the demo server and open the site.
rem Keep this window open during the demo; close it to stop the site.
cd /d "%~dp0flexi-mvp"
set PY=python
where py >nul 2>nul && set PY=py -3
echo Flexi: http://localhost:8000
echo Keep this window open. Close it to stop the site.
start "" cmd /c "timeout /t 2 >nul & start http://localhost:8000"
%PY% server\main.py
pause
