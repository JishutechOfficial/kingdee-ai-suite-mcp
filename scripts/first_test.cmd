@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo 首次只读实测：只查询，不写入，只查 KDMCP_ALLOWED_ORGS 内的组织
python scripts\first_readonly_test.py %*
if "%~1"=="" pause
