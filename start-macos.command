#!/bin/bash
# Multi-platform publisher - double-click launcher for macOS
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo "[错误] 没找到 python3。请先到 https://www.python.org/downloads/ 安装 Python 3.10 或更新版本，"
  echo "       或用 Homebrew：brew install python3，然后重新双击本文件。"
  read -r -p "按回车关闭…" _
  exit 1
fi

echo "正在启动多平台发布助手，浏览器会自动打开 http://127.0.0.1:8765"
echo "关闭本窗口（或按 Ctrl+C）即停止服务。"
python3 -m publisher serve
status=$?
if [ $status -ne 0 ]; then
  echo
  echo "[错误] 启动失败（退出码 $status）。常见原因：8765 端口被占用，或 Python 版本低于 3.10。"
  echo "       可尝试在终端运行：python3 -m publisher serve --port 8766"
  read -r -p "按回车关闭…" _
fi
