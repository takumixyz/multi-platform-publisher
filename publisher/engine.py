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

import json
import os
import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path

from .i18n import localize_label, norm_lang, status_text
from .metadata import load_meta
from .platforms import PLATFORMS

# ---------------------------------------------------------------- config

# Pre-rename config directory / env override, read only for migration.
_LEGACY_HOME_DIR = ".onefish"
_LEGACY_HOME_ENV = "ONEFISH_HOME"


def app_home() -> Path:
    override = (os.environ.get("MULTI_PLATFORM_PUBLISHER_HOME")
                or os.environ.get(_LEGACY_HOME_ENV))
    if override:
        return Path(override)
    home = Path.home() / ".multi-platform-publisher"
    legacy = Path.home() / _LEGACY_HOME_DIR
    if not home.exists() and legacy.is_dir():
        # One-time copy (config + browser profile, so sign-in state
        # survives); staged beside the target so a failed copy never
        # leaves a half-migrated directory that blocks a retry.
        staging = home.with_name(home.name + f".migrating-{os.getpid()}")
        try:
            shutil.copytree(legacy, staging)
            staging.rename(home)
        except OSError:
            shutil.rmtree(staging, ignore_errors=True)
    return home


def load_config() -> dict:
    cfg_file = app_home() / "config.json"
    if cfg_file.is_file():
        try:
            return json.loads(cfg_file.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass
    return {}


def save_config(cfg: dict) -> None:
    home = app_home()
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def profile_dir() -> Path:
    """Playwright persistent browser profile: login state lives only here;
    the tool stores no passwords or cookies."""
    d = app_home() / "browser-profile"
    d.mkdir(parents=True, exist_ok=True)
    return d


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
    f = _history_file(root)
    f.parent.mkdir(parents=True, exist_ok=True)
    history = load_history(root)
    history.append(record)
    f.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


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


def save_links(episode_path, links: dict) -> dict:
    """Merge {platform_id: url} into the episode's links.json;
    return all links after the merge."""
    current = load_links(episode_path)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    for pid, url in (links or {}).items():
        url = (url or "").strip()
        if pid in PLATFORMS and url:
            current[pid] = {"url": url, "saved_at": now}
    f = Path(episode_path) / "links.json"
    f.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


# ---------------------------------------------------------------- run registry

class RunRegistry:
    """In-memory run state, polled by the UI; written to history on completion."""

    def __init__(self):
        self._runs = {}
        self._lock = threading.Lock()

    def create(self, run: dict) -> dict:
        with self._lock:
            self._runs[run["id"]] = run
        return run

    def get(self, run_id: str):
        with self._lock:
            return self._runs.get(run_id)


REGISTRY = RunRegistry()


def _now_str() -> str:
    return datetime.now().strftime("%H:%M:%S")


def make_log(run: dict):
    def log(message: str, platform_name: str = ""):
        prefix = f"[{_now_str()}]"
        if platform_name:
            prefix += f" [{platform_name}]"
        run["log"].append(f"{prefix} {message}")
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
    run["status"] = "done"
    run["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    if root:
        append_history(root, {
            "run_id": run["id"], "kind": run["kind"], "mode": run["mode"],
            "episode_id": run["episode_id"], "episode_name": run["episode_name"],
            "started_at": run["started_at"], "finished_at": run["finished_at"],
            "platforms": [{"id": p["id"], "name": p["name"],
                           "name_zh": p.get("name_zh"), "name_en": p.get("name_en"),
                           "status": p["status"],
                           "status_key": p.get("status_key"),
                           "steps": p["steps"]} for p in run["platforms"]],
        })


