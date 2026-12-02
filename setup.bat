@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在准备运行环境…
if not exist ".venv" python -m venv .venv
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
echo.
echo 安装完成，双击「启动.bat」即可使用。
pause
