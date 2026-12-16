#!/usr/bin/env python3
"""Fallback CLI for Fama / 朱雀 — prefer the real `fama` CLI
(`pip install .` in the repo; see docs/cli.md). This standalone
wrapper exists for environments where the CLI cannot be installed;
it has a simpler legacy syntax/output than `fama --json`.

Every command prints one JSON object to stdout (errors too, with "error").
Exit codes: 0 ok, 1 not-ready / validation errors / fill failures,
2 usage or IO error, 3 environment not ready (e.g. Playwright missing).

Fama only fills upload forms. It never clicks Publish; the user reviews
each open page and publishes themselves.

Usage:
  fama.py doctor
  fama.py platforms
  fama.py scan ROOT
  fama.py validate EPISODE_DIR [--platforms douyin,bilibili] [--lang en|zh]
  fama.py plan EPISODE_DIR [--platforms ...] [--lang en|zh]
  fama.py fill EPISODE_DIR --platforms douyin,bilibili [--serial] [--lang en|zh]
  fama.py check-login PLATFORM [PLATFORM...]
  fama.py links EPISODE_DIR [platform=url ...]
  fama.py init EPISODE_DIR [--title T]

The `publisher` package is found via $FAMA_HOME, the repo root relative to
this script (../../..), or an installed `multi-platform-publisher` package.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _bootstrap() -> None:
    candidates = []
    if os.environ.get("FAMA_HOME"):
        candidates.append(Path(os.environ["FAMA_HOME"]))
    parents = Path(__file__).resolve().parents
    if len(parents) > 3:
        candidates.append(parents[3])  # repo root
    candidates.append(Path.cwd())
    for c in candidates:
        if (c / "publisher" / "__init__.py").is_file():
            sys.path.insert(0, str(c))
            return
    try:
        import publisher  # noqa: F401  (installed package)
    except ImportError:
        emit({"error": "publisher package not found; set FAMA_HOME to the "
                       "multi-platform-publisher repo root or pip install it"}, 2)


def emit(obj, code=0):
    try:
        print(json.dumps(obj, ensure_ascii=False, indent=2))
    except BrokenPipeError:
        pass
    raise SystemExit(code)


def parse_platforms(raw, default_all=False):
    from publisher.platforms import DEFAULT_PLATFORMS, PLATFORM_ORDER
    if not raw:
        return list(PLATFORM_ORDER if default_all else DEFAULT_PLATFORMS)
    ids = [p.strip() for p in raw.split(",") if p.strip()]
    bad = [p for p in ids if p not in PLATFORM_ORDER]
    if bad:
        emit({"error": f"unknown platform ids: {bad}",
              "valid": PLATFORM_ORDER}, 2)
    return ids


def episode_or_die(path):
    from publisher.scan import describe_episode
    d = Path(path).expanduser()
    if not d.is_dir():
        emit({"error": f"episode folder not found: {d}"}, 2)
    return describe_episode(d, d.parent), d


def cmd_doctor(_args):
    from publisher import engine, filler
    ok, message = filler.playwright_status("en")
    emit({"ok": True, "app_home": str(engine.app_home()),
          "browser_profile": str(engine.profile_dir()),
          "playwright": {"ready": ok, "message": message},
          "note": "fill needs Playwright + a signed-in browser profile; "
                  "scan/validate/plan/links work without it"})


def cmd_platforms(_args):
    from publisher.platforms import DEFAULT_PLATFORMS, public_platforms
    emit({"default_platforms": DEFAULT_PLATFORMS,
          "platforms": public_platforms("en")})


def cmd_scan(args):
    from publisher.scan import scan_root
    root = Path(args.root).expanduser()
    if not root.is_dir():
        emit({"error": f"root folder not found: {root}"}, 2)
    emit({"root": str(root), "episodes": scan_root(root)})


def cmd_validate(args):
    from publisher.validate import validate_episode
    episode, _ = episode_or_die(args.episode)
    ids = parse_platforms(args.platforms, default_all=True)
    checks = validate_episode(episode, ids, lang=args.lang)
    errors = [c for c in checks if c["level"] == "error"]
    emit({"episode": episode["id"], "platforms": ids, "checks": checks,
          "errors": len(errors),
          "warnings": sum(1 for c in checks if c["level"] == "warn")},
         1 if errors else 0)


def cmd_plan(args):
    """Dry run: per-platform readiness + the exact values that would fill."""
    from publisher.metadata import load_meta, resolve_for_platform
    from publisher.platforms import platform_readiness
    episode, _ = episode_or_die(args.episode)
    ids = parse_platforms(args.platforms)
    meta = load_meta(episode["path"], args.lang)
    readiness = platform_readiness(episode, meta, lang=args.lang)
    plan = {pid: {"ready": readiness[pid]["ready"],
                  "issues": readiness[pid]["issues"],
                  "values": resolve_for_platform(meta, pid)}
            for pid in ids}
    emit({"episode": episode["id"], "video": episode["video"],
          "covers": episode["covers"], "meta_source": meta.get("source"),
          "plan": plan,
          "all_ready": all(p["ready"] for p in plan.values())},
         0 if all(p["ready"] for p in plan.values()) else 1)


def cmd_fill(args):
    """Real fill via Playwright. Pages stay open; Publish is never clicked."""
    from publisher import engine, filler
    episode, d = episode_or_die(args.episode)
    ids = parse_platforms(args.platforms)
    ok, message = filler.playwright_status(args.lang)
    if not ok:
        emit({"error": message,
              "hint": "pip install playwright && playwright install chromium"},
             3)
    run = engine.new_run("fill", "fill", episode, ids,
                         parallel=not args.serial, lang=args.lang)
    try:
        filler.run_real_fill(run, d.parent, episode)
        failed = [p["id"] for p in run["platforms"]
                  if p["status_key"] == "failed"]
        payload = {"run_id": run["id"], "status": run["status"],
                   "platforms": [{"id": p["id"], "status_key": p["status_key"],
                                  "steps": p["steps"]} for p in run["platforms"]],
                   "log": run["log"],
                   "next": "Pages stay open in the browser. The user reviews each "
                           "page and clicks Publish themselves."}
        if getattr(args, "hold", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
            print("Pages stay open. Press Enter to close the browser…",
                  file=sys.stderr, flush=True)
            try:
                input()
            except (EOFError, KeyboardInterrupt):
                pass
            raise SystemExit(1 if failed or run["status"] == "error" else 0)
        emit(payload, 1 if failed or run["status"] == "error" else 0)
    finally:
        filler.SESSION.close()


def cmd_check_login(args):
    from publisher import engine, filler
    ids = parse_platforms(",".join(args.platforms))
    ok, message = filler.playwright_status("en")
    if not ok:
        emit({"error": message}, 3)
    run = engine.new_run("login", "fill", None, ids, lang="en")
    try:
        filler.check_login(run, ids)
        payload = {"login": run["login_results"], "log": run["log"],
                   "note": "heuristic only; if signed out, the user signs in "
                           "(QR/OAuth) in the opened browser — never ask for "
                           "their password"}
        if getattr(args, "hold", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
            print("Browser stays open for sign-in. Press Enter to close the browser…",
                  file=sys.stderr, flush=True)
            try:
                input()
            except (EOFError, KeyboardInterrupt):
                pass
            raise SystemExit(0)
        emit(payload)
    finally:
        filler.SESSION.close()


def cmd_links(args):
    from publisher import engine
    episode, d = episode_or_die(args.episode)
    if args.pairs:
        updates = {}
        for pair in args.pairs:
            if "=" not in pair:
                emit({"error": f"expected platform=url, got: {pair}"}, 2)
            pid, url = pair.split("=", 1)
            updates[pid.strip()] = url.strip()
        links = engine.save_links(d, updates)
    else:
        links = engine.load_links(d)
    emit({"episode": episode["id"], "links": links})


def cmd_init(args):
    d = Path(args.episode).expanduser()
    d.mkdir(parents=True, exist_ok=True)
    target = d / "publish.json"
    if target.exists():
        emit({"error": f"{target} already exists; not overwriting"}, 2)
    skeleton = {
        "title": args.title or "",
        "short_title": "",
        "description": "",
        "tags": [],
        "schedule": None,
        "declarations": {"ai_generated": False, "original": False},
        "platforms": {},
    }
    target.write_text(json.dumps(skeleton, ensure_ascii=False, indent=2),
                      encoding="utf-8")
    emit({"created": str(target),
          "next": "add video + cover-4x3.jpg / cover-3x4.jpg / "
                  "cover-16x9.jpg, fill publish.json, then validate"})


def _configure_utf8_stdio() -> None:
    """Reconfigure standard streams to UTF-8 so CJK JSON works on cp1252."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main(argv=None) -> int:
    _configure_utf8_stdio()
    _bootstrap()
    ap = argparse.ArgumentParser(prog="fama", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    sub.add_parser("platforms")
    p = sub.add_parser("scan"); p.add_argument("root")
    for name in ("validate", "plan", "fill"):
        p = sub.add_parser(name)
        p.add_argument("episode")
        p.add_argument("--platforms", default=None,
                       help="comma-separated ids (see: fama.py platforms)")
        p.add_argument("--lang", default="en", choices=("en", "zh"))
        if name == "fill":
            p.add_argument("--serial", action="store_true",
                           help="fill one platform at a time")
            p.add_argument("--hold", action="store_true",
                           help="keep browser open until Enter is pressed")
    p = sub.add_parser("check-login"); p.add_argument("platforms", nargs="+")
    p.add_argument("--hold", action="store_true",
                   help="keep browser open until Enter is pressed")
    p = sub.add_parser("links")
    p.add_argument("episode"); p.add_argument("pairs", nargs="*")
    p = sub.add_parser("init")
    p.add_argument("episode"); p.add_argument("--title", default=None)
    args = ap.parse_args(argv)
    handler = {"doctor": cmd_doctor, "platforms": cmd_platforms,
               "scan": cmd_scan, "validate": cmd_validate,
               "plan": cmd_plan, "fill": cmd_fill,
               "check-login": cmd_check_login, "links": cmd_links,
               "init": cmd_init}[args.cmd]
    handler(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
