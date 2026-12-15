"""Pacing, platform-family cooldowns, foreground focus, human-paced input,
and upload-ready polling for the fill engine.

Design goals:
- Cap concurrency by pacing profile (`safe=1`, `normal=2`, `fast=3`) even
  when `run["parallel"]` is True for backward compatibility.
- Space out sibling platforms belonging to the same corporate/anti-bot
  family (ByteDance, Meta, Tencent) so they are not hit back-to-back.
- Bring each tab to the front before interacting so window focus telemetry
  matches real human editing.
- Provide jittered/chunked typing for Chromium/Chrome/CDP while avoiding
  stacking redundant per-keystroke synthetic jitter on top of Camoucat's
  native `humanize=True` (keeping only light inter-field pauses).
- Replace fixed post-upload sleeps with C6-driven upload-ready polling
  that NEVER calls `wait_for_load_state("networkidle")`.
- Provide state-aware toggle inspection (`aria-checked`, `checked`,
  `data-state`, toggle CSS classes) and element-kind detection so
  `opt_select` never calls `.fill()` on non-input `<button>`/`<div>`/`<span>`.
"""
from __future__ import annotations

import asyncio
import random
import re
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

PACING_MODES = ("safe", "normal", "fast")


@dataclass(frozen=True)
class PacingProfile:
    name: str
    max_concurrency: int
    inter_platform_delay: tuple[float, float]
    family_cooldown: float
    inter_step_delay: tuple[float, float]
    inter_field_delay: tuple[float, float]
    char_delay: tuple[float, float]
    chunk_size: tuple[int, int]
    chunk_delay: tuple[float, float]
    short_text_threshold: int = 80
    upload_poll_interval: float = 1.0
    upload_poll_timeout: float = 15.0


PACING_PROFILES: dict[str, PacingProfile] = {
    "safe": PacingProfile(
        name="safe",
        max_concurrency=1,
        inter_platform_delay=(2.5, 5.5),
        family_cooldown=8.0,
        inter_step_delay=(0.40, 1.10),
        inter_field_delay=(0.25, 0.60),
        char_delay=(0.035, 0.11),
        chunk_size=(30, 60),
        chunk_delay=(0.12, 0.32),
        short_text_threshold=80,
        upload_poll_interval=1.0,
        upload_poll_timeout=15.0,
    ),
    "normal": PacingProfile(
        name="normal",
        max_concurrency=2,
        inter_platform_delay=(1.2, 2.8),
        family_cooldown=4.0,
        inter_step_delay=(0.20, 0.55),
        inter_field_delay=(0.12, 0.30),
        char_delay=(0.02, 0.055),
        chunk_size=(35, 65),
        chunk_delay=(0.06, 0.16),
        short_text_threshold=80,
        upload_poll_interval=0.8,
        upload_poll_timeout=15.0,
    ),
    "fast": PacingProfile(
        name="fast",
        max_concurrency=3,
        inter_platform_delay=(0.3, 0.8),
        family_cooldown=1.5,
        inter_step_delay=(0.05, 0.18),
        inter_field_delay=(0.04, 0.12),
        char_delay=(0.005, 0.02),
        chunk_size=(45, 80),
        chunk_delay=(0.02, 0.06),
        short_text_threshold=80,
        upload_poll_interval=0.5,
        upload_poll_timeout=12.0,
    ),
}

# Sibling platforms sharing anti-bot / account-graph infrastructure.
PLATFORM_FAMILY: dict[str, str] = {
    "douyin": "bytedance",
    "xigua": "bytedance",
    "tiktok": "bytedance",
    "instagram": "meta",
    "facebook": "meta",
    "shipinhao": "tencent",
    "xiaohongshu": "xiaohongshu",
    "bilibili": "bilibili",
    "kuaishou": "kuaishou",
    "weibo": "weibo",
    "zhihu": "zhihu",
    "youtube": "google",
    "x": "x",
}

