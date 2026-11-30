@echo off
chcp 65001 >nul
cd /d "%~dp0.."
python scripts\doctor.py %*
if "%~1"=="" pause
