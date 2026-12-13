"""Agent-friendly command line interface for Fama / 朱雀.

Design rules (see docs/cli.md for the full contract):

- Every command accepts ``--json`` and then prints exactly one JSON
  envelope to stdout: ``{"ok", "command", "schema", "data"}`` on
  success, ``{"ok": false, "command", "schema", "error": {"code",
  "message", "hint"}}`` on failure. Nothing else goes to stdout.
- Exit codes are meaningful: 0 ok, 1 generic error, 2 usage error,
  3 not found, 4 validation / not-ready / signed-out, 5 environment
  (e.g. Playwright missing), 6 fill finished with failures.
- No interactive prompts when ``--json`` is given or stdin/stdout is
  not a TTY. The only prompt ever is "press Enter to close the
  browser" after a real fill on a TTY (``--hold`` forces it,
  ``--no-hold`` suppresses it).
- Output ordering is deterministic: platforms always in registry
  order, JSON keys sorted.
- Fill only. Publish is never clicked, here or anywhere else.
"""
from __future__ import annotations

import argparse
import json
import os
import platform as _platform
import shutil
import sys
from pathlib import Path

from . import __version__, engine
from .i18n import norm_lang
from .metadata import load_meta, resolve_for_platform
from .platforms import (DEFAULT_PLATFORMS, PLATFORM_ORDER, PLATFORMS,
                        derive_platform_result, platform_readiness,
                        public_platforms)
from .scan import describe_episode, resolve_episode, scan_root
from .validate import validate_episode

SCHEMA_PREFIX = "fama"
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_NOT_FOUND = 3
EXIT_VALIDATION = 4
EXIT_ENV = 5
EXIT_FILL_FAILED = 6


class CliError(Exception):
    def __init__(self, code, message, hint="", exit_code=EXIT_ERROR):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.exit_code = exit_code


# ------------------------------------------------------------------ output

def _emit(args, command, data, human=None):
    if getattr(args, "json", False):
        print(json.dumps(
            {"ok": True, "command": command,
             "schema": f"{SCHEMA_PREFIX}.{command}/v1", "data": data},
            ensure_ascii=False, sort_keys=True))
    elif human is not None:
        print(human)
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))
    return EXIT_OK


def _emit_error(args, command, err: CliError):
    if getattr(args, "json", False):
        print(json.dumps(
            {"ok": False, "command": command,
             "schema": f"{SCHEMA_PREFIX}.error/v1",
             "error": {"code": err.code, "message": err.message,
                       "hint": err.hint}},
            ensure_ascii=False, sort_keys=True))
    else:
        print(f"error[{err.code}]: {err.message}", file=sys.stderr)
        if err.hint:
            print(f"hint: {err.hint}", file=sys.stderr)
    return err.exit_code


# ------------------------------------------------------------------ helpers

def _lang(args):
    return norm_lang(getattr(args, "lang", None) or "en")


def _root_arg(args, required=False):
    raw = getattr(args, "root", None) or engine.load_config().get("root") or ""
    if not raw:
        if required:
            raise CliError(
                "no_workspace", "No workspace root is set",
                "Pass --root <dir> or run: fama workspace switch <dir>",
                EXIT_NOT_FOUND)
        return ""
    return str(Path(raw).expanduser().resolve())


def _read_stdin_text():
    if sys.stdin.isatty():
        raise CliError("stdin_tty", "Expected input on stdin but stdin is a TTY",
                       "Pipe JSON/text in, e.g. echo '{...}' | fama links set <ep> --stdin",
                       EXIT_USAGE)
    return sys.stdin.read()


def _episode_arg(args, value):
    """Resolve an episode argument: a path, an id under --root/config
    root, or '-' to read the path/id from stdin."""
    if value == "-":
        lines = _read_stdin_text().strip().splitlines()
        value = lines[0].strip() if lines else ""
    if not value:
        raise CliError("missing_episode", "No episode given",
                       "Pass an episode folder path or id", EXIT_USAGE)
    p = Path(value).expanduser()
    if p.is_dir():
        root = _root_arg(args) or str(p.resolve().parent)
        return describe_episode(p.resolve(), Path(root),
                                is_root=(str(p.resolve()) == root))
    root = _root_arg(args, required=True)
    ep = resolve_episode(root, value)
    if ep is None:
        raise CliError("episode_not_found",
                       f"Episode not found: {value} (root: {root})",
                       "Run `fama scan` to list episode ids",
                       EXIT_NOT_FOUND)
    return ep


