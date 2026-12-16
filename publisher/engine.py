"""Run engine: run registry, history, published links, local config.

History lives in .multi-platform-publisher/history.json under the episodes
root (it travels with the episodes; dot-directories are skipped when
scanning); published links live in each episode folder's links.json; tool
config (root folder, browser profile path) lives in
~/.multi-platform-publisher/config.json (override with
MULTI_PLATFORM_PUBLISHER_HOME).

Rename migration: the pre-rename locations (~/.onefish/, the ONEFISH_HOME
override, and <root>/.onefish/history.json) are still read once — the config
directory is copied to the new location when the new one is absent, and a
legacy history file is read until the next append writes the new one.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
import threading
import uuid
from datetime import datetime
from pathlib import Path

from .i18n import localize_label, norm_lang, status_text
from .metadata import load_meta
from .platforms import PLATFORMS

_FILE_LOCK = threading.RLock()
_MIGRATE_LOCK = threading.Lock()
_HISTORY_MAX_RECORDS = 500
_RUN_REGISTRY_MAX = 100


def write_json_atomic(path: Path, payload, *, indent: int = 2,
                      trailing_newline: bool = False) -> None:
    """Atomically write JSON to *path* via temp file + ``os.replace``."""
    path = Path(path)
    text = json.dumps(payload, ensure_ascii=False, indent=indent)
    if trailing_newline:
        text += "\n"
    with _FILE_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(path.parent), prefix=path.name + ".", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(text)
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

# ---------------------------------------------------------------- config

# Pre-rename config directory / env override, read only for migration.
_LEGACY_HOME_DIR = ".onefish"
_LEGACY_HOME_ENV = "ONEFISH_HOME"

BROWSER_ENGINES = ("camoucat", "chrome", "chromium", "cdp")
CAMOUCAT_IDENTITIES = ("passthrough", "pinned", "rotate")
PACING_MODES = ("safe", "normal", "fast")
BROWSER_CONFIG_DEFAULTS = {
    "browser_engine": "camoucat",
    "camoucat_identity": "passthrough",
    "pacing": "safe",
    "cdp_url": "",
    "auto_resume_after_verify": False,
    "auto_resume_accepted_at": "",
}


def app_home() -> Path:
    override = (os.environ.get("MULTI_PLATFORM_PUBLISHER_HOME")
                or os.environ.get(_LEGACY_HOME_ENV))
    if override:
        return Path(override)
    home = Path.home() / ".multi-platform-publisher"
    legacy = Path.home() / _LEGACY_HOME_DIR
    if not home.exists() and legacy.is_dir():
        with _MIGRATE_LOCK:
            if not home.exists() and legacy.is_dir():
                # One-time copy (config + browser profile, so sign-in state
                # survives); staged beside the target so a failed copy never
                # leaves a half-migrated directory that blocks a retry.
                staging = home.with_name(
                    home.name + f".migrating-{os.getpid()}-{uuid.uuid4().hex[:6]}"
                )
                try:
                    shutil.copytree(
                        legacy, staging,
                        symlinks=True, ignore_dangling_symlinks=True,
                    )
                    staging.rename(home)
                except OSError:
                    shutil.rmtree(staging, ignore_errors=True)
    return home


def load_config() -> dict:
    cfg_file = app_home() / "config.json"
    if cfg_file.is_file():
        try:
            data = json.loads(cfg_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (ValueError, OSError):
            pass
    return {}


def save_config(cfg: dict) -> None:
    write_json_atomic(app_home() / "config.json", cfg)


def selectors_file() -> Path:
    return app_home() / "selectors.json"


def _clean_selector_list(val) -> list:
    if val is None:
        return []
    if isinstance(val, str):
        items = [val]
    elif isinstance(val, (list, tuple)):
        items = list(val)
    else:
        items = [str(val)]
    out = []
    for item in items:
        s = str(item).strip()
        if s and s not in out:
            out.append(s)
    return out


def load_selector_overrides() -> dict:
    """Load per-platform user selector overrides from selectors.json."""
    f = selectors_file()
    if not f.is_file():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for pid, mapping in data.items():
        if pid not in PLATFORMS or not isinstance(mapping, dict):
            continue
        cleaned = {}
        for key, val in mapping.items():
            sels = _clean_selector_list(val)
            if sels:
                cleaned[str(key)] = sels
        if cleaned:
            out[pid] = cleaned
    return out


def save_selector_overrides(platform_id: str, selectors: dict | None = None,
                            *, clear=None, reset: bool = False) -> dict:
    """Update user selector overrides for one platform in selectors.json."""
    if platform_id not in PLATFORMS:
        raise ValueError("unknown_platform")
    with _FILE_LOCK:
        all_overrides = load_selector_overrides()
        if reset:
            all_overrides.pop(platform_id, None)
            current = {}
        else:
            current = dict(all_overrides.get(platform_id) or {})
        for key, val in (selectors or {}).items():
            sels = _clean_selector_list(val)
            if sels:
                current[str(key)] = sels
            else:
                current.pop(str(key), None)
        for key in (clear or ()):
            current.pop(str(key), None)
        if current:
            all_overrides[platform_id] = current
        else:
            all_overrides.pop(platform_id, None)
        write_json_atomic(selectors_file(), all_overrides, trailing_newline=True)
        return dict(all_overrides.get(platform_id) or {})


def profile_dir(engine: str = "chromium") -> Path:
    """Persistent browser profile directory: login state lives only here;
    the tool stores no passwords or cookies.

    Chromium-family engines (chromium/chrome/cdp) keep the legacy
    ``browser-profile`` directory; Camoucat (Firefox-based) uses an
    isolated ``browser-profile-camoucat`` directory.
    """
    eng = str(engine or "chromium").strip().lower()
    folder = "browser-profile-camoucat" if eng == "camoucat" else "browser-profile"
    d = app_home() / folder
    d.mkdir(parents=True, exist_ok=True)
    return d


def camoucat_identity_file() -> Path:
    """Path to the persisted Camoucat pinned identity JSON file."""
    return app_home() / "camoucat" / "identity.json"


# ---------------------------------------------------------------- history

def _history_file(root) -> Path:
    return Path(root) / ".multi-platform-publisher" / "history.json"


def load_history(root) -> list:
    f = _history_file(root)
    if not f.is_file():
        # Pre-rename history location; read until the next append
        # writes the new file (append_history loads through here).
        legacy = Path(root) / _LEGACY_HOME_DIR / "history.json"
        if legacy.is_file():
            f = legacy
    if f.is_file():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (ValueError, OSError):
            return []
    return []


def append_history(root, record: dict) -> None:
    with _FILE_LOCK:
        f = _history_file(root)
        history = load_history(root)
        history.append(record)
        if len(history) > _HISTORY_MAX_RECORDS:
            history = history[-_HISTORY_MAX_RECORDS:]
        write_json_atomic(f, history)


# ---------------------------------------------------------------- published links

def load_links(episode_path) -> dict:
    f = Path(episode_path) / "links.json"
    if f.is_file():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (ValueError, OSError):
            return {}
    return {}


def save_links(episode_path, links: dict, *, clear=None,
               replace: bool = False) -> dict:
    """Update the episode's links.json; return all links after the update.

    Default merges non-empty valid platform URLs into existing links.
    With replace=True, rebuilds from links (keeping existing saved_at when
    a platform's URL is unchanged); clear removes any listed platform ids.
    """
    with _FILE_LOCK:
        existing = load_links(episode_path)
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        current = {} if replace else dict(existing)
        for pid, url in (links or {}).items():
            url = (url or "").strip()
            if pid in PLATFORMS and url:
                prev = existing.get(pid)
                if (replace and isinstance(prev, dict) and prev.get("url") == url
                        and prev.get("saved_at")):
                    current[pid] = {"url": url, "saved_at": prev["saved_at"]}
                else:
                    current[pid] = {"url": url, "saved_at": now}
        for pid in (clear or ()):
            current.pop(pid, None)
        write_json_atomic(Path(episode_path) / "links.json", current)
        return current



# ---------------------------------------------------------------- workspace

def migrate_workspace(from_root, to_root) -> dict:
    """Copy workspace data from one root folder to another.

    Copies every episode folder (non-hidden subdirectories,
    recursively), root-level files (the root-as-episode case) and
    the tool data directory .multi-platform-publisher/ (history).
    Other hidden entries and symlinks are skipped. Existing
    destination files are skipped and reported, never overwritten;
    originals are never moved or deleted. Raises ValueError with a
    stable code ("same" / "nested" / "missing") for invalid pairs.
    Returns {copied_episodes, copied_files, skipped, failures}.
    """
    src = Path(from_root).expanduser().resolve()
    dst = Path(to_root).expanduser().resolve()
    if src == dst:
        raise ValueError("same")
    if dst.is_relative_to(src) or src.is_relative_to(dst):
        raise ValueError("nested")
    if not src.is_dir():
        raise ValueError("missing")
    dst.mkdir(parents=True, exist_ok=True)

    result = {"copied_episodes": 0, "copied_files": 0,
              "skipped": [], "failures": {}}

    def copy_file(file: Path, rel: Path) -> None:
        target = dst / rel
        if target.exists() or target.is_symlink():
            result["skipped"].append(str(rel))
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, target)
            if target.stat().st_size != file.stat().st_size:
                result["failures"][str(rel)] = "size mismatch after copy"
                target.unlink(missing_ok=True)
                return
            result["copied_files"] += 1
        except OSError as e:
            result["failures"][str(rel)] = str(e)

    def copy_dir(directory: Path, rel: Path) -> None:
        try:
            entries = sorted(directory.iterdir(), key=lambda e: e.name)
        except OSError as e:
            result["failures"][str(rel)] = str(e)
            return
        for entry in entries:
            child = rel / entry.name
            if entry.is_symlink():
                result["skipped"].append(str(child))
            elif entry.is_dir():
                copy_dir(entry, child)
            elif entry.is_file():
                copy_file(entry, child)

    for entry in sorted(src.iterdir(), key=lambda e: e.name):
        if entry.is_symlink():
            result["skipped"].append(entry.name)
        elif entry.is_dir():
            if entry.name.startswith(".") and \
                    entry.name != ".multi-platform-publisher":
                continue
            before = result["copied_files"]
            copy_dir(entry, Path(entry.name))
            if not entry.name.startswith(".") and \
                    result["copied_files"] > before:
                result["copied_episodes"] += 1
        elif entry.is_file():
            copy_file(entry, Path(entry.name))
    return result

# ---------------------------------------------------------------- run registry

class RunRegistry:
    """In-memory run state, polled by the UI; written to history on completion."""

    def __init__(self, max_runs: int = _RUN_REGISTRY_MAX):
        self._runs: dict[str, dict] = {}
        self._lock = threading.RLock()
        self._max_runs = max(10, int(max_runs))

    def create(self, run: dict) -> dict:
        with self._lock:
            self._runs[run["id"]] = run
            if len(self._runs) > self._max_runs:
                # Evict oldest non-running runs first.
                for rid in list(self._runs.keys()):
                    if len(self._runs) <= self._max_runs:
                        break
                    if rid != run["id"] and self._runs[rid].get("status") != "running":
                        self._runs.pop(rid, None)
        return run

    def get(self, run_id: str):
        with self._lock:
            return self._runs.get(run_id)

    def snapshot(self, run_id: str):
        """Return a thread-safe deep copy of a run for JSON serialization."""
        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                return None
            return copy.deepcopy(run)

    def update(self, run: dict, fn):
        """Run *fn(run)* while holding the registry lock."""
        with self._lock:
            return fn(run)


REGISTRY = RunRegistry()


def _now_str() -> str:
    return datetime.now().strftime("%H:%M:%S")


def make_log(run: dict):
    def log(message: str, platform_name: str = ""):
        prefix = f"[{_now_str()}]"
        if platform_name:
            prefix += f" [{platform_name}]"
        line = f"{prefix} {message}"
        with REGISTRY._lock:
            run["log"].append(line)
    return log


def new_run(kind: str, mode: str, episode: dict, platform_ids, parallel=True,
            debug=True, lang="zh") -> dict:
    lang = norm_lang(lang) if lang else "zh"
    return {
        "id": uuid.uuid4().hex[:12],
        "kind": kind,               # fill / login
        "mode": mode,               # fill (old history records may say dry)
        "episode_id": episode.get("id") if episode else None,
        "episode_name": episode.get("name") if episode else "",
        "episode_path": episode.get("path") if episode else "",
        "parallel": parallel,
        "debug": debug,
        "lang": lang,
        "status": "running",        # running / done / error
        "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "finished_at": None,
        "platforms": [{
            "id": pid, "name": PLATFORMS[pid].localized_name(lang),
            "name_zh": PLATFORMS[pid].name_zh,
            "name_en": PLATFORMS[pid].name_en,
            "group": localize_label(PLATFORMS[pid].group, lang),
            "group_zh": PLATFORMS[pid].group,
            "group_en": localize_label(PLATFORMS[pid].group, "en"),
            "upload_url": PLATFORMS[pid].upload_url,
            "status": status_text("running", lang),
            "status_key": "running", "steps": [],
        } for pid in platform_ids if pid in PLATFORMS],
        "log": [],
        "login_results": {},
    }


def _finish_run(run: dict, root) -> None:
    with REGISTRY._lock:
        run["status"] = "done"
        run["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        record = {
            "run_id": run["id"], "kind": run["kind"], "mode": run["mode"],
            "episode_id": run["episode_id"], "episode_name": run["episode_name"],
            "started_at": run["started_at"], "finished_at": run["finished_at"],
            "platforms": [{"id": p["id"], "name": p["name"],
                           "name_zh": p.get("name_zh"), "name_en": p.get("name_en"),
                           "status": p["status"],
                           "status_key": p.get("status_key"),
                           "steps": copy.deepcopy(p["steps"])} for p in run["platforms"]],
        }
    if root:
        append_history(root, record)


