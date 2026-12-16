"""Scan the episodes root: each subfolder is one episode, and loose
files in the root itself also count as one episode."""
from __future__ import annotations

import re
from pathlib import Path

from .metadata import META_JSON, META_MD_NAMES, load_meta

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm"}
COVER_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
COVER_RATIOS = ("4x3", "3x4", "16x9", "6x7")

_COVER_RE = re.compile(
    r"^(?:封面|cover)[-_ ]?(4x3|3x4|16x9|6x7|4:3|3:4|16:9|6:7)?$", re.IGNORECASE)


def classify_cover(filename: str):
    """cover-4x3.jpg / cover_16x9.png (legacy 封面-*.jpg too) -> '4x3'/'16x9';
    cover.jpg -> 'any'; otherwise None."""
    p = Path(filename)
    if p.suffix.lower() not in COVER_EXTS:
        return None
    m = _COVER_RE.match(p.stem.strip())
    if not m:
        return None
    ratio = m.group(1)
    if not ratio:
        return "any"
    return ratio.replace(":", "x").lower()


def _episode_files(d: Path):
    videos, covers, mtimes = [], {}, []
    try:
        children = sorted(d.iterdir())
    except OSError:
        return videos, covers, mtimes
    for child in children:
        if child.name.startswith("."):
            continue
        try:
            if not child.is_file():
                continue
            st = child.stat()
        except OSError:
            continue
        ext = child.suffix.lower()
        if ext in VIDEO_EXTS:
            videos.append((st.st_size, child))
            mtimes.append(st.st_mtime)
        elif ext in COVER_EXTS:
            ratio = classify_cover(child.name)
            if ratio and ratio not in covers:
                covers[ratio] = child
                mtimes.append(st.st_mtime)
        elif child.name == META_JSON or child.name in META_MD_NAMES:
            mtimes.append(st.st_mtime)
    # Main video: the largest file (usually the feature; trailers/clips are smaller)
    videos.sort(key=lambda item: item[0], reverse=True)
    return [p for _, p in videos], covers, mtimes


def describe_episode(d: Path, root: Path, is_root=False) -> dict:
    videos, covers, mtimes = _episode_files(d)
    meta = load_meta(d)
    if is_root:
        name = meta.get("title") or root.name
        ep_id = "."
    else:
        name = d.name
        ep_id = str(d.relative_to(root))
    try:
        fallback_mtime = d.stat().st_mtime
    except OSError:
        fallback_mtime = 0.0
    return {
        "id": ep_id,
        "name": name,
        "path": str(d),
        "is_root": is_root,
        "mtime": max(mtimes) if mtimes else fallback_mtime,
        "video": str(videos[0]) if videos else None,
        "videos": [str(v) for v in videos],
        "covers": {r: (str(covers[r]) if r in covers else None)
                   for r in (*COVER_RATIOS, "any")},
        "meta_source": meta.get("source"),
        "title": meta.get("title", ""),
        "schedule": meta.get("schedule"),
    }


def scan_root(root) -> list:
    """Scan the episodes root; return the episode list, newest first."""
    root = Path(root).expanduser()
    try:
        if not root.is_dir():
            return []
        entries = list(root.iterdir())
    except OSError:
        return []
    episodes = []
    # Loose files in the root count as one episode (only with a video or
    # metadata, so an empty root does not sprout a phantom episode)
    root_ep = describe_episode(root, root, is_root=True)
    if root_ep["video"] or root_ep["meta_source"]:
        episodes.append(root_ep)
    for child in entries:
        if child.name.startswith("."):
            continue
        try:
            if not child.is_dir():
                continue
        except OSError:
            continue
        episodes.append(describe_episode(child, root))
    episodes.sort(key=lambda e: e["mtime"], reverse=True)
    return episodes


def resolve_episode(root, episode_id: str):
    """Locate one episode by id inside the root; guards against path
    traversal and returns None when not found."""
    root = Path(root).expanduser().resolve()
    if episode_id in (".", "", None):
        target = root
    else:
        target = (root / episode_id).resolve()
        if root != target and root not in target.parents:
            return None
    if not target.is_dir():
        return None
    return describe_episode(target, root, is_root=(target == root))