GENERIC_UPLOAD_ERROR_TEXTS: tuple[str, ...] = (
    "重新上传",
    "上传失败",
    "上传出错",
    "格式不支持",
    "文件过大",
    "Upload failed",
    "Failed to upload",
    "Unsupported format",
    "File too large",
)

GENERIC_UPLOAD_READY_TEXTS: tuple[str, ...] = (
    "上传完成",
    "上传成功",
    "转码中",
    "处理中",
    "Upload complete",
    "Checks complete",
    "Finished processing",
    "Processing complete",
)


def get_profile(name: str | PacingProfile | None) -> PacingProfile:
    """Resolve a pacing profile name; invalid/empty names fall back to 'safe'."""
    if isinstance(name, PacingProfile):
        return name
    key = str(name or "").strip().lower()
    return PACING_PROFILES.get(key, PACING_PROFILES["safe"])


def effective_concurrency(profile: str | PacingProfile | None,
                          requested_parallel: bool = True) -> int:
    """Return actual concurrency cap, honoring both `parallel` and pacing profile."""
    prof = get_profile(profile)
    if not requested_parallel:
        return 1
    return max(1, int(prof.max_concurrency))


def platform_family(platform_id: str) -> str:
    """Map a platform id to its anti-bot/corporate family."""
    pid = str(platform_id or "").strip().lower()
    return PLATFORM_FAMILY.get(pid, pid)


async def bring_page_to_front(page) -> bool:
    """Best-effort focus of the target tab before interacting with it."""
    if page is None:
        return False
    fn = getattr(page, "bring_to_front", None)
    if fn is None:
        return False
    try:
        await fn()
        return True
    except Exception:
        return False


