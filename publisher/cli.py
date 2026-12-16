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
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from . import __version__, agent_api, engine
from .i18n import norm_lang
from .metadata import (BOOL_KEYS, LIST_KEYS, _as_bool,
                       clear_platform_override, load_meta,
                       resolve_for_platform, save_platform_override)
from .platforms import (DEFAULT_PLATFORMS, PLATFORM_ORDER, PLATFORMS,
                        allowed_override_keys, copy_bundle,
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


class _FamaParser(argparse.ArgumentParser):
    def error(self, message):
        raise CliError(
            "usage_error", message,
            "Run `fama --help` or `fama <command> --help`", EXIT_USAGE)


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
                       "Pipe JSON/text in, e.g. echo '{...}' | fama links <ep> set --stdin",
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
    root = _root_arg(args) or str(Path(ep["path"]).resolve().parent)
    checks = validate_episode(ep, ids, lang=_lang(args), root=root)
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
    root = _root_arg(args) or str(Path(ep["path"]).resolve().parent)
    preflight = agent_api.preflight_media_and_quota(
        Path(root) if root else None, ep, ids, lang=lang)
    plans = []
    for pid in ids:
        result = derive_platform_result(pid, ep, meta, lang=lang)
        entry = {
            "platform": pid, "name": result["name"],
            "upload_url": result["upload_url"],
            "ready": readiness[pid]["ready"],
            "issues": readiness[pid]["issues"],
            "preview": readiness[pid]["preview"],
            "steps": result["steps"],
        }
        if pid in preflight["media_warnings"]:
            entry["media_warnings"] = preflight["media_warnings"][pid]
        if pid in preflight["quota"]:
            entry["quota"] = preflight["quota"][pid]
        plans.append(entry)
    data = {"episode_id": ep["id"], "plans": plans,
            "ready_count": sum(1 for p in plans if p["ready"]),
            "count": len(plans),
            "media": preflight["media"],
            "quota": preflight["quota"],
            "warnings": preflight["warnings"]}
    human_lines = [
        f"{p['platform']:<12} {'ready' if p['ready'] else 'NOT READY'}"
        + ("" if p["ready"] else
           "  " + "; ".join(i["label"] for i in p["issues"]))
        for p in plans]
    for w in preflight["warnings"]:
        human_lines.append(f"[warn] {w}")
    human = "\n".join(human_lines)
    rc = _emit(args, "plan", data, human)
    return rc if data["ready_count"] == data["count"] else EXIT_VALIDATION


def cmd_copy(args):
    ep = _episode_arg(args, args.episode)
    ids = _platform_ids(args)
    bundles = copy_bundle(ep, ids, _lang(args))
    data = {"episode_id": ep["id"], "bundles": bundles}
    human = "\n\n---\n\n".join(
        f"# {b['name']} ({b['platform']})\n{b['text']}" for b in bundles)
    return _emit(args, "copy", data, human)


def _cli_browser_override(args):
    try:
        return agent_api.normalize_browser_override(
            getattr(args, "browser", None),
            identity=getattr(args, "identity", None),
            pacing=getattr(args, "pacing", None),
            cdp_url=getattr(args, "cdp_url", None),
            auto_resume=(False if getattr(args, "no_auto_resume", False) else None),
        )
    except agent_api.AgentError as exc:
        raise CliError(
            exc.code, exc.message,
            "Use --browser camoucat|chrome|chromium|cdp, "
            "--identity passthrough|pinned|rotate, "
            "--pacing safe|normal|fast, and a loopback --cdp-url",
            EXIT_USAGE) from exc


def cmd_fill(args):
    ep = _episode_arg(args, args.episode)
    ids = _platform_ids(args)
    lang = _lang(args)
    browser_override, browser_warnings = _cli_browser_override(args)
    b_status, status_warnings = agent_api.browser_status_data(browser_override)
    root = _root_arg(args) or str(Path(ep["path"]).resolve().parent)
    preflight = agent_api.preflight_media_and_quota(
        Path(root) if root else None, ep, ids, lang=lang)
    warnings = []
    for w in (*preflight["warnings"], *browser_warnings, *status_warnings):
        if w not in warnings:
            warnings.append(w)

    if args.dry_run:
        meta = load_meta(ep["path"], lang)
        plans = []
        for pid in ids:
            result = derive_platform_result(pid, ep, meta, lang=lang)
            plans.append({"platform": pid, "name": result["name"],
                          "upload_url": result["upload_url"],
                          "steps": result["steps"]})
        data = {"episode_id": ep["id"], "dry_run": True,
                "publish_clicked": False, "browser": b_status,
                "warnings": warnings, "platforms": plans}
        human_lines = [
            f"{p['platform']}: " + ", ".join(
                f"{s['key']}={s['status']}" for s in p["steps"])
            for p in plans]
        for w in warnings:
            human_lines.append(f"[warn] {w}")
        return _emit(args, "fill", data, "\n".join(human_lines))

    if args.idempotency_key and not args.force:
        prior = agent_api._load_agent_runs(Path(root)).get(args.idempotency_key)
        if prior:
            data = {
                "episode_id": ep["id"], "dry_run": False,
                "publish_clicked": False, "deduplicated": True,
                "idempotency_key": args.idempotency_key,
                "prior_result": prior,
            }
            return _emit(
                args, "fill", data,
                f"Deduplicated fill for {ep['id']} (key={args.idempotency_key})")

    from . import filler
    ok, message = filler.playwright_status(lang)
    if not ok:
        raise CliError("playwright_missing", message,
                       "pip install playwright && playwright install chromium, "
                       "or use --dry-run / `fama copy`", EXIT_ENV)
    run = engine.new_run("fill", "fill", ep, ids,
                         parallel=not args.serial, debug=not args.no_debug,
                         lang=lang)
    if browser_override:
        run["browser"] = dict(browser_override)
    filler.run_real_fill(run, root, ep)
    if args.idempotency_key:
        agent_api._record_agent_run(Path(root), args.idempotency_key, {
            "run_id": run["id"],
            "episode_id": ep["id"],
            "platforms": ids,
            "status": run["status"],
            "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        })
    failed = [p["id"] for p in run["platforms"]
              if p.get("status_key") == "failed"]
    needs_human = [p["id"] for p in run["platforms"]
                   if p.get("status_key") == "needs_human"]
    plat_out = []
    for p in run["platforms"]:
        entry = {
            "platform": p["id"], "name": p["name"],
            "status_key": p.get("status_key"),
            "steps": p["steps"],
        }
        if p.get("challenge"):
            entry["challenge"] = p["challenge"]
        plat_out.append(entry)
    hold = args.hold or (sys.stdin.isatty() and not args.no_hold
                         and not getattr(args, "json", False))
    data = {"episode_id": ep["id"], "dry_run": False,
            "publish_clicked": False, "run_id": run["id"],
            "status": run["status"], "failed_platforms": failed,
            "needs_human_platforms": needs_human,
            "browser": run.get("browser_info") or b_status,
            "warnings": warnings,
            "platforms": plat_out,
            "log": run["log"],
            "pages_close_on_exit": not hold,
            "next": "Review each opened page and click Publish yourself; "
                    "then record links with `fama links <ep> set`."}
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
    return EXIT_FILL_FAILED if (failed or needs_human) else rc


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
                           "Example: fama links <ep> set bilibili=https://…",
                           EXIT_USAGE)
        pid, url = item.split("=", 1)
        pairs[pid.strip()] = url.strip()
    clear_ids = [str(pid).strip() for pid in (args.clear or []) if str(pid).strip()]
    unknown = [pid for pid in (*pairs.keys(), *clear_ids) if pid not in PLATFORMS]
    if unknown:
        unknown = list(dict.fromkeys(unknown))
        raise CliError("unknown_platform",
                       f"Unknown platform id(s): {', '.join(unknown)}",
                       "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
    if not pairs and not clear_ids:
        raise CliError("nothing_to_set", "No links given",
                       "Pass platform=url pairs, --stdin, or --clear", EXIT_USAGE)
    links = engine.save_links(ep["path"], pairs, clear=clear_ids)
    data = {"episode_id": ep["id"], "links": links,
            "set": sorted(pairs), "cleared": sorted(clear_ids)}
    return _emit(args, "links", data)


def _parse_override_value(key: str, raw_val: str):
    if key in BOOL_KEYS or key in ("declarations.ai_generated", "declarations.original"):
        return _as_bool(raw_val)
    if key in LIST_KEYS:
        s = raw_val.strip()
        if s.startswith("["):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, list):
                    return parsed
            except ValueError:
                pass
        return raw_val
    if key == "x_char_limit":
        try:
            return int(raw_val)
        except ValueError as exc:
            raise CliError("invalid_value",
                           f"x_char_limit must be an integer, got: {raw_val}",
                           "Example: x_char_limit=280", EXIT_USAGE) from exc
    if key == "schedule" and raw_val.strip().lower() in ("", "null", "none"):
        return None
    return raw_val.strip()


def cmd_override(args):
    ep = _episode_arg(args, args.episode)
    lang = _lang(args)
    pid = args.platform
    if pid not in PLATFORMS:
        raise CliError("unknown_platform", f"Unknown platform id: {pid}",
                       "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
    allowed = allowed_override_keys(pid)
    values = {} if (args.stdin or args.pairs) else None
    if args.stdin:
        try:
            raw = json.loads(_read_stdin_text())
        except ValueError as exc:
            raise CliError("invalid_json", f"stdin is not valid JSON: {exc}",
                           'Expected {"title": "..."}', EXIT_USAGE)
        if not isinstance(raw, dict):
            raise CliError("invalid_json", "stdin JSON must be an object",
                           'Expected {"title": "..."}', EXIT_USAGE)
        values.update(raw)
    for item in args.pairs or []:
        if "=" not in item:
            raise CliError("invalid_pair", f"Expected key=value, got: {item}",
                           f"Example: fama override <ep> {pid} title=\"Short title\"",
                           EXIT_USAGE)
        k, v = item.split("=", 1)
        k = k.strip()
        values[k] = _parse_override_value(k, v)
    if values is not None:
        bad = []
        for k, v in values.items():
            if k == "declarations":
                if not isinstance(v, dict) or any(
                        dk not in ("ai_generated", "original") for dk in v):
                    bad.append(k)
            elif k not in allowed:
                bad.append(k)
        if bad:
            raise CliError(
                "invalid_field",
                f"Unknown override field(s) for {pid}: {', '.join(bad)}",
                "Valid fields: " + ", ".join(sorted(allowed)), EXIT_USAGE)
    clear_keys = [str(k).strip() for k in (args.clear or []) if str(k).strip()]
    if clear_keys:
        allowed_clear = allowed | {"declarations"}
        bad_clear = [k for k in clear_keys if k not in allowed_clear]
        if bad_clear:
            raise CliError(
                "invalid_field",
                f"Unknown override field(s) for {pid}: {', '.join(bad_clear)}",
                "Valid fields: " + ", ".join(sorted(allowed_clear)), EXIT_USAGE)
    if not args.reset and not clear_keys and values is None:
        raise CliError("nothing_to_set", "No override changes given",
                       "Pass key=value pairs, --stdin, --clear, or --reset",
                       EXIT_USAGE)
    note = ""
    created = False
    if args.reset:
        res = clear_platform_override(ep["path"], pid, reset=True, lang=lang)
        note = res["note"]
    elif clear_keys:
        res = clear_platform_override(ep["path"], pid, keys=clear_keys, lang=lang)
        note = res["note"]
    if values is not None:
        res = save_platform_override(ep["path"], pid, values, lang=lang)
        created = res["created"]
        note = res["note"]
    resolved = resolve_for_platform(load_meta(ep["path"], lang), pid)
    data = {
        "episode_id": ep["id"], "platform": pid,
        "created": created, "note": note, "resolved": resolved,
    }
    return _emit(args, "override", data, f"{pid}: {note}")


def cmd_batch_plan(args):
    root = args.path or _root_arg(args, required=True)
    root_p = Path(root).expanduser()
    if not root_p.is_dir():
        raise CliError("root_not_found", f"Workspace root not found: {root}",
                       "Pass an existing folder or set one with "
                       "`fama workspace switch <dir>`", EXIT_NOT_FOUND)
    ids = _platform_ids(args)
    lang = _lang(args)
    rows = []
    for ep in scan_root(root_p):
        meta = load_meta(ep["path"], lang)
        readiness = platform_readiness(ep, meta, lang=lang)
        links = engine.load_links(ep["path"])
        rows.append({
            "episode_id": ep["id"], "name": ep["name"],
            "title": ep.get("title", ""),
            "ready": [pid for pid in ids if readiness[pid]["ready"]],
            "not_ready": {pid: [i["label"] for i in readiness[pid]["issues"]]
                          for pid in ids if not readiness[pid]["ready"]},
            "already_linked": [pid for pid in ids
                               if (links.get(pid) or {}).get("url")],
        })
    all_ready = all(not r["not_ready"] for r in rows)
    data = {
        "root": str(root_p.resolve()), "platforms": ids,
        "episode_count": len(rows), "episodes": rows, "all_ready": all_ready,
    }
    human = "\n".join(
        f"{r['episode_id']:<24} ready={len(r['ready'])}/{len(ids)}"
        + ("" if not r["not_ready"] else
           f"  issues={','.join(sorted(r['not_ready']))}")
        for r in rows) or "(no episodes)"
    rc = _emit(args, "batch-plan", data, human)
    return rc if all_ready else EXIT_VALIDATION


def cmd_history(args):
    root = _root_arg(args, required=True)
    records = engine.load_history(root)
    limit = max(0, int(args.limit))
    sliced = records[-limit:] if limit else []
    data = {"root": root, "total": len(records), "records": sliced}
    human = "\n".join(
        f"{r.get('started_at', '')} {r.get('kind', '')} {r.get('episode_id', '')}"
        for r in sliced) or "(no history)"
    return _emit(args, "history", data, human)


def cmd_watch(args):
    from . import watch as _watch
    raw_path = getattr(args, "path", None) or getattr(args, "root", None)
    if raw_path:
        p = Path(raw_path).expanduser()
        if not p.is_dir():
            raise CliError("root_not_found", f"Folder does not exist: {raw_path}",
                           "Create it first or pass an existing workspace root",
                           EXIT_NOT_FOUND)
        root = str(p.resolve())
    else:
        root = _root_arg(args, required=True)
        if not Path(root).is_dir():
            raise CliError("root_not_found", f"Folder does not exist: {root}",
                           "Switch workspace or pass an existing folder",
                           EXIT_NOT_FOUND)
    ids = _platform_ids(args)
    lang = _lang(args)
    json_mode = getattr(args, "json", False)

    def on_event(ev: dict) -> None:
        if json_mode:
            print(json.dumps(
                {"ok": True, "command": "watch",
                 "schema": f"{SCHEMA_PREFIX}.watch/v1", "data": ev},
                ensure_ascii=False, sort_keys=True), flush=True)
        else:
            kind = ev.get("event", "")
            if kind == "snapshot":
                print(f"[snapshot] {ev.get('episode_count', 0)} episode(s) in {root}",
                      flush=True)
            else:
                ep = ev.get("episode") or {}
                print(f"[{kind}] {ep.get('id', '')} "
                      f"ready={len(ep.get('ready') or [])}/{len(ids)}",
                      flush=True)

    try:
        _watch.watch_root(
            root, ids, interval=max(0.05, float(args.interval)), lang=lang,
            once=args.once, max_events=max(0, int(args.max_events)),
            on_event=on_event)
    except KeyboardInterrupt:
        pass
    return EXIT_OK


def cmd_selectors(args):
    from . import calibrate
    action = args.action
    if action == "get":
        pid = args.opt_platform or args.target
        if pid and pid not in PLATFORMS:
            raise CliError("unknown_platform", f"Unknown platform id: {pid}",
                           "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
        custom = engine.load_selector_overrides()
        if pid:
            data = {
                "selectors_file": str(engine.selectors_file()),
                "platform": pid,
                "custom": custom.get(pid, {}),
                "builtin": dict(PLATFORMS[pid].selectors or {}),
            }
        else:
            data = {
                "selectors_file": str(engine.selectors_file()),
                "custom": custom,
                "builtin": {k: dict(PLATFORMS[k].selectors or {})
                            for k in PLATFORM_ORDER},
            }
        return _emit(args, "selectors", data)

    if action == "snapshots":
        pid = args.opt_platform or args.target
        if pid and pid not in PLATFORMS:
            raise CliError("unknown_platform", f"Unknown platform id: {pid}",
                           "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
        snaps = calibrate.list_snapshots(platform_id=pid)
        data = {
            "snapshots_dir": str(engine.app_home() / "snapshots"),
            "platform": pid,
            "snapshots": snaps,
        }
        human = "\n".join(
            f"{s['name']} ({s['platform']}/{s['step']})" for s in snaps
        ) or "(no snapshots)"
        return _emit(args, "selectors", data, human)

    if action == "inspect":
        target = args.target or (args.pairs[0] if args.pairs else None)
        if not target:
            raise CliError("missing_snapshot", "selectors inspect needs a snapshot name or HTML path",
                           "fama selectors inspect <snapshot.html> [--platform douyin]",
                           EXIT_USAGE)
        pid = args.opt_platform
        if pid and pid not in PLATFORMS:
            raise CliError("unknown_platform", f"Unknown platform id: {pid}",
                           "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
        try:
            data = calibrate.inspect_snapshot_file(
                target, platform_id=pid, step_key=args.step)
        except FileNotFoundError:
            raise CliError("snapshot_not_found", f"Snapshot not found: {target}",
                           "Run `fama selectors snapshots` to list available snapshots",
                           EXIT_NOT_FOUND)
        lines = [f"{k}: {', '.join(c['selector'] for c in v[:3])}"
                 for k, v in data.get("suggestions", {}).items()]
        return _emit(args, "selectors", data, "\n".join(lines) or "(no suggestions)")

    if action == "test":
        pid = args.opt_platform or args.target
        if not pid:
            raise CliError("missing_platform", "selectors test needs a platform id",
                           "fama selectors test <platform>", EXIT_USAGE)
        if pid not in PLATFORMS:
            raise CliError("unknown_platform", f"Unknown platform id: {pid}",
                           "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
        keys = [s.strip() for s in args.steps.split(",") if s.strip()] if args.steps else None
        report = calibrate.calibrate_live(pid, step_keys=keys, lang=_lang(args))
        if not report.get("ok"):
            raise CliError("playwright_missing",
                           report.get("message") or "Playwright unavailable",
                           "pip install playwright && playwright install chromium",
                           EXIT_ENV)
        return _emit(args, "selectors", report)

    if action == "apply":
        pid = args.opt_platform or args.target
        if not pid:
            raise CliError("missing_platform", "selectors apply needs a platform id",
                           "fama selectors apply <platform> <snapshot.html> [--write]",
                           EXIT_USAGE)
        if pid not in PLATFORMS:
            raise CliError("unknown_platform", f"Unknown platform id: {pid}",
                           "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
        snap = args.pairs[0] if args.pairs else None
        if not snap:
            raise CliError("missing_snapshot", "selectors apply needs a snapshot name or HTML path",
                           f"fama selectors apply {pid} <snapshot.html> [--write]",
                           EXIT_USAGE)
        try:
            report = calibrate.inspect_snapshot_file(snap, platform_id=pid)
        except FileNotFoundError:
            raise CliError("snapshot_not_found", f"Snapshot not found: {snap}",
                           "Run `fama selectors snapshots` to list available snapshots",
                           EXIT_NOT_FOUND)
        suggestions = report.get("suggestions") or {}
        want_steps = ([s.strip() for s in args.steps.split(",") if s.strip()]
                      if args.steps else list(suggestions.keys()))
        proposed = {}
        for skey in want_steps:
            cands = [c["selector"] for c in (suggestions.get(skey) or [])[:3]]
            if cands:
                proposed[skey] = cands
        applied = bool(args.write and proposed)
        if applied:
            custom = engine.save_selector_overrides(pid, proposed)
        else:
            custom = engine.load_selector_overrides().get(pid, {})
        data = {
            "selectors_file": str(engine.selectors_file()),
            "platform": pid,
            "snapshot": report.get("snapshot", snap),
            "proposed": proposed,
            "applied": applied,
            "filtered_publish_count": report.get("filtered_publish_count", 0),
            "custom": custom,
        }
        return _emit(args, "selectors", data)

    # set
    pid = args.opt_platform or args.target
    if not pid:
        raise CliError("missing_platform", "selectors set needs a platform id",
                       "fama selectors set <platform> step_key=css_selector",
                       EXIT_USAGE)
    if pid not in PLATFORMS:
        raise CliError("unknown_platform", f"Unknown platform id: {pid}",
                       "Valid ids: " + ", ".join(PLATFORM_ORDER), EXIT_USAGE)
    selectors = {} if (args.stdin or args.pairs) else None
    if args.stdin:
        try:
            raw = json.loads(_read_stdin_text())
        except ValueError as exc:
            raise CliError("invalid_json", f"stdin is not valid JSON: {exc}",
                           'Expected {"title": ["input.my-title"]}',
                           EXIT_USAGE)
        if not isinstance(raw, dict):
            raise CliError("invalid_json", "stdin JSON must be an object",
                           'Expected {"title": ["input.my-title"]}',
                           EXIT_USAGE)
        selectors.update(raw)
    for item in args.pairs or []:
        if "=" not in item:
            raise CliError("invalid_pair", f"Expected step_key=selector, got: {item}",
                           f"Example: fama selectors set {pid} title=\"input.title\"",
                           EXIT_USAGE)
        k, v = item.split("=", 1)
        k = k.strip()
        s = v.strip()
        if s.startswith("["):
            try:
                parsed = json.loads(s)
                selectors[k] = parsed
                continue
            except ValueError:
                pass
        selectors[k] = [s] if s else []
    clear_keys = [str(k).strip() for k in (args.clear or []) if str(k).strip()]
    if not args.reset and not clear_keys and selectors is None:
        raise CliError("nothing_to_set", "No selector changes given",
                       "Pass step_key=selector pairs, --stdin, --clear, or --reset",
                       EXIT_USAGE)
    updated = engine.save_selector_overrides(
        pid, selectors, clear=clear_keys, reset=args.reset)
    data = {
        "selectors_file": str(engine.selectors_file()),
        "platform": pid,
        "custom": updated,
    }
    return _emit(args, "selectors", data)


def _format_browser_human(data: dict, warnings: list[str]) -> str:
    s = data.get("settings") or {}
    eff = data.get("effective_engine", "")
    fb = data.get("fallback_reason", "")
    cam = data.get("camoucat") or {}
    lines = [
        f"engine: {s.get('engine')} (effective: {eff}"
        + (f", fallback: {fb})" if fb else ")"),
        f"identity: {s.get('identity')}",
        f"pacing: {s.get('pacing')}",
        f"auto_resume: {'on' if s.get('auto_resume') else 'off'}",
    ]
    if s.get("cdp_url"):
        lines.append(f"cdp_url: {s.get('cdp_url')}")
    lines.append(
        f"camoucat: installed={cam.get('installed')} "
        f"browser_fetched={cam.get('browser_fetched')} "
        f"python_ok={cam.get('python_ok')}"
        + (f" version={cam.get('version')}" if cam.get("version") else "")
        + (f" ({cam.get('reason')})" if cam.get("reason") else ""))
    lines.append(f"chrome_available: {data.get('chrome_available')}")
    for w in warnings:
        lines.append(f"[warn] {w}")
    return "\n".join(lines)


def cmd_browser(args):
    action = args.action
    lang = _lang(args)
    if action == "status":
        data, warnings = agent_api.browser_status_data()
        out = {**data, "warnings": warnings}
        return _emit(args, "browser", out, _format_browser_human(data, warnings))

    if action == "set":
        auto_resume_val = None
        if args.auto_resume == "on":
            auto_resume_val = True
        elif args.auto_resume == "off":
            auto_resume_val = False
        if (args.engine is None and args.identity is None and args.pacing is None
                and args.cdp_url is None and auto_resume_val is None):
            raise CliError(
                "nothing_to_set", "No browser settings given",
                "Pass --engine, --identity, --pacing, --cdp-url, or --auto-resume",
                EXIT_USAGE)
        res = agent_api.browser_set(
            engine=args.engine,
            identity=args.identity,
            pacing=args.pacing,
            cdp_url=args.cdp_url,
            auto_resume=auto_resume_val,
            accept_risk=bool(args.accept_risk),
            lang=lang,
        )
        if not res["ok"]:
            err = res["error"]
            hint = (
                "Review the platform risk warning and pass "
                "`--auto-resume on --accept-risk` (recommended to keep off)"
                if err["code"] == agent_api.ERR_RISK_NOT_ACCEPTED else
                "Use --engine camoucat|chrome|chromium|cdp, "
                "--identity passthrough|pinned|rotate, "
                "--pacing safe|normal|fast, and a loopback --cdp-url"
            )
            raise CliError(err["code"], err["message"], hint, EXIT_USAGE)
        data = dict(res["data"])
        warnings = res.get("warnings") or []
        out = {**data, "warnings": warnings}
        return _emit(args, "browser", out, _format_browser_human(data, warnings))

    # install
    target = args.target or "camoucat"
    if target != "camoucat":
        raise CliError("invalid_argument", f"Unsupported install target: {target}",
                       "Supported target: camoucat", EXIT_USAGE)
    mod = agent_api._browser_install_mod()
    if mod is None:
        raise CliError("install_failed", "browser_install module is unavailable",
                       "Check installation or switch engine: `fama browser set --engine chrome`",
                       EXIT_ENV)
    logs = []
    json_mode = getattr(args, "json", False)

    def on_progress(msg):
        line = str(msg)
        logs.append(line)
        if not json_mode:
            print(line, file=sys.stderr, flush=True)

    result = mod.install_camoucat(
        python_exe=args.python_exe, on_progress=on_progress)
    if not result.get("ok"):
        err_code = result.get("error") or "install_failed"
        hint = (
            "Camoucat requires Python >= 3.11. Pass --python <path-to-py311+> "
            "or switch to Chrome: `fama browser set --engine chrome`"
            if err_code == "python_too_old" else
            "Check pip/network logs or switch to Chrome: "
            "`fama browser set --engine chrome`"
        )
        detail = logs[-1] if logs else err_code
        msg = err_code if detail == err_code else f"{err_code}: {detail}"
        raise CliError(err_code, msg, hint, EXIT_ENV)
    status_data, warnings = agent_api.browser_status_data()
    data = {
        "target": target,
        "ok": True,
        "steps": result.get("steps") or [],
        "logs": logs,
        "browser": status_data,
        "warnings": warnings,
    }
    human = "\n".join([f"Installed {target}.", _format_browser_human(status_data, warnings)])
    return _emit(args, "browser", data, human)


def cmd_check_login(args):
    ids = _platform_ids(args)
    lang = _lang(args)
    browser_override, _ = _cli_browser_override(args)
    from . import filler
    ok, message = filler.playwright_status(lang)
    if not ok:
        data = {"results": {pid: {"logged_in": None, "note": message}
                            for pid in ids},
                "playwright": False}
        _emit(args, "check-login", data, message)
        return EXIT_ENV
    run = engine.new_run("login", "fill", None, ids, lang=lang)
    if browser_override:
        run["browser"] = dict(browser_override)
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
    hold = getattr(args, "hold", False) or (
        sys.stdin.isatty() and not getattr(args, "no_hold", False)
        and not getattr(args, "json", False)
    )
    rc = _emit(args, "check-login", data, human)
    if hold:
        print("Browser stays open for sign-in. Press Enter to close the browser…",
              file=sys.stderr)
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass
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
    with engine._FILE_LOCK:
        cfg = engine.load_config()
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
        with engine._FILE_LOCK:
            cfg = engine.load_config()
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
    with engine._FILE_LOCK:
        cfg = engine.load_config()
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
    b_status, _ = agent_api.browser_status_data()
    cam = b_status["camoucat"]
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
        {"name": "browser_engine", "ok": True,
         "detail": f"configured={b_status['settings']['engine']} "
                   f"effective={b_status['effective_engine']}"
                   + (f" (fallback: {b_status['fallback_reason']})"
                      if b_status["fallback_reason"] else "")},
        {"name": "camoucat",
         "ok": bool(cam.get("installed") and cam.get("browser_fetched")),
         "detail": cam.get("reason") or (cam.get("version") or "ready")},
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
            "browser": b_status,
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
    "batch-plan": "data {root, platforms[], episode_count, episodes[], all_ready}; exit 4 when any episode is not ready",
    "override": "data {episode_id, platform, created, note, resolved}",
    "history": "data {root, total, records[]}",
    "selectors": "data {selectors_file, custom, builtin} / {snapshots[]} / {suggestions{}} / {proposed, applied}",
    "fill": "data {episode_id, dry_run, publish_clicked:false, browser, "
            "platforms[] {platform,status_key,challenge?,steps[]}, "
            "failed_platforms, needs_human_platforms, warnings[]}; "
            "exit 6 on failures or needs_human, 5 without Playwright",
    "browser": "data {settings{engine,identity,pacing,cdp_url,auto_resume}, "
               "effective_engine, fallback_reason, camoucat, chrome_available, "
               "warnings[]} (status/set) / {target, ok, steps[], logs[], browser} (install)",
    "links": "data {episode_id, links {platform_id: {url, saved_at}}}",
    "check-login": "data {results {platform_id: {logged_in: true|false|null, note}}, "
                   "signed_in[], signed_out[], unknown[]}; exit 4 unless all signed in",
    "workspace": "data {root, previous_root, migrated, migration, episode_count}",
    "config": "data {config, path} / {key, value}",
    "doctor": "data {version, healthy, checks[] {name,ok,detail}}; exit 5 when unhealthy",
    "init": "data {created, episode_dir, next}; exit 2 when publish.json "
            "already exists (use --force to replace)",
    "watch": "NDJSON event stream {event: snapshot|episode_added|episode_updated|episode_removed, ...}",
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
    parser = _FamaParser(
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
               "  fama links ep01 set bilibili=https://www.bilibili.com/video/BV…\n"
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

    p = sub.add_parser("batch-plan", help="readiness across all episodes in root")
    _add_common(p, platforms=True)
    p.add_argument("path", nargs="?", help="root folder (default: config root)")
    p.set_defaults(fn=cmd_batch_plan)

    p = sub.add_parser("override", help="write/clear per-platform overrides in publish.json")
    _add_common(p, episode=True)
    p.add_argument("platform", help="platform id")
    p.add_argument("pairs", nargs="*", help="key=value overrides")
    p.add_argument("--stdin", action="store_true",
                   help="read JSON override object from stdin")
    p.add_argument("--clear", action="append", default=[],
                   help="field key to remove (repeatable)")
    p.add_argument("--reset", action="store_true",
                   help="remove all overrides for this platform")
    p.set_defaults(fn=cmd_override)

    p = sub.add_parser("history", help="recent fill/links runs under workspace root")
    _add_common(p)
    p.add_argument("--limit", type=int, default=20,
                   help="max records to return (default 20)")
    p.set_defaults(fn=cmd_history)

    p = sub.add_parser("selectors", help="inspect or calibrate custom user selectors")
    _add_common(p)
    p.add_argument("action", choices=("get", "set", "snapshots", "inspect", "test", "apply"))
    p.add_argument("target", nargs="?",
                   help="platform id (get/set/snapshots/test/apply) or snapshot HTML path (inspect)")
    p.add_argument("pairs", nargs="*",
                   help="step_key=selector (set) or snapshot HTML path (apply)")
    p.add_argument("--platform", dest="opt_platform", default=None,
                   help="platform id (explicit, useful with inspect)")
    p.add_argument("--step", default=None,
                   help="focus inspection on one step key (inspect)")
    p.add_argument("--steps", default=None,
                   help="comma-separated step keys (test/apply)")
    p.add_argument("--write", action="store_true",
                   help="write top proposed selectors into selectors.json (apply; dry-run without)")
    p.add_argument("--stdin", action="store_true",
                   help='read {"step_key": ["css", ...]} JSON from stdin (set)')
    p.add_argument("--clear", action="append", default=[],
                   help="step key to remove (set, repeatable)")
    p.add_argument("--reset", action="store_true",
                   help="remove all custom selectors for this platform (set)")
    p.set_defaults(fn=cmd_selectors)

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
    p.add_argument("--idempotency-key", default=None,
                   help="dedupe repeated real fill runs using this key")
    p.add_argument("--force", action="store_true",
                   help="ignore an existing --idempotency-key record")
    p.add_argument("--browser", choices=("camoucat", "chrome", "chromium", "cdp"),
                   default=None, help="browser engine override for this run")
    p.add_argument("--identity", choices=("passthrough", "pinned", "rotate"),
                   default=None, help="Camoucat identity mode override")
    p.add_argument("--pacing", choices=("safe", "normal", "fast"),
                   default=None, help="fill pacing profile (safe=1, normal=2, fast=3)")
    p.add_argument("--cdp-url", dest="cdp_url", default=None,
                   help="loopback CDP endpoint (127.0.0.1 / localhost / [::1])")
    p.add_argument("--no-auto-resume", dest="no_auto_resume",
                   action="store_true", default=False,
                   help="disable persisted auto-resume for this run")
    p.set_defaults(fn=cmd_fill)

    p = sub.add_parser("browser", help="browser engine status, settings, and Camoucat install")
    _add_common(p)
    p.add_argument("action", choices=("status", "set", "install"))
    p.add_argument("--engine", choices=("camoucat", "chrome", "chromium", "cdp"),
                   default=None, help="browser engine (set)")
    p.add_argument("--identity", choices=("passthrough", "pinned", "rotate"),
                   default=None, help="Camoucat identity mode (set)")
    p.add_argument("--pacing", choices=("safe", "normal", "fast"),
                   default=None, help="fill pacing profile (set)")
    p.add_argument("--cdp-url", dest="cdp_url", default=None,
                   help="loopback CDP URL (set; pass '' to clear)")
    p.add_argument("--auto-resume", dest="auto_resume", choices=("on", "off"),
                   default=None,
                   help="auto-resume after manual verification (on requires --accept-risk)")
    p.add_argument("--accept-risk", dest="accept_risk", action="store_true",
                   default=False,
                   help="acknowledge platform risk warning when enabling --auto-resume on")
    p.add_argument("--target", choices=("camoucat",), default="camoucat",
                   help="install target (install; default camoucat)")
    p.add_argument("--python", dest="python_exe", default=None,
                   help="Python >= 3.11 executable path for Camoucat install")
    p.set_defaults(fn=cmd_browser)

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
    p.add_argument("--browser", choices=("camoucat", "chrome", "chromium", "cdp"),
                   default=None, help="browser engine override")
    p.add_argument("--identity", choices=("passthrough", "pinned", "rotate"),
                   default=None, help="Camoucat identity mode override")
    p.add_argument("--pacing", choices=("safe", "normal", "fast"),
                   default=None, help="fill pacing profile override")
    p.add_argument("--cdp-url", dest="cdp_url", default=None,
                   help="loopback CDP endpoint")
    p.add_argument("--hold", action="store_true",
                   help="keep browser open until Enter is pressed")
    p.add_argument("--no-hold", action="store_true",
                   help="do not wait for Enter after checking login")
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

    p = sub.add_parser("watch", help="watch workspace root for episode/readiness changes (read-only)")
    _add_common(p, platforms=True)
    p.add_argument("path", nargs="?", help="root folder (default: config root)")
    p.add_argument("--interval", type=float, default=2.0,
                   help="polling interval in seconds (default 2.0)")
    p.add_argument("--once", action="store_true",
                   help="emit the initial snapshot event and exit")
    p.add_argument("--max-events", type=int, default=0,
                   help="stop after N total events (0 = run until Ctrl+C)")
    p.set_defaults(fn=cmd_watch)

    p = sub.add_parser("mcp", help="run the MCP server on stdio "
                                   "(for MCP-capable agents)")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(fn=None)

    # Legacy / UI commands, kept working.
    p = sub.add_parser("serve", help="start the local Web UI")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--root", default=None)
    p.add_argument("--no-open", action="store_true")
    p.add_argument("--parent-stdin", action="store_true",
                   help="shut down when stdin reaches EOF (sidecar mode)")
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


def _configure_utf8_stdio() -> None:
    """Reconfigure standard streams to UTF-8 so CJK output works on cp1252."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main(argv=None) -> int:
    _configure_utf8_stdio()
    argv_list = list(sys.argv[1:] if argv is None else argv)
    json_mode = "--json" in argv_list
    known_cmds = set(SCHEMAS) | {"serve", "make-sample", "check"}
    inferred_cmd = next(
        (a for a in argv_list if a in known_cmds),
        next((a for a in argv_list if not a.startswith("-")), "fama"))
    fallback_args = SimpleNamespace(json=json_mode)
    parser = build_parser()
    try:
        args = parser.parse_args(argv_list)
    except CliError as err:
        return _emit_error(fallback_args, inferred_cmd, err)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 0
    command = args.cmd or "serve"
    try:
        if args.cmd is None or args.cmd == "serve":
            from .server import serve
            serve(port=getattr(args, "port", 8765),
                  root=getattr(args, "root", None),
                  open_browser=not getattr(args, "no_open", False),
                  parent_stdin=getattr(args, "parent_stdin", False))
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
    finally:
        filler_mod = sys.modules.get("publisher.filler")
        if filler_mod is not None:
            sess = getattr(filler_mod, "SESSION", None)
            if sess is not None and callable(getattr(sess, "close", None)):
                try:
                    sess.close()
                except Exception:
                    pass
