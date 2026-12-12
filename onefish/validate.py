"""「文件检查」：填之前先把一期的问题列清楚。

检查项：视频存在/大小、mp4 faststart（moov 在 mdat 之前）、各平台封面
比例、标题/正文字数、元数据完整性、定时是否在将来、是否已回传过链接
（防重复发布提醒）。
"""
from __future__ import annotations

import json
import os
import struct
from datetime import datetime
from pathlib import Path

from .metadata import load_meta, resolve_for_platform
from .platforms import PLATFORMS, parse_schedule


def check_faststart(path) -> str:
    """mp4/mov 的 moov 是否在 mdat 之前：'faststart' / 'slow' / 'unknown'。

    moov 在前（faststart）时平台能边传边处理、网页也能秒开；
    在后则要等整个文件传完。只读顶层 box 头，不解析内容。
    """
    try:
        with open(path, "rb") as f:
            file_size = os.fstat(f.fileno()).st_size
            offset = 0
            seen = []
            while offset + 8 <= file_size and len(seen) < 32:
                f.seek(offset)
                header = f.read(8)
                if len(header) < 8:
                    break
                size, box_type = struct.unpack(">I4s", header)
                box_type = box_type.decode("latin-1")
                if size == 1:  # 64 位 largesize
                    size = struct.unpack(">Q", f.read(8))[0]
                elif size == 0:  # box 一直延伸到文件尾
                    size = file_size - offset
                if size < 8:
                    break
                seen.append(box_type)
                if box_type == "moov":
                    return "faststart" if "mdat" not in seen[:-1] else "slow"
                if box_type == "mdat" and "moov" not in seen:
                    return "slow"
                offset += size
    except OSError:
        return "unknown"
    return "unknown"


def _check(level, label, detail=""):
    return {"level": level, "label": label, "detail": detail}


def validate_episode(episode: dict, platform_ids, now=None) -> list:
    """返回检查清单 [{level: ok|warn|error, label, detail}]。"""
    now = now or datetime.now().astimezone()
    checks = []
    meta = load_meta(episode["path"])

    if meta.get("error"):
        checks.append(_check("error", "元数据", meta["error"]))
    elif not meta.get("source"):
        checks.append(_check("warn", "元数据",
                             "无 publish.json / 发布素材.md，"
                             "文案为空"))
    else:
        checks.append(_check("ok", "元数据", f"来自 {meta['source']}"))

    video = episode.get("video")
    if not video:
        checks.append(_check("error", "视频文件",
                             "无 .mp4/.mov/.mkv/.webm"))
    else:
        size_mb = os.path.getsize(video) / 1024 / 1024
        checks.append(_check("ok", "视频文件",
                             f"{os.path.basename(video)}（{size_mb:.1f} MB）"))
        if len(episode.get("videos") or []) > 1:
            checks.append(_check("warn", "多个视频",
                                 f"这一期有 {len(episode['videos'])} 个视频，"
                                 f"将上传体积最大的 {os.path.basename(video)}"))
        if Path(video).suffix.lower() in (".mp4", ".mov"):
            fs = check_faststart(video)
            if fs == "faststart":
                checks.append(_check("ok", "faststart", "moov 在 mdat 之前"))
            elif fs == "slow":
                checks.append(_check("warn", "faststart",
                                     "moov 在 mdat 之后。"
                                     "修复：ffmpeg -i in.mp4 -c copy -movflags +faststart out.mp4 修复"))
            else:
                checks.append(_check("warn", "faststart", "无法解析"))

    # 封面：按所选平台需要的比例汇总
    covers = episode.get("covers") or {}
    needed = {}
    for pid in platform_ids:
        p = PLATFORMS.get(pid)
        if p:
            for ratio in p.covers:
                needed.setdefault(ratio, []).append(p.name)
    for ratio, names in sorted(needed.items()):
        if covers.get(ratio):
            checks.append(_check("ok", f"封面 {ratio.replace('x', ':')}",
                                 f"{os.path.basename(covers[ratio])}（{'、'.join(names)} 用）"))
        else:
            checks.append(_check("warn", f"封面 {ratio.replace('x', ':')}",
                                 f"缺 封面-{ratio}.jpg，{'、'.join(names)} 封面缺失"))

    # 标题/正文字数（按平台）
    for pid in platform_ids:
        p = PLATFORMS.get(pid)
        if not p:
            continue
        resolved = resolve_for_platform(meta, pid)
        title = (resolved.get("short_title") or resolved.get("title") or "").strip() \
            if pid == "shipinhao" else (resolved.get("title") or "").strip()
        if p.title_limit:
            if not title:
                checks.append(_check("error", f"{p.name}标题", "无标题"))
            elif len(title) > p.title_limit:
                checks.append(_check("warn", f"{p.name}标题",
                                     f"{len(title)} 字，超过上限 {p.title_limit} 字"))
        if p.body_limit:
            body = (resolved.get("description") or resolved.get("title") or "").strip()
            limit = resolved.get("x_char_limit", 280) if pid == "x" else p.body_limit
            if body and len(body) > limit:
                checks.append(_check("warn", f"{p.name}正文",
                                     f"{len(body)} 字，超过上限 {limit} 字"))

    if not (meta.get("description") or "").strip():
        checks.append(_check("warn", "简介/正文", "没写简介，相关步骤会跳过或用标题代替"))
    if not meta.get("tags"):
        checks.append(_check("warn", "标签/话题", "没写标签，相关步骤会跳过"))

    sched = meta.get("schedule")
    if sched:
        dt = parse_schedule(sched)
        if dt is None:
            checks.append(_check("error", "定时", f"「{sched}」解析不了"))
        elif dt <= now:
            checks.append(_check("error", "定时", f"{dt:%Y-%m-%d %H:%M} 已经过去了"))
        else:
            checks.append(_check("ok", "定时", f"{dt:%Y-%m-%d %H:%M}"))

    # 防重复发布：links.json 里已有链接的平台提醒
    links_file = Path(episode["path"]) / "links.json"
    if links_file.is_file():
        try:
            links = json.loads(links_file.read_text(encoding="utf-8"))
            done = [PLATFORMS[pid].name for pid in platform_ids
                    if isinstance(links, dict) and links.get(pid, {}).get("url")
                    and pid in PLATFORMS]
            if done:
                checks.append(_check("warn", "防重复发布",
                                     f"{'、'.join(done)} 已有发布链接，"
                                     f"重复填写前请确认不是重复发布"))
        except (ValueError, OSError):
            checks.append(_check("warn", "links.json", "解析失败，已忽略"))
    return checks