class PacingController:
    """Coordinates inter-platform spacing, family cooldowns, foreground
    focus, and human-paced typing for a single fill run."""

    def __init__(
        self,
        profile: str | PacingProfile | None = "safe",
        *,
        engine: str = "chrome",
        humanize: bool = True,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
        rng: random.Random | None = None,
    ):
        self.profile: PacingProfile = get_profile(profile)
        self.engine: str = str(engine or "chrome").strip().lower()
        self.humanize: bool = bool(humanize)
        self._sleep = sleep
        self._clock = clock
        self._rng = rng or random.Random()
        self._lock = asyncio.Lock()
        self._last_platform_ts: float | None = None
        self._last_family_ts: dict[str, float] = {}
        self._last_family_platform: dict[str, str] = {}

    @property
    def native_humanize_active(self) -> bool:
        """True when Camoucat's built-in humanize handles cursor/keystroke
        timing, so we must NOT stack synthetic per-keystroke jitter."""
        return self.engine == "camoucat" and self.humanize

    def _uniform(self, low: float, high: float) -> float:
        if high <= low:
            return max(0.0, float(low))
        return max(0.0, float(self._rng.uniform(low, high)))

    async def pause(self, low: float, high: float) -> float:
        delay = self._uniform(low, high)
        if delay > 0:
            await self._sleep(delay)
        return delay

    async def before_platform(self, platform_id: str, page=None) -> float:
        """Apply inter-platform spacing & sibling-family cooldown, then
        bring the platform tab to front."""
        fam = platform_family(platform_id)
        slept = 0.0
        async with self._lock:
            now = self._clock()
            wait_needed = 0.0
            if self._last_platform_ts is not None:
                target_inter = self._uniform(*self.profile.inter_platform_delay)
                elapsed = now - self._last_platform_ts
                wait_needed = max(wait_needed, target_inter - elapsed)
            if fam in self._last_family_ts:
                elapsed_fam = now - self._last_family_ts[fam]
                wait_needed = max(wait_needed, self.profile.family_cooldown - elapsed_fam)
            if wait_needed > 0:
                await self._sleep(wait_needed)
                slept = wait_needed
            ts = self._clock()
            self._last_platform_ts = ts
            self._last_family_ts[fam] = ts
            self._last_family_platform[fam] = platform_id
        if page is not None:
            await bring_page_to_front(page)
        return slept

    def mark_platform_done(self, platform_id: str) -> None:
        """Record completion timestamp so sibling-family cooldown starts after
        this platform finishes interacting."""
        fam = platform_family(platform_id)
        ts = self._clock()
        self._last_platform_ts = ts
        self._last_family_ts[fam] = ts
        self._last_family_platform[fam] = platform_id

    async def before_step(self, page=None) -> float:
        """Randomized inter-step / inter-field pause.

        When Camoucat native `humanize=True` is active, keeps light
        inter-field pauses only.
        """
        bounds = (
            self.profile.inter_field_delay
            if self.native_humanize_active
            else self.profile.inter_step_delay
        )
        slept = await self.pause(*bounds)
        return slept

    async def type_text(
        self,
        page,
        locator,
        text: str,
        *,
        clear: bool = True,
        timeout: int = 4000,
    ) -> bool:
        """Focus `locator` and enter `text` with engine-aware pacing.

        - When `native_humanize_active` (Camoucat + humanize=True): uses
          direct `locator.fill` (fallback single `keyboard.insert_text`)
          plus a light inter-field pause — ZERO synthetic per-keystroke
          or per-chunk jitter stacked on top of Camoucat.
        - Otherwise (Chrome/Chromium/CDP or humanize=False): if `page`
          exposes `keyboard.insert_text`, uses randomized per-char jitter
          for short text (<= short_text_threshold) and randomized chunks
          for long text; on minimal fake pages without `keyboard`, falls
          back cleanly to `locator.fill`.
        """
        value = str(text or "")
        scroll_fn = getattr(locator, "scroll_into_view_if_needed", None)
        if callable(scroll_fn):
            try:
                await scroll_fn(timeout=min(timeout, 2000))
            except TypeError:
                try:
                    await scroll_fn()
                except Exception:
                    pass
            except Exception:
                pass

        await locator.click(timeout=timeout)

        kb = getattr(page, "keyboard", None)
        kb_insert = getattr(kb, "insert_text", None) if kb is not None else None

        if self.native_humanize_active:
            try:
                await locator.fill(value, timeout=timeout)
                await self.pause(*self.profile.inter_field_delay)
                return True
            except Exception:
                if callable(kb_insert):
                    await kb_insert(value)
                    await self.pause(*self.profile.inter_field_delay)
                    return True
                raise

        if not callable(kb_insert):
            await locator.fill(value, timeout=timeout)
            return True

        # Clear existing text if requested (ignore failure on contenteditable
        # elements where Playwright rejects fill).
        if clear:
            fill_fn = getattr(locator, "fill", None)
            if callable(fill_fn):
                try:
                    await fill_fn("", timeout=timeout)
                except Exception:
                    pass

        if not value:
            return True

        try:
            if len(value) <= self.profile.short_text_threshold:
                for idx, ch in enumerate(value):
                    await kb_insert(ch)
                    if idx + 1 < len(value):
                        await self.pause(*self.profile.char_delay)
            else:
                lo, hi = self.profile.chunk_size
                pos = 0
                n = len(value)
                while pos < n:
                    step = self._rng.randint(lo, hi) if hi > lo else max(1, lo)
                    chunk = value[pos:pos + step]
                    await kb_insert(chunk)
                    pos += step
                    if pos < n:
                        await self.pause(*self.profile.chunk_delay)
            return True
        except Exception:
            await locator.fill(value, timeout=timeout)
            return True


# ---------------------------------------------------------------- toggle & element helpers

async def _safe_attr(loc, name: str) -> str | None:
    fn = getattr(loc, "get_attribute", None)
    if not callable(fn):
        return None
    try:
        val = await fn(name, timeout=500)
    except TypeError:
        try:
            val = await fn(name)
        except Exception:
            return None
    except Exception:
        return None
    return val if val is None else str(val)


