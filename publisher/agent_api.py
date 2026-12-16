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
from urllib.parse import urlparse

from . import engine
from .metadata import (clear_platform_override, load_meta,
                       resolve_for_platform, save_platform_override)
from .platforms import (DEFAULT_PLATFORMS, PLATFORM_ORDER, PLATFORMS,
                        allowed_override_keys, copy_bundle,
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
ERR_ALREADY_EXISTS = "already_exists"
ERR_RISK_NOT_ACCEPTED = "risk_not_accepted"
ERR_INSTALL_FAILED = "install_failed"

_DEFAULT_ENGINES = ("camoucat", "chrome", "chromium", "cdp")
_DEFAULT_IDENTITY_MODES = ("passthrough", "pinned", "rotate")
_PACING_MODES = ("safe", "normal", "fast")
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_FORBIDDEN_BROWSER_KEYS = {"proxy", "geoip", "disable_coop"}

ROTATE_IDENTITY_WARNING = (
    "Camoucat identity mode 'rotate' changes browser fingerprint per session "
    "and may trigger one-device-one-account (一机一号) risk control; "
    "prefer 'passthrough' or 'pinned'."
)
AUTO_RESUME_RISK_WARNING = (
    "Auto-resume after manual verification is enabled. Resuming automation "
    "immediately after verification may be flagged as unusual behavior by "
    "platforms (more challenges, rate limits, restrictions, or suspension). "
    "Fama never solves CAPTCHAs; keeping this off is recommended."
)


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


def _browser_session_mod():
    try:
        from . import browser_session
        return browser_session
    except ImportError:
        return None


def _browser_install_mod():
    try:
        from . import browser_install
        return browser_install
    except ImportError:
        return None


def is_loopback_cdp_url(url: str) -> bool:
    """Return True if url is empty or a loopback http(s)/ws(s) URL."""
    s = str(url or "").strip()
    if not s:
        return True
    mod = _browser_session_mod()
    if mod is not None and callable(getattr(mod, "is_loopback_cdp_url", None)):
        return bool(mod.is_loopback_cdp_url(s))
    try:
        parsed = urlparse(s)
        _ = parsed.port
    except ValueError:
        return False
    if parsed.scheme.lower() not in ("http", "https", "ws", "wss"):
        return False
    if parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").lower()
    return host in _LOOPBACK_HOSTS


def _valid_engines() -> tuple:
    mod = _browser_session_mod()
    return tuple(getattr(mod, "ENGINES", _DEFAULT_ENGINES)) if mod else _DEFAULT_ENGINES


def _valid_identities() -> tuple:
    mod = _browser_session_mod()
    return (tuple(getattr(mod, "IDENTITY_MODES", _DEFAULT_IDENTITY_MODES))
            if mod else _DEFAULT_IDENTITY_MODES)


def validate_browser_params(*, engine_name=None, identity=None, pacing=None,
                            cdp_url=None, auto_resume=None,
                            accept_risk=False,
                            allow_enable_auto_resume=True) -> dict:
    """Validate browser settings / per-run overrides; raise AgentError on bad input."""
    engines = _valid_engines()
    identities = _valid_identities()
    out = {}
    if engine_name is not None:
        if not isinstance(engine_name, str) or engine_name not in engines:
            raise AgentError(
                ERR_INVALID_ARGUMENT,
                f"Invalid browser engine: {engine_name!r}",
                {"valid": list(engines)})
        out["engine"] = engine_name
    if identity is not None:
        if not isinstance(identity, str) or identity not in identities:
            raise AgentError(
                ERR_INVALID_ARGUMENT,
                f"Invalid camoucat identity mode: {identity!r}",
                {"valid": list(identities)})
        out["identity"] = identity
    if pacing is not None:
        if not isinstance(pacing, str) or pacing not in _PACING_MODES:
            raise AgentError(
                ERR_INVALID_ARGUMENT,
                f"Invalid pacing profile: {pacing!r}",
                {"valid": list(_PACING_MODES)})
        out["pacing"] = pacing
    if cdp_url is not None:
        if not isinstance(cdp_url, str):
            raise AgentError(ERR_INVALID_ARGUMENT, "cdp_url must be a string")
        cleaned = cdp_url.strip()
        if cleaned and not is_loopback_cdp_url(cleaned):
            raise AgentError(
                ERR_INVALID_ARGUMENT,
                "cdp_url must be a loopback URL (127.0.0.1, localhost, or [::1])",
                {"cdp_url": cleaned})
        out["cdp_url"] = cleaned
    if auto_resume is not None:
        if not isinstance(auto_resume, bool):
            raise AgentError(ERR_INVALID_ARGUMENT, "auto_resume must be a boolean")
        if auto_resume:
            if allow_enable_auto_resume:
                if accept_risk is not True:
                    raise AgentError(
                        ERR_RISK_NOT_ACCEPTED,
                        "Enabling auto-resume after manual verification requires "
                        "explicit risk acceptance (accept_risk=True).",
                        {"required": "accept_risk"})
                out["auto_resume"] = True
            # When allow_enable_auto_resume is False (per-run override),
            # never forward auto_resume=True (C8: run overrides may only turn OFF).
        else:
            out["auto_resume"] = False
    return out


def normalize_browser_override(browser=None, *, identity=None, pacing=None,
                               cdp_url=None, auto_resume=None) -> tuple[dict | None, list[str]]:
    """Normalize flat flags or a browser dict into a C5 run['browser'] dict."""
    warnings = []
    engine_name = None
    eff_identity = identity
    eff_pacing = pacing
    eff_cdp_url = cdp_url
    eff_auto_resume = auto_resume

    if browser is not None:
        if isinstance(browser, str):
            engine_name = browser
        elif isinstance(browser, dict):
            forbidden = sorted(k for k in browser if k in _FORBIDDEN_BROWSER_KEYS)
            if forbidden:
                raise AgentError(
                    ERR_INVALID_ARGUMENT,
                    f"Unsupported browser option(s): {', '.join(forbidden)}",
                    {"unsupported": forbidden})
            allowed = {"engine", "identity", "pacing", "cdp_url", "auto_resume"}
            unknown = sorted(k for k in browser if k not in allowed)
            if unknown:
                raise AgentError(
                    ERR_INVALID_ARGUMENT,
                    f"Unknown browser override key(s): {', '.join(unknown)}",
                    {"unknown": unknown, "valid": sorted(allowed)})
            if "engine" in browser and browser["engine"] is not None:
                engine_name = browser["engine"]
            if "identity" in browser and browser["identity"] is not None and eff_identity is None:
                eff_identity = browser["identity"]
            if "pacing" in browser and browser["pacing"] is not None and eff_pacing is None:
                eff_pacing = browser["pacing"]
            if "cdp_url" in browser and browser["cdp_url"] is not None and eff_cdp_url is None:
                eff_cdp_url = browser["cdp_url"]
            if "auto_resume" in browser and browser["auto_resume"] is not None and eff_auto_resume is None:
                eff_auto_resume = browser["auto_resume"]
        else:
            raise AgentError(
                ERR_INVALID_ARGUMENT,
                "browser must be an engine string or a settings object")

    if eff_auto_resume is True:
        warnings.append(
            "Per-run override cannot enable auto_resume; enable it in browser "
            "settings with accept_risk=True.")

    clean = validate_browser_params(
        engine_name=engine_name,
        identity=eff_identity,
        pacing=eff_pacing,
        cdp_url=eff_cdp_url,
        auto_resume=eff_auto_resume,
        allow_enable_auto_resume=False,
    )
    if clean.get("identity") == "rotate":
        warnings.append(ROTATE_IDENTITY_WARNING)
    return (clean or None), warnings


def browser_status_data(overrides: dict | None = None) -> tuple[dict, list[str]]:
    """Build C7/C8 browser status payload and advisory warnings."""
    cfg = engine.load_config()
    mod = _browser_session_mod()
    if mod is not None:
        settings_obj = mod.load_settings(overrides)
        cam_status = mod.camoucat_status()
        chrome_ok = bool(mod.chrome_available())
        try:
            effective, fallback_reason = mod.resolve_engine(
                settings_obj, cam_status=cam_status, chrome_ok=chrome_ok
            )
        except TypeError:
            effective, fallback_reason = mod.resolve_engine(settings_obj)
        settings_dict = {
            "engine": settings_obj.engine,
            "identity": settings_obj.identity,
            "pacing": settings_obj.pacing,
            "cdp_url": settings_obj.cdp_url,
            "auto_resume": bool(getattr(settings_obj, "auto_resume", False)),
        }
    else:
        ov = overrides or {}
        eng = ov.get("engine") or cfg.get("browser_engine") or "camoucat"
        if eng not in _DEFAULT_ENGINES:
            eng = "camoucat"
        ident = ov.get("identity") or cfg.get("camoucat_identity") or "passthrough"
        if ident not in _DEFAULT_IDENTITY_MODES:
            ident = "passthrough"
        pac = ov.get("pacing") or cfg.get("pacing") or "safe"
        if pac not in _PACING_MODES:
            pac = "safe"
        cdp = ov.get("cdp_url") if "cdp_url" in ov else (cfg.get("cdp_url") or "")
        if not isinstance(cdp, str) or (cdp.strip() and not is_loopback_cdp_url(cdp)):
            cdp = ""
        auto_res = bool(cfg.get("auto_resume_after_verify", False))
        if ov.get("auto_resume") is False:
            auto_res = False
        py_ok = sys.version_info >= (3, 11)
        cam_status = {
            "installed": False,
            "browser_fetched": False,
            "version": "",
            "python_ok": py_ok,
            "reason": "not_installed" if py_ok else "python_too_old",
        }
        chrome_ok = False
        effective = "chromium" if eng == "camoucat" else eng
        fallback_reason = (cam_status["reason"] if eng == "camoucat" else "")
        settings_dict = {
            "engine": eng,
            "identity": ident,
            "pacing": pac,
            "cdp_url": cdp.strip(),
            "auto_resume": auto_res,
        }

    warnings = []
    if fallback_reason and effective != settings_dict["engine"]:
        warnings.append(
            f"Browser engine '{settings_dict['engine']}' falling back to "
            f"'{effective}' ({fallback_reason}).")
    if settings_dict["identity"] == "rotate" and settings_dict["engine"] == "camoucat":
        warnings.append(ROTATE_IDENTITY_WARNING)
    data = {
        "settings": settings_dict,
        "effective_engine": effective,
        "fallback_reason": fallback_reason or "",
        "camoucat": cam_status,
        "chrome_available": chrome_ok,
        "auto_resume_accepted_at": cfg.get("auto_resume_accepted_at") or "",
    }
    return data, warnings


def preflight_media_and_quota(root_path: Path | None, ep: dict | None,
                              platform_ids: list[str],
                              lang: str = "en") -> dict:
    """Collect media_probe and quota_guard warnings/info safely."""
    out = {
        "media": None,
        "media_warnings": {},
        "quota": {},
        "warnings": [],
    }
    try:
        from . import media_probe
    except ImportError:
        media_probe = None

    if media_probe is not None and ep and ep.get("video"):
        try:
            media_info = media_probe.probe_media(ep["video"])
            out["media"] = media_info
            seen_global: set[str] = set()
            for pid in platform_ids:
                plat = PLATFORMS.get(pid)
                if not plat:
                    continue
                findings = media_probe.check_media_against_platform(
                    media_info, plat, lang=lang)
                if findings:
                    out["media_warnings"][pid] = findings
                    for item in findings:
                        code = item.get("code")
                        if code in ("no_video_stream", "high_bit_depth"):
                            if code in seen_global:
                                continue
                            seen_global.add(code)
                        msg = item.get("detail") or item.get("label") or str(item)
                        if msg not in out["warnings"]:
                            out["warnings"].append(msg)
        except Exception:
            pass

    try:
        from . import quota_guard
    except ImportError:
        quota_guard = None

    if quota_guard is not None and platform_ids:
        try:
            ep_id = ep["id"] if ep else None
            m_hash = (quota_guard.compute_media_hash(ep.get("video"))
                      if ep and ep.get("video") else None)
            q_all = quota_guard.check_quota_for_platforms(
                platform_ids, episode_id=ep_id, media_hash=m_hash,
                root=root_path, lang=lang)
            out["quota"] = q_all.get("by_platform") or {}
            for item in (*(q_all.get("blockers") or []),
                         *(q_all.get("warnings") or [])):
                msg = item.get("detail") or item.get("label") or str(item)
                if msg not in out["warnings"]:
                    out["warnings"].append(msg)
        except Exception:
            pass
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
        checks = validate_episode(ep, ids, lang=lang, root=root_path)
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
        preflight = preflight_media_and_quota(root_path, ep, ids, lang=lang)
        for pid in ids:
            if pid in preflight["media_warnings"]:
                per_platform[pid]["media_warnings"] = preflight["media_warnings"][pid]
            if pid in preflight["quota"]:
                per_platform[pid]["quota"] = preflight["quota"][pid]
        for w in preflight["warnings"]:
            if w not in warnings:
                warnings.append(w)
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
            "media": preflight["media"],
            "media_warnings": preflight["media_warnings"],
            "quota": preflight["quota"],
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
        checks = validate_episode(ep, ids, lang=lang, root=root_path)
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

        b_status, b_warnings = browser_status_data()
        cam = b_status["camoucat"]
        check("python", sys.version_info >= (3, 10),
              f"{_platform.python_version()} ({sys.executable})")
        check("playwright", pw_ok, pw_msg)
        check("browser_engine", True,
              f"configured={b_status['settings']['engine']} "
              f"effective={b_status['effective_engine']}"
              + (f" (fallback: {b_status['fallback_reason']})"
                 if b_status["fallback_reason"] else ""))
        check("camoucat",
              bool(cam.get("installed") and cam.get("browser_fetched")),
              cam.get("reason") or (cam.get("version") or "ready"))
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
            "browser": b_status,
            "config": {"root": cfg.get("root", "")},
            "app_home": str(home),
        }, b_warnings)
    return _guard("doctor", run)