def _platform_ids(args, default_all=False):
    raw = getattr(args, "platforms", None)
    if getattr(args, "all", False):
        return list(PLATFORM_ORDER)
    if not raw:
        return list(PLATFORM_ORDER if default_all else DEFAULT_PLATFORMS)
    if isinstance(raw, str):
        ids = [s.strip() for s in raw.split(",") if s.strip()]
    else:
        ids = []
        for item in raw:
            ids.extend(s.strip() for s in str(item).split(",") if s.strip())
    if ids == ["all"]:
        return list(PLATFORM_ORDER)
    unknown = [i for i in ids if i not in PLATFORMS]
    if unknown:
        raise CliError(
            "unknown_platform",
            f"Unknown platform id(s): {', '.join(unknown)}",
            "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
    # Deterministic: registry order, de-duplicated.
    return [pid for pid in PLATFORM_ORDER if pid in set(ids)]


def _episode_public(ep):
    return {k: ep.get(k) for k in
            ("id", "name", "path", "is_root", "title", "schedule",
             "meta_source", "video", "videos", "covers")}


# ------------------------------------------------------------------ commands

def cmd_platforms(args):
    lang = _lang(args)
    plats = public_platforms(lang)
    if getattr(args, "platform", None):
        pid = args.platform
        if pid not in PLATFORMS:
            raise CliError("unknown_platform", f"Unknown platform id: {pid}",
                           "Valid ids: " + ", ".join(PLATFORM_ORDER),
                           EXIT_USAGE)
        plats = [p for p in plats if p["id"] == pid]
    if not getattr(args, "fields", False) and not getattr(args, "platform", None):
        for p in plats:
            p.pop("fields", None)
    data = {"platforms": plats, "count": len(plats),
            "default_platforms": list(DEFAULT_PLATFORMS)}
    human = "\n".join(
        f"{p['id']:<12} {p['name']:<16} covers={','.join(p['covers']) or '-'} "
        f"title<={p['title_limit'] or '-'} body<={p['body_limit'] or '-'} "
        f"{p['upload_url']}" for p in plats)
    return _emit(args, "platforms", data, human)


def cmd_scan(args):
    root = args.path or _root_arg(args, required=True)
    root_p = Path(root).expanduser()
    if not root_p.is_dir():
        raise CliError("root_not_found", f"Workspace root not found: {root}",
                       "Pass an existing folder or set one with "
                       "`fama workspace switch <dir>`", EXIT_NOT_FOUND)
    root = str(root_p.resolve())
    episodes = [_episode_public(e) for e in scan_root(root)]
    data = {"root": root, "episodes": episodes, "count": len(episodes)}
    human = "\n".join(f"{e['id']:<24} {e['title'] or e['name']}"
                      for e in episodes) or "(no episodes)"
    return _emit(args, "scan", data, human)


def cmd_show(args):
    ep = _episode_arg(args, args.episode)
    meta = load_meta(ep["path"], _lang(args))
    data = {"episode": _episode_public(ep), "meta": meta,
            "links": engine.load_links(ep["path"])}
    return _emit(args, "show", data)


def cmd_validate(args):
    ep = _episode_arg(args, args.episode)
    ids = _platform_ids(args)
    checks = validate_episode(ep, ids, lang=_lang(args))
    counts = {lvl: sum(1 for c in checks if c["level"] == lvl)
              for lvl in ("ok", "warn", "error")}
    data = {"episode_id": ep["id"], "platforms": ids, "checks": checks,
            "counts": counts, "valid": counts["error"] == 0}
    human = "\n".join(f"[{c['level']}] {c['label']}: {c['detail']}"
                      for c in checks)
    rc = _emit(args, "validate", data, human)
    return rc if data["valid"] else EXIT_VALIDATION


def cmd_plan(args):
    ep = _episode_arg(args, args.episode)
    ids = _platform_ids(args)
    lang = _lang(args)
    meta = load_meta(ep["path"], lang)
    readiness = platform_readiness(ep, meta, lang=lang)
    plans = []
    for pid in ids:
        result = derive_platform_result(pid, ep, meta, lang=lang)
        plans.append({
            "platform": pid, "name": result["name"],
            "upload_url": result["upload_url"],
            "ready": readiness[pid]["ready"],
            "issues": readiness[pid]["issues"],
            "preview": readiness[pid]["preview"],
            "steps": result["steps"],
        })
    data = {"episode_id": ep["id"], "plans": plans,
            "ready_count": sum(1 for p in plans if p["ready"]),
            "count": len(plans)}
    human = "\n".join(
        f"{p['platform']:<12} {'ready' if p['ready'] else 'NOT READY'}"
        + ("" if p["ready"] else
           "  " + "; ".join(i["label"] for i in p["issues"]))
        for p in plans)
    rc = _emit(args, "plan", data, human)
    return rc if data["ready_count"] == data["count"] else EXIT_VALIDATION


def _copy_bundle(ep, ids, lang):
    meta = load_meta(ep["path"], lang)
    bundles = []
    for pid in ids:
        resolved = resolve_for_platform(meta, pid)
        fields = {}
        for f in PLATFORMS[pid].fields:
            if f.type == "cover":
                continue
            val = resolved.get(f.key)
            if val in (None, "", [], {}):
                continue
            fields[f.key] = val
        title = (resolved.get("short_title") if pid == "shipinhao"
                 else "") or resolved.get("title") or ""
        body = resolved.get("description") or ""
        tags = resolved.get("tags") or []
        lines = [t for t in (title, body) if t]
        if tags:
            lines.append(" ".join("#" + str(t).lstrip("#") for t in tags))
        bundles.append({
            "platform": pid, "name": PLATFORMS[pid].localized_name(lang),
            "upload_url": PLATFORMS[pid].upload_url,
            "title": title, "description": body, "tags": tags,
            "fields": fields, "text": "\n\n".join(lines),
        })
    return bundles


def cmd_copy(args):
    ep = _episode_arg(args, args.episode)
    ids = _platform_ids(args)
    bundles = _copy_bundle(ep, ids, _lang(args))
    data = {"episode_id": ep["id"], "bundles": bundles}
    human = "\n\n---\n\n".join(
        f"# {b['name']} ({b['platform']})\n{b['text']}" for b in bundles)
    return _emit(args, "copy", data, human)


def cmd_fill(args):
    ep = _episode_arg(args, args.episode)
    ids = _platform_ids(args)
    lang = _lang(args)
    if args.dry_run:
        meta = load_meta(ep["path"], lang)
        plans = []
        for pid in ids:
            result = derive_platform_result(pid, ep, meta, lang=lang)
            plans.append({"platform": pid, "name": result["name"],
                          "upload_url": result["upload_url"],
                          "steps": result["steps"]})
        data = {"episode_id": ep["id"], "dry_run": True,
                "publish_clicked": False, "platforms": plans}
        human = "\n".join(
            f"{p['platform']}: " + ", ".join(
                f"{s['key']}={s['status']}" for s in p["steps"])
            for p in plans)
        return _emit(args, "fill", data, human)

    from . import filler
    ok, message = filler.playwright_status(lang)
    if not ok:
        raise CliError("playwright_missing", message,
                       "pip install playwright && playwright install chromium, "
                       "or use --dry-run / `fama copy`", EXIT_ENV)
    root = _root_arg(args) or str(Path(ep["path"]).resolve().parent)
    run = engine.new_run("fill", "fill", ep, ids,
                         parallel=not args.serial, debug=not args.no_debug,
                         lang=lang)
    filler.run_real_fill(run, root, ep)
    failed = [p["id"] for p in run["platforms"]
              if p.get("status_key") == "failed"]
    hold = args.hold or (sys.stdin.isatty() and not args.no_hold
                         and not getattr(args, "json", False))
    data = {"episode_id": ep["id"], "dry_run": False,
            "publish_clicked": False, "run_id": run["id"],
            "status": run["status"], "failed_platforms": failed,
            "platforms": [{"platform": p["id"], "name": p["name"],
                           "status_key": p.get("status_key"),
                           "steps": p["steps"]} for p in run["platforms"]],
            "log": run["log"],
            "pages_close_on_exit": not hold,
            "next": "Review each opened page and click Publish yourself; "
                    "then record links with `fama links set`."}
    rc = _emit(args, "fill", data,
               "\n".join(run["log"]) or run["status"])
    if hold:
        print("Pages stay open. Press Enter to close the browser…",
              file=sys.stderr)
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass
    if run["status"] == "error":
        return EXIT_ENV
    return EXIT_FILL_FAILED if failed else rc


def cmd_links(args):
    ep = _episode_arg(args, args.episode)
    if args.action == "get":
        links = engine.load_links(ep["path"])
        data = {"episode_id": ep["id"], "links": links}
        human = "\n".join(f"{pid}: {v.get('url', '')}"
                          for pid, v in sorted(links.items())) or "(no links)"
        return _emit(args, "links", data, human)
    # set
    pairs = {}
    if args.stdin:
        try:
            raw = json.loads(_read_stdin_text())
        except ValueError as exc:
            raise CliError("invalid_json", f"stdin is not valid JSON: {exc}",
                           'Expected {"platform_id": "https://…"}',
                           EXIT_USAGE)
        if not isinstance(raw, dict):
            raise CliError("invalid_json", "stdin JSON must be an object",
                           'Expected {"platform_id": "https://…"}',
                           EXIT_USAGE)
        pairs.update({str(k): str(v) for k, v in raw.items()})
    for item in args.pairs or []:
        if "=" not in item:
            raise CliError("invalid_pair", f"Expected platform=url, got: {item}",
                           "Example: fama links set <ep> bilibili=https://…",
                           EXIT_USAGE)
        pid, url = item.split("=", 1)
        pairs[pid.strip()] = url.strip()
    unknown = [pid for pid in pairs if pid not in PLATFORMS]
    if unknown:
        raise CliError("unknown_platform",
                       f"Unknown platform id(s): {', '.join(unknown)}",
                       "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
    if not pairs and not args.clear:
        raise CliError("nothing_to_set", "No links given",
                       "Pass platform=url pairs or --stdin", EXIT_USAGE)
    links = engine.save_links(ep["path"], pairs) if pairs \
        else engine.load_links(ep["path"])
    if args.clear:
        for pid in args.clear:
            links.pop(pid, None)
        Path(ep["path"], "links.json").write_text(
            json.dumps(links, ensure_ascii=False, indent=2),
            encoding="utf-8")
    data = {"episode_id": ep["id"], "links": links,
            "set": sorted(pairs), "cleared": sorted(args.clear or [])}
    return _emit(args, "links", data)


def cmd_check_login(args):
    ids = _platform_ids(args)
    lang = _lang(args)
    from . import filler
    ok, message = filler.playwright_status(lang)
    if not ok:
        data = {"results": {pid: {"logged_in": None, "note": message}
                            for pid in ids},
                "playwright": False}
        _emit(args, "check-login", data, message)
        return EXIT_ENV
    run = engine.new_run("login", "fill", None, ids, lang=lang)
    filler.check_login(run, ids)
    results = {pid: run["login_results"].get(
        pid, {"logged_in": None, "note": "no result"}) for pid in ids}
    data = {"results": results, "playwright": True,
            "signed_in": [p for p in ids if results[p].get("logged_in")],
            "signed_out": [p for p in ids
                           if results[p].get("logged_in") is False],
            "unknown": [p for p in ids
                        if results[p].get("logged_in") is None]}
    human = "\n".join(f"{pid}: {results[pid].get('logged_in')} "
                      f"{results[pid].get('note', '')}" for pid in ids)
    rc = _emit(args, "check-login", data, human)
    return rc if len(data["signed_in"]) == len(ids) else EXIT_VALIDATION


def cmd_workspace(args):
    cfg = engine.load_config()
    current = cfg.get("root") or ""
    if args.action == "show":
        root = _root_arg(args)
        data = {"root": root or None,
                "exists": bool(root) and Path(root).is_dir(),
                "episode_count": len(scan_root(root)) if root else 0}
        return _emit(args, "workspace", data, root or "(not set)")
    if args.action == "migrate":
        try:
            result = engine.migrate_workspace(args.from_root, args.to_root)
        except ValueError as exc:
            raise CliError(f"migrate_{exc}", f"Migration rejected: {exc}",
                           "Source and target must exist and not be the "
                           "same or nested folders", EXIT_VALIDATION)
        data = {"from": str(Path(args.from_root).expanduser().resolve()),
                "to": str(Path(args.to_root).expanduser().resolve()),
                "migration": result}
        return _emit(args, "workspace", data)
    # switch
    target = Path(args.path).expanduser()
    if not target.is_dir():
        raise CliError("root_not_found", f"Folder does not exist: {args.path}",
                       "Create it first or pass an existing folder",
                       EXIT_NOT_FOUND)
    target = str(target.resolve())
    migration = None
    if args.migrate and current and target != str(
            Path(current).expanduser().resolve()):
        try:
            migration = engine.migrate_workspace(current, target)
        except ValueError as exc:
            raise CliError(f"migrate_{exc}",
                           f"Migration rejected: {exc}; root unchanged",
                           "Use --no-migrate to switch without copying",
                           EXIT_VALIDATION)
    cfg["root"] = target
    engine.save_config(cfg)
    data = {"root": target, "previous_root": current or None,
            "migrated": migration is not None, "migration": migration,
            "episode_count": len(scan_root(target))}
    return _emit(args, "workspace", data, target)


def cmd_config(args):
    cfg = engine.load_config()
    if args.action == "show":
        return _emit(args, "config",
                     {"config": cfg, "path": str(engine.app_home() / "config.json")})
    if args.action == "get":
        if args.key not in cfg:
            raise CliError("config_key_missing", f"No config key: {args.key}",
                           "Run `fama config show`", EXIT_NOT_FOUND)
        return _emit(args, "config", {"key": args.key, "value": cfg[args.key]},
                     str(cfg[args.key]))
    if args.action == "unset":
        cfg.pop(args.key, None)
        engine.save_config(cfg)
        return _emit(args, "config", {"config": cfg, "unset": args.key})
    # set
    if args.stdin:
        try:
            value = json.loads(_read_stdin_text())
        except ValueError as exc:
            raise CliError("invalid_json", f"stdin is not valid JSON: {exc}",
                           "Pipe a JSON value, e.g. echo '\"/path\"' | "
                           "fama config set root --stdin", EXIT_USAGE)
    else:
        if args.value is None:
            raise CliError("missing_value", "No value given",
                           "fama config set <key> <value>  (or --stdin)",
                           EXIT_USAGE)
        value = args.value
        if value in ("true", "false"):
            value = value == "true"
    cfg[args.key] = value
    engine.save_config(cfg)
    return _emit(args, "config", {"key": args.key, "value": value,
                                  "config": cfg})


def cmd_init(args):
    """Scaffold an episode folder with a publish.json skeleton.
    Never overwrites an existing publish.json."""
    d = Path(args.path).expanduser()
    d.mkdir(parents=True, exist_ok=True)
    target = d / "publish.json"
    if target.exists() and not args.force:
        raise CliError("already_exists",
                       f"{target} already exists; not overwriting",
                       "Edit it directly, or pass --force to replace it",
                       EXIT_USAGE)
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
    data = {"created": str(target), "episode_dir": str(d.resolve()),
            "next": "Add video + cover-4x3.jpg / cover-3x4.jpg / "
                    "cover-16x9.jpg, fill publish.json, then "
                    "`fama validate <episode> --json`"}
    return _emit(args, "init", data, f"created {target}")


def cmd_doctor(args):
    lang = _lang(args)
    from . import filler
    pw_ok, pw_note = filler.playwright_status(lang)
    root = _root_arg(args)
    home = engine.app_home()
    checks = [
        {"name": "version", "ok": True, "detail": __version__},
        {"name": "python", "ok": True,
         "detail": f"{_platform.python_version()} ({sys.executable})"},
        {"name": "os", "ok": True,
         "detail": f"{_platform.system()} {_platform.release()}"},
        {"name": "app_home", "ok": home.is_dir(), "detail": str(home)},
        {"name": "config", "ok": (home / "config.json").is_file(),
         "detail": str(home / "config.json")},
        {"name": "workspace", "ok": bool(root) and Path(root).is_dir(),
         "detail": root or "(not set)"},
        {"name": "playwright", "ok": pw_ok, "detail": pw_note},
        {"name": "browser_profile", "ok": (home / "browser-profile").is_dir(),
         "detail": str(home / "browser-profile")},
        {"name": "ffmpeg", "ok": bool(shutil.which("ffmpeg")),
         "detail": shutil.which("ffmpeg") or "(not found)"},
        {"name": "ffprobe", "ok": bool(shutil.which("ffprobe")),
         "detail": shutil.which("ffprobe") or "(not found)"},
    ]
    data = {"version": __version__, "checks": checks,
            "healthy": all(c["ok"] for c in checks
                           if c["name"] in ("workspace", "playwright")),
            "platform_count": len(PLATFORM_ORDER),
            "episode_count": len(scan_root(root)) if root else 0}
    human = "\n".join(f"[{'ok' if c['ok'] else '!!'}] {c['name']}: {c['detail']}"
                      for c in checks)
    rc = _emit(args, "doctor", data, human)
    return rc if data["healthy"] else EXIT_ENV


SCHEMAS = {
    "platforms": "data.platforms[] {id,name,name_zh,name_en,group,upload_url,"
                 "title_limit,body_limit,covers,cover_strict,default,fields[]}",
    "scan": "data {root, count, episodes[] {id,name,path,title,video,covers,meta_source}}",
    "show": "data {episode, meta, links}",
    "validate": "data {episode_id, platforms, valid, counts{ok,warn,error}, "
                "checks[] {level,label,detail}}; exit 4 when errors exist",
    "plan": "data {episode_id, ready_count, count, plans[] {platform,ready,"
            "issues[],steps[] {key,kind,status,note}}}; exit 4 when not all ready",
    "copy": "data {episode_id, bundles[] {platform,title,description,tags,fields,text}}",
    "fill": "data {episode_id, dry_run, publish_clicked:false, platforms[] "
            "{platform,steps[]}, failed_platforms}; exit 6 on failures, 5 without Playwright",
    "links": "data {episode_id, links {platform_id: {url, saved_at}}}",
    "check-login": "data {results {platform_id: {logged_in: true|false|null, note}}, "
                   "signed_in[], signed_out[], unknown[]}; exit 4 unless all signed in",
    "workspace": "data {root, previous_root, migrated, migration, episode_count}",
    "config": "data {config, path} / {key, value}",
    "doctor": "data {version, healthy, checks[] {name,ok,detail}}; exit 5 when unhealthy",
    "init": "data {created, episode_dir, next}; exit 2 when publish.json "
            "already exists (use --force to replace)",
    "mcp": "stdio MCP server (JSON-RPC 2.0); no envelope — see docs/agent-api.md",
    "error": "error {code, message, hint}; exit codes 1 generic, 2 usage, "
             "3 not found, 4 validation, 5 environment, 6 fill failures",
}


def cmd_schema(args):
    if args.command:
        if args.command not in SCHEMAS:
            raise CliError("unknown_command", f"No schema for: {args.command}",
                           "Known: " + ", ".join(sorted(SCHEMAS)), EXIT_USAGE)
        data = {"command": args.command,
                "schema": f"{SCHEMA_PREFIX}.{args.command}/v1",
                "shape": SCHEMAS[args.command]}
    else:
        data = {"envelope": {"ok": True, "command": "<command>",
                             "schema": "fama.<command>/v1", "data": {}},
                "schemas": {k: SCHEMAS[k] for k in sorted(SCHEMAS)}}
    return _emit(args, "schema", data)


# ------------------------------------------------------------------ parser

def _add_common(p, platforms=False, episode=False):
    p.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                   help="print one JSON envelope to stdout (agent mode)")
    p.add_argument("--lang", choices=("en", "zh"), default="en",
                   help="label language (default en)")
    p.add_argument("--root", default=None,
                   help="workspace root (default: saved config root)")
    if episode:
        p.add_argument("episode",
                       help="episode folder path, episode id under --root, "
                            "or - to read it from stdin")
    if platforms:
        p.add_argument("--platforms", default=None,
                       help="comma-separated platform ids, or 'all' "
                            "(default: the 5 default platforms)")
        p.add_argument("--all", action="store_true",
                       help="all 13 platforms")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="fama",
        description="Fama / 朱雀 — fill upload forms on 13 platforms from a "
                    "local folder. Never clicks Publish. Agent-first: "
                    "every command supports --json (see docs/cli.md).",
        epilog="Examples:\n"
               "  fama platforms --json\n"
               "  fama scan ~/videos --json\n"
               "  fama plan ep01 --root ~/videos --all --json\n"
               "  fama fill ep01 --platforms bilibili,youtube --dry-run --json\n"
               "  fama copy ep01 --all --json\n"
               "  fama links set ep01 bilibili=https://www.bilibili.com/video/BV…\n"
               "  fama doctor --json",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version",
                        version=f"fama {__version__}")
    parser.add_argument("--json", action="store_true",
                        help="JSON envelope output (also accepted per command)")
    sub = parser.add_subparsers(dest="cmd")

    p = sub.add_parser("platforms", help="list platforms, limits, field schemas")
    _add_common(p)
    p.add_argument("platform", nargs="?", help="single platform id")
    p.add_argument("--fields", action="store_true",
                   help="include field schemas for all platforms")
    p.set_defaults(fn=cmd_platforms)

    p = sub.add_parser("scan", help="list episodes in a workspace root")
    _add_common(p)
    p.add_argument("path", nargs="?", help="root folder (default: config root)")
    p.set_defaults(fn=cmd_scan)

    for name, fn, help_text in (
            ("show", cmd_show, "episode detail: assets, metadata, links"),
            ("validate", cmd_validate, "file/metadata checks for one episode"),
            ("plan", cmd_plan, "readiness + fill steps per platform"),
            ("copy", cmd_copy, "resolved copy bundle per platform")):
        p = sub.add_parser(name, help=help_text)
        _add_common(p, platforms=name != "show", episode=True)
        p.set_defaults(fn=fn)

    p = sub.add_parser("fill", help="fill upload forms (never publishes)")
    _add_common(p, platforms=True, episode=True)
    p.add_argument("--dry-run", action="store_true",
                   help="derive steps only; open no browser")
    p.add_argument("--serial", action="store_true",
                   help="fill platforms one by one (default: parallel tabs)")
    p.add_argument("--no-debug", action="store_true",
                   help="no page snapshots on failure")
    p.add_argument("--hold", action="store_true",
                   help="keep browser open until Enter/EOF on stdin")
    p.add_argument("--no-hold", action="store_true",
                   help="never wait; pages close when the process exits")
    p.set_defaults(fn=cmd_fill)

    p = sub.add_parser("links", help="published links per episode")
    _add_common(p, episode=True)
    p.add_argument("action", choices=("get", "set"))
    p.add_argument("pairs", nargs="*", help="platform=url (set only)")
    p.add_argument("--stdin", action="store_true",
                   help='read {"platform_id": "url"} JSON from stdin (set)')
    p.add_argument("--clear", action="append", default=[],
                   help="platform id to remove (set, repeatable)")
    p.set_defaults(fn=cmd_links)

    p = sub.add_parser("check-login", help="heuristic sign-in check per platform")
    _add_common(p, platforms=True)
    p.set_defaults(fn=cmd_check_login)

    p = sub.add_parser("workspace", help="show / switch / migrate workspace root")
    _add_common(p)
    p.add_argument("action", choices=("show", "switch", "migrate"))
    p.add_argument("path", nargs="?", help="new root (switch)")
    p.add_argument("from_root", nargs="?", help="source root (migrate)")
    p.add_argument("to_root", nargs="?", help="target root (migrate)")
    mig = p.add_mutually_exclusive_group()
    mig.add_argument("--migrate", dest="migrate", action="store_true",
                     default=True,
                     help="copy previous workspace data (default, like the UI)")
    mig.add_argument("--no-migrate", dest="migrate", action="store_false",
                     help="switch only; previous folder untouched")
    p.set_defaults(fn=cmd_workspace)

    p = sub.add_parser("config", help="show / get / set / unset config values")
    _add_common(p)
    p.add_argument("action", choices=("show", "get", "set", "unset"))
    p.add_argument("key", nargs="?")
    p.add_argument("value", nargs="?")
    p.add_argument("--stdin", action="store_true",
                   help="read the value as JSON from stdin (set)")
    p.set_defaults(fn=cmd_config)

    p = sub.add_parser("doctor", help="environment diagnostics")
    _add_common(p)
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("schema", help="JSON output schemas per command")
    _add_common(p)
    p.add_argument("command", nargs="?")
    p.set_defaults(fn=cmd_schema)

    p = sub.add_parser("init", help="scaffold an episode folder + publish.json")
    _add_common(p)
    p.add_argument("path", help="episode folder to create/use")
    p.add_argument("--title", default=None, help="initial title")
    p.add_argument("--force", action="store_true",
                   help="replace an existing publish.json")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("mcp", help="run the MCP server on stdio "
                                   "(for MCP-capable agents)")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(fn=None)

    # Legacy / UI commands, kept working.
    p = sub.add_parser("serve", help="start the local Web UI")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--root", default=None)
    p.add_argument("--no-open", action="store_true")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(fn=None)

    p = sub.add_parser("make-sample", help="generate sample episode data")
    p.add_argument("path", nargs="?",
                   default=str(Path.home() / "multi-platform-publisher-sample"))
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=None)

    p = sub.add_parser("check", help="alias of validate (legacy)")
    _add_common(p, platforms=True, episode=True)
    p.set_defaults(fn=cmd_validate)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.cmd or "serve"
    try:
        if args.cmd is None or args.cmd == "serve":
            from .server import serve
            serve(port=getattr(args, "port", 8765),
                  root=getattr(args, "root", None),
                  open_browser=not getattr(args, "no_open", False))
            return EXIT_OK
        if args.cmd == "mcp":
            from .mcp_server import main as mcp_main
            return mcp_main()
        if args.cmd == "make-sample":
            from .sample import make_sample
            result = make_sample(args.path)
            return _emit(args, "make-sample", result)
        if args.cmd == "workspace":
            # argparse positionals: switch uses path; migrate uses
            # path/from_root as from/to for a natural CLI shape.
            if args.action == "switch" and not args.path:
                raise CliError("missing_path", "switch needs a folder path",
                               "fama workspace switch <dir>", EXIT_USAGE)
            if args.action == "migrate":
                if not args.path or not args.from_root:
                    raise CliError("missing_path",
                                   "migrate needs <from> <to>",
                                   "fama workspace migrate <from> <to>",
                                   EXIT_USAGE)
                args.to_root = args.from_root
                args.from_root = args.path
            if args.action == "config":
                pass
        if args.cmd == "config" and args.action != "show" and not args.key:
            raise CliError("missing_key", f"config {args.action} needs a key",
                           "fama config show lists keys", EXIT_USAGE)
        return args.fn(args)
    except CliError as err:
        return _emit_error(args, command, err)
    except BrokenPipeError:
        return EXIT_OK
    except Exception as exc:  # never leak a traceback into agent stdout
        if os.environ.get("FAMA_DEBUG"):
            raise
        return _emit_error(args, command, CliError(
            "internal", f"{type(exc).__name__}: {exc}",
            "Run `fama doctor --json`; set FAMA_DEBUG=1 for a traceback"
            if not os.environ.get("FAMA_DEBUG") else "", EXIT_ERROR))