async def _safe_tag_name(loc) -> str:
    ev = getattr(loc, "evaluate", None)
    if callable(ev):
        try:
            res = await ev("el => (el.tagName || '').toLowerCase()", timeout=500)
            if isinstance(res, str) and res.strip():
                return res.strip().lower()
        except TypeError:
            try:
                res = await ev("el => (el.tagName || '').toLowerCase()")
                if isinstance(res, str) and res.strip():
                    return res.strip().lower()
            except Exception:
                pass
        except Exception:
            pass
    attr_tag = getattr(loc, "tag_name", None)
    if isinstance(attr_tag, str) and attr_tag.strip():
        return attr_tag.strip().lower()
    if callable(attr_tag):
        try:
            res = await attr_tag()
            if isinstance(res, str) and res.strip():
                return res.strip().lower()
        except Exception:
            pass
    return ""


_CHECKED_CLASSES = frozenset({
    "checked", "is-checked", "ant-switch-checked", "el-switch--checked",
    "semi-switch-checked", "arco-switch-checked", "t-is-checked",
    "switch-on", "toggle-on", "is-active", "active", "on",
})
_UNCHECKED_CLASSES = frozenset({
    "unchecked", "is-unchecked", "switch-off", "toggle-off",
    "is-inactive", "inactive", "off",
})


async def read_toggle_state(loc) -> bool | None:
    """Inspect a toggle/switch/checkbox element's current state without clicking.

    Returns True (on/checked), False (off/unchecked), or None (unknown).
    """
    aria_checked = await _safe_attr(loc, "aria-checked")
    if aria_checked is not None:
        v = aria_checked.strip().lower()
        if v == "true":
            return True
        if v == "false":
            return False

    aria_pressed = await _safe_attr(loc, "aria-pressed")
    if aria_pressed is not None:
        v = aria_pressed.strip().lower()
        if v == "true":
            return True
        if v == "false":
            return False

    data_state = await _safe_attr(loc, "data-state")
    if data_state is not None:
        v = data_state.strip().lower()
        if v in ("checked", "on", "active", "open", "true"):
            return True
        if v in ("unchecked", "off", "inactive", "closed", "false"):
            return False

    is_checked_fn = getattr(loc, "is_checked", None)
    if callable(is_checked_fn):
        try:
            val = await is_checked_fn(timeout=500)
        except TypeError:
            try:
                val = await is_checked_fn()
            except Exception:
                val = None
        except Exception:
            val = None
        if isinstance(val, bool):
            return val

    checked_attr = await _safe_attr(loc, "checked")
    if checked_attr is not None:
        v = checked_attr.strip().lower()
        if v in ("false", "0", "off", "no"):
            return False
        if v in ("", "true", "checked", "1", "on", "yes"):
            return True

    cls_attr = await _safe_attr(loc, "class")
    if cls_attr:
        tokens = {t.strip().lower() for t in cls_attr.split() if t.strip()}
        if tokens & _UNCHECKED_CLASSES or any("uncheck" in t for t in tokens):
            return False
        if tokens & _CHECKED_CLASSES or any(
            (t.endswith("-checked") or t.endswith("--checked") or t.endswith("_checked"))
            and "uncheck" not in t
            for t in tokens
        ):
            return True

    return None


_NON_INPUT_TAGS = frozenset({
    "button", "div", "span", "a", "li", "ul", "ol", "label", "p", "section",
    "article", "nav", "header", "footer", "svg", "i",
})
_NON_TEXT_INPUT_TYPES = frozenset({
    "button", "submit", "reset", "checkbox", "radio", "file", "hidden", "image",
})
_NON_INPUT_ROLES = frozenset({
    "button", "combobox", "listbox", "menu", "menuitem", "option",
    "tab", "switch", "checkbox", "radio",
})
_SELECTOR_INPUT_RE = re.compile(r"(?:^|[\s>+~])(?:input|textarea)(?:$|[\[\.#:\s])", re.I)
_SELECTOR_NON_INPUT_RE = re.compile(r"(?:^|[\s>+~])(?:button|div|span|a|li|label)(?:$|[\[\.#:\s])", re.I)


