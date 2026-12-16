"""Local Web UI server: stdlib http.server, bound to 127.0.0.1 only.

API:
  GET  /api/state                     root / episodes / platforms / Playwright state
  POST /api/root        {path, migrate?}  switch root folder
                                      (migrate copies old data first)
  POST /api/make-sample {path?}       generate sample data and set it as root
  POST /api/validate    {episode_id, platforms}
  POST /api/fill        {episode_id, platforms, parallel, debug} -> {run_id}
  GET  /api/run?id=                   run state (polled)
  POST /api/retry       {run_id, platform}
  POST /api/check-login {platforms}   -> {run_id}
  POST /api/view        {platform}    view (bring that platform tab to front)
  GET  /api/links?episode_id=
  POST /api/links       {episode_id, links:{platform:url}}
  GET  /api/history
  GET  /api/episode?episode_id=        episode detail: assets / resolved copy / readiness
  GET  /api/cover?episode_id=&ratio=   cover image (ratio slots only, no traversal)
  GET  /api/copy?episode_id=&platforms= resolved copy bundles per platform
  POST /api/platform-config {episode_id, platform, values}  save platform overrides
  GET  /api/browser                   browser settings, effective engine, Camoucat/Chrome status
  POST /api/browser                   save engine/identity/pacing/cdp_url/auto_resume (+accept_risk)
  POST /api/browser/install {target}  spawn async Camoucat install run -> {run_id}
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from . import agent_api, calibrate, engine, filler
from .i18n import norm_lang, pick
from .media_probe import probe_duration
from .metadata import (_normalize as normalize_meta, load_meta,
                       resolve_for_platform, save_platform_override)
from .platforms import (PLATFORM_ORDER, PLATFORMS, allowed_override_keys,
                        copy_bundle, platform_readiness, public_platforms)
from .sample import make_sample
from .scan import COVER_EXTS, COVER_RATIOS, resolve_episode, scan_root
from .validate import validate_episode

IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".png": "image/png", ".webp": "image/webp"}


def _fmt_size(n) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def episode_detail(ep: dict, lang="zh", root=None) -> dict:
    """Episode detail: real assets + resolved copy per platform + readiness."""
    meta = load_meta(ep["path"], lang)
    preflight = agent_api.preflight_media_and_quota(
        Path(root) if root else None, ep, list(PLATFORM_ORDER), lang=lang)
    video = ep.get("video")
    assets = {"video": None, "covers": []}
    if video:
        try:
            size = os.path.getsize(video)
        except OSError:
            size = 0
        media_info = preflight.get("media")
        duration = (media_info.get("duration") if isinstance(media_info, dict)
                    else probe_duration(video))
        assets["video"] = {"name": os.path.basename(video), "size": size,
                           "size_text": _fmt_size(size),
                           "duration": duration}
    for ratio in (*COVER_RATIOS, "any"):
        path = (ep.get("covers") or {}).get(ratio)
        assets["covers"].append({
            "ratio": ratio, "name": os.path.basename(path) if path else None,
            "url": (f"/api/cover?episode_id={quote(ep['id'])}&ratio={ratio}"
                    if path else None),
        })
    resolved = {pid: resolve_for_platform(meta, pid) for pid in PLATFORMS}
    return {"episode": ep, "meta": meta, "assets": assets,
            "resolved": resolved,
            "readiness": platform_readiness(ep, meta, lang=lang),
            "overrides": sorted((meta.get("platforms") or {}).keys()),
            "media": preflight["media"],
            "media_warnings": preflight["media_warnings"],
            "quota": preflight["quota"],
            "preflight_warnings": preflight["warnings"]}

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8")}


def _read_web_asset(rel_path: str) -> bytes | None:
    """Read a static Web UI asset from repo ``web/`` or installed ``publisher._web``."""
    parts = [p for p in rel_path.replace("\\", "/").split("/")
             if p and p not in (".", "..")]
    if not parts:
        return None
    local = WEB_DIR.joinpath(*parts)
    if local.is_file():
        return local.read_bytes()
    try:
        from importlib.resources import files
        res = files("publisher").joinpath("_web", *parts)
        if res.is_file():
            return res.read_bytes()
    except (ImportError, ModuleNotFoundError, OSError, AttributeError):
        pass
    return None


def _etag_matches(if_none_match: str, etag: str) -> bool:
    """RFC 9110 weak ETag comparison for comma-separated If-None-Match headers."""
    if not if_none_match:
        return False
    target = etag[2:] if etag.startswith("W/") else etag
    for raw in if_none_match.split(","):
        token = raw.strip()
        if not token:
            continue
        if token == "*":
            return True
        if token.startswith("W/"):
            token = token[2:]
        if token == target:
            return True
    return False


class App:
    _RUN_META_MAX = 100

    def __init__(self, root=None):
        cfg = engine.load_config()
        raw = root or cfg.get("root") or ""
        self._lock = threading.Lock()
        self._root = str(Path(raw).expanduser().resolve()) if raw else ""
        self._run_meta = {}
        self._run_roots = {}
        self._active_install_run_id: str | None = None

    @property
    def root(self) -> str:
        with self._lock:
            return self._root

    @root.setter
    def root(self, value: str) -> None:
        with self._lock:
            self._root = value

    def remember_run(self, run_id: str, root: str, meta_override=None) -> None:
        with self._lock:
            self._run_roots[run_id] = root
            if meta_override is not None:
                self._run_meta[run_id] = meta_override
            while len(self._run_roots) > self._RUN_META_MAX:
                oldest = next(iter(self._run_roots))
                self._run_roots.pop(oldest, None)
                self._run_meta.pop(oldest, None)

    def run_context(self, run_id: str):
        with self._lock:
            return self._run_roots.get(run_id) or self._root, self._run_meta.get(run_id)

    def set_root(self, path: str, lang="zh", migrate=False):
        """Switch the workspace root. With migrate=True and a
        previous root set, copy its data to the new folder first
        (engine.migrate_workspace: copies only, conflicts skipped,
        originals untouched); a migration error leaves the current
        root unchanged. Returns (root, error, migration|None)."""
        p = Path(path).expanduser()
        if not p.is_dir():
            return None, pick(lang, f"目录不存在：{path}",
                              f"Folder does not exist: {path}"), None
        target = str(p.resolve())
        prev_root = self.root
        migration = None
        if migrate and prev_root and target != prev_root:
            try:
                migration = engine.migrate_workspace(prev_root, target)
            except ValueError as e:
                messages = {
                    "same": ("这已经是当前工作资料夹。",
                             "That is already the current workspace folder."),
                    "nested": ("新资料夹不能位于当前资料夹内，也不能包含它。",
                               "The new folder cannot be inside the current "
                               "one, or contain it."),
                    "missing": ("原资料夹不存在，未切换。",
                                "The previous folder does not exist; "
                                "nothing was switched."),
                }
                zh, en = messages.get(str(e), messages["missing"])
                return None, pick(lang, zh, en), None
        self.root = target
        with engine._FILE_LOCK:
            cfg = engine.load_config()
            cfg["root"] = target
            engine.save_config(cfg)
        return target, "", migration

    def state(self, lang="en") -> dict:
        # The web UI defaults to English and passes its language;
        # platform labels come back localized plus *_en/*_zh variants.
        lang = norm_lang(lang)
        cur_root = self.root
        episodes = scan_root(cur_root) if cur_root else []
        for ep in episodes:
            ep["mtime_text"] = datetime.fromtimestamp(ep["mtime"]).strftime(
                "%Y/%m/%d %H:%M:%S")
        pw_ok, pw_msg = filler.playwright_status(lang)
        b_status, _ = agent_api.browser_status_data()
        return {
            "root": cur_root,
            "root_name": Path(cur_root).name if cur_root else "",
            "episodes": episodes,
            "platforms": public_platforms(lang),
            "playwright": {"available": pw_ok, "message": pw_msg},
            "browser": b_status,
            "lang": lang,
        }


def make_handler(app: App, shutdown_cb=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep it quiet
            pass

        def _send_json(self, obj, status=200):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if not length:
                return {}
            try:
                return json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return {}

        def _lang(self, data=None, query=None):
            raw = (data or {}).get("lang") or ((query or {}).get("lang") or [None])[0]
            return norm_lang(raw) if raw else "en"

        def _episode_or_404(self, episode_id, lang="en", root_override=None):
            use_root = root_override or app.root
            if not use_root:
                self._send_json({"ok": False, "message": pick(
                    lang, "还没设置成品根目录", "No root folder set yet")}, 400)
                return None
            ep = resolve_episode(use_root, episode_id or ".")
            if ep is None:
                self._send_json({"ok": False, "message": pick(
                    lang, f"未找到：{episode_id}",
                    f"Not found: {episode_id}")}, 404)
            return ep

        # ------------------------------------------------ GET
        def do_GET(self):
            parsed = urlparse(self.path)
            path, query = parsed.path, parse_qs(parsed.query)
            lang = self._lang(query=query)
            if path.startswith("/icons/") and path.endswith(".svg"):
                pid = path[len("/icons/"):-len(".svg")]
                body = _read_web_asset(f"icons/{pid}.svg") if pid in PLATFORMS else None
                if body is None:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "未知图标", "Unknown icon")}, 404)
                self.send_response(200)
                self.send_header("Content-Type", "image/svg+xml")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "max-age=86400")
                self.end_headers()
                self.wfile.write(body)
                return
            if path in STATIC:
                name, ctype = STATIC[path]
                body = _read_web_asset(name)
                if body is None:
                    return self._send_json({"ok": False, "message": pick(
                        lang, f"缺少 {name}", f"Missing {name}")}, 500)
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/state":
                return self._send_json({"ok": True, **app.state(lang)})
            if path == "/api/browser":
                b_status, b_warnings = agent_api.browser_status_data()
                return self._send_json({"ok": True, **b_status, "warnings": b_warnings})
            if path == "/api/run":
                run = engine.REGISTRY.snapshot((query.get("id") or [""])[0])
                if run is None:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "找不到这次运行", "Run not found")}, 404)
                return self._send_json({"ok": True, "run": run})
            if path == "/api/links":
                ep = self._episode_or_404((query.get("episode_id") or ["."])[0], lang)
                if ep:
                    return self._send_json({"ok": True, "links": engine.load_links(ep["path"])})
                return
            if path == "/api/episode":
                cur_root = app.root
                ep = self._episode_or_404(
                    (query.get("episode_id") or ["."])[0], lang, root_override=cur_root)
                if ep:
                    return self._send_json({"ok": True, **episode_detail(ep, lang, root=cur_root)})
                return
            if path == "/api/copy":
                ep = self._episode_or_404((query.get("episode_id") or ["."])[0], lang)
                if not ep:
                    return
                raw_plats = (query.get("platforms") or [""])[0].strip()
                if not raw_plats or raw_plats == "all":
                    ids = list(PLATFORM_ORDER)
                else:
                    ids = [p.strip() for p in raw_plats.split(",") if p.strip()]
                    unknown = [p for p in ids if p not in PLATFORMS]
                    if unknown:
                        return self._send_json({
                            "ok": False,
                            "message": pick(
                                lang,
                                f"未知平台：{', '.join(unknown)}",
                                f"Unknown platform(s): {', '.join(unknown)}"),
                        }, 400)
                    ids = [pid for pid in PLATFORM_ORDER if pid in set(ids)]
                return self._send_json({
                    "ok": True,
                    "episode_id": ep["id"],
                    "bundles": copy_bundle(ep, ids, lang),
                })
            if path == "/api/cover":
                ep = self._episode_or_404((query.get("episode_id") or ["."])[0], lang)
                if not ep:
                    return
                ratio = (query.get("ratio") or [""])[0]
                # Only scanned ratio slots are served; never accept arbitrary paths
                cover = (ep.get("covers") or {}).get(ratio)
                if not cover:
                    return self._send_json(
                        {"ok": False, "message": pick(
                            lang, f"无 {ratio} 封面", f"No {ratio} cover")}, 404)
                target = Path(cover).resolve()
                ep_dir = Path(ep["path"]).resolve()
                if target.parent != ep_dir or \
                        target.suffix.lower() not in COVER_EXTS or \
                        not target.is_file():
                    return self._send_json(
                        {"ok": False, "message": pick(
                            lang, "封面路径不合法", "Invalid cover path")}, 400)
                try:
                    st = target.stat()
                except OSError:
                    return self._send_json(
                        {"ok": False, "message": pick(
                            lang, "封面读取失败", "Could not read cover")}, 404)
                etag = f'W/"{st.st_mtime_ns:x}-{st.st_size:x}"'
                if _etag_matches(self.headers.get("If-None-Match") or "", etag):
                    self.send_response(304)
                    self.send_header("ETag", etag)
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    return
                body = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type",
                                 IMAGE_TYPES.get(target.suffix.lower(),
                                                 "application/octet-stream"))
                self.send_header("Content-Length", str(len(body)))
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/history":
                cur_root = app.root
                history = engine.load_history(cur_root) if cur_root else []
                return self._send_json({"ok": True, "history": list(reversed(history))})
            if path == "/api/selectors":
                pid = (query.get("platform") or [""])[0].strip() or None
                if pid and pid not in PLATFORMS:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "未知平台", "Unknown platform")}, 400)
                overrides = engine.load_selector_overrides()
                if pid:
                    return self._send_json({
                        "ok": True,
                        "selectors_file": str(engine.selectors_file()),
                        "platform": pid,
                        "custom": overrides.get(pid, {}),
                        "builtin": dict(PLATFORMS[pid].selectors or {}),
                    })
                return self._send_json({
                    "ok": True,
                    "selectors_file": str(engine.selectors_file()),
                    "custom": overrides,
                    "builtin": {k: dict(PLATFORMS[k].selectors or {})
                                for k in PLATFORM_ORDER},
                })
            if path == "/api/snapshots":
                pid = (query.get("platform") or [""])[0].strip() or None
                if pid and pid not in PLATFORMS:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "未知平台", "Unknown platform")}, 400)
                return self._send_json({
                    "ok": True,
                    "snapshots_dir": str(engine.app_home() / "snapshots"),
                    "snapshots": calibrate.list_snapshots(platform_id=pid),
                })
            return self._send_json({"ok": False, "message": pick(
                lang, f"未知路径 {path}", f"Unknown path {path}")}, 404)

        # ------------------------------------------------ POST
        def do_POST(self):
            path = urlparse(self.path).path
            data = self._read_json()
            lang = self._lang(data)

            if path == "/api/root":
                root, err, migration = app.set_root(
                    data.get("path") or "", lang,
                    migrate=bool(data.get("migrate")))
                if err:
                    return self._send_json({"ok": False, "message": err}, 400)
                return self._send_json({"ok": True, "migration": migration,
                                        **app.state(lang)})

            if path == "/api/make-sample":
                target = data.get("path") or str(Path.home() / "multi-platform-publisher-sample")
                result = make_sample(target)
                root, err, _ = app.set_root(result["root"], lang)
                if err:
                    return self._send_json({"ok": False, "message": err}, 400)
                return self._send_json({"ok": True, "sample": result,
                                        **app.state(lang)})

            if path == "/api/validate":
                cur_root = app.root
                ep = self._episode_or_404(
                    data.get("episode_id"), lang, root_override=cur_root)
                if ep:
                    plats = data.get("platforms") or []
                    checks = validate_episode(
                        ep, plats, lang=lang, root=cur_root or None)
                    preflight = agent_api.preflight_media_and_quota(
                        Path(cur_root) if cur_root else None, ep,
                        [p for p in plats if p in PLATFORMS], lang=lang)
                    return self._send_json({
                        "ok": True, "checks": checks,
                        "meta": load_meta(ep["path"], lang),
                        "media": preflight["media"],
                        "media_warnings": preflight["media_warnings"],
                        "quota": preflight["quota"],
                        "preflight_warnings": preflight["warnings"],
                    })
                return

            if path == "/api/browser":
                allowed_keys = {"engine", "identity", "pacing", "cdp_url",
                                "auto_resume", "accept_risk", "lang"}
                unknown = sorted(k for k in data if k not in allowed_keys)
                if unknown:
                    return self._send_json({
                        "ok": False,
                        "error": "invalid_argument",
                        "message": pick(
                            lang,
                            f"不支持的参数：{', '.join(unknown)}",
                            f"Unsupported browser parameter(s): {', '.join(unknown)}"),
                    }, 400)
                res = agent_api.browser_set(
                    engine=data.get("engine"),
                    identity=data.get("identity"),
                    pacing=data.get("pacing"),
                    cdp_url=data.get("cdp_url"),
                    auto_resume=data.get("auto_resume"),
                    accept_risk=bool(data.get("accept_risk", False)),
                    lang=lang,
                )
                if not res["ok"]:
                    err = res["error"]
                    code = err["code"]
                    msg = (
                        pick(
                            lang,
                            "开启验证后自动继续前必须确认风险提示。",
                            "You must accept the risk warning before enabling auto-resume after verification.")
                        if code == agent_api.ERR_RISK_NOT_ACCEPTED
                        else err["message"]
                    )
                    return self._send_json(
                        {"ok": False, "error": code, "message": msg}, 400)
                return self._send_json({
                    "ok": True, **res["data"],
                    "warnings": res.get("warnings") or [],
                })

            if path == "/api/browser/install":
                target = str(data.get("target") or "camoucat").strip()
                if target != "camoucat":
                    return self._send_json({
                        "ok": False,
                        "error": "invalid_argument",
                        "message": pick(
                            lang,
                            f"不支持的安装目标：{target}",
                            f"Unsupported install target: {target}"),
                    }, 400)
                python_exe = data.get("python_exe")
                if python_exe is not None and not isinstance(python_exe, str):
                    return self._send_json({
                        "ok": False,
                        "error": "invalid_argument",
                        "message": "python_exe must be a string",
                    }, 400)
                with app._lock:
                    existing_id = app._active_install_run_id
                    if existing_id:
                        existing = engine.REGISTRY.get(existing_id)
                        if existing is not None and existing.get("status") == "running":
                            return self._send_json({
                                "ok": True,
                                "run_id": existing_id,
                                "already_running": True,
                            })
                    run = {
                        "id": uuid.uuid4().hex[:12],
                        "kind": "install",
                        "mode": "install",
                        "target": target,
                        "episode_id": None,
                        "episode_name": "",
                        "episode_path": "",
                        "parallel": False,
                        "debug": True,
                        "lang": lang,
                        "status": "running",
                        "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                        "finished_at": None,
                        "platforms": [],
                        "log": [],
                        "login_results": {},
                        "result": None,
                    }
                    engine.REGISTRY.create(run)
                    app._active_install_run_id = run["id"]

                def _run_install():
                    log = engine.make_log(run)
                    try:
                        mod = agent_api._browser_install_mod()
                        if mod is None:
                            res = {"ok": False, "steps": [],
                                   "error": "browser_install module unavailable"}
                            log(res["error"])
                        else:
                            res = mod.install_camoucat(
                                python_exe=python_exe,
                                on_progress=lambda m: log(str(m)))
                        finished_at = datetime.now().astimezone().isoformat(timespec="seconds")
                        with engine.REGISTRY._lock:
                            run["result"] = res
                            run["status"] = "done" if res.get("ok") else "error"
                            if not res.get("ok"):
                                run["error"] = res.get("error") or "install_failed"
                            run["finished_at"] = finished_at
                    except Exception as exc:
                        log(f"Error: {exc}")
                        finished_at = datetime.now().astimezone().isoformat(timespec="seconds")
                        with engine.REGISTRY._lock:
                            run["result"] = {"ok": False, "steps": [], "error": str(exc)}
                            run["error"] = str(exc)
                            run["status"] = "error"
                            run["finished_at"] = finished_at
                    finally:
                        with engine.REGISTRY._lock:
                            if not run.get("finished_at"):
                                run["finished_at"] = (
                                    datetime.now().astimezone().isoformat(timespec="seconds"))
                                if run.get("status") == "running":
                                    run["status"] = "error"
                        with app._lock:
                            if app._active_install_run_id == run["id"]:
                                app._active_install_run_id = None

                threading.Thread(target=_run_install, daemon=True).start()
                return self._send_json({"ok": True, "run_id": run["id"]})

            if path == "/api/fill":
                raw_root = (data.get("root") or "").strip()
                use_root = app.root
                if raw_root:
                    rp = Path(raw_root).expanduser()
                    if not rp.is_dir():
                        return self._send_json({"ok": False, "message": pick(
                            lang, f"目录不存在：{raw_root}",
                            f"Folder does not exist: {raw_root}")}, 400)
                    use_root = str(rp.resolve())
                ep = self._episode_or_404(data.get("episode_id"), lang, root_override=use_root)
                if not ep:
                    return
                platform_ids = [p for p in (data.get("platforms") or []) if p in PLATFORMS]
                if not platform_ids:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "至少勾选一个平台",
                        "Select at least one platform")}, 400)
                browser_override = None
                browser_warnings = []
                if data.get("browser") is not None:
                    try:
                        browser_override, browser_warnings = (
                            agent_api.normalize_browser_override(data.get("browser")))
                    except agent_api.AgentError as exc:
                        return self._send_json({
                            "ok": False, "error": exc.code,
                            "message": exc.message,
                        }, 400)
                meta_override = None
                raw_meta = data.get("meta")
                if isinstance(raw_meta, dict):
                    meta_override = normalize_meta(
                        raw_meta, raw_meta.get("_meta_source") or "draft")
                preflight = agent_api.preflight_media_and_quota(
                    Path(use_root) if use_root else None, ep, platform_ids, lang=lang)
                warnings = list(preflight["warnings"])
                for w in browser_warnings:
                    if w not in warnings:
                        warnings.append(w)
                run = engine.new_run("fill", "real", ep, platform_ids,
                                     parallel=bool(data.get("parallel", True)),
                                     debug=bool(data.get("debug", True)),
                                     lang=lang)
                if browser_override:
                    run["browser"] = dict(browser_override)
                if warnings:
                    run["warnings"] = warnings
                engine.REGISTRY.create(run)
                app.remember_run(run["id"], use_root, meta_override)
                target = lambda: filler.run_real_fill(
                    run, use_root, ep, meta_override=meta_override)
                threading.Thread(target=target, daemon=True).start()
                return self._send_json({
                    "ok": True, "run_id": run["id"], "warnings": warnings,
                })

            if path == "/api/retry":
                run = engine.REGISTRY.get(data.get("run_id") or "")
                platform_id = data.get("platform")
                if run is None or platform_id not in PLATFORMS:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "找不到运行或平台",
                        "Run or platform not found")}, 404)
                use_root, meta_override = app.run_context(run["id"])
                ep = self._episode_or_404(run["episode_id"], lang, root_override=use_root)
                if not ep:
                    return
                with engine.REGISTRY._lock:
                    run["status"] = "running"
                target = lambda: filler.retry_platform_real(
                    run, use_root, ep, platform_id, meta_override=meta_override)
                threading.Thread(target=target, daemon=True).start()
                return self._send_json({"ok": True, "run_id": run["id"]})

            if path == "/api/check-login":
                platform_ids = [p for p in (data.get("platforms") or []) if p in PLATFORMS]
                if not platform_ids:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "至少勾选一个平台",
                        "Select at least one platform")}, 400)
                browser_override = None
                if data.get("browser") is not None:
                    try:
                        browser_override, _ = (
                            agent_api.normalize_browser_override(data.get("browser")))
                    except agent_api.AgentError as exc:
                        return self._send_json({
                            "ok": False, "error": exc.code,
                            "message": exc.message,
                        }, 400)
                run = engine.new_run("login", "real", None, platform_ids,
                                     lang=lang)
                if browser_override:
                    run["browser"] = dict(browser_override)
                engine.REGISTRY.create(run)
                threading.Thread(target=lambda: filler.check_login(run, platform_ids),
                                 daemon=True).start()
                return self._send_json({"ok": True, "run_id": run["id"]})

            if path == "/api/view":
                platform_id = data.get("platform")
                if platform_id not in PLATFORMS:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "未知平台", "Unknown platform")}, 400)
                return self._send_json(filler.bring_to_front(platform_id, lang))

            if path == "/api/platform-config":
                cur_root = app.root
                ep = self._episode_or_404(
                    data.get("episode_id"), lang, root_override=cur_root)
                if not ep:
                    return
                platform_id = data.get("platform")
                if platform_id not in PLATFORMS:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "未知平台", "Unknown platform")}, 400)
                values = data.get("values") or {}
                if not isinstance(values, dict):
                    return self._send_json({"ok": False, "message": pick(
                        lang, "values 必须是对象",
                        "values must be an object")}, 400)
                # Only fields declared in the platform schema; no arbitrary keys
                allowed = allowed_override_keys(platform_id)
                clean = {k: v for k, v in values.items() if k in allowed}
                result = save_platform_override(ep["path"], platform_id, clean, lang)
                detail = episode_detail(
                    resolve_episode(cur_root, ep["id"]) or ep, lang, root=cur_root)
                return self._send_json({"ok": True, **result, **detail})

            if path == "/api/links":
                cur_root = app.root
                ep = self._episode_or_404(
                    data.get("episode_id"), lang, root_override=cur_root)
                if not ep:
                    return
                raw_clear = data.get("clear") or []
                clear_ids = [str(p).strip() for p in raw_clear
                             if str(p).strip() in PLATFORMS] if isinstance(raw_clear, list) else []
                links = engine.save_links(
                    ep["path"], data.get("links") or {},
                    clear=clear_ids, replace=bool(data.get("replace")))
                engine.append_history(cur_root, {
                    "kind": "links", "episode_id": ep["id"],
                    "episode_name": ep["name"],
                    "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "links": links,
                })
                return self._send_json({"ok": True, "links": links})

            if path == "/api/selectors":
                platform_id = (data.get("platform") or "").strip()
                if platform_id not in PLATFORMS:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "未知平台", "Unknown platform")}, 400)
                selectors = data.get("selectors")
                if selectors is not None and not isinstance(selectors, dict):
                    return self._send_json({"ok": False, "message": pick(
                        lang, "selectors 必须是对象",
                        "selectors must be an object")}, 400)
                raw_clear = data.get("clear") or []
                clear_keys = [str(k).strip() for k in raw_clear
                              if str(k).strip()] if isinstance(raw_clear, list) else []
                reset = bool(data.get("reset"))
                if not reset and selectors is None and not clear_keys:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "请提供 selectors、clear 或 reset",
                        "Provide selectors, clear, or reset")}, 400)
                updated = engine.save_selector_overrides(
                    platform_id, selectors, clear=clear_keys, reset=reset)
                return self._send_json({
                    "ok": True,
                    "selectors_file": str(engine.selectors_file()),
                    "platform": platform_id,
                    "custom": updated,
                })

            if path == "/api/snapshots/inspect":
                snap = str(data.get("snapshot") or "").strip()
                pid = (data.get("platform") or "").strip() or None
                step = (data.get("step") or "").strip() or None
                if pid and pid not in PLATFORMS:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "未知平台", "Unknown platform")}, 400)
                if not snap:
                    return self._send_json({"ok": False, "message": pick(
                        lang, "缺少快照文件名", "Missing snapshot filename")}, 400)
                try:
                    report = calibrate.inspect_snapshot_file(
                        snap, platform_id=pid, step_key=step, snapshots_only=True)
                except FileNotFoundError:
                    return self._send_json({"ok": False, "message": pick(
                        lang, f"找不到快照：{snap}", f"Snapshot not found: {snap}")}, 404)
                return self._send_json({"ok": True, **report})

            if path == "/api/shutdown":
                if callable(shutdown_cb):
                    threading.Timer(0.05, shutdown_cb).start()
                return self._send_json({"ok": True, "message": "Shutting down"})

            return self._send_json({"ok": False, "message": pick(
                lang, f"未知路径 {path}", f"Unknown path {path}")}, 404)

    return Handler


def _watch_win32_stdin_pipe() -> bool:
    """Poll Windows anonymous stdin pipe without holding a blocking ReadFile.

    A pending synchronous ReadFile on STD_INPUT_HANDLE deadlocks if another
    thread loads a DLL (e.g. OpenBLAS via camoucat -> numpy) whose DllMain
    calls GetFileType(STD_INPUT_HANDLE). Returns True once the pipe reaches
    EOF/broken-pipe, or False when stdin is not a Windows pipe.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        get_std_handle = kernel32.GetStdHandle
        get_std_handle.argtypes = [wintypes.DWORD]
        get_std_handle.restype = wintypes.HANDLE

        get_file_type = kernel32.GetFileType
        get_file_type.argtypes = [wintypes.HANDLE]
        get_file_type.restype = wintypes.DWORD

        peek_named_pipe = kernel32.PeekNamedPipe
        peek_named_pipe.argtypes = [
            wintypes.HANDLE,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
        ]
        peek_named_pipe.restype = wintypes.BOOL

        read_file = kernel32.ReadFile
        read_file.argtypes = [
            wintypes.HANDLE,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            wintypes.LPVOID,
        ]
        read_file.restype = wintypes.BOOL

        STD_INPUT_HANDLE = wintypes.DWORD(-10 & 0xFFFFFFFF)
        FILE_TYPE_PIPE = 3
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

        handle = get_std_handle(STD_INPUT_HANDLE)
        if not handle or handle == INVALID_HANDLE_VALUE:
            return False
        if get_file_type(handle) != FILE_TYPE_PIPE:
            return False

        avail = wintypes.DWORD(0)
        read_n = wintypes.DWORD(0)
        buf = ctypes.create_string_buffer(4096)
        while True:
            avail.value = 0
            if not peek_named_pipe(handle, None, 0, None, ctypes.byref(avail), None):
                return True
            if avail.value > 0:
                to_read = min(int(avail.value), len(buf))
                if not read_file(handle, buf, to_read, ctypes.byref(read_n), None):
                    return True
                if read_n.value == 0:
                    return True
            else:
                time.sleep(0.15)
    except Exception:
        return False


def _watch_parent_stdin(server: ThreadingHTTPServer, stdin=None) -> None:
    if stdin is not None or not _watch_win32_stdin_pipe():
        stream = stdin or sys.stdin
        try:
            stream.read()
        except Exception:
            pass
    try:
        server.shutdown()
    except Exception:
        pass


def serve(port=8765, root=None, open_browser=True, parent_stdin=False) -> None:
    app = App(root=root)
    holder: dict[str, ThreadingHTTPServer] = {}
    handler = make_handler(
        app, shutdown_cb=lambda: holder["server"].shutdown() if "server" in holder else None)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    holder["server"] = server
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}"
    print(url, flush=True)
    if open_browser:
        threading.Timer(0.6, webbrowser.open, args=(url,)).start()
    if parent_stdin:
        threading.Thread(
            target=_watch_parent_stdin, args=(server,), daemon=True).start()
    print("Ctrl+C to quit / 退出。", flush=True)
    if app.root:
        print(f"Root folder / 根目录：{app.root}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nExited / 已退出。")
    finally:
        try:
            filler.SESSION.close()
        except Exception:
            pass
        server.server_close()
