"""Read-only workspace watcher emitting episode readiness change events.

Never triggers browser launches, form filling, or publishing; it only
scans the workspace root on a polling interval and emits structured
snapshot/added/updated/removed events so external orchestrators or agents
can react safely.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from pathlib import Path

from . import engine
from .metadata import load_meta
from .platforms import PLATFORM_ORDER, platform_readiness
from .scan import scan_root

_WATCHED_META_FILES = ("publish.json", "metadata.md", "发布素材.md", "links.json")
_WATCH_EVENTS_MAX = 500


def _fast_tree_stamp(root: str) -> tuple:
    """Cheap mtime/size/inode fingerprint of root and 1-level episode entries."""
    base = Path(root)
    try:
        entries = sorted(base.iterdir(), key=lambda p: p.name)
    except OSError:
        return ()
    stamps = []
    for entry in entries:
        if entry.name.startswith("."):
            continue
        try:
            st = entry.stat()
        except OSError:
            continue
        if entry.is_dir():
            sub_stamps = []
            try:
                for child in sorted(entry.iterdir(), key=lambda p: p.name):
                    if child.name.startswith("."):
                        continue
                    try:
                        cst = child.stat()
                        sub_stamps.append((child.name, cst.st_mtime_ns, cst.st_size, cst.st_ino))
                    except OSError:
                        continue
            except OSError:
                pass
            stamps.append((entry.name, "d", st.st_mtime_ns, tuple(sub_stamps)))
        elif entry.is_file():
            stamps.append((entry.name, "f", st.st_mtime_ns, st.st_size, st.st_ino))
    return tuple(stamps)


def _meta_file_stamps(ep_path: str) -> tuple:
    base = Path(ep_path)
    stamps = []
    for name in _WATCHED_META_FILES:
        f = base / name
        try:
            st = f.stat()
            stamps.append((name, st.st_mtime_ns, st.st_size))
        except OSError:
            stamps.append((name, None, None))
    return tuple(stamps)


def _episode_fingerprint(ep: dict) -> tuple:
    covers = tuple(sorted((k, str(v or "")) for k, v in (ep.get("covers") or {}).items()))
    return (
        ep.get("mtime"),
        str(ep.get("video") or ""),
        covers,
        ep.get("meta_source"),
        _meta_file_stamps(ep["path"]),
    )


def snapshot_episodes(root, platform_ids=None, lang: str = "en") -> dict[str, dict]:
    """Scan ``root`` and return {episode_id: {fingerprint, summary}}."""
    ids = [pid for pid in (platform_ids or PLATFORM_ORDER) if pid in PLATFORM_ORDER]
    out = {}
    for ep in scan_root(root):
        meta = load_meta(ep["path"], lang)
        readiness = platform_readiness(ep, meta, lang=lang)
        links = engine.load_links(ep["path"])
        summary = {
            "id": ep["id"],
            "name": ep["name"],
            "path": ep["path"],
            "title": ep.get("title", ""),
            "video": ep.get("video"),
            "meta_source": ep.get("meta_source"),
            "schedule": ep.get("schedule"),
            "ready": [pid for pid in ids if readiness[pid]["ready"]],
            "not_ready": {
                pid: [i["label"] for i in readiness[pid]["issues"]]
                for pid in ids if not readiness[pid]["ready"]
            },
            "already_linked": [
                pid for pid in ids if (links.get(pid) or {}).get("url")
            ],
        }
        out[ep["id"]] = {
            "fingerprint": _episode_fingerprint(ep),
            "summary": summary,
        }
    return out


def diff_snapshots(prev: dict[str, dict], curr: dict[str, dict],
                   root: str) -> list[dict]:
    """Compute sorted change events between two snapshots."""
    events = []
    prev_keys = set(prev.keys())
    curr_keys = set(curr.keys())
    for k in sorted(curr_keys - prev_keys):
        events.append({
            "event": "episode_added",
            "root": root,
            "episode": curr[k]["summary"],
        })
    for k in sorted(curr_keys & prev_keys):
        if curr[k]["fingerprint"] != prev[k]["fingerprint"]:
            events.append({
                "event": "episode_updated",
                "root": root,
                "episode": curr[k]["summary"],
            })
    for k in sorted(prev_keys - curr_keys):
        events.append({
            "event": "episode_removed",
            "root": root,
            "episode": prev[k]["summary"],
        })
    return events


def watch_root(root, platform_ids=None, *, interval: float = 2.0,
               lang: str = "en", once: bool = False, max_events: int = 0,
               on_event=None, stop_event: threading.Event | None = None) -> list[dict]:
    """Watch ``root`` for episode additions, updates, and removals.

    Read-only: emits an initial ``snapshot`` event and subsequent delta events.
    Stops immediately if ``once=True``, once ``max_events`` total events have been
    emitted (when ``max_events > 0``), or when ``stop_event`` is set.
    """
    root_str = str(Path(root).expanduser().resolve())
    ids = [pid for pid in (platform_ids or PLATFORM_ORDER) if pid in PLATFORM_ORDER]
    sleep_s = max(0.05, float(interval))
    cap = max(_WATCH_EVENTS_MAX, int(max_events or 0))
    events: deque[dict] = deque(maxlen=cap)
    emitted = [0]

    def emit(ev: dict) -> bool:
        emitted[0] += 1
        events.append(ev)
        if on_event is not None:
            on_event(ev)
        return bool(max_events and emitted[0] >= max_events)

    prev_stamp = _fast_tree_stamp(root_str)
    prev = snapshot_episodes(root_str, ids, lang=lang)
    initial = {
        "event": "snapshot",
        "root": root_str,
        "platforms": ids,
        "episode_count": len(prev),
        "episodes": [prev[k]["summary"] for k in sorted(prev.keys())],
    }
    if emit(initial) or once:
        return list(events)

    while not (stop_event and stop_event.is_set()):
        if stop_event is not None:
            if stop_event.wait(sleep_s):
                break
        else:
            time.sleep(sleep_s)
        curr_stamp = _fast_tree_stamp(root_str)
        if curr_stamp == prev_stamp:
            continue
        prev_stamp = curr_stamp
        curr = snapshot_episodes(root_str, ids, lang=lang)
        deltas = diff_snapshots(prev, curr, root_str)
        prev = curr
        for ev in deltas:
            if emit(ev):
                return list(events)
    return list(events)
