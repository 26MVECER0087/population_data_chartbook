@echo off
title Population Data Chartbook
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
    python population_chartbook_web.py
) else (
    py population_chartbook_web.py
)
pause