async def classify_control_kind(loc, selector: str = "") -> str:
    """Classify a locator as 'native_select', 'text_input', 'toggle', or 'clickable'.

    Ensures `opt_select` never calls `.fill()` on `<button>`/`<div>`/`<span>`.
    """
    tag = await _safe_tag_name(loc)
    role = (await _safe_attr(loc, "role") or "").strip().lower()
    contenteditable = await _safe_attr(loc, "contenteditable")
    input_type = (await _safe_attr(loc, "type") or "").strip().lower()

    if tag == "select":
        return "native_select"
    if contenteditable is not None and contenteditable.strip().lower() in ("", "true"):
        return "text_input"
    if tag in ("input", "textarea"):
        if input_type in ("checkbox", "radio"):
            return "toggle"
        if input_type in _NON_TEXT_INPUT_TYPES:
            return "clickable"
        return "text_input"
    if tag in _NON_INPUT_TAGS:
        if role in ("switch", "checkbox", "radio"):
            return "toggle"
        return "clickable"

    # Tag unknown (e.g. minimal fake locator without evaluate/tag_name)
    if role in ("switch", "checkbox", "radio"):
        return "toggle"
    if role == "textbox":
        return "text_input"
    if role in _NON_INPUT_ROLES:
        return "clickable"
    if input_type in ("checkbox", "radio"):
        return "toggle"
    if input_type in _NON_TEXT_INPUT_TYPES:
        return "clickable"
    if input_type in ("text", "search", "url", "email", "tel", "number", "datetime-local"):
        return "text_input"

    sel = (selector or "").strip()
    if sel:
        if "contenteditable" in sel.lower():
            return "text_input"
        if _SELECTOR_NON_INPUT_RE.search(sel) and not _SELECTOR_INPUT_RE.search(sel):
            return "clickable"
        if _SELECTOR_INPUT_RE.search(sel):
            return "text_input"
    return "clickable"


# ---------------------------------------------------------------- upload-ready polling

@dataclass
class UploadPollResult:
    status: str          # "ready" | "error" | "challenge" | "timeout"
    detail: str = ""
    challenge: Any = None
    attempts: int = 0


def _as_str_tuple(val) -> tuple[str, ...]:
    if not val:
        return ()
    if isinstance(val, str):
        return (val,) if val.strip() else ()
    out = []
    for item in val:
        s = str(item or "").strip()
        if s and s not in out:
            out.append(s)
    return tuple(out)


async def _selector_visible(page, selector: str) -> bool:
    try:
        group = page.locator(selector)
    except Exception:
        return False
    count_fn = getattr(group, "count", None)
    if callable(count_fn):
        try:
            c = await count_fn()
            if isinstance(c, int) and c <= 0:
                return False
        except Exception:
            pass
    first = getattr(group, "first", group)
    vis_fn = getattr(first, "is_visible", None)
    if callable(vis_fn):
        try:
            return bool(await vis_fn(timeout=400))
        except TypeError:
            try:
                return bool(await vis_fn())
            except Exception:
                return False
        except Exception:
            return False
    # Fake locator without is_visible: trust positive count() if available.
    if callable(count_fn):
        try:
            c = await count_fn()
            return isinstance(c, int) and c > 0
        except Exception:
            return False
    return False