def show(root=None, episode_id=".", lang="en") -> dict:
    """Episode detail: assets, parsed metadata, and published links."""
    lang = _lang(lang)

    def run():
        ep = _episode(_root(root), episode_id)
        meta = load_meta(ep["path"], lang)
        return _ok("show", {
            "episode": _episode_summary(ep),
            "meta": meta,
            "links": engine.load_links(ep["path"]),
        })
    return _guard("show", run)


def copy(root=None, episode_id=".", platform_ids=None, lang="en") -> dict:
    """Resolved copy bundle per platform."""
    lang = _lang(lang)

    def run():
        root_path = _root(root)
        ids = _platform_ids(platform_ids)
        ep = _episode(root_path, episode_id)
        return _ok("copy", {
            "episode_id": ep["id"],
            "bundles": copy_bundle(ep, ids, lang),
        })
    return _guard("copy", run)


def workspace_show(root=None) -> dict:
    """Current workspace root and episode count."""
    def run():
        raw = root or engine.load_config().get("root") or ""
        if not raw:
            return _ok("workspace_show",
                       {"root": None, "exists": False, "episode_count": 0})
        p = Path(raw).expanduser().resolve()
        return _ok("workspace_show", {
            "root": str(p),
            "exists": p.is_dir(),
            "episode_count": len(scan_root(p)) if p.is_dir() else 0,
        })
    return _guard("workspace_show", run)


