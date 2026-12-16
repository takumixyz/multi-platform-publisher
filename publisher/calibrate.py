"""Selector calibration tooling (offline snapshot parser + optional live probe).

Safety rules (non-negotiable):
- Fill only, never publish: any interactive control matching
  ``filler.is_publish_action_text`` or known publish/tweet submit testids
  is stripped from inspection output and NEVER suggested as a selector.
- Never stores credentials or injects passwords; live probing opens the
  user's existing Playwright browser profile and reports login walls
  honestly.
"""
from __future__ import annotations

import os
import re
from html.parser import HTMLParser
from pathlib import Path

from . import engine
from .i18n import pick
from .platforms import PLATFORMS

_INTERACTIVE_TAGS = {"input", "textarea", "select", "button"}
_INTERACTIVE_ROLES = {"textbox", "combobox", "switch", "checkbox", "radio", "button", "tab"}
_SKIP_TAGS = {"script", "style", "noscript", "svg", "template"}

_SNAP_NAME_RE = re.compile(r"^([a-z0-9_]+)-([a-z0-9_]+)-(\d{8}-\d{6})$")
_HASHED_CLASS_RE = re.compile(r"(?:^_|^css-|^sc-|^[a-zA-Z]+_[a-zA-Z0-9]{5,}$|.*[0-9]{4,}.*)")
_RANDOM_ID_RE = re.compile(r"(?:^:|ember\d+|react-|radix-|headlessui-|[0-9a-f]{8,})", re.I)
_PUBLISH_TESTID_RE = re.compile(r"(tweetbutton|publish|submitpost|postbutton)", re.I)

_STEP_HINTS = {
    "upload": {
        "tokens": ("upload video", "select video", "选择视频", "上传视频", "拖拽视频", "drag and drop", "file"),
        "tags": {"input"},
        "types": {"file"},
    },
    "cover": {
        "tokens": ("cover", "thumbnail", "封面", "缩略图", "竖图", "横图", "upload image"),
        "tags": {"input", "button", "div"},
    },
    "title": {
        "tokens": ("title", "标题", "稿件标题", "作品标题", "视频标题", "55 字"),
        "tags": {"input", "textarea", "div"},
    },
    "short_title": {
        "tokens": ("short title", "短标题", "概括"),
        "tags": {"input", "textarea", "div"},
    },
    "description": {
        "tokens": ("description", "caption", "简介", "说明", "描述"),
        "tags": {"textarea", "div"},
    },
    "body": {
        "tokens": ("body", "caption", "tweet", "post", "正文", "文案", "新鲜事", "微博正文", "写点什么"),
        "tags": {"textarea", "div"},
    },
    "tags": {
        "tokens": ("tag", "标签", "添加标签", "回车创建标签"),
        "tags": {"input", "textarea", "div"},
    },
    "topics": {
        "tokens": ("topic", "hashtag", "话题", "添加话题"),
        "tags": {"input", "textarea", "div"},
    },
    "collection": {
        "tokens": ("collection", "合集", "选择合集"),
        "tags": {"input", "div", "select"},
    },
    "location": {
        "tokens": ("location", "place", "位置", "地点", "添加地点"),
        "tags": {"input", "div"},
    },
    "playlist": {
        "tokens": ("playlist", "播放列表"),
        "tags": {"input", "div", "select", "button"},
    },
    "subtitles": {
        "tokens": ("subtitle", "caption file", "字幕", ".srt", ".vtt", ".ass"),
        "tags": {"input"},
    },
    "alt_text": {
        "tokens": ("alt text", "alternative text", "alttext", "替代文本", "描述图片"),
        "tags": {"input", "textarea"},
    },
    "super_topic": {
        "tokens": ("super topic", "超话"),
        "tags": {"input"},
    },
    "domain": {
        "tokens": ("domain", "领域"),
        "tags": {"input", "select"},
    },
    "mentions": {
        "tokens": ("mention", "@用户", "@提及", "提醒谁看"),
        "tags": {"input", "div"},
    },
    "collab": {
        "tokens": ("collab", "collaborator", "合作者"),
        "tags": {"input", "div"},
    },
    "declaration": {
        "tokens": ("declaration", "自主声明", "创作声明", "作者声明", "内容声明", "视频标注"),
        "tags": {"select", "div", "button", "input"},
    },
    "privacy": {
        "tokens": ("privacy", "visibility", "隐私", "谁可以看", "可见范围"),
        "tags": {"select", "div", "button", "input"},
    },
    "schedule": {
        "tokens": ("schedule", "datetime", "定时", "发布时间", "预约"),
        "tags": {"input", "button", "div"},
    },
    "category": {
        "tokens": ("category", "分区", "分类", "类别"),
        "tags": {"select", "input", "div", "button"},
    },
    "yt_category": {
        "tokens": ("category", "类别"),
        "tags": {"select", "div", "button"},
    },
}


