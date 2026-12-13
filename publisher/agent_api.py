"""Agent-facing API: structured, headless operations over the engine.

This is the stable surface for agents, the CLI and the MCP server.
Every function returns a JSON-serializable envelope:

    {"ok": True,  "schema_version": "1", "operation": "plan",
     "data": {...}, "warnings": [...]}
    {"ok": False, "schema_version": "1", "operation": "plan",
     "error": {"code": "episode_not_found", "message": "...",
               "details": {...}}}

Design rules for agent use:
- No interactive prompts, no browser opening except in fill /
  check_login (which is their whole point), no stdout prints.
- ``fill`` is dry-run by default; a real fill must pass
  ``dry_run=False`` explicitly. Filling never clicks Publish.
- Mutations are idempotent where the domain allows: links merge,
  overrides overwrite the same keys, and fill accepts an
  ``idempotency_key`` so a retried agent call does not re-fill.
- Errors carry stable machine-readable codes; messages are for humans.
- ``lang`` is "en" (default) or "zh" for human-readable labels/notes;
  keys, ids and codes are language-independent.

Schemas for the envelopes live in docs/schemas/. The audit of what
existed before this module and what is still missing is in
docs/agent-api.md.
"""
from __future__ import annotations

import json
import os
import platform as _platform
import shutil
import sys
from datetime import datetime
from pathlib import Path

from . import engine
from .metadata import load_meta, resolve_for_platform, save_platform_override
from .platforms import (DEFAULT_PLATFORMS, PLATFORM_ORDER, PLATFORMS,
                        derive_platform_result, platform_readiness,
                        public_platforms)
from .scan import resolve_episode, scan_root
from .validate import validate_episode

SCHEMA_VERSION = "1"
API_VERSION = "1.0"

# Stable error codes (agents may branch on these).
ERR_ROOT_MISSING = "root_missing"
ERR_EPISODE_NOT_FOUND = "episode_not_found"
ERR_UNKNOWN_PLATFORM = "unknown_platform"
ERR_INVALID_ARGUMENT = "invalid_argument"
ERR_FILL_FAILED = "fill_failed"
ERR_DUPLICATE = "already_filled"


