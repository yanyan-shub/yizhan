@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0dist\yizhan\yizhan.exe" (
  start "" "%~dp0dist\yizhan\yizhan.exe"
  exit /b
)
where pyw >nul 2>nul
if %errorlevel%==0 (
  start "" pyw "%~dp0yizhan_gui.py"
  exit /b
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "%~dp0yizhan_gui.py"
  exit /b
)
echo 没找到 yizhan.exe，也没找到 Python。
echo 请直接双击 dist\yizhan\yizhan.exe，或者安装 Python 后重试。
pause