def workspace_switch(path=None, migrate=True) -> dict:
    """Switch workspace root, optionally migrating previous episodes/history."""
    def run():
        if not path or not str(path).strip():
            raise AgentError(ERR_INVALID_ARGUMENT, "path must be a non-empty folder path")
        target_p = Path(str(path)).expanduser()
        if not target_p.is_dir():
            raise AgentError(ERR_ROOT_MISSING,
                             f"Folder does not exist: {path}",
                             {"root": str(target_p)})
        target = str(target_p.resolve())
        current = engine.load_config().get("root") or ""
        migration = None
        if migrate and current and target != str(Path(current).expanduser().resolve()):
            try:
                migration = engine.migrate_workspace(current, target)
            except ValueError as exc:
                raise AgentError(ERR_INVALID_ARGUMENT,
                                 f"Migration rejected: {exc}",
                                 {"reason": str(exc)})
        with engine._FILE_LOCK:
            cfg = engine.load_config()
            cfg["root"] = target
            engine.save_config(cfg)
        return _ok("workspace_switch", {
            "root": target,
            "previous_root": current or None,
            "migrated": migration is not None,
            "migration": migration,
            "episode_count": len(scan_root(target)),
        })
    return _guard("workspace_switch", run)


def selectors_get(platform_id=None) -> dict:
    """Return user selector overrides and built-in selectors."""
    def run():
        overrides = engine.load_selector_overrides()
        if platform_id is not None:
            pid = _platform_ids([platform_id])[0]
            return _ok("selectors_get", {
                "selectors_file": str(engine.selectors_file()),
                "platform": pid,
                "custom": overrides.get(pid, {}),
                "builtin": dict(PLATFORMS[pid].selectors or {}),
            })
        return _ok("selectors_get", {
            "selectors_file": str(engine.selectors_file()),
            "custom": overrides,
            "builtin": {pid: dict(PLATFORMS[pid].selectors or {})
                        for pid in PLATFORM_ORDER},
        })
    return _guard("selectors_get", run)


