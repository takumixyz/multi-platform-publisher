"""File check: list an episode's problems before filling anything.

Checks: video presence/size, mp4 faststart (moov before mdat), ffprobe
media specs per platform, cover ratios per platform, title/body lengths
(including X weighted count), platform-specific conflicts and schedule
windows, metadata completeness, quota/cooldown guard, and whether links
were already reported (duplicate-publish warning).
"""
from __future__ import annotations

import json
import os
import re
import struct
from datetime import datetime, timedelta
from pathlib import Path

from .i18n import localize_label, pick
from .media_probe import check_media_for_platforms
from .metadata import load_meta, resolve_for_platform
from .platforms import (PLATFORMS, _PRIVATE_PRIVACY_VALUES, _as_items, _truthy,
                        derive_step, parse_schedule, x_weighted_len)
from .quota_guard import check_quota_for_platforms

_INLINE_HASHTAG_RE = re.compile(r"(?<!\w)#([^\s#]+)")

# Soft schedule window warnings: (min_delta, max_delta, zh_desc, en_desc)
_SOFT_SCHEDULE_WINDOWS = {
    "douyin": (timedelta(hours=2), timedelta(days=15), "2 小时～15 天", "2 hours to 15 days"),
    "xiaohongshu": (timedelta(hours=1), timedelta(days=14), "1 小时～14 天", "1 hour to 14 days"),
    "bilibili": (timedelta(hours=2), timedelta(days=15), "2 小时～15 天", "2 hours to 15 days"),
    "kuaishou": (timedelta(minutes=15), timedelta(days=7), "15 分钟～7 天", "15 minutes to 7 days"),
    "weibo": (None, timedelta(days=14), "14 天内", "within 14 days"),
    "xigua": (None, timedelta(days=14), "14 天内", "within 14 days"),
}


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