async def wait_for_upload_ready(
    page,
    platform,
    *,
    profile: str | PacingProfile | None = "safe",
    probe_challenge: Callable[[], Awaitable[Any]] | None = None,
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    clock: Callable[[], float] = time.monotonic,
    timeout: float | None = None,
    poll_interval: float | None = None,
) -> UploadPollResult:
    """Poll upload readiness using C6 `platform.upload_ready` and safe fallbacks.

    NEVER calls `page.wait_for_load_state("networkidle")`.
    Runs `probe_challenge` on every poll iteration so mid-upload challenges
    trip the circuit breaker immediately.
    """
    prof = get_profile(profile)
    spec = getattr(platform, "upload_ready", None) or {}
    if not isinstance(spec, dict):
        spec = {}

    ready_selectors = list(
        _as_str_tuple(spec.get("ready_selectors") or spec.get("selectors"))
    )
    # Fallback: presence of the platform's own title/description/body input
    # means the post-upload editor form is mounted.
    plat_sels = getattr(platform, "selectors", None) or {}
    for key in ("title", "short_title", "description", "body"):
        for s in _as_str_tuple(plat_sels.get(key)):
            if s not in ready_selectors:
                ready_selectors.append(s)

    ready_texts = list(
        _as_str_tuple(spec.get("ready_texts") or spec.get("texts"))
    )
    for t in GENERIC_UPLOAD_READY_TEXTS:
        if t not in ready_texts:
            ready_texts.append(t)

    error_texts = list(
        _as_str_tuple(spec.get("error_texts") or spec.get("errors"))
    )
    for t in GENERIC_UPLOAD_ERROR_TEXTS:
        if t not in error_texts:
            error_texts.append(t)

    error_selectors = list(_as_str_tuple(spec.get("error_selectors")))
    url_patterns = list(
        _as_str_tuple(spec.get("url_contains") or spec.get("url_patterns"))
    )

    eff_timeout = float(
        timeout
        if timeout is not None
        else (spec.get("timeout") or spec.get("timeout_s") or prof.upload_poll_timeout)
    )
    eff_interval = float(
        poll_interval
        if poll_interval is not None
        else (spec.get("poll_interval") or spec.get("interval_s") or prof.upload_poll_interval)
    )

    deadline = clock() + max(0.0, eff_timeout)
    attempts = 0
    while True:
        attempts += 1
        if probe_challenge is not None:
            hit = await probe_challenge()
            if hit is not None:
                return UploadPollResult(
                    status="challenge",
                    detail=getattr(hit, "detail", "") or str(hit),
                    challenge=hit,
                    attempts=attempts,
                )

        body = ""
        inner_fn = getattr(page, "inner_text", None)
        if callable(inner_fn):
            try:
                body = await inner_fn("body", timeout=1500)
            except TypeError:
                try:
                    body = await inner_fn("body")
                except Exception:
                    body = ""
            except Exception:
                body = ""
        body_low = body.lower()

        # 1. Error signals take priority so "重新上传" / "Upload failed" fails fast.
        for err in error_texts:
            if err.lower() in body_low:
                return UploadPollResult(status="error", detail=err, attempts=attempts)
        for esel in error_selectors:
            if await _selector_visible(page, esel):
                return UploadPollResult(status="error", detail=esel, attempts=attempts)

        # 2. URL transition (e.g. Douyin /upload -> /post/video).
        cur_url = str(getattr(page, "url", "") or "").lower()
        for pat in url_patterns:
            if pat.lower() in cur_url:
                return UploadPollResult(status="ready", detail=f"url:{pat}", attempts=attempts)

        # 3. Ready text signals.
        for tok in ready_texts:
            if tok.lower() in body_low:
                return UploadPollResult(status="ready", detail=tok, attempts=attempts)

        # 4. Ready selector signals (post-upload editor mounted).
        for sel in ready_selectors:
            if await _selector_visible(page, sel):
                return UploadPollResult(status="ready", detail=sel, attempts=attempts)

        now = clock()
        if now >= deadline:
            return UploadPollResult(status="timeout", detail="timeout", attempts=attempts)
        step_sleep = min(eff_interval, max(0.0, deadline - now))
        if step_sleep > 0:
            await sleep(step_sleep)
        else:
            return UploadPollResult(status="timeout", detail="timeout", attempts=attempts)