def selectors_set(platform_id=None, selectors=None, clear=None,
                  reset=False) -> dict:
    """Save, clear, or reset user selector overrides for one platform."""
    def run():
        pid = _platform_ids([platform_id] if platform_id else [])[0]
        if selectors is not None and not isinstance(selectors, dict):
            raise AgentError(ERR_INVALID_ARGUMENT, "selectors must be a dict")
        if clear is None:
            clear_keys = []
        elif isinstance(clear, str):
            clear_keys = [s.strip() for s in clear.split(",") if s.strip()]
        elif isinstance(clear, (list, tuple)):
            clear_keys = [str(s).strip() for s in clear if str(s).strip()]
        else:
            raise AgentError(ERR_INVALID_ARGUMENT, "clear must be a list or string")
        if not reset and selectors is None and not clear_keys:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "Provide selectors, clear, or reset=True")
        updated = engine.save_selector_overrides(
            pid, selectors, clear=clear_keys, reset=bool(reset))
        return _ok("selectors_set", {
            "selectors_file": str(engine.selectors_file()),
            "platform": pid,
            "custom": updated,
        })
    return _guard("selectors_set", run)


def selectors_snapshots(platform_id=None) -> dict:
    """List saved Playwright failure snapshots available for inspection."""
    def run():
        from . import calibrate
        pid = _platform_ids([platform_id])[0] if platform_id is not None else None
        snaps = calibrate.list_snapshots(platform_id=pid)
        return _ok("selectors_snapshots", {
            "snapshots_dir": str(engine.app_home() / "snapshots"),
            "platform": pid,
            "snapshots": snaps,
        })
    return _guard("selectors_snapshots", run)


