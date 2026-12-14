"""Per-episode metadata parsing: publish.json (preferred), metadata.md,
or the legacy 发布素材.md.

Both formats normalize to the same dict (EpisodeMeta is a plain dict, for
easy JSON round-trips):

    {
      "title": str, "short_title": str, "description": str,
      "tags": [str, ...],
      "schedule": "2026-12-13T20:00:00+08:00" | None,
      "declarations": {"ai_generated": bool, "original": bool},
      "category": str,          # category (Bilibili/Xigua etc.)
      "type": str,              # type: original/repost (Bilibili)
      "save_permission": str,   # save permission (Douyin)
      "chapters": str,          # video chapters (Douyin)
      "privacy": str,           # privacy (TikTok)
      "collection"/"location"/"declaration"/"linked_article"/"topic"/
      "source"/"subtitles"/"super_topic"/"domain"/"originality"/
      "playlist"/"yt_category"/"made_for_kids"/"license"/
      "allow_comments"/"allow_duet"/"allow_stitch"/"branded_content"/
      "alt_text"/"poll_duration": str,   # optional per-platform fields (see platforms.PLATFORM_FIELDS)
      "mentions"/"collab"/"poll_options": [str, ...],
      "audience_subtitles"/"sync_douyin"/"ai_label"/"crosspost"/
      "thread": bool,
      "x_char_limit": int,      # X body limit (Premium can raise it)
      "platforms": {platform_id: {field overrides...}},
      "source": "publish.json" | "metadata.md" | "发布素材.md" | None,
    }
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .i18n import pick

META_JSON = "publish.json"
META_MD = "metadata.md"
META_MD_LEGACY = "发布素材.md"  # legacy name, still read
META_MD_NAMES = (META_MD, META_MD_LEGACY)

# Keys recognized in metadata.md / legacy 发布素材.md (Chinese or English)
_KEY_ALIASES = {
    "标题": "title", "title": "title",
    "短标题": "short_title", "short title": "short_title", "short_title": "short_title",
    "简介": "description", "描述": "description", "正文": "description",
    "说明": "description", "文案": "description", "description": "description",
    "标签": "tags", "话题": "tags", "tags": "tags", "topics": "tags",
    "定时": "schedule", "定时发布": "schedule", "schedule": "schedule",
    "分区": "category", "category": "category",
    "类型": "type", "type": "type",
    "保存权限": "save_permission", "save permission": "save_permission",
    "save_permission": "save_permission",
    "视频章节": "chapters", "章节": "chapters", "chapters": "chapters",
    "隐私": "privacy", "隐私设置": "privacy", "privacy": "privacy",
    "原创": "original", "原创声明": "original", "original": "original",
    "ai生成": "ai_generated", "AI生成": "ai_generated",
    "ai-generated": "ai_generated", "ai_generated": "ai_generated",
    "合集": "collection", "collection": "collection",
    "位置": "location", "location": "location",
    "自主声明": "declaration", "创作声明": "declaration", "内容声明": "declaration",
    "作者声明": "declaration", "视频标注": "declaration", "内容类型声明": "declaration",
    "content declaration": "declaration", "declaration": "declaration",
    "关联公众号文章": "linked_article", "linked article": "linked_article",
    "linked_article": "linked_article",
    "话题活动": "topic", "topic": "topic",
    "转载来源": "source", "source (repost)": "source", "source": "source",
    "字幕": "subtitles", "字幕文件": "subtitles", "subtitles": "subtitles",
    "允许观众投稿字幕": "audience_subtitles", "audience subtitles": "audience_subtitles",
    "audience_subtitles": "audience_subtitles",
    "超话": "super_topic", "super topic": "super_topic", "super_topic": "super_topic",
    "领域": "domain", "domain": "domain",
    "原创/转载": "originality", "original or repost": "originality",
    "originality": "originality",
    "播放列表": "playlist", "playlist": "playlist",
    "类别": "yt_category", "yt_category": "yt_category",
    "面向儿童": "made_for_kids", "made for kids": "made_for_kids",
    "made_for_kids": "made_for_kids",
    "许可": "license", "license": "license",
    "允许评论": "allow_comments", "allow comments": "allow_comments",
    "allow_comments": "allow_comments",
    "允许合拍": "allow_duet", "allow duet": "allow_duet", "allow_duet": "allow_duet",
    "允许拼接": "allow_stitch", "allow stitch": "allow_stitch",
    "allow_stitch": "allow_stitch",
    "商业内容披露": "branded_content", "branded content": "branded_content",
    "branded_content": "branded_content",
    "ai标签": "ai_label", "ai生成标签": "ai_label", "ai label": "ai_label",
    "ai-generated label": "ai_label", "ai_label": "ai_label",
    "图片替代文本": "alt_text", "alt text": "alt_text", "alt_text": "alt_text",
    "投票选项": "poll_options", "poll options": "poll_options",
    "poll_options": "poll_options",
    "投票时长": "poll_duration", "poll duration": "poll_duration",
    "poll_duration": "poll_duration",
    "长文拆串": "thread", "post as thread": "thread", "thread": "thread",
    "合作者": "collab", "合作者邀请": "collab", "collaborators": "collab",
    "collab": "collab",
    "@用户": "mentions", "@提及": "mentions", "mentions": "mentions",
    "同步到抖音": "sync_douyin", "sync to douyin": "sync_douyin",
    "sync_douyin": "sync_douyin",
    "跨平台发布": "crosspost", "跨平台发布/交叉发布": "crosspost",
    "crosspost": "crosspost",
    "x_char_limit": "x_char_limit",
}

# Platform section headings recognized in the md file -> platform id
_PLATFORM_SECTIONS = {
    "抖音": "douyin", "douyin": "douyin",
    "小红书": "xiaohongshu", "xiaohongshu": "xiaohongshu",
    "视频号": "shipinhao", "shipinhao": "shipinhao", "wechat channels": "shipinhao",
    "b站": "bilibili", "B站": "bilibili", "哔哩哔哩": "bilibili", "bilibili": "bilibili",
    "快手": "kuaishou", "kuaishou": "kuaishou",
    "微博": "weibo", "weibo": "weibo",
    "知乎": "zhihu", "zhihu": "zhihu",
    "西瓜": "xigua", "西瓜视频": "xigua", "xigua": "xigua", "xigua video": "xigua",
    "youtube": "youtube", "YouTube": "youtube",
    "tiktok": "tiktok", "TikTok": "tiktok",
    "x": "x", "X": "x", "推特": "x",
    "instagram": "instagram", "Instagram": "instagram", "ins": "instagram",
    "facebook": "facebook", "Facebook": "facebook",
}


def _lookup_alias(name: str):
    return _KEY_ALIASES.get(name) or _KEY_ALIASES.get(name.lower())


def _lookup_platform_section(name: str):
    return _PLATFORM_SECTIONS.get(name) or _PLATFORM_SECTIONS.get(name.lower())

_TRUE_WORDS = {"是", "true", "yes", "y", "1", "有", "声明", "原创"}
_FALSE_WORDS = {"否", "false", "no", "n", "0", "无", "不声明", "非原创", ""}


# Key classes for optional per-platform fields: normalize / resolve / save
# share one definition; add a new field's key to the right tuple instead
# of touching three places.
STRING_KEYS = ("title", "short_title", "description", "category", "type",
               "save_permission", "chapters", "privacy",
               "collection", "location", "declaration", "linked_article",
               "topic", "source", "subtitles", "super_topic", "domain",
               "originality", "playlist", "yt_category", "made_for_kids",
               "license", "allow_comments", "allow_duet", "allow_stitch",
               "branded_content", "alt_text", "poll_duration")
LIST_KEYS = ("tags", "mentions", "collab", "poll_options")
# mentions / collab store usernames without @ (added back when filling)
_AT_KEYS = ("mentions", "collab")
BOOL_KEYS = ("audience_subtitles", "sync_douyin", "ai_label",
             "crosspost", "thread")


def empty_meta(source=None) -> dict:
    meta = {key: "" for key in STRING_KEYS}
    meta.update({key: [] for key in LIST_KEYS})
    meta.update({key: False for key in BOOL_KEYS})
    meta.update({
        "schedule": None,
        "declarations": {"ai_generated": False, "original": False},
        "x_char_limit": 280,
        "platforms": {}, "source": source,
    })
    return meta


def _clean_tags(raw) -> list:
    """Normalize 'a, b #c' or a list into a deduped, order-preserving
    tag list (without #)."""
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        items = [str(x) for x in raw]
    else:
        items = re.split(r"[,，、\s]+", str(raw))
    out = []
    for it in items:
        t = it.strip().lstrip("#").strip()
        if t and t not in out:
            out.append(t)
    return out


def _clean_list(raw, strip_at=False, split_ws=True) -> list:
    """Normalize a chips-style list: dedupe, keep order, trim blanks;
    mentions/collab also lose their leading @.

    poll_options is not split on whitespace (options may contain spaces),
    only on commas and newlines.
    """
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        items = [str(x) for x in raw]
    elif split_ws:
        items = re.split(r"[,，、\s]+", str(raw))
    else:
        items = re.split(r"[,，、\n]+", str(raw))
    out = []
    for it in items:
        t = it.strip()
        if strip_at:
            t = t.lstrip("@").strip()
        if t and t not in out:
            out.append(t)
    return out


def _clean_for_key(key, raw) -> list:
    if key == "tags":
        return _clean_tags(raw)
    return _clean_list(raw, strip_at=key in _AT_KEYS,
                       split_ws=key != "poll_options")


def _as_bool(raw, default=False) -> bool:
    if isinstance(raw, bool):
        return raw
    if raw is None:
        return default
    s = str(raw).strip()
    if s in _TRUE_WORDS:
        return True
    if s in _FALSE_WORDS:
        return False
    return default


def _normalize(raw: dict, source) -> dict:
    """Normalize a raw dict from any source into standard meta."""
    meta = empty_meta(source)
    if not isinstance(raw, dict):
        return meta
    for key in STRING_KEYS:
        if raw.get(key) is not None:
            meta[key] = str(raw[key]).strip()
    for key in LIST_KEYS:
        meta[key] = _clean_for_key(key, raw.get(key))
    for key in BOOL_KEYS:
        if key in raw:
            meta[key] = _as_bool(raw[key])
    # "source" collides with the source marker: at the global level the
    # repost source must not overwrite it; Bilibili's repost source goes
    # in the platforms.bilibili.source override instead.
    meta["source"] = source
    sched = raw.get("schedule")
    meta["schedule"] = str(sched).strip() if sched else None
    if raw.get("x_char_limit"):
        try:
            meta["x_char_limit"] = int(raw["x_char_limit"])
        except (TypeError, ValueError):
            pass
    decl = raw.get("declarations") or {}
    if isinstance(decl, dict):
        meta["declarations"]["ai_generated"] = _as_bool(decl.get("ai_generated"))
        meta["declarations"]["original"] = _as_bool(decl.get("original"))
    # original / ai_generated may also be written at the top level
    if "original" in raw:
        meta["declarations"]["original"] = _as_bool(raw["original"])
    if "ai_generated" in raw:
        meta["declarations"]["ai_generated"] = _as_bool(raw["ai_generated"])
    # Per-platform sections: bilibili/douyin/... or platforms: {...}
    platforms = {}
    if isinstance(raw.get("platforms"), dict):
        platforms.update(raw["platforms"])
    for pid, val in raw.items():
        if pid in _PLATFORM_SECTIONS.values() and isinstance(val, dict):
            platforms.setdefault(pid, {}).update(val)
    meta["platforms"] = {pid: dict(v) for pid, v in platforms.items()
                         if isinstance(v, dict)}
    return meta


def parse_publish_json(text: str) -> dict:
    return _normalize(json.loads(text), META_JSON)


_KV_RE = re.compile(r"^\s*[-*]?\s*([^:：]{1,32})\s*[:：]\s*(.*)$")


def parse_publish_md(text: str, source: str = META_MD) -> dict:
    """Parse metadata.md (or the legacy 发布素材.md).

    Accepted syntax (lenient; keys may be Chinese or English):
      # Title line             -> first # heading is the title unless a
                                  title key is given
      key: value lines         -> title/short_title/tags/schedule/category/
                                  original/ai_generated/save_permission/
                                  chapters, in Chinese or English
      ## Description           -> section body (multi-line) is the
                                  description; Chinese headings work too
      ## Bilibili              -> per-platform override section, same
                                  key: value lines inside
    """
    raw: dict = {}
    platforms: dict = {}
    section = None          # None | "description" | platform_id
    desc_lines: list = []
    plat_desc: dict = {}

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("##"):
            name = stripped.lstrip("#").strip()
            key = _lookup_alias(name)
            sec_pid = _lookup_platform_section(name)
            if key == "description":
                section = "description"
            elif sec_pid:
                section = sec_pid
                platforms.setdefault(section, {})
            else:
                section = None
            continue
        if stripped.startswith("# ") or stripped == "#":
            if not raw.get("title"):
                raw["title"] = stripped.lstrip("#").strip()
            section = None
            continue
        if section == "description":
            desc_lines.append(line.rstrip())
            continue
        m = _KV_RE.match(line)
        if m:
            key = _lookup_alias(m.group(1).strip())
            value = m.group(2).strip()
            if key is None:
                continue
            target = platforms[section] if section else raw
            if key in ("original", "ai_generated"):
                target.setdefault("declarations", {})[key] = _as_bool(value)
            elif key == "description":
                if section:
                    plat_desc[section] = value
                else:
                    raw["description"] = value
            else:
                target[key] = value
            continue
        # Free-text lines in a platform section become that platform's description
        if section and stripped:
            plat_desc[section] = (plat_desc.get(section, "") + "\n" + stripped).strip()

    if desc_lines:
        body = "\n".join(desc_lines).strip()
        if body:
            raw["description"] = body
    for pid, body in plat_desc.items():
        if body:
            platforms.setdefault(pid, {})["description"] = body
    raw["platforms"] = platforms
    return _normalize(raw, source)


def load_meta(episode_dir, lang="zh") -> dict:
    """Read metadata from an episode folder: publish.json first, then
    metadata.md, then the legacy 发布素材.md; empty meta if none."""
    d = Path(episode_dir)
    pj = d / META_JSON
    if pj.is_file():
        try:
            return parse_publish_json(pj.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            meta = empty_meta(META_JSON)
            meta["error"] = pick(lang, f"publish.json 解析失败：{exc}",
                                 f"Could not parse publish.json: {exc}")
            return meta
    for name in META_MD_NAMES:
        md = d / name
        if md.is_file():
            try:
                return parse_publish_md(md.read_text(encoding="utf-8"), name)
            except OSError as exc:
                meta = empty_meta(name)
                meta["error"] = pick(lang, f"{name} 读取失败：{exc}",
                                     f"Could not read {name}: {exc}")
                return meta
    return empty_meta(None)


def resolve_for_platform(meta: dict, platform_id: str) -> dict:
    """Merge global meta with the platform override: the fields actually
    used when filling."""
    out = {}
    for k, v in meta.items():
        if k in ("platforms", "source"):
            continue
        # Copy lists/dicts so callers mutating resolved cannot pollute meta
        out[k] = list(v) if isinstance(v, list) else \
            dict(v) if isinstance(v, dict) else v
    out["declarations"] = dict(meta.get("declarations") or {})
    out.setdefault("source", "")   # repost source (filled from the platform override, see above)
    override = (meta.get("platforms") or {}).get(platform_id) or {}
    for key, val in override.items():
        if key in LIST_KEYS:
            out[key] = _clean_for_key(key, val)
        elif key in BOOL_KEYS:
            out[key] = _as_bool(val)
        elif key == "declarations" and isinstance(val, dict):
            for dk, dv in val.items():
                out["declarations"][dk] = _as_bool(dv)
        elif key in ("original", "ai_generated"):
            out["declarations"][key] = _as_bool(val)
        elif key == "schedule":
            out["schedule"] = str(val).strip() if val else None
        elif key == "x_char_limit":
            try:
                out["x_char_limit"] = int(val)
            except (TypeError, ValueError):
                pass
        elif isinstance(val, bool):
            out[key] = val
        elif isinstance(val, (list, tuple)):
            out[key] = list(val)
        elif isinstance(val, dict):
            out[key] = dict(val)
        else:
            out[key] = str(val).strip() if val is not None else ""
    out["platform"] = platform_id
    return out


def save_platform_override(episode_dir, platform_id: str, values: dict,
                           lang="zh") -> dict:
    """Write a platform's field overrides back to platforms.<id> in this
    episode's publish.json.

    - publish.json exists: read the raw JSON, touch only platforms.<id>,
      keep everything else as-is.
    - Only an md file (metadata.md / legacy 发布素材.md): create
      publish.json from the parsed meta (md untouched) and return
      created=True so the UI can tell the user publish.json now wins.
    - Neither: create publish.json.
    Keys in values may be dotted (declarations.original); chapters
    accepts bool. Returns {"created": bool, "note": str}.
    """
    d = Path(episode_dir)
    pj = d / META_JSON
    created = not pj.is_file()
    if pj.is_file():
        try:
            raw = json.loads(pj.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raw = {}
        except (ValueError, OSError):
            raw = {}
        note = pick(lang, "已保存", "Saved")
    else:
        meta = load_meta(d)
        raw = {k: v for k, v in meta.items() if k not in ("source", "error")}
        if meta.get("source") in META_MD_NAMES:
            note = pick(lang,
                        f"已新建 publish.json（将优先于 {meta['source']} 使用）",
                        f"Created publish.json (takes precedence over {meta['source']})")
        else:
            note = pick(lang, "已新建 publish.json", "Created publish.json")
    platforms = raw.get("platforms")
    if not isinstance(platforms, dict):
        platforms = {}
        raw["platforms"] = platforms
    override = platforms.get(platform_id)
    if not isinstance(override, dict):
        override = {}
        platforms[platform_id] = override
    for key, val in (values or {}).items():
        if key == "cover":
            continue  # the cover is a file, not metadata
        if key == "chapters" and isinstance(val, bool):
            val = "智能生成" if val else ""
        if "." in key:
            head, _, tail = key.partition(".")
            sub = override.get(head)
            if not isinstance(sub, dict):
                sub = {}
                override[head] = sub
            sub[tail] = val
        elif key in LIST_KEYS:
            override[key] = _clean_for_key(key, val)
        else:
            override[key] = val
    pj.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n",
                  encoding="utf-8")
    return {"created": created, "note": note}


def clear_platform_override(episode_dir, platform_id: str, keys=None,
                            *, reset: bool = False, lang="zh") -> dict:
    """Remove per-platform overrides from publish.json without creating it."""
    d = Path(episode_dir)
    pj = d / META_JSON
    if not pj.is_file():
        return {"changed": False,
                "note": pick(lang, "无 publish.json，无需清理",
                             "No publish.json to update")}
    try:
        raw = json.loads(pj.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise ValueError(f"Could not parse publish.json: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("publish.json must be a JSON object")
    platforms = raw.get("platforms")
    if not isinstance(platforms, dict) or not isinstance(platforms.get(platform_id), dict):
        return {"changed": False,
                "note": pick(lang, "无平台覆盖项", "No overrides for this platform")}
    changed = False
    if reset or keys is None:
        platforms.pop(platform_id, None)
        changed = True
    else:
        override = platforms[platform_id]
        for key in keys:
            if "." in key:
                head, _, tail = key.partition(".")
                sub = override.get(head)
                if isinstance(sub, dict) and tail in sub:
                    sub.pop(tail, None)
                    changed = True
                    if not sub:
                        override.pop(head, None)
            elif key in override:
                override.pop(key, None)
                changed = True
        if not override:
            platforms.pop(platform_id, None)
    if changed:
        pj.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    return {"changed": changed,
            "note": pick(lang,
                         "已清除平台覆盖" if changed else "无需更改",
                         "Cleared override" if changed else "No changes")}