class AgentError(Exception):
    def __init__(self, code: str, message: str, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


def _ok(operation: str, data: dict, warnings=None) -> dict:
    return {"ok": True, "schema_version": SCHEMA_VERSION,
            "operation": operation, "data": data,
            "warnings": warnings or []}


def _err(operation: str, exc: AgentError) -> dict:
    return {"ok": False, "schema_version": SCHEMA_VERSION,
            "operation": operation,
            "error": {"code": exc.code, "message": exc.message,
                      "details": exc.details}}


def _guard(operation: str, fn) -> dict:
    try:
        return fn()
    except AgentError as exc:
        return _err(operation, exc)


def _lang(lang) -> str:
    return "zh" if str(lang or "").lower().startswith("zh") else "en"


def _platform_ids(platform_ids) -> list:
    """Normalize/validate a platform id list; None -> defaults,
    "all" -> every platform. Unknown ids are an error, never
    silently dropped (an agent typo must not fill the wrong set)."""
    if platform_ids is None:
        return list(DEFAULT_PLATFORMS)
    if isinstance(platform_ids, str):
        if platform_ids == "all":
            return list(PLATFORM_ORDER)
        platform_ids = [p.strip() for p in platform_ids.split(",") if p.strip()]
    ids = list(dict.fromkeys(platform_ids))
    unknown = [p for p in ids if p not in PLATFORMS]
    if unknown:
        raise AgentError(
            ERR_UNKNOWN_PLATFORM,
            f"Unknown platform id(s): {', '.join(unknown)}",
            {"unknown": unknown, "valid": list(PLATFORM_ORDER)})
    if not ids:
        raise AgentError(ERR_INVALID_ARGUMENT, "No platforms selected")
    return ids


def _root(root) -> Path:
    raw = root or engine.load_config().get("root") or ""
    if not raw:
        raise AgentError(ERR_ROOT_MISSING,
                         "No workspace root given and none in config; "
                         "pass root explicitly")
    path = Path(raw).expanduser()
    if not path.is_dir():
        raise AgentError(ERR_ROOT_MISSING,
                         f"Workspace root does not exist: {path}",
                         {"root": str(path)})
    return path.resolve()


def _episode(root: Path, episode_id) -> dict:
    ep = resolve_episode(root, episode_id or ".")
    if ep is None:
        raise AgentError(ERR_EPISODE_NOT_FOUND,
                         f"Episode not found: {episode_id}",
                         {"episode_id": episode_id, "root": str(root)})
    return ep


def _episode_summary(ep: dict, readiness=None) -> dict:
    out = {
        "id": ep["id"], "name": ep["name"], "path": ep["path"],
        "is_root": ep["is_root"], "title": ep.get("title", ""),
        "video": ep.get("video"), "videos": ep.get("videos", []),
        "covers": ep.get("covers", {}),
        "meta_source": ep.get("meta_source"),
        "schedule": ep.get("schedule"),
        "mtime": ep.get("mtime"),
    }
    if readiness is not None:
        out["readiness"] = {
            pid: {"ready": r["ready"],
                  "issues": [i["label"] for i in r["issues"]]}
            for pid, r in readiness.items()}
        out["ready_platforms"] = [pid for pid, r in readiness.items()
                                  if r["ready"]]
    return out


# ------------------------------------------------------------------ read

def platforms(lang="en") -> dict:
    """All 13 platforms with field schemas, limits and upload URLs."""
    lang = _lang(lang)
    return _guard("platforms", lambda: _ok("platforms", {
        "platforms": public_platforms(lang),
        "default_platforms": list(DEFAULT_PLATFORMS),
        "platform_order": list(PLATFORM_ORDER),
    }))


def scan(root=None, lang="en", with_readiness=True) -> dict:
    """List episodes in the workspace root (newest first)."""
    lang = _lang(lang)

    def run():
        root_path = _root(root)
        episodes = []
        for ep in scan_root(root_path):
            readiness = None
            if with_readiness:
                meta = load_meta(ep["path"], lang)
                readiness = platform_readiness(ep, meta, lang=lang)
            episodes.append(_episode_summary(ep, readiness))
        return _ok("scan", {"root": str(root_path),
                            "episode_count": len(episodes),
                            "episodes": episodes})
    return _guard("scan", run)


def plan(root=None, episode_id=".", platform_ids=None, lang="en") -> dict:
    """Full dry-run plan for one episode: resolved copy per platform,
    step-by-step readiness, validation checks, existing links and
    suggested next actions. Reads only; safe to call repeatedly."""
    lang = _lang(lang)

    def run():
        root_path = _root(root)
        ids = _platform_ids(platform_ids)
        ep = _episode(root_path, episode_id)
        meta = load_meta(ep["path"], lang)
        readiness = platform_readiness(ep, meta, lang=lang)
        checks = validate_episode(ep, ids, lang=lang)
        links = engine.load_links(ep["path"])
        per_platform = {}
        for pid in ids:
            result = derive_platform_result(pid, ep, meta, lang=lang)
            per_platform[pid] = {
                "ready": readiness[pid]["ready"],
                "issues": readiness[pid]["issues"],
                "preview": readiness[pid]["preview"],
                "upload_url": PLATFORMS[pid].upload_url,
                "resolved": resolve_for_platform(meta, pid),
                "steps": result["steps"],
                "already_linked": bool((links.get(pid) or {}).get("url")),
            }
        warnings = []
        linked = [pid for pid in ids if per_platform[pid]["already_linked"]]
        if linked:
            warnings.append(
                f"Already has published link(s): {', '.join(linked)}; "
                "filling again may duplicate the post")
        next_actions = []
        not_ready = [pid for pid in ids if not per_platform[pid]["ready"]]
        if not_ready:
            next_actions.append(
                {"action": "fix_issues", "platforms": not_ready})
        ready = [pid for pid in ids if per_platform[pid]["ready"]
                 and pid not in linked]
        if ready:
            next_actions.append(
                {"action": "fill", "platforms": ready, "dry_run_first": True})
        return _ok("plan", {
            "root": str(root_path),
            "episode": _episode_summary(ep),
            "meta_source": meta.get("source"),
            "meta_error": meta.get("error"),
            "platforms": per_platform,
            "checks": checks,
            "links": links,
            "next_actions": next_actions,
        }, warnings)
    return _guard("plan", run)


def validate(root=None, episode_id=".", platform_ids=None, lang="en") -> dict:
    """Validation checklist only (lighter than plan)."""
    lang = _lang(lang)

    def run():
        root_path = _root(root)
        ids = _platform_ids(platform_ids)
        ep = _episode(root_path, episode_id)
        checks = validate_episode(ep, ids, lang=lang)
        counts = {"ok": 0, "warn": 0, "error": 0}
        for c in checks:
            counts[c["level"]] = counts.get(c["level"], 0) + 1
        return _ok("validate", {"episode_id": ep["id"], "checks": checks,
                                "counts": counts,
                                "passed": counts.get("error", 0) == 0})
    return _guard("validate", run)


def batch_plan(root=None, platform_ids=None, lang="en") -> dict:
    """Plan summary for every episode in the root (batch/agent sweeps)."""
    lang = _lang(lang)

    def run():
        root_path = _root(root)
        ids = _platform_ids(platform_ids)
        rows = []
        for ep in scan_root(root_path):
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
        return _ok("batch_plan", {"root": str(root_path),
                                  "platforms": ids, "episodes": rows})
    return _guard("batch_plan", run)


def history(root=None, limit=20) -> dict:
    """Recent fill/login runs recorded under the root."""
    def run():
        root_path = _root(root)
        records = engine.load_history(root_path)
        count = max(0, int(limit))
        return _ok("history", {"root": str(root_path),
                               "total": len(records),
                               "records": records[-count:] if count else []})
    return _guard("history", run)


def doctor(root=None, lang="en") -> dict:
    """Environment report: versions, Playwright, ffprobe, config,
    profile, root. Read-only; safe for agent preflight."""
    lang = _lang(lang)

    def run():
        from . import filler
        pw_ok, pw_msg = filler.playwright_status(lang)
        cfg = engine.load_config()
        raw_root = root or cfg.get("root") or ""
        root_path = Path(raw_root).expanduser() if raw_root else None
        home = engine.app_home()
        checks = []

        def check(name, ok, detail):
            checks.append({"name": name, "ok": bool(ok), "detail": detail})

        check("python", sys.version_info >= (3, 10),
              f"{_platform.python_version()} ({sys.executable})")
        check("playwright", pw_ok, pw_msg)
        check("ffprobe", shutil.which("ffprobe") is not None,
              shutil.which("ffprobe") or "not found (duration probe off)")
        check("app_home", home.is_dir() or os.access(home.parent, os.W_OK),
              str(home))
        check("browser_profile", (home / "browser-profile").is_dir(),
              str(home / "browser-profile"))
        check("root", bool(root_path and root_path.is_dir()),
              str(root_path) if root_path else "not set")
        return _ok("doctor", {
            "api_version": API_VERSION,
            "platform": _platform.platform(),
            "checks": checks,
            "healthy": all(c["ok"] for c in checks
                           if c["name"] in ("python", "root")),
            "fill_ready": pw_ok,
            "config": {"root": cfg.get("root", "")},
            "app_home": str(home),
        })
    return _guard("doctor", run)


# ------------------------------------------------------------------ write

def links_get(root=None, episode_id=".") -> dict:
    def run():
        ep = _episode(_root(root), episode_id)
        return _ok("links_get", {"episode_id": ep["id"],
                                 "links": engine.load_links(ep["path"])})
    return _guard("links_get", run)


def links_set(root=None, episode_id=".", links=None) -> dict:
    """Merge published links into links.json. Idempotent: setting the
    same URL again only refreshes saved_at."""
    def run():
        if not isinstance(links, dict) or not links:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "links must be a non-empty {platform_id: url} dict")
        unknown = [p for p in links if p not in PLATFORMS]
        if unknown:
            raise AgentError(ERR_UNKNOWN_PLATFORM,
                             f"Unknown platform id(s): {', '.join(unknown)}",
                             {"unknown": unknown,
                              "valid": list(PLATFORM_ORDER)})
        ep = _episode(_root(root), episode_id)
        merged = engine.save_links(ep["path"], links)
        return _ok("links_set", {"episode_id": ep["id"], "links": merged})
    return _guard("links_set", run)