def selectors_inspect(snapshot=None, html=None, platform_id=None,
                      step_key=None) -> dict:
    """Inspect snapshot HTML or raw HTML and suggest safe selector candidates."""
    def run():
        from . import calibrate
        pid = _platform_ids([platform_id])[0] if platform_id is not None else None
        if html is not None and str(html).strip():
            report = calibrate.inspect_snapshot(
                str(html), platform_id=pid,
                step_key=str(step_key).strip() if step_key else None)
            return _ok("selectors_inspect", report)
        snap = str(snapshot or "").strip()
        if not snap:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "Provide snapshot filename/path or html")
        try:
            report = calibrate.inspect_snapshot_file(
                snap, platform_id=pid,
                step_key=str(step_key).strip() if step_key else None)
        except FileNotFoundError:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             f"Snapshot file not found: {snap}",
                             {"snapshot": snap})
        return _ok("selectors_inspect", report)
    return _guard("selectors_inspect", run)


def selectors_test(platform_id=None, step_keys=None, lang="en",
                   _on_progress=None) -> dict:
    """Live-test configured & built-in selectors on the platform upload page."""
    lang = _lang(lang)

    def run():
        from . import calibrate
        pid = _platform_ids([platform_id] if platform_id else [])[0]
        if step_keys is None:
            keys = None
        elif isinstance(step_keys, str):
            keys = [s.strip() for s in step_keys.split(",") if s.strip()]
        elif isinstance(step_keys, (list, tuple)):
            keys = [str(s).strip() for s in step_keys if str(s).strip()]
        else:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "step_keys must be a list or comma-separated string")
        if _on_progress is not None:
            report = calibrate.calibrate_live(
                pid, step_keys=keys, lang=lang, on_progress=_on_progress)
        else:
            report = calibrate.calibrate_live(pid, step_keys=keys, lang=lang)
        if not report.get("ok"):
            raise AgentError(
                ERR_FILL_FAILED,
                report.get("message") or "Selector test failed",
                {"playwright": False, "platform": pid})
        return _ok("selectors_test", report)
    return _guard("selectors_test", run)


# ------------------------------------------------------------------ write

def init(path=None, title="", force=False) -> dict:
    """Scaffold an episode folder with publish.json (never overwrites unless force=True)."""
    def run():
        if not path or not str(path).strip():
            raise AgentError(ERR_INVALID_ARGUMENT, "path must be a non-empty folder path")
        d = Path(str(path)).expanduser()
        d.mkdir(parents=True, exist_ok=True)
        target = d / "publish.json"
        if target.exists() and not force:
            raise AgentError(ERR_ALREADY_EXISTS,
                             f"{target} already exists; not overwriting",
                             {"path": str(target)})
        skeleton = {
            "title": title or "",
            "short_title": "",
            "description": "",
            "tags": [],
            "schedule": None,
            "declarations": {"ai_generated": False, "original": False},
            "platforms": {},
        }
        target.write_text(json.dumps(skeleton, ensure_ascii=False, indent=2),
                          encoding="utf-8")
        return _ok("init", {
            "created": str(target),
            "episode_dir": str(d.resolve()),
            "next": "Add video + cover-4x3.jpg / cover-3x4.jpg / "
                    "cover-16x9.jpg, fill publish.json, then validate",
        })
    return _guard("init", run)


