"""每期元数据解析：publish.json（优先）或 发布素材.md。

两种格式最终都归一成同一个 dict（EpisodeMeta 只是普通 dict，方便 JSON 往返）：

    {
      "title": str, "short_title": str, "description": str,
      "tags": [str, ...],
      "schedule": "2026-12-13T20:00:00+08:00" | None,
      "declarations": {"ai_generated": bool, "original": bool},
      "category": str,          # 分区（B站/西瓜等）
      "type": str,              # 类型：自制/转载（B站）
      "save_permission": str,   # 保存权限（抖音）
      "chapters": str,          # 视频章节（抖音）
      "privacy": str,           # 隐私（TikTok）
      "x_char_limit": int,      # X 正文上限（Premium 可调大）
      "platforms": {platform_id: {字段覆盖...}},
      "source": "publish.json" | "发布素材.md" | None,
    }
"""
from __future__ import annotations

import json
import re
from pathlib import Path

META_JSON = "publish.json"
META_MD = "发布素材.md"

# 发布素材.md 里认的键名（中文/英文都可）
_KEY_ALIASES = {
    "标题": "title", "title": "title",
    "短标题": "short_title", "short_title": "short_title",
    "简介": "description", "描述": "description", "正文": "description",
    "说明": "description", "文案": "description", "description": "description",
    "标签": "tags", "话题": "tags", "tags": "tags",
    "定时": "schedule", "定时发布": "schedule", "schedule": "schedule",
    "分区": "category", "category": "category",
    "类型": "type", "type": "type",
    "保存权限": "save_permission", "save_permission": "save_permission",
    "视频章节": "chapters", "章节": "chapters", "chapters": "chapters",
    "隐私": "privacy", "隐私": "privacy", "privacy": "privacy",
    "原创": "original", "原创声明": "original",
    "ai生成": "ai_generated", "AI生成": "ai_generated", "ai_generated": "ai_generated",
}

# 发布素材.md 里认的平台小节标题 -> platform id
_PLATFORM_SECTIONS = {
    "抖音": "douyin", "小红书": "xiaohongshu", "视频号": "shipinhao",
    "b站": "bilibili", "B站": "bilibili", "哔哩哔哩": "bilibili",
    "快手": "kuaishou", "微博": "weibo", "知乎": "zhihu",
    "西瓜": "xigua", "西瓜视频": "xigua",
    "youtube": "youtube", "YouTube": "youtube",
    "tiktok": "tiktok", "TikTok": "tiktok",
    "x": "x", "X": "x", "推特": "x",
    "instagram": "instagram", "Instagram": "instagram", "ins": "instagram",
    "facebook": "facebook", "Facebook": "facebook",
}

_TRUE_WORDS = {"是", "true", "yes", "y", "1", "有", "声明", "原创"}
_FALSE_WORDS = {"否", "false", "no", "n", "0", "无", "不声明", "非原创", ""}


def empty_meta(source=None) -> dict:
    return {
        "title": "", "short_title": "", "description": "", "tags": [],
        "schedule": None,
        "declarations": {"ai_generated": False, "original": False},
        "category": "", "type": "", "save_permission": "", "chapters": "",
        "privacy": "", "x_char_limit": 280,
        "platforms": {}, "source": source,
    }


def _clean_tags(raw) -> list:
    """把 'a, b #c、d' 或 list 归一成去重保序的标签列表（不带 #）。"""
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
    """把任意来源的原始 dict 归一成标准 meta。"""
    meta = empty_meta(source)
    if not isinstance(raw, dict):
        return meta
    for key in ("title", "short_title", "description", "category", "type",
                "save_permission", "chapters", "privacy"):
        if raw.get(key) is not None:
            meta[key] = str(raw[key]).strip()
    meta["tags"] = _clean_tags(raw.get("tags"))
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
    # 顶层也允许直接写 original / ai_generated
    if "original" in raw:
        meta["declarations"]["original"] = _as_bool(raw["original"])
    if "ai_generated" in raw:
        meta["declarations"]["ai_generated"] = _as_bool(raw["ai_generated"])
    # 平台专属段：bilibili/douyin/... 或 platforms: {...}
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