class _DomExtractor(HTMLParser):
    """Extract interactive HTML elements with text and key attributes."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self._skip_depth = 0
        self._stack = []  # active interactive element frames

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        t = tag.lower()
        if t in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        attr_map = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        role = attr_map.get("role", "").strip().lower()
        ce = attr_map.get("contenteditable")
        is_ce = ce is not None and ce.strip().lower() != "false"
        is_interactive = (
            t in _INTERACTIVE_TAGS
            or is_ce
            or role in _INTERACTIVE_ROLES
        )
        if t == "input" and attr_map.get("type", "").strip().lower() == "hidden":
            is_interactive = False
        if t in ("area", "base", "br", "col", "embed", "hr", "img", "input",
                 "link", "meta", "param", "source", "track", "wbr"):
            if is_interactive:
                self.elements.append({"tag": t, "attrs": attr_map, "text": ""})
            return
        self._stack.append({
            "tag": t, "attrs": attr_map, "text_parts": [],
            "capture": is_interactive,
        })

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]):
        t = tag.lower()
        if self._skip_depth > 0 or t in _SKIP_TAGS:
            return
        attr_map = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        role = attr_map.get("role", "").strip().lower()
        ce = attr_map.get("contenteditable")
        is_ce = ce is not None and ce.strip().lower() != "false"
        if t == "input" and attr_map.get("type", "").strip().lower() == "hidden":
            return
        if t in _INTERACTIVE_TAGS or is_ce or role in _INTERACTIVE_ROLES:
            self.elements.append({"tag": t, "attrs": attr_map, "text": ""})

    def handle_data(self, data: str):
        if self._skip_depth > 0:
            return
        if not data or not data.strip():
            return
        for frame in reversed(self._stack):
            if frame["capture"]:
                frame["text_parts"].append(data.strip())
                break

    def handle_endtag(self, tag: str):
        t = tag.lower()
        if t in _SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return
        for idx in range(len(self._stack) - 1, -1, -1):
            if self._stack[idx]["tag"] == t:
                frame = self._stack.pop(idx)
                if frame["capture"]:
                    text = " ".join(frame["text_parts"]).strip()
                    self.elements.append({
                        "tag": frame["tag"],
                        "attrs": frame["attrs"],
                        "text": text,
                    })
                break


def _escape_css_val(val: str) -> str:
    return val.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ").strip()


_CLICKABLE_ROLES = {"button", "tab", "switch", "checkbox", "radio"}
_CLICKABLE_INPUT_TYPES = {"submit", "button", "image", "reset"}


def _is_publish_element(el: dict, *, allow_schedule_toggle: bool = False) -> bool:
    tag = el["tag"]
    attrs = el["attrs"]
    itype = attrs.get("type", "").strip().lower()
    role = attrs.get("role", "").strip().lower()
    tid = attrs.get("data-testid", "") or attrs.get("id", "") or attrs.get("name", "")
    if tid and _PUBLISH_TESTID_RE.search(tid):
        return True
    if tag in ("button", "input") and itype == "submit":
        return True
    is_clickable = (
        tag == "button"
        or (tag == "input" and itype in _CLICKABLE_INPUT_TYPES)
        or role in _CLICKABLE_ROLES
    )
    if not is_clickable:
        return False
    candidates = [
        el.get("text", ""),
        attrs.get("aria-label", ""),
        attrs.get("value", ""),
        attrs.get("title", ""),
    ]
    from . import filler
    return any(
        filler.is_publish_action_text(c, allow_schedule_toggle=allow_schedule_toggle)
        for c in candidates if c and c.strip()
    )


def _selector_candidates(el: dict) -> list[tuple[str, int]]:
    """Build prioritized stable CSS selectors -> [(selector, base_score), ...]."""
    tag = el["tag"]
    attrs = el["attrs"]
    out: list[tuple[str, int]] = []
    seen = set()

    def add(sel: str, score: int):
        s = sel.strip()
        if s and s not in seen:
            seen.add(s)
            out.append((s, score))

    tid = (attrs.get("data-testid") or attrs.get("data-test") or "").strip()
    if tid:
        attr_name = "data-testid" if attrs.get("data-testid") else "data-test"
        add(f"{tag}[{attr_name}='{_escape_css_val(tid)}']", 42)
        add(f"[{attr_name}='{_escape_css_val(tid)}']", 40)

    el_id = (attrs.get("id") or "").strip()
    if el_id and not _RANDOM_ID_RE.search(el_id) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", el_id):
        add(f"#{el_id}", 36)

    aria = (attrs.get("aria-label") or "").strip()
    if aria:
        short = aria[:32]
        if len(aria) <= 32:
            add(f"{tag}[aria-label='{_escape_css_val(short)}']", 34)
        else:
            add(f"{tag}[aria-label*='{_escape_css_val(short)}']", 32)

    for ph_attr in ("data-placeholder", "aria-placeholder", "placeholder"):
        ph = (attrs.get(ph_attr) or "").strip()
        if ph:
            snippet = ph[:24]
            if ph_attr == "placeholder" and tag in ("input", "textarea"):
                add(f"{tag}[placeholder*='{_escape_css_val(snippet)}']", 32)
            else:
                add(f"{tag}[{ph_attr}*='{_escape_css_val(snippet)}']", 30)

    name = (attrs.get("name") or "").strip()
    if name:
        add(f"{tag}[name='{_escape_css_val(name)}']", 28)

    if tag == "input" and attrs.get("type", "").strip().lower() == "file":
        accept = (attrs.get("accept") or "").strip()
        if "video" in accept.lower():
            add("input[type='file'][accept*='video']", 34)
        elif "image" in accept.lower():
            add("input[type='file'][accept*='image']", 34)
        else:
            add("input[type='file']", 28)

    ce = attrs.get("contenteditable")
    if ce is not None and ce.strip().lower() != "false":
        role = attrs.get("role", "").strip().lower()
        if role:
            add(f"{tag}[role='{role}'][contenteditable='true']", 24)
        add(f"{tag}[contenteditable='true']", 20)

    classes = [
        c.strip() for c in (attrs.get("class") or "").split()
        if c.strip() and not _HASHED_CLASS_RE.match(c.strip())
    ]
    if classes:
        add(f"{tag}.{classes[0]}", 16)

    return out


def _element_hint(el: dict) -> str:
    attrs = el["attrs"]
    for k in ("aria-label", "placeholder", "data-placeholder", "aria-placeholder",
              "data-testid", "id", "name"):
        v = (attrs.get(k) or "").strip()
        if v:
            return v[:60]
    text = el.get("text", "").strip()
    return text[:60] if text else el["tag"]


def inspect_snapshot(html_text: str, platform_id: str | None = None,
                     step_key: str | None = None) -> dict:
    """Inspect HTML markup, filter out publish actions, and rank safe selector candidates."""
    parser = _DomExtractor()
    parser.feed(html_text or "")
    parser.close()

    allow_sched = (step_key == "schedule")
    safe_elements = []
    filtered_publish_count = 0

    for el in parser.elements:
        if _is_publish_element(el, allow_schedule_toggle=allow_sched):
            filtered_publish_count += 1
            continue
        cands = _selector_candidates(el)
        if not cands:
            continue
        attrs = el["attrs"]
        blob = " ".join([
            el.get("text", ""),
            attrs.get("aria-label", ""),
            attrs.get("placeholder", ""),
            attrs.get("data-placeholder", ""),
            attrs.get("aria-placeholder", ""),
            attrs.get("data-testid", ""),
            attrs.get("id", ""),
            attrs.get("name", ""),
            attrs.get("accept", ""),
        ]).lower()
        safe_elements.append({
            "tag": el["tag"],
            "attrs": attrs,
            "text": el["text"],
            "hint": _element_hint(el),
            "candidates": cands,
            "blob": blob,
            "is_publish_strict": (
                _is_publish_element(el, allow_schedule_toggle=False)
                if allow_sched else False
            ),
        })

    if step_key:
        target_steps = [step_key]
    elif platform_id and platform_id in PLATFORMS:
        target_steps = [s.key for s in PLATFORMS[platform_id].steps]
    else:
        target_steps = list(_STEP_HINTS.keys())

    suggestions: dict[str, list[dict]] = {}
    for skey in target_steps:
        spec = _STEP_HINTS.get(skey)
        if not spec:
            continue
        tokens = spec.get("tokens", ())
        pref_tags = spec.get("tags", set())
        per_sel: dict[str, dict] = {}
        for el in safe_elements:
            attrs = el["attrs"]
            # Also exclude schedule controls from non-schedule suggestions
            if skey != "schedule" and el["is_publish_strict"]:
                continue
            blob = el["blob"]
            token_hits = sum(1 for tok in tokens if tok in blob)
            if skey == "upload" and el["tag"] == "input" and attrs.get("type", "").lower() == "file":
                accept = attrs.get("accept", "").lower()
                if "image" not in accept:
                    token_hits = max(token_hits, 1)
            if skey == "cover" and el["tag"] == "input" and attrs.get("type", "").lower() == "file":
                if "image" in attrs.get("accept", "").lower():
                    token_hits = max(token_hits, 2)
            if skey in ("body", "description") and attrs.get("contenteditable") not in (None, "false"):
                if token_hits == 0 and el["tag"] == "div":
                    token_hits = 1
            if token_hits == 0:
                continue
            tag_bonus = 10 if (not pref_tags or el["tag"] in pref_tags) else 0
            for sel, base_score in el["candidates"]:
                score = base_score + token_hits * 20 + tag_bonus
                prev = per_sel.get(sel)
                if prev is None or score > prev["score"]:
                    per_sel[sel] = {
                        "selector": sel,
                        "score": score,
                        "tag": el["tag"],
                        "hint": el["hint"],
                    }
        if per_sel:
            ranked = sorted(per_sel.values(), key=lambda x: (-x["score"], x["selector"]))
            suggestions[skey] = ranked[:8]

    return {
        "platform": platform_id,
        "step_filter": step_key,
        "element_count": len(safe_elements),
        "filtered_publish_count": filtered_publish_count,
        "suggestions": suggestions,
        "elements": [
            {
                "tag": e["tag"],
                "selector": e["candidates"][0][0],
                "selectors": [s for s, _ in e["candidates"][:3]],
                "hint": e["hint"],
            }
            for e in safe_elements[:50]
        ],
    }


def list_snapshots(platform_id: str | None = None) -> list[dict]:
    """List saved failure snapshots under ``app_home()/snapshots``, newest first."""
    snap_dir = engine.app_home() / "snapshots"
    if not snap_dir.is_dir():
        return []
    rows = []
    for f in snap_dir.iterdir():
        if not f.is_file() or f.suffix.lower() != ".html":
            continue
        stem = f.stem
        plat, step = "", ""
        m = _SNAP_NAME_RE.match(stem)
        if m:
            plat, step = m.group(1), m.group(2)
        elif "-" in stem:
            plat, step = stem.split("-", 1)
        if platform_id and plat != platform_id:
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        rows.append({
            "name": f.name,
            "path": str(f),
            "platform": plat,
            "step": step,
            "mtime": st.st_mtime,
            "size": st.st_size,
            "has_png": f.with_suffix(".png").is_file(),
        })
    rows.sort(key=lambda r: -r["mtime"])
    return rows


def resolve_snapshot_path(snapshot: str, *, snapshots_only: bool = False) -> Path | None:
    """Resolve a snapshot filename safely (blocking path traversal when constrained)."""
    raw = (snapshot or "").strip()
    if not raw:
        return None
    snap_dir = (engine.app_home() / "snapshots").resolve()
    if snapshots_only:
        if "/" in raw or "\\" in raw or ".." in raw:
            return None
        candidate = (snap_dir / raw).resolve()
        if candidate.parent != snap_dir or candidate.suffix.lower() != ".html":
            return None
        return candidate if candidate.is_file() else None
    # CLI / Python API: check snapshots dir first for bare names, then explicit file path
    if "/" not in raw and "\\" not in raw and ".." not in raw:
        candidate = snap_dir / raw
        if candidate.is_file():
            return candidate.resolve()
    explicit = Path(raw).expanduser()
    if explicit.is_file():
        return explicit.resolve()
    return None


def inspect_snapshot_file(snapshot: str, platform_id: str | None = None,
                          step_key: str | None = None,
                          *, snapshots_only: bool = False) -> dict:
    path = resolve_snapshot_path(snapshot, snapshots_only=snapshots_only)
    if path is None:
        raise FileNotFoundError(snapshot)
    inferred_plat = platform_id
    if not inferred_plat:
        stem = path.stem
        m = _SNAP_NAME_RE.match(stem)
        if m and m.group(1) in PLATFORMS:
            inferred_plat = m.group(1)
    html_text = path.read_text(encoding="utf-8", errors="replace")
    result = inspect_snapshot(html_text, platform_id=inferred_plat, step_key=step_key)
    result["snapshot"] = path.name
    result["path"] = str(path)
    return result


def calibrate_live(platform_id: str, step_keys=None, lang: str = "en",
                   on_progress=None) -> dict:
    """Open the platform upload page in the resident browser and test configured
    and built-in selectors without clicking Publish.
    """
    if platform_id not in PLATFORMS:
        raise ValueError(f"Unknown platform id: {platform_id}")
    from . import filler
    ok, pw_msg = filler.playwright_status(lang)
    if not ok:
        return {
            "ok": False,
            "playwright": False,
            "platform": platform_id,
            "message": pw_msg,
            "steps": {},
            "suggestions": {},
        }

    platform = PLATFORMS[platform_id]
    custom = engine.load_selector_overrides().get(platform_id, {})
    builtin = platform.selectors or {}
    if step_keys:
        keys = [k for k in step_keys if k]
    else:
        keys = [s.key for s in platform.steps]
        for k in (*custom.keys(), *builtin.keys()):
            if k not in keys:
                keys.append(k)

    def _emit_prog(done, total, msg):
        if on_progress is None:
            return
        try:
            on_progress(done, total, msg)
        except Exception:
            pass

    async def job():
        ctx = await filler.SESSION.ensure_context()
        page = filler.SESSION.pages.get(platform_id)
        if page is None or page.is_closed():
            page = await ctx.new_page()
            filler.SESSION.pages[platform_id] = page
        await page.goto(platform.upload_url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2000)
        try:
            text = await page.inner_text("body", timeout=5000)
        except Exception:
            text = ""
        verdict = filler.classify_login(page.url, text, platform.login_markers)
        logged_in = None if verdict is None else (not verdict)
        login_notes = {
            True: pick(lang, "疑似未登录，请先在浏览器中登录后重试",
                       "Looks signed out; sign in in the opened browser first"),
            False: pick(lang, "看起来已登录（启发式）", "Looks signed in (heuristic)"),
            None: pick(lang, "登录状态未知", "Sign-in state unknown"),
        }

        html = await page.content()
        inspected = inspect_snapshot(html, platform_id=platform_id)
        suggestions = inspected.get("suggestions", {})

        step_report = {}
        total = max(1, len(keys))
        for idx, skey in enumerate(keys, start=1):
            custom_sels = list(custom.get(skey) or [])
            builtin_sels = list(builtin.get(skey) or [])
            tested = []
            for source_name, sel_list in (("custom", custom_sels), ("builtin", builtin_sels)):
                for sel in sel_list:
                    try:
                        count = await page.locator(sel).count()
                    except Exception:
                        count = 0
                    tested.append({"selector": sel, "source": source_name, "count": int(count)})
            matched = any(t["count"] > 0 for t in tested)
            step_report[skey] = {
                "selectors": tested,
                "matched": matched,
                "suggested": [] if matched else suggestions.get(skey, []),
            }
            _emit_prog(idx, total, f"{platform.localized_name(lang)}: {skey}")

        return {
            "ok": True,
            "playwright": True,
            "platform": platform_id,
            "url": page.url,
            "logged_in": logged_in,
            "login_note": login_notes[verdict],
            "steps": step_report,
            "suggestions": suggestions,
        }

    return filler.SESSION.submit(job)