def links_get(root=None, episode_id=".") -> dict:
    def run():
        ep = _episode(_root(root), episode_id)
        return _ok("links_get", {"episode_id": ep["id"],
                                 "links": engine.load_links(ep["path"])})
    return _guard("links_get", run)


def links_set(root=None, episode_id=".", links=None, clear=None) -> dict:
    """Merge or clear published links in links.json."""
    def run():
        if links is not None and not isinstance(links, dict):
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "links must be a {platform_id: url} dict")
        if clear is None:
            clear_ids = []
        elif isinstance(clear, str):
            clear_ids = [s.strip() for s in clear.split(",") if s.strip()]
        elif isinstance(clear, (list, tuple)):
            clear_ids = [str(s).strip() for s in clear if str(s).strip()]
        else:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "clear must be a list or comma-separated string")
        links_dict = links or {}
        if not links_dict and not clear_ids:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "Provide a non-empty links dict or clear platform ids")
        unknown = [p for p in (*links_dict.keys(), *clear_ids) if p not in PLATFORMS]
        if unknown:
            unknown = list(dict.fromkeys(unknown))
            raise AgentError(ERR_UNKNOWN_PLATFORM,
                             f"Unknown platform id(s): {', '.join(unknown)}",
                             {"unknown": unknown,
                              "valid": list(PLATFORM_ORDER)})
        ep = _episode(_root(root), episode_id)
        merged = engine.save_links(ep["path"], links_dict, clear=clear_ids)
        return _ok("links_set", {"episode_id": ep["id"], "links": merged})
    return _guard("links_set", run)


def set_override(root=None, episode_id=".", platform_id=None,
                 values=None, clear=None, reset=False, lang="en") -> dict:
    """Write, clear, or reset per-platform field overrides in publish.json."""
    lang = _lang(lang)

    def run():
        ids = _platform_ids([platform_id] if platform_id else [])
        pid = ids[0]
        allowed = allowed_override_keys(pid)
        if clear is None:
            clear_keys = []
        elif isinstance(clear, str):
            clear_keys = [s.strip() for s in clear.split(",") if s.strip()]
        elif isinstance(clear, (list, tuple)):
            clear_keys = [str(s).strip() for s in clear if str(s).strip()]
        else:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "clear must be a list or comma-separated string")
        if values is not None:
            if not isinstance(values, dict):
                raise AgentError(ERR_INVALID_ARGUMENT, "values must be a dict")
            bad = []
            for k, v in values.items():
                if k == "declarations":
                    if not isinstance(v, dict) or any(
                            dk not in ("ai_generated", "original") for dk in v):
                        bad.append(k)
                elif k not in allowed:
                    bad.append(k)
            if bad:
                raise AgentError(
                    ERR_INVALID_ARGUMENT,
                    f"Unknown override field(s) for {pid}: {', '.join(bad)}",
                    {"unknown": bad, "valid": sorted(allowed)})
        if clear_keys:
            allowed_clear = allowed | {"declarations"}
            bad_clear = [k for k in clear_keys if k not in allowed_clear]
            if bad_clear:
                raise AgentError(
                    ERR_INVALID_ARGUMENT,
                    f"Unknown override field(s) for {pid}: {', '.join(bad_clear)}",
                    {"unknown": bad_clear, "valid": sorted(allowed_clear)})
        if not reset and not clear_keys and values is None:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "Provide values, clear, or reset=True")
        ep = _episode(_root(root), episode_id)
        result = {"note": ""}
        if reset:
            result = clear_platform_override(ep["path"], pid, reset=True, lang=lang)
        elif clear_keys:
            result = clear_platform_override(ep["path"], pid, keys=clear_keys, lang=lang)
        if values is not None:
            try:
                result = save_platform_override(ep["path"], pid, values, lang=lang)
            except ValueError as exc:
                raise AgentError(ERR_INVALID_ARGUMENT, str(exc))
        return _ok("set_override", {"episode_id": ep["id"],
                                    "platform": pid, **result})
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


_AGENT_RUNS_MAX = 500


def _record_agent_run(root_path: Path, key: str, record: dict) -> None:
    with engine._FILE_LOCK:
        runs = _load_agent_runs(root_path)
        runs[key] = record
        while len(runs) > _AGENT_RUNS_MAX:
            oldest = next(iter(runs))
            if oldest == key:
                break
            runs.pop(oldest, None)
        engine.write_json_atomic(_agent_runs_file(root_path), runs)