def set_override(root=None, episode_id=".", platform_id=None,
                 values=None, lang="en") -> dict:
    """Write per-platform field overrides to publish.json
    (platforms.<id>). Idempotent for identical values."""
    lang = _lang(lang)

    def run():
        ids = _platform_ids([platform_id] if platform_id else [])
        if not isinstance(values, dict):
            raise AgentError(ERR_INVALID_ARGUMENT, "values must be a dict")
        ep = _episode(_root(root), episode_id)
        result = save_platform_override(ep["path"], ids[0], values, lang=lang)
        return _ok("set_override", {"episode_id": ep["id"],
                                    "platform": ids[0], **result})
    return _guard("set_override", run)


# ------------------------------------------------------------------ fill

def _agent_runs_file(root_path: Path) -> Path:
    return root_path / ".multi-platform-publisher" / "agent-runs.json"


def _load_agent_runs(root_path: Path) -> dict:
    f = _agent_runs_file(root_path)
    if f.is_file():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (ValueError, OSError):
            return {}
    return {}


def _record_agent_run(root_path: Path, key: str, record: dict) -> None:
    runs = _load_agent_runs(root_path)
    runs[key] = record
    f = _agent_runs_file(root_path)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(runs, ensure_ascii=False, indent=2),
                 encoding="utf-8")


