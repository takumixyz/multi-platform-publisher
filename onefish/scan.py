"""成品根目录扫描：每个子文件夹 = 一期，根目录散文件也算一期。"""
from __future__ import annotations

import re
from pathlib import Path

from .metadata import META_JSON, META_MD, load_meta

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm"}
COVER_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
COVER_RATIOS = ("4x3", "3x4", "16x9")

_COVER_RE = re.compile(
    r"^(?:封面|cover)[-_ ]?(4x3|3x4|16x9|4:3|3:4|16:9)?$", re.IGNORECASE)


def classify_cover(filename: str):
    """封面-4x3.jpg / cover_16x9.png -> '4x3'/'16x9'；封面.jpg -> 'any'；否则 None。"""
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
    for child in sorted(d.iterdir()):
        if not child.is_file() or child.name.startswith("."):
            continue
        ext = child.suffix.lower()
        if ext in VIDEO_EXTS:
            videos.append(child)
            mtimes.append(child.stat().st_mtime)
        elif ext in COVER_EXTS:
            ratio = classify_cover(child.name)
            if ratio and ratio not in covers:
                covers[ratio] = child
                mtimes.append(child.stat().st_mtime)
        elif child.name in (META_JSON, META_MD):
            mtimes.append(child.stat().st_mtime)
    # 主视频：体积最大的那个（多半是正片，预告/片段通常更小）
    videos.sort(key=lambda p: p.stat().st_size, reverse=True)
    return videos, covers, mtimes


def describe_episode(d: Path, root: Path, is_root=False) -> dict:
    videos, covers, mtimes = _episode_files(d)
    meta = load_meta(d)
    if is_root:
        name = meta.get("title") or f"{root.name}（根目录）"
        ep_id = "."
    else:
        name = d.name
        ep_id = str(d.relative_to(root))
    return {
        "id": ep_id,
        "name": name,
        "path": str(d),
        "is_root": is_root,
        "mtime": max(mtimes) if mtimes else d.stat().st_mtime,
        "video": str(videos[0]) if videos else None,
        "videos": [str(v) for v in videos],
        "covers": {r: (str(covers[r]) if r in covers else None)
                   for r in (*COVER_RATIOS, "any")},
        "meta_source": meta.get("source"),
        "title": meta.get("title", ""),
        "schedule": meta.get("schedule"),
    }


def scan_root(root) -> list:
    """扫描成品根目录，返回各期列表（按修改时间倒序）。"""
    root = Path(root).expanduser()
    if not root.is_dir():
        return []
    episodes = []
    # 根目录散文件 = 一期（有视频或元数据才算，避免空根目录也冒出一期）
    root_ep = describe_episode(root, root, is_root=True)
    if root_ep["video"] or root_ep["meta_source"]:
        episodes.append(root_ep)
    for child in root.iterdir():
        if not child.is_dir() or child.name.startswith("."):
            continue
        episodes.append(describe_episode(child, root))
    episodes.sort(key=lambda e: e["mtime"], reverse=True)
    return episodes


def resolve_episode(root, episode_id: str):
    """按 id 在根目录内定位一期；防路径穿越，找不到返回 None。"""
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