load_agent_runs = _load_agent_runs
record_agent_run = _record_agent_run


def browser_status(lang="en") -> dict:
    """Inspect persisted browser settings, effective engine, and Camoucat status."""
    _lang(lang)

    def run():
        data, warnings = browser_status_data()
        return _ok("browser_status", data, warnings)
    return _guard("browser_status", run)


def browser_set(engine_name=None, identity=None, pacing=None, cdp_url=None,
                auto_resume=None, accept_risk=False, lang="en",
                **extra) -> dict:
    """Persist browser engine settings in config.json.

    Accepts ``engine`` (preferred, matching MCP/HTTP/C7) or ``engine_name``.
    Enabling ``auto_resume=True`` requires ``accept_risk=True`` (C8).
    """
    _lang(lang)

    def run():
        eng_val = extra.pop("engine", None)
        if eng_val is not None and engine_name is not None:
            raise AgentError(ERR_INVALID_ARGUMENT,
                             "Pass engine or engine_name, not both")
        if extra:
            raise AgentError(
                ERR_INVALID_ARGUMENT,
                f"Unknown browser_set argument(s): {', '.join(sorted(extra))}")
        chosen_engine = eng_val if eng_val is not None else engine_name
        clean = validate_browser_params(
            engine_name=chosen_engine,
            identity=identity,
            pacing=pacing,
            cdp_url=cdp_url,
            auto_resume=auto_resume,
            accept_risk=accept_risk,
            allow_enable_auto_resume=True,
        )
        if not clean:
            raise AgentError(
                ERR_INVALID_ARGUMENT,
                "Provide at least one of engine, identity, pacing, cdp_url, or auto_resume")
        with engine._FILE_LOCK:
            cfg = engine.load_config()
            if "engine" in clean:
                cfg["browser_engine"] = clean["engine"]
            if "identity" in clean:
                cfg["camoucat_identity"] = clean["identity"]
            if "pacing" in clean:
                cfg["pacing"] = clean["pacing"]
            if "cdp_url" in clean:
                cfg["cdp_url"] = clean["cdp_url"]
            if "auto_resume" in clean:
                cfg["auto_resume_after_verify"] = clean["auto_resume"]
                if clean["auto_resume"]:
                    cfg["auto_resume_accepted_at"] = (
                        datetime.now().astimezone().isoformat(timespec="seconds"))
            engine.save_config(cfg)
        data, warnings = browser_status_data()
        if clean.get("identity") == "rotate" and ROTATE_IDENTITY_WARNING not in warnings:
            warnings.append(ROTATE_IDENTITY_WARNING)
        if clean.get("auto_resume") is True:
            warnings.append(AUTO_RESUME_RISK_WARNING)
        return _ok("browser_set", data, warnings)
    return _guard("browser_set", run)


def browser_install(target="camoucat", python_exe=None,
                    _on_progress=None) -> dict:
    """Install Camoucat package and browser binary (requires Python >= 3.11)."""
    def run():
        if target != "camoucat":
            raise AgentError(
                ERR_INVALID_ARGUMENT,
                f"Unsupported browser install target: {target!r}",
                {"valid": ["camoucat"]})
        mod = _browser_install_mod()
        if mod is None:
            raise AgentError(
                ERR_INSTALL_FAILED,
                "browser_install module is unavailable",
                {"target": target})
        tick = [0]

        def on_progress(msg):
            if _on_progress is not None:
                tick[0] += 1
                _on_progress(tick[0], None, str(msg))

        res = mod.install_camoucat(
            python_exe=python_exe,
            on_progress=on_progress if _on_progress is not None else None)
        if not res.get("ok"):
            err_msg = res.get("error") or "Camoucat installation failed"
            raise AgentError(
                ERR_INSTALL_FAILED,
                err_msg,
                {"target": target, "error": err_msg,
                 "steps": res.get("steps") or [], "result": res})
        status_data, warnings = browser_status_data()
        return _ok("browser_install", {
            "target": target,
            "ok": True,
            "steps": res.get("steps") or [],
            "error": "",
            "browser": status_data,
        }, warnings)
    return _guard("browser_install", run)


