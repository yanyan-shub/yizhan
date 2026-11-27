@echo off
chcp 65001 >nul
net session >nul 2>nul
if %errorlevel% neq 0 (
  echo 请右键这个文件，选「以管理员身份运行」。
  pause
  exit /b 1
)
set "ROOT=%~dp0"
powershell -NoProfile -Command "Add-MpPreference -ExclusionPath '%ROOT%dist\yizhan' -ErrorAction SilentlyContinue; Add-MpPreference -ExclusionPath '%ROOT%dist' -ErrorAction SilentlyContinue; Write-Host '已把 dist 目录加入 Windows Defender 排除项，之后运行不会被 SmartScreen 拦。'"
pause
