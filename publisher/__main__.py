"""Command-line entry point:

  python -m publisher serve [--port 8765] [--root EPISODES_DIR] [--no-open]
  python -m publisher make-sample [DIR]      generate sample data (default ~/multi-platform-publisher-sample)
  python -m publisher check <EPISODE_DIR>    check one episode from the CLI (JSON out)
  python -m publisher check-login <platform-id...>  check login state (JSON out)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .platforms import PLATFORM_ORDER
from .sample import make_sample
from .scan import describe_episode
from .server import serve
from .validate import validate_episode


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="publisher", description="多平台发布助手")
    sub = parser.add_subparsers(dest="cmd")

    p_serve = sub.add_parser("serve", help="启动本地 Web UI")
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--root", default=None, help="成品根目录")
    p_serve.add_argument("--no-open", action="store_true",
                         help="启动后不自动打开浏览器")

    p_sample = sub.add_parser("make-sample", help="生成成品数据")
    p_sample.add_argument("path", nargs="?", default=str(Path.home() / "multi-platform-publisher-sample"))

    p_check = sub.add_parser("check", help="检查一期文件夹")
    p_check.add_argument("path")

    p_login = sub.add_parser("check-login", help="检查平台登录状态")
    p_login.add_argument("platforms", nargs="+")

    args = parser.parse_args(argv)
    if args.cmd == "make-sample":
        print(json.dumps(make_sample(args.path), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "check":
        d = Path(args.path).expanduser()
        if not d.is_dir():
            print(f"目录不存在：{d}", file=sys.stderr)
            return 1
        episode = describe_episode(d, d.parent)
        print(json.dumps(validate_episode(episode, PLATFORM_ORDER),
                         ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "check-login":
        from . import filler
        ids = [pid for pid in args.platforms if pid in PLATFORM_ORDER]
        run = {"log": [], "login_results": {}, "status": "running"}
        filler.check_login(run, ids)
        out = {pid: (run["login_results"].get(pid) or {}).get("logged_in")
               for pid in ids}
        print(json.dumps(out, ensure_ascii=False))
        return 0
    serve(port=getattr(args, "port", 8765), root=getattr(args, "root", None),
          open_browser=not getattr(args, "no_open", False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
