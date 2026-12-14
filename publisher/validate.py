"""File check: list an episode's problems before filling anything.

Checks: video presence/size, mp4 faststart (moov before mdat), cover
ratios per platform, title/body lengths, metadata completeness, whether
the schedule is in the future, and whether links were already reported
(duplicate-publish warning).
"""
from __future__ import annotations

import json
import os
import struct
from datetime import datetime
from pathlib import Path

from .i18n import localize_label, pick
from .metadata import load_meta, resolve_for_platform
from .platforms import PLATFORMS, _truthy, derive_step, parse_schedule


def check_faststart(path) -> str:
    """Whether moov precedes mdat in an mp4/mov: 'faststart' / 'slow' / 'unknown'.

    With moov first (faststart) platforms can process while uploading and
    web playback starts instantly; with moov last the whole file must
    arrive first. Only top-level box headers are read, never contents.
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
                if size == 1:  # 64-bit largesize
                    size = struct.unpack(">Q", f.read(8))[0]
                elif size == 0:  # box extends to end of file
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


def validate_episode(episode: dict, platform_ids, now=None, lang="zh") -> list:
    """Return the checklist [{level: ok|warn|error, label, detail}].

    Labels/details are localized to ``lang`` ("en"/"zh"; default zh
    for API compat, the web UI passes its UI language).
    """
    now = now or datetime.now().astimezone()
    checks = []
    meta = load_meta(episode["path"], lang)
    joiner = pick(lang, "、", ", ")

    if meta.get("error"):
        checks.append(_check("error", pick(lang, "元数据", "Metadata"),
                             meta["error"]))
    elif not meta.get("source"):
        checks.append(_check("warn", pick(lang, "元数据", "Metadata"),
                             pick(lang, "无 publish.json / metadata.md，文案为空",
                                  "No publish.json / metadata.md; copy is empty")))
    else:
        checks.append(_check("ok", pick(lang, "元数据", "Metadata"),
                             pick(lang, f"来自 {meta['source']}",
                                  f"From {meta['source']}")))

    video = episode.get("video")
    if not video:
        checks.append(_check("error", pick(lang, "视频文件", "Video file"),
                             pick(lang, "无 .mp4/.mov/.mkv/.webm",
                                  "No .mp4/.mov/.mkv/.webm")))
    else:
        size_mb = os.path.getsize(video) / 1024 / 1024
        checks.append(_check("ok", pick(lang, "视频文件", "Video file"),
                             pick(lang,
                                  f"{os.path.basename(video)}（{size_mb:.1f} MB）",
                                  f"{os.path.basename(video)} ({size_mb:.1f} MB)")))
        if len(episode.get("videos") or []) > 1:
            n = len(episode["videos"])
            checks.append(_check(
                "warn", pick(lang, "多个视频", "Multiple videos"),
                pick(lang,
                     f"这一期有 {n} 个视频，将上传体积最大的 {os.path.basename(video)}",
                     f"{n} videos in this episode; the largest "
                     f"({os.path.basename(video)}) will be uploaded")))
        if Path(video).suffix.lower() in (".mp4", ".mov"):
            fs = check_faststart(video)
            if fs == "faststart":
                checks.append(_check("ok", "faststart",
                                     pick(lang, "moov 在 mdat 之前",
                                          "moov before mdat")))
            elif fs == "slow":
                checks.append(_check(
                    "warn", "faststart",
                    pick(lang,
                         "moov 在 mdat 之后。修复：ffmpeg -i in.mp4 -c copy -movflags +faststart out.mp4",
                         "moov after mdat. Fix: ffmpeg -i in.mp4 -c copy -movflags +faststart out.mp4")))
            else:
                checks.append(_check("warn", "faststart",
                                     pick(lang, "无法解析", "Could not parse")))

    # Covers: summarize by the ratios the selected platforms need
    covers = episode.get("covers") or {}
    needed = {}
    for pid in platform_ids:
        p = PLATFORMS.get(pid)
        if p:
            for ratio in p.covers:
                needed.setdefault(ratio, []).append(p.localized_name(lang))
    for ratio, names in sorted(needed.items()):
        label = pick(lang, f"封面 {ratio.replace('x', ':')}",
                     f"Cover {ratio.replace('x', ':')}")
        if covers.get(ratio):
            checks.append(_check(
                "ok", label,
                pick(lang,
                     f"{os.path.basename(covers[ratio])}（{joiner.join(names)} 用）",
                     f"{os.path.basename(covers[ratio])} (for {joiner.join(names)})")))
        else:
            checks.append(_check(
                "warn", label,
                pick(lang,
                     f"缺 cover-{ratio}.jpg，{joiner.join(names)} 封面缺失",
                     f"Missing cover-{ratio}.jpg for {joiner.join(names)}")))

    # Title/body lengths (per platform)
    for pid in platform_ids:
        p = PLATFORMS.get(pid)
        if not p:
            continue
        resolved = resolve_for_platform(meta, pid)
        title = (resolved.get("short_title") or resolved.get("title") or "").strip() \
            if pid == "shipinhao" else (resolved.get("title") or "").strip()
        if p.title_limit:
            label = pick(lang, f"{p.name}标题", f"{p.name_en} title")
            if not title:
                checks.append(_check("error", label,
                                     pick(lang, "无标题", "No title")))
            elif len(title) > p.title_limit:
                checks.append(_check(
                    "warn", label,
                    pick(lang, f"{len(title)} 字，超过上限 {p.title_limit} 字",
                         f"{len(title)} characters, over the limit of {p.title_limit}")))
        if p.body_limit:
            body = (resolved.get("description") or resolved.get("title") or "").strip()
            limit = resolved.get("x_char_limit", 280) if pid == "x" else p.body_limit
            is_thread = pid == "x" and _truthy(resolved.get("thread"))
            if body and limit and len(body) > limit and not is_thread:
                checks.append(_check(
                    "warn", pick(lang, f"{p.name}正文", f"{p.name_en} text"),
                    pick(lang, f"{len(body)} 字，超过上限 {limit} 字",
                         f"{len(body)} characters, over the limit of {limit}")))
        for step in p.steps:
            if step.kind in ("upload", "title", "short_title", "body", "cover"):
                continue
            if step.kind == "schedule":
                sched_override = resolved.get("schedule")
                if not sched_override or sched_override == meta.get("schedule"):
                    continue
                status, note = derive_step(p, step, episode, resolved, now=now, lang=lang)
                if status == "fail":
                    step_label = localize_label(step.label, lang)
                    checks.append(_check(
                        "error",
                        pick(lang, f"{p.name} · {step_label}",
                             f"{p.name_en} · {step_label}"),
                        note))
                continue
            status, note = derive_step(p, step, episode, resolved, now=now, lang=lang)
            if status == "fail":
                step_label = localize_label(step.label, lang)
                checks.append(_check(
                    "warn",
                    pick(lang, f"{p.name} · {step_label}",
                         f"{p.name_en} · {step_label}"),
                    note))

    if not (meta.get("description") or "").strip():
        checks.append(_check(
            "warn", pick(lang, "简介/正文", "Description/text"),
            pick(lang, "没写简介，相关步骤会跳过或用标题代替",
                 "No description; related steps are skipped or use the title")))
    if not meta.get("tags"):
        checks.append(_check(
            "warn", pick(lang, "标签/话题", "Tags/topics"),
            pick(lang, "没写标签，相关步骤会跳过",
                 "No tags; related steps are skipped")))

    sched = meta.get("schedule")
    if sched:
        dt = parse_schedule(sched)
        label = pick(lang, "定时", "Schedule")
        if dt is None:
            checks.append(_check("error", label,
                                 pick(lang, f"「{sched}」解析不了",
                                      f"Could not parse “{sched}”")))
        elif dt <= now:
            checks.append(_check("error", label,
                                 pick(lang, f"{dt:%Y-%m-%d %H:%M} 已经过去了",
                                      f"{dt:%Y-%m-%d %H:%M} has passed")))
        else:
            checks.append(_check("ok", label, f"{dt:%Y-%m-%d %H:%M}"))

    # Duplicate-publish guard: warn for platforms already in links.json
    links_file = Path(episode["path"]) / "links.json"
    if links_file.is_file():
        try:
            links = json.loads(links_file.read_text(encoding="utf-8"))
            done = [PLATFORMS[pid].localized_name(lang) for pid in platform_ids
                    if isinstance(links, dict) and links.get(pid, {}).get("url")
                    and pid in PLATFORMS]
            if done:
                checks.append(_check(
                    "warn", pick(lang, "防重复发布", "Duplicate-publish guard"),
                    pick(lang,
                         f"{joiner.join(done)} 已有发布链接，重复填写前请确认不是重复发布",
                         f"{joiner.join(done)} already has a published link; "
                         f"confirm this is not a duplicate before filling again")))
        except (ValueError, OSError):
            checks.append(_check("warn", "links.json",
                                 pick(lang, "解析失败，已忽略",
                                      "Could not parse; ignored")))
    return checks