def fill(root=None, episode_id=".", platform_ids=None, dry_run=True,
         parallel=True, debug=True, lang="en", idempotency_key=None,
         force=False, browser=None, identity=None, pacing=None,
         cdp_url=None, auto_resume=None, _on_progress=None) -> dict:
    """Fill upload forms. Dry-run by default: returns the plan and
    what would be filled, touching nothing.

    Real fill (dry_run=False) opens the resident browser, fills each
    platform's form and leaves pages open for the human to review and
    click Publish — this API never publishes and never solves CAPTCHAs.
    With an idempotency_key, a repeat call returns the recorded result
    instead of filling again (pass force=True to override).
    """
    lang = _lang(lang)

    def run():
        root_path = _root(root)
        ids = _platform_ids(platform_ids)
        browser_override, browser_warnings = normalize_browser_override(
            browser, identity=identity, pacing=pacing,
            cdp_url=cdp_url, auto_resume=auto_resume)
        b_status, status_warnings = browser_status_data(browser_override)
        ep = _episode(root_path, episode_id)
        planned = plan(str(root_path), ep["id"], ids, lang)
        if not planned["ok"]:
            return planned
        combined_warnings = list(planned["warnings"])
        for w in (*browser_warnings, *status_warnings):
            if w not in combined_warnings:
                combined_warnings.append(w)
        if dry_run:
            return _ok("fill", {
                "dry_run": True,
                "would_fill": ids,
                "ready": [pid for pid in ids
                          if planned["data"]["platforms"][pid]["ready"]],
                "not_ready": [pid for pid in ids
                              if not planned["data"]["platforms"][pid]["ready"]],
                "browser": b_status,
                "plan": planned["data"],
            }, combined_warnings)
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
        if browser_override:
            run_record["browser"] = dict(browser_override)
        if _on_progress is not None:
            filler.run_real_fill(run_record, root_path, ep, on_progress=_on_progress)
        else:
            filler.run_real_fill(run_record, root_path, ep)
        plat_results = []
        needs_human = []
        for p in run_record["platforms"]:
            entry = {
                "id": p["id"],
                "status_key": p["status_key"],
                "steps": p["steps"],
            }
            if p.get("challenge"):
                entry["challenge"] = p["challenge"]
            if p.get("status_key") == "needs_human":
                needs_human.append(p["id"])
            plat_results.append(entry)
        if needs_human:
            combined_warnings.append(
                f"Manual human verification required for: {', '.join(needs_human)}. "
                "Complete the challenge in the opened browser tab; Fama never bypasses challenges.")
        summary = {
            "dry_run": False,
            "run_id": run_record["id"],
            "status": run_record["status"],
            "started_at": run_record["started_at"],
            "finished_at": run_record["finished_at"],
            "browser": run_record.get("browser_info") or b_status,
            "needs_human_platforms": needs_human,
            "platforms": plat_results,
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
        return _ok("fill", summary, combined_warnings)
    return _guard("fill", run)


def check_login(platform_ids=None, lang="en", browser=None, identity=None,
                pacing=None, cdp_url=None, _on_progress=None) -> dict:
    """Heuristic sign-in check per platform (opens upload pages in
    the resident browser). logged_in is True/False/None(unknown) —
    never a fabricated verdict."""
    lang = _lang(lang)

    def run():
        ids = _platform_ids(platform_ids)
        browser_override, warnings = normalize_browser_override(
            browser, identity=identity, pacing=pacing, cdp_url=cdp_url)
        from . import filler
        run_record = {"log": [], "login_results": {},
                      "status": "running", "lang": lang}
        if browser_override:
            run_record["browser"] = dict(browser_override)
        if _on_progress is not None:
            filler.check_login(run_record, ids, on_progress=_on_progress)
        else:
            filler.check_login(run_record, ids)
        return _ok("check_login", {
            "status": run_record["status"],
            "results": {pid: run_record["login_results"].get(pid)
                        for pid in ids},
            "log": run_record["log"],
        }, warnings)
    return _guard("check_login", run)


OPERATIONS = {
    "platforms": platforms,
    "scan": scan,
    "show": show,
    "plan": plan,
    "validate": validate,
    "copy": copy,
    "batch_plan": batch_plan,
    "history": history,
    "doctor": doctor,
    "init": init,
    "links_get": links_get,
    "links_set": links_set,
    "set_override": set_override,
    "workspace_show": workspace_show,
    "workspace_switch": workspace_switch,
    "selectors_get": selectors_get,
    "selectors_set": selectors_set,
    "selectors_snapshots": selectors_snapshots,
    "selectors_inspect": selectors_inspect,
    "selectors_test": selectors_test,
    "browser_status": browser_status,
    "browser_set": browser_set,
    "browser_install": browser_install,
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
