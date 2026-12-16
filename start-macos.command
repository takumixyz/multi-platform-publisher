#!/bin/bash
# Multi-platform publisher - double-click launcher for macOS
cd "$(dirname "$0")" || exit 1

# Finder launches have a minimal PATH and /usr/bin/python3 is often 3.9;
# search Homebrew / python.org / pyenv / conda locations for Python >= 3.10.
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.pyenv/shims:$HOME/miniconda3/bin:$HOME/anaconda3/bin:$PATH"

PY=""
for cand in \
  /opt/homebrew/bin/python3 \
  /usr/local/bin/python3 \
  /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
  python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
      PY="$cand"
      break
    fi
  fi
done

if [ -z "$PY" ]; then
  echo "[错误] 没找到 Python 3.10 或更新版本（macOS 自带 python3 可能为 3.9）。"
  echo "       请到 https://www.python.org/downloads/ 安装 Python 3.11+，"
  echo "       或用 Homebrew：brew install python3，然后重新双击本文件。"
  read -r -p "按回车关闭…" _
  exit 1
fi

echo "正在启动多平台发布助手，浏览器会自动打开 http://127.0.0.1:8765"
echo "关闭本窗口（或按 Ctrl+C）即停止服务。"
"$PY" -m publisher serve
status=$?
if [ $status -ne 0 ]; then
  echo
  echo "[错误] 启动失败（退出码 $status）。常见原因：8765 端口被占用。"
  echo "       可尝试在终端运行：$PY -m publisher serve --port 8766"
  read -r -p "按回车关闭…" _
fi
