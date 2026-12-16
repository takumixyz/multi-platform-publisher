@echo off
chcp 65001 >nul
title 多平台发布助手
cd /d "%~dp0"

rem Find a real Python >= 3.10 (skipping the Microsoft Store AppExecutionAlias stub)
set "PY="
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=py -3"
if not defined PY (
  python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
  python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python3"
)
if not defined PY (
  echo [错误] 没找到 Python 3.10 或更新版本（已跳过微软商店空占位符）。
  echo        请先到 https://www.python.org/downloads/ 安装 Python 3.11+，
  echo        安装时记得勾选 "Add python.exe to PATH"，然后重新双击本文件。
  pause
  exit /b 1
)

echo 正在启动多平台发布助手，浏览器会自动打开 http://127.0.0.1:8765
echo 关闭本窗口即停止服务。
%PY% -m publisher serve
if errorlevel 1 (
  echo.
  echo [错误] 启动失败。常见原因：8765 端口被占用，或 Python 版本低于 3.10。
  echo        可尝试：%PY% -m publisher serve --port 8766
  pause
)