def fill(root=None, episode_id=".", platform_ids=None, dry_run=True,
         parallel=True, debug=True, lang="en", idempotency_key=None,
         force=False) -> dict:
    """Fill upload forms. Dry-run by default: returns the plan and
    what would be filled, touching nothing.

    Real fill (dry_run=False) opens the resident browser, fills each
    platform's form and leaves pages open for the human to review and
    click Publish — this API never publishes. With an
    idempotency_key, a repeat call returns the recorded result
    instead of filling again (pass force=True to override).
    """
    lang = _lang(lang)

    def run():
        root_path = _root(root)
        ids = _platform_ids(platform_ids)
        ep = _episode(root_path, episode_id)
        planned = plan(str(root_path), ep["id"], ids, lang)
        if not planned["ok"]:
            return planned
        if dry_run:
            return _ok("fill", {
                "dry_run": True,
                "would_fill": ids,
                "ready": [pid for pid in ids
                          if planned["data"]["platforms"][pid]["ready"]],
                "not_ready": [pid for pid in ids
                              if not planned["data"]["platforms"][pid]["ready"]],
                "plan": planned["data"],
            }, planned["warnings"])
        if idempotency_key and not force:
            prior = _load_agent_runs(root_path).get(idempotency_key)
            if prior:
                return _ok("fill", {"dry_run": False, "deduplicated": True,
                                    "idempotency_key": idempotency_key,
                                    "prior_result": prior},
                           ["Idempotency key already used; "
                            "pass force=True to fill again"])
        from . import filler
        run_record = engine.new_run("fill", "fill", ep, ids,
                                    parallel=parallel, debug=debug, lang=lang)
        filler.run_real_fill(run_record, root_path, ep)
        summary = {
            "dry_run": False,
            "run_id": run_record["id"],
            "status": run_record["status"],
            "started_at": run_record["started_at"],
            "finished_at": run_record["finished_at"],
            "platforms": [{
                "id": p["id"], "status_key": p["status_key"],
                "steps": p["steps"],
            } for p in run_record["platforms"]],
            "log": run_record["log"],
            "note": "Pages stay open; a human reviews and clicks Publish.",
        }
        if idempotency_key:
            _record_agent_run(root_path, idempotency_key, {
                "run_id": run_record["id"], "episode_id": ep["id"],
                "platforms": ids, "status": run_record["status"],
                "recorded_at": datetime.now().astimezone()
                .isoformat(timespec="seconds"),
            })
        if run_record["status"] == "error":
            return _err("fill", AgentError(
                ERR_FILL_FAILED, "Fill run failed; see log",
                {"result": summary}))
        return _ok("fill", summary, planned["warnings"])
    return _guard("fill", run)


def check_login(platform_ids=None, lang="en") -> dict:
    """Heuristic sign-in check per platform (opens upload pages in
    the resident browser). logged_in is True/False/None(unknown) —
    never a fabricated verdict."""
    lang = _lang(lang)

    def run():
        ids = _platform_ids(platform_ids)
        from . import filler
        run_record = {"log": [], "login_results": {},
                      "status": "running", "lang": lang}
        filler.check_login(run_record, ids)
        return _ok("check_login", {
            "status": run_record["status"],
            "results": {pid: run_record["login_results"].get(pid)
                        for pid in ids},
            "log": run_record["log"],
        })
    return _guard("check_login", run)


OPERATIONS = {
    "platforms": platforms,
    "scan": scan,
    "plan": plan,
    "validate": validate,
    "batch_plan": batch_plan,
    "history": history,
    "doctor": doctor,
    "links_get": links_get,
    "links_set": links_set,
    "set_override": set_override,
    "fill": fill,
    "check_login": check_login,
}


def call(operation: str, **kwargs) -> dict:
    """Dispatch by name (CLI/MCP share this). Unknown operation ->
    structured error, never an exception."""
    fn = OPERATIONS.get(operation)
    if fn is None:
        return _err(operation, AgentError(
            ERR_INVALID_ARGUMENT, f"Unknown operation: {operation}",
            {"valid": sorted(OPERATIONS)}))
    try:
        return fn(**kwargs)
    except TypeError as exc:
        return _err(operation, AgentError(
            ERR_INVALID_ARGUMENT, f"Bad arguments for {operation}: {exc}"))