def validate_episode(episode: dict, platform_ids, now=None, lang="zh", *,
                     root=None, include_quota: bool = True) -> list:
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
        # ffprobe / media_spec preflight checks
        _, media_issues = check_media_for_platforms(video, platform_ids, lang=lang)
        for item in media_issues:
            checks.append(_check(item["level"], item["label"], item["detail"]))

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

    # Title/body lengths and platform-specific rules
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
            elif pid == "shipinhao" and len(title) < 6:
                checks.append(_check(
                    "error", label,
                    pick(lang, f"{len(title)} 字，微信视频号短标题至少需要 6 字（6–16 字）",
                         f"{len(title)} characters; WeChat Channels short title requires at least 6 (6-16)")))
            elif pid == "zhihu" and len(title) < 5:
                checks.append(_check(
                    "warn", label,
                    pick(lang, f"{len(title)} 字，知乎标题要求至少 5 字（5–50 字）",
                         f"{len(title)} characters; Zhihu requires at least 5 (5-50)")))
            elif len(title) > p.title_limit:
                checks.append(_check(
                    "warn", label,
                    pick(lang, f"{len(title)} 字，超过上限 {p.title_limit} 字",
                         f"{len(title)} characters, over the limit of {p.title_limit}")))
            elif pid == "douyin" and len(title) > 30:
                checks.append(_check(
                    "warn", label,
                    pick(lang,
                         f"{len(title)} 字，抖音网页主流标题框建议 ≤30 字（硬上限 {p.title_limit} 字）",
                         f"{len(title)} characters; Douyin web title box recommends ≤30 (hard cap {p.title_limit})")))
        if p.body_limit:
            body = (resolved.get("description") or resolved.get("title") or "").strip()
            limit = resolved.get("x_char_limit", 280) if pid == "x" else p.body_limit
            is_thread = pid == "x" and _truthy(resolved.get("thread"))
            body_len = x_weighted_len(body) if pid == "x" else len(body)
            if body and limit and body_len > limit and not is_thread:
                if pid == "x":
                    checks.append(_check(
                        "warn", pick(lang, f"{p.name}正文", f"{p.name_en} text"),
                        pick(lang,
                             f"{body_len} 加权字（中日韩/Emoji 计 2，URL 计 23），超过上限 {limit} 字",
                             f"{body_len} weighted characters (CJK/Emoji=2, URL=23), over the limit of {limit}")))
                else:
                    checks.append(_check(
                        "warn", pick(lang, f"{p.name}正文", f"{p.name_en} text"),
                        pick(lang, f"{body_len} 字，超过上限 {limit} 字",
                             f"{body_len} characters, over the limit of {limit}")))

        for step in p.steps:
            if step.kind in ("upload", "title", "short_title", "body", "cover"):
                continue
            if step.kind == "schedule":
                sched_val = resolved.get("schedule")
                if not sched_val:
                    continue
                is_override = sched_val != meta.get("schedule")
                dt = parse_schedule(sched_val)
                if dt is None or dt <= now:
                    if is_override:
                        status, note = derive_step(p, step, episode, resolved, now=now, lang=lang)
                        if status == "fail":
                            step_label = localize_label(step.label, lang)
                            checks.append(_check(
                                "error",
                                pick(lang, f"{p.name} · {step_label}",
                                     f"{p.name_en} · {step_label}"),
                                note))
                    continue
                # Platform-specific schedule bounds (always check, even when global)
                status, note = derive_step(p, step, episode, resolved, now=now, lang=lang)
                if status == "fail":
                    step_label = localize_label(step.label, lang)
                    checks.append(_check(
                        "error",
                        pick(lang, f"{p.name} · {step_label}",
                             f"{p.name_en} · {step_label}"),
                        note))
                    continue
                win = _SOFT_SCHEDULE_WINDOWS.get(pid)
                if win:
                    min_d, max_d, zh_win, en_win = win
                    delta = dt - now
                    if (min_d and delta < min_d) or (max_d and delta > max_d):
                        step_label = localize_label(step.label, lang)
                        checks.append(_check(
                            "warn",
                            pick(lang, f"{p.name} · {step_label}",
                                 f"{p.name_en} · {step_label}"),
                            pick(lang,
                                 f"定时时间超出{p.name}常见窗口（{zh_win}）",
                                 f"Schedule is outside {p.name_en}'s typical window ({en_win})")))
                continue

            status, note = derive_step(p, step, episode, resolved, now=now, lang=lang)
            if status == "fail":
                step_label = localize_label(step.label, lang)
                is_hard_conflict = (
                    (pid == "x" and step.kind == "poll" and bool(episode.get("video")))
                    or (pid == "tiktok" and step.key == "branded_content")
                )
                checks.append(_check(
                    "error" if is_hard_conflict else "warn",
                    pick(lang, f"{p.name} · {step_label}",
                         f"{p.name_en} · {step_label}"),
                    note))

        # Extra platform consistency warnings (never block unless hard conflict)
        if pid == "bilibili":
            if (resolved.get("type") or "").strip() == "转载" and not (resolved.get("source") or "").strip():
                checks.append(_check(
                    "warn", pick(lang, "B站 · 转载来源", "Bilibili · Source (repost)"),
                    pick(lang, "类型为「转载」时需填写转载来源",
                         "Repost type requires filling in the source")))
            if _truthy(resolved.get("commercial")) and resolved.get("schedule"):
                checks.append(_check(
                    "warn", pick(lang, "B站 · 定时发布", "Bilibili · Schedule"),
                    pick(lang, "B站商业推广/商单通常不支持定时发布",
                         "Bilibili commercial posts generally do not support scheduled publishing")))
            over_tags = [t for t in _as_items(resolved.get("tags")) if len(t) > 20]
            if over_tags:
                checks.append(_check(
                    "warn", pick(lang, "B站 · 标签", "Bilibili · Tags"),
                    pick(lang, f"单个标签超过 20 字：{joiner.join(over_tags[:3])}",
                         f"Tag exceeds 20 characters: {joiner.join(over_tags[:3])}")))
        elif pid == "shipinhao":
            priv = str(resolved.get("privacy") or "").strip().lower()
            if priv in _PRIVATE_PRIVACY_VALUES and (resolved.get("declarations") or {}).get("original"):
                checks.append(_check(
                    "warn", pick(lang, "视频号 · 原创声明", "WeChat Channels · Original declaration"),
                    pick(lang, "设为「仅自己可见」的视频不可申请原创声明",
                         "Private videos cannot apply for an original declaration")))
        elif pid == "xigua":
            if _truthy(resolved.get("sync_douyin")) and not covers.get("3x4"):
                checks.append(_check(
                    "warn", pick(lang, "西瓜视频 · 同步到抖音", "Xigua Video · Sync to Douyin"),
                    pick(lang, "开启同步到抖音建议准备竖版 3:4 封面（cover-3x4.jpg）",
                         "Syncing to Douyin works best with a vertical 3:4 cover (cover-3x4.jpg)")))
        elif pid == "instagram":
            tags_list = _as_items(resolved.get("tags"))
            inline = [m.group(1).strip()
                      for m in _INLINE_HASHTAG_RE.finditer(resolved.get("description") or "")]
            combined = []
            for t in list(tags_list) + inline:
                tl = t.lower()
                if tl and tl not in combined:
                    combined.append(tl)
            if len(tags_list) <= 5 and len(combined) > 5:
                checks.append(_check(
                    "warn", pick(lang, "Instagram · 话题", "Instagram · Topics"),
                    pick(lang,
                         f"说明内 #话题 与标签合计 {len(combined)} 个，超过 Instagram 5 个上限",
                         f"{len(combined)} combined hashtags (tags + caption), over Instagram's 5-hashtag cap")))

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

    # Quota / cooldown / failure-burst / 24h duplicate guard
    if include_quota:
        ws_root = root
        if ws_root is None and episode.get("path"):
            ep_path = Path(episode["path"])
            ws_root = ep_path if episode.get("is_root") else ep_path.parent
        qres = check_quota_for_platforms(
            platform_ids,
            episode_id=episode.get("id") or episode.get("name"),
            root=ws_root,
            now=now,
            lang=lang,
        )
        for item in qres["checks"]:
            checks.append(_check(item["level"], item["label"], item["detail"]))

    return checks
