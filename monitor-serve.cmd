@echo off
rem Double-click to open the live monitor in your browser. Close this window to stop it.
rem Extra options pass through, for example: monitor-serve.cmd --lang zh-TW
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (set "PYEXE=py -3") else (set "PYEXE=python")
%PYEXE% monitor.py --serve %*
if errorlevel 1 pause