_KV_RE = re.compile(r"^\s*[-*]?\s*([^:：]{1,12})\s*[:：]\s*(.*)$")


def parse_publish_md(text: str) -> dict:
    """解析 发布素材.md。

    认的写法（宽松）：
      # 标题行                 -> 若没写「标题：」，第一个 # 标题当标题
      标题：xxx / 短标题：xxx / 标签：a, b #c / 定时：2026-12-13 20:00
      分区：科技 / 原创：是 / AI生成：否 / 保存权限：允许 / 视频章节：智能生成
      ## 简介                  -> 该小节正文（多行）作简介；也认 ## 正文/说明/文案
      ## B站                   -> 平台覆盖小节，里面同样写 标题：/分区：等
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
            key = _KEY_ALIASES.get(name)
            if key == "description":
                section = "description"
            elif name in _PLATFORM_SECTIONS:
                section = _PLATFORM_SECTIONS[name]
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
            key = _KEY_ALIASES.get(m.group(1).strip())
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
        # 平台小节里的自由文本行当该平台简介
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
    return _normalize(raw, META_MD)


def load_meta(episode_dir) -> dict:
    """从一期文件夹读元数据；publish.json 优先，其次 发布素材.md，都没有返回空 meta。"""
    d = Path(episode_dir)
    pj = d / META_JSON
    if pj.is_file():
        try:
            return parse_publish_json(pj.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            meta = empty_meta(META_JSON)
            meta["error"] = f"publish.json 解析失败：{exc}"
            return meta
    md = d / META_MD
    if md.is_file():
        try:
            return parse_publish_md(md.read_text(encoding="utf-8"))
        except OSError as exc:
            meta = empty_meta(META_MD)
            meta["error"] = f"发布素材.md 读取失败：{exc}"
            return meta
    return empty_meta(None)


def resolve_for_platform(meta: dict, platform_id: str) -> dict:
    """把全局 meta 与该平台的覆盖段合并，得到填写时实际用的字段。"""
    out = {k: v for k, v in meta.items() if k not in ("platforms", "source")}
    out["declarations"] = dict(meta.get("declarations") or {})
    override = (meta.get("platforms") or {}).get(platform_id) or {}
    for key, val in override.items():
        if key == "tags":
            out["tags"] = _clean_tags(val)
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
        else:
            out[key] = str(val).strip() if val is not None else ""
    out["platform"] = platform_id
    return out


def save_platform_override(episode_dir, platform_id: str, values: dict) -> dict:
    """把某平台的字段覆盖写回这一期的 publish.json 的 platforms.<id>。

    - 已有 publish.json：读原始 JSON，只动 platforms.<id> 段，其余原样保留。
    - 只有 发布素材.md：以解析出的 meta 为底新建 publish.json（md 不动），
      并在返回值里注明 created=True，UI 会提示用户此后以 publish.json 为准。
    - 都没有：新建 publish.json。
    values 的键可带点（declarations.original），chapters 接受 bool。
    返回 {"created": bool, "note": str}。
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
        note = "已保存"
    else:
        meta = load_meta(d)
        raw = {k: v for k, v in meta.items() if k not in ("source", "error")}
        if meta.get("source") == META_MD:
            note = "已新建 publish.json"
        else:
            note = "已新建 publish.json"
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
            continue  # 封面是文件，不是元数据
        if key == "chapters" and isinstance(val, bool):
            val = "智能生成" if val else ""
        if "." in key:
            head, _, tail = key.partition(".")
            sub = override.get(head)
            if not isinstance(sub, dict):
                sub = {}
                override[head] = sub
            sub[tail] = val
        elif key == "tags":
            override[key] = _clean_tags(val)
        else:
            override[key] = val
    pj.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n",
                  encoding="utf-8")
    return {"created": created, "note": note}
