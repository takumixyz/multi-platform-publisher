"""Fill engine (Playwright / Camoucat, optional dependency).

Honest note: this layer is best-effort. Platform upload pages change
their DOM often, so selectors need a first calibration on your own
machine, signed in to your own account. Steps that cannot be filled are
reported as skipped/failed with a reason, and the debug log keeps a page
snapshot path (screenshot + HTML excerpt) so you can fix the selectors
in platforms.py from the snapshot.

Hard rules:
- Fill only; never click the final publish button (every click and fill
  helper passes through _is_safe_to_click / is_publish_action_text).
- Never solve, click into, or bypass any CAPTCHA, slider, SMS, 2FA, QR,
  Turnstile, or Arkose challenge; on detection stop that platform
  immediately, bring the tab to front, capture one redacted snapshot,
  mark `needs_human`, and record a per-platform cooldown.
- Never launch or attach to unsupported browsers; only Camoucat, Google
  Chrome, Chromium, and loopback CDP are supported.
- You sign in yourself in the opened browser (QR/OAuth); the tool stores
  no passwords or cookies, login state lives only in the persistent
  browser profile directory.
- One step failing does not sink the whole platform; a missing element
  is reported as skipped/failed, never as a fake success.
"""
from __future__ import annotations

import asyncio
import os
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from . import challenge, pacing
from .engine import (REGISTRY, app_home, load_config, load_selector_overrides,
                     make_log, profile_dir)
from .i18n import (
    AUTO_RESUME_WAIT_EN,
    AUTO_RESUME_WAIT_ZH,
    localize_label,
    pick,
    status_text,
)
from .metadata import load_meta, resolve_for_platform
from .platforms import CRITICAL_KINDS, PLATFORMS, derive_step

# Wording that is never clicked (exact match; the schedule toggle is exempt)
NEVER_CLICK = {
    "发布", "立即发布", "立即投稿", "投稿", "提交", "确认发布",
    "发布视频", "发布笔记", "发微博", "发表", "立即发表", "确定发布", "保存并发布",
    "Post", "Publish", "Tweet", "Share", "分享",
    "Publish now", "Post now", "Submit", "Schedule post", "Confirm schedule",
}
_NEVER_CLICK_LOWER = {s.lower() for s in NEVER_CLICK}
_EN_PUBLISH_PATTERNS = (
    re.compile(r"\bpublish\b", re.I),
    re.compile(r"^post$", re.I),
    re.compile(r"\bpost\s+(now|video|reel)\b", re.I),
    re.compile(r"\btweet\b", re.I),
    re.compile(r"\bsubmit\b", re.I),
    re.compile(r"^share$", re.I),
    re.compile(r"\bshare\s+now\b", re.I),
    re.compile(r"\bschedule\s+post\b", re.I),
    re.compile(r"\bconfirm\s+schedule\b", re.I),
    re.compile(r"\bsave\s+and\s+publish\b", re.I),
)
_FORBIDDEN_TESTIDS = frozenset({
    "tweetbutton",
    "tweetbuttoninline",
    "publish-button",
    "publish_button",
    "submit-button",
    "submit_button",
    "schedule-confirm",
    "confirm-schedule",
})

_PRIVACY_CANDIDATES = {
    "公开": ["公开", "Public", "Everyone"],
    "不公开": ["不公开", "Unlisted"],
    "私享": ["私享", "Private"],
    "好友可见": ["好友可见", "Friends"],
    "互关好友可见": ["互关好友可见", "互关好友", "Mutual friends", "Friends"],
    "好友圈": ["好友圈", "Close friends"],
    "粉丝可见": ["粉丝可见", "仅粉丝可见", "Followers"],
    "仅粉丝可见": ["仅粉丝可见", "粉丝可见", "Followers"],
    "仅关注者可见": ["仅关注者可见", "关注者", "Followers"],
    "部分可见": ["部分可见", "部分好友可见"],
    "部分好友可见": ["部分好友可见", "部分可见"],
    "仅自己可见": ["仅自己可见", "Only me", "Only you", "Private"],
}

_DEFAULT_PRIVACY_LABELS = ("隐私", "谁可以看", "Privacy")
_PLATFORM_DEFAULT_PRIVACY_LABELS = {
    "youtube": ("隐私", "谁可以看", "Privacy", "Visibility", "公开范围"),
    "tiktok": ("隐私", "谁可以看", "Privacy", "Who can watch"),
}


def is_publish_action_text(text: str, *, allow_schedule_toggle: bool = False) -> bool:
    """Return True if text appears to trigger publishing/submitting."""
    norm = " ".join(str(text or "").split())
    if not norm:
        return False
    low = norm.lower()
    if norm in ("定时发布", "定时") or low == "schedule":
        return not allow_schedule_toggle
    if norm in NEVER_CLICK or low in _NEVER_CLICK_LOWER:
        return True
    if any(tok in norm for tok in ("发布", "投稿", "发表", "提交", "发微博")):
        return True
    return any(pat.search(norm) for pat in _EN_PUBLISH_PATTERNS)


def playwright_status(lang="zh"):
    """(available?, note)."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False, pick(
            lang,
            "未安装 Playwright。填写需要 "
            "pip install playwright && playwright install chromium",
            "Playwright is not installed. Filling needs "
            "pip install playwright && playwright install chromium")
    return True, pick(lang, "Playwright 已安装", "Playwright installed")


# ---------------------------------------------------------------- browser session (C2/C5/C8)

@dataclass
class _FallbackBrowserSettings:
    """C2/C8-compatible settings fallback used only if browser_session is unavailable."""
    engine: str = "camoucat"
    identity: str = "passthrough"
    pacing: str = "safe"
    cdp_url: str = ""
    humanize: bool = True
    auto_resume: bool = False


def _browser_session_mod():
    try:
        from . import browser_session
        return browser_session
    except ImportError:
        return None


def _load_browser_settings(overrides: dict | None = None):
    """Load BrowserSettings via C2 `browser_session.load_settings` (with safe fallback).

    Enforces C8 invariant: run-level `overrides["auto_resume"]` may only turn
    auto_resume OFF, never ON (enabling is only via persisted config).
    """
    bs = _browser_session_mod()
    cfg = load_config()
    persisted_auto_resume = bool(cfg.get("auto_resume_after_verify", False))

    clean_overrides = dict(overrides) if isinstance(overrides, dict) else None
    if clean_overrides is not None and "auto_resume" in clean_overrides:
        if bool(clean_overrides["auto_resume"]):
            # C8: run overrides may NEVER turn auto_resume ON.
            clean_overrides["auto_resume"] = persisted_auto_resume

    if bs is not None and hasattr(bs, "load_settings"):
        settings = bs.load_settings(clean_overrides)
        # Double-enforce C8 invariant regardless of browser_session version.
        if hasattr(settings, "auto_resume"):
            eff_ar = bool(getattr(settings, "auto_resume", False)) and persisted_auto_resume
            if clean_overrides is not None and clean_overrides.get("auto_resume") is False:
                eff_ar = False
            try:
                settings.auto_resume = eff_ar
            except Exception:
                pass
        return settings

    # Minimal C2/C8 fallback if browser_session has not been imported yet.
    valid_engines = ("camoucat", "chrome", "chromium", "cdp")
    valid_ids = ("passthrough", "pinned", "rotate")
    valid_pacing = pacing.PACING_MODES

    engine = str(cfg.get("browser_engine") or "camoucat").strip().lower()
    identity = str(cfg.get("camoucat_identity") or "passthrough").strip().lower()
    pace = str(cfg.get("pacing") or "safe").strip().lower()
    cdp_url = str(cfg.get("cdp_url") or "").strip()
    humanize = bool(cfg.get("humanize", True))
    auto_resume = persisted_auto_resume

    if clean_overrides:
        if clean_overrides.get("engine"):
            engine = str(clean_overrides["engine"]).strip().lower()
        if clean_overrides.get("identity"):
            identity = str(clean_overrides["identity"]).strip().lower()
        if clean_overrides.get("pacing"):
            pace = str(clean_overrides["pacing"]).strip().lower()
        if "cdp_url" in clean_overrides and clean_overrides["cdp_url"] is not None:
            cdp_url = str(clean_overrides["cdp_url"]).strip()
        if "humanize" in clean_overrides and clean_overrides["humanize"] is not None:
            humanize = bool(clean_overrides["humanize"])
        if clean_overrides.get("auto_resume") is False:
            auto_resume = False

    if engine not in valid_engines:
        engine = "camoucat"
    if identity not in valid_ids:
        identity = "passthrough"
    if pace not in valid_pacing:
        pace = "safe"

    return _FallbackBrowserSettings(
        engine=engine,
        identity=identity,
        pacing=pace,
        cdp_url=cdp_url,
        humanize=humanize,
        auto_resume=auto_resume,
    )


def _settings_signature(settings) -> tuple:
    """Browser-launch signature; changing any element triggers clean relaunch."""
    return (
        str(getattr(settings, "engine", "camoucat") or "camoucat").lower(),
        str(getattr(settings, "identity", "passthrough") or "passthrough").lower(),
        str(getattr(settings, "cdp_url", "") or "").strip(),
        bool(getattr(settings, "humanize", True)),
    )


class _BrowserSession:
    """Resident browser session: pages stay open after filling so you can
    review and click publish yourself.

    Wired to `publisher.browser_session.launch_context(pw, settings)`. Tracks
    active launch settings signature; if engine/identity/cdp_url changes
    between runs, cleanly closes/disconnects the previous session before
    relaunching (for CDP where `owns_context=False`, `close()` only
    disconnects and never closes user tabs).
    """

    def __init__(self):
        self._loop = None
        self._thread = None
        self._pw = None
        self._context = None
        self._launched = None
        self._owns_context: bool = True
        self._active_signature = None
        self._pending_settings = None
        self.active_settings = None
        self.effective_engine: str = "chromium"
        self.launch_info: dict = {}
        self.pages = {}          # platform_id -> page
        self._ready = threading.Event()
        self._start_lock = threading.Lock()
        self._ctx_lock = None
        self._ctx_lock_loop = None
        self._job_lock = None
        self._job_lock_loop = None
        self._error = None

    @property
    def owns_context(self) -> bool:
        return self._owns_context

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and self._loop is not None)

    def _get_ctx_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._ctx_lock is None or self._ctx_lock_loop is not loop:
            self._ctx_lock = asyncio.Lock()
            self._ctx_lock_loop = loop
        return self._ctx_lock

    def job_lock(self) -> asyncio.Lock:
        """Asyncio lock serializing active browser fill / login-check jobs."""
        loop = asyncio.get_running_loop()
        if self._job_lock is None or self._job_lock_loop is not loop:
            self._job_lock = asyncio.Lock()
            self._job_lock_loop = loop
        return self._job_lock

    def _on_context_closed(self, *_args):
        self._context = None
        self._launched = None
        self._active_signature = None
        self.pages.clear()

    def ensure_started(self):
        if self._thread and self._thread.is_alive() and self._loop is not None:
            return self._error
        with self._start_lock:
            if self._thread and self._thread.is_alive() and self._loop is not None:
                return self._error
            self._error = None
            self._ready.clear()
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            if not self._ready.wait(timeout=60):
                self._error = "Browser event loop failed to start"
            return self._error

    def _run_loop(self):
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        self._ready.set()
        try:
            loop.run_forever()
        finally:
            try:
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(
                        asyncio.gather(*pending, return_exceptions=True)
                    )
            except Exception:
                pass
            try:
                loop.close()
            except Exception:
                pass
            self._loop = None

    async def _close_active(self):
        """Close or disconnect the active session without closing user CDP tabs."""
        launched = self._launched
        ctx = self._context
        owns = self._owns_context
        self._launched = None
        self._context = None
        self._active_signature = None
        self._owns_context = True
        self.pages.clear()
        if launched is not None and callable(getattr(launched, "close", None)):
            try:
                await launched.close()
            except Exception:
                pass
            return
        if ctx is not None and owns and callable(getattr(ctx, "close", None)):
            try:
                await ctx.close()
            except Exception:
                pass

    async def _shutdown_async(self):
        async with self._get_ctx_lock():
            await self._close_active()
            pw = self._pw
            self._pw = None
            if pw is not None:
                stop_fn = getattr(pw, "stop", None)
                if callable(stop_fn):
                    try:
                        await stop_fn()
                    except Exception:
                        pass

    def close(self, timeout: float = 10.0) -> None:
        """Gracefully close browser context, Playwright driver, and loop thread."""
        with self._start_lock:
            thread = self._thread
            loop = self._loop
            if not (thread and thread.is_alive() and loop is not None and not loop.is_closed()):
                self._thread = None
                self._loop = None
                return
            try:
                fut = asyncio.run_coroutine_threadsafe(self._shutdown_async(), loop)
                try:
                    fut.result(timeout=timeout)
                except Exception:
                    fut.cancel()
            except Exception:
                pass
            try:
                loop.call_soon_threadsafe(loop.stop)
            except Exception:
                pass
            thread.join(timeout=min(5.0, max(1.0, timeout)))
            self._thread = None
            self._loop = None

    async def _launch(self):
        settings = self._pending_settings
        if settings is None:
            settings = _load_browser_settings(None)
        if self._pw is None:
            from playwright.async_api import async_playwright
            self._pw = await async_playwright().start()

        bs = _browser_session_mod()
        if bs is not None and hasattr(bs, "launch_context"):
            launched = await bs.launch_context(self._pw, settings)
            self._launched = launched
            self._context = launched.context
            self._owns_context = bool(getattr(launched, "owns_context", True))
            self.effective_engine = str(getattr(launched, "engine", settings.engine) or settings.engine)
            self.launch_info = dict(getattr(launched, "info", None) or {})
        else:
            # Hardened Chromium fallback (never Edge, no --enable-automation, no fixed viewport)
            self._launched = None
            self._context = await self._pw.chromium.launch_persistent_context(
                str(profile_dir()),
                headless=False,
                no_viewport=True,
                ignore_default_args=["--enable-automation"],
            )
            self._owns_context = True
            self.effective_engine = "chromium"
            self.launch_info = {
                "requested_engine": getattr(settings, "engine", "chromium"),
                "effective_engine": "chromium",
                "fallback_reason": "browser_session_unavailable",
            }
        self.active_settings = settings
        self._active_signature = _settings_signature(settings)
        if hasattr(self._context, "on"):
            self._context.on("close", self._on_context_closed)

    async def ensure_context(self, settings=None):
        """Return active browser context, relaunching if launch settings changed."""
        async with self._get_ctx_lock():
            if settings is not None:
                new_sig = _settings_signature(settings)
                if (
                    self._context is not None
                    and self._active_signature is not None
                    and new_sig != self._active_signature
                ):
                    await self._close_active()
                self._pending_settings = settings
            if self._context is None:
                try:
                    await self._launch()
                finally:
                    self._pending_settings = None
            return self._context

    def submit(self, coro_factory, timeout: float = 1800):
        """Run a coroutine on the browser thread and block for its result
        (called from the server thread)."""
        err = self.ensure_started()
        if err:
            raise RuntimeError(err)
        loop = self._loop
        if loop is None or loop.is_closed():
            raise RuntimeError("Browser event loop is not running")
        future = asyncio.run_coroutine_threadsafe(coro_factory(), loop)
        try:
            return future.result(timeout=timeout)
        except BaseException:
            future.cancel()
            raise


SESSION = _BrowserSession()


class _NullAsyncLock:
    async def __aenter__(self):
        return None

    async def __aexit__(self, *_args):
        return False


def _session_job_lock():
    lock_fn = getattr(SESSION, "job_lock", None)
    return lock_fn() if callable(lock_fn) else _NullAsyncLock()


# ---------------------------------------------------------------- page helpers

_SNAPSHOT_MAX_FILES = 100


def _prune_snapshots(snap_dir: Path, max_files: int = _SNAPSHOT_MAX_FILES) -> None:
    try:
        files = [p for p in snap_dir.iterdir() if p.is_file()]
        if len(files) <= max_files:
            return
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[max_files:]:
            try:
                old.unlink()
            except OSError:
                pass
    except OSError:
        pass


async def _snapshot(page, platform_id: str, step_key: str, lang="zh") -> str:
    """On failure, save a redacted page snapshot (screenshot + HTML) and return a
    note for the log."""
    try:
        snap_dir = app_home() / "snapshots"
        snap_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = snap_dir / f"{platform_id}-{step_key}-{stamp}"
        await page.screenshot(path=str(base) + ".png")
        html = await page.content()
        Path(str(base) + ".html").write_text(
            challenge.redact_html(html, max_chars=200_000), encoding="utf-8"
        )
        _prune_snapshots(snap_dir)
        return pick(lang, f"（页面快照：{base}.png / .html，照着它校准选择器）",
                    f" (page snapshot: {base}.png / .html; calibrate selectors from it)")
    except Exception as exc:
        return pick(lang, f"（快照保存失败：{exc}）",
                    f" (snapshot failed: {exc})")


async def _read_attr(loc, attr: str):
    fn = getattr(loc, "get_attribute", None)
    if fn is None:
        return None
    try:
        return await fn(attr, timeout=500)
    except TypeError:
        try:
            return await fn(attr)
        except Exception:
            return None
    except Exception:
        return None


async def _locator_labels(loc) -> list[str]:
    labels = []
    fn = getattr(loc, "inner_text", None)
    if fn is not None:
        try:
            val = await fn(timeout=500)
        except TypeError:
            try:
                val = await fn()
            except Exception:
                val = None
        except Exception:
            val = None
        if val and str(val).strip():
            labels.append(str(val).strip())
    for attr in ("aria-label", "value", "title"):
        val = await _read_attr(loc, attr)
        if val and str(val).strip():
            labels.append(str(val).strip())
    return labels


async def _is_safe_to_click(loc, *, allow_schedule_toggle: bool = False) -> bool:
    testid = await _read_attr(loc, "data-testid")
    if testid and str(testid).strip().lower() in _FORBIDDEN_TESTIDS:
        return False
    for lbl in await _locator_labels(loc):
        if is_publish_action_text(lbl, allow_schedule_toggle=allow_schedule_toggle):
            return False
    return True


def _selectors_for(platform, *keys: str) -> list[str]:
    """Return user selector overrides first, then built-in platform selectors."""
    custom = load_selector_overrides().get(platform.id, {})
    builtin = platform.selectors or {}
    out = []
    for source in (custom, builtin):
        for key in keys:
            vals = source.get(key) or []
            if isinstance(vals, str):
                vals = [vals]
            for sel in vals:
                s = str(sel).strip()
                if s and s not in out:
                    out.append(s)
    return out


async def _click_text(page, texts, timeout=3000, *, allow_schedule_toggle: bool = False) -> bool:
    for text in texts:
        if is_publish_action_text(text, allow_schedule_toggle=allow_schedule_toggle):
            continue
        try:
            group = page.get_by_text(text, exact=False)
            count_fn = getattr(group, "count", None)
            n = 1
            if callable(count_fn):
                try:
                    c = await count_fn()
                    if isinstance(c, int) and c > 0:
                        n = min(c, 5)
                except Exception:
                    n = 1
            if n == 1 or not hasattr(group, "nth"):
                candidates = [group.first]
            else:
                candidates = [group.nth(i) for i in range(n)]
            for loc in candidates:
                if not await _is_safe_to_click(
                        loc, allow_schedule_toggle=allow_schedule_toggle):
                    continue
                await loc.click(timeout=timeout)
                return True
        except Exception:
            continue
    return False


async def _click_first(page, selectors, timeout=3000, *,
                       allow_schedule_toggle: bool = False) -> bool:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if not await _is_safe_to_click(
                    loc, allow_schedule_toggle=allow_schedule_toggle):
                continue
            await loc.click(timeout=timeout)
            return True
        except Exception:
            continue
    return False


async def _fill_first(page, selectors, text, timeout=4000, *,
                      pacing_ctrl=None) -> bool:
    """Safely focus and fill the first matching input selector.

    ALWAYS checks `_is_safe_to_click(loc)` before clicking or filling.
    Uses `pacing_ctrl.type_text` when a PacingController is active.
    """
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if not await _is_safe_to_click(loc):
                continue
            if pacing_ctrl is not None:
                if await pacing_ctrl.type_text(page, loc, text, timeout=timeout):
                    return True
                continue
            await loc.click(timeout=timeout)
            await loc.fill(text, timeout=timeout)
            return True
        except Exception:
            try:
                loc = page.locator(sel).first
                if not await _is_safe_to_click(loc):
                    continue
                kb = getattr(page, "keyboard", None)
                if kb is None or not callable(getattr(kb, "insert_text", None)):
                    continue
                await loc.click(timeout=timeout)
                await kb.insert_text(text)
                return True
            except Exception:
                continue
    return False


async def _set_toggle_first(page, selectors, *, desired: bool = True,
                            timeout: int = 3000,
                            allow_schedule_toggle: bool = False) -> tuple[str | None, str]:
    """State-aware toggle setter: inspects aria-checked / checked / data-state /
    CSS classes BEFORE clicking so already-matching toggles are never inverted.

    Returns ("already" | "clicked" | None, matched_selector).
    """
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if not await _is_safe_to_click(
                loc, allow_schedule_toggle=allow_schedule_toggle
            ):
                continue
            current = await pacing.read_toggle_state(loc)
            if current is not None:
                if current == desired:
                    return "already", sel
                await loc.click(timeout=timeout)
                return "clicked", sel
            await loc.click(timeout=timeout)
            return "clicked", sel
        except Exception:
            continue
    return None, ""


async def _select_via_selectors(
    page,
    selectors,
    option_texts,
    *,
    timeout: int = 3000,
    pacing_ctrl=None,
    allow_direct_click: bool = False,
) -> bool:
    """Select an option using calibrated selectors without calling `.fill()` on
    non-input `<button>` / `<div>` / `<span>` elements."""
    options = [str(x) for x in option_texts if str(x).strip()]
    if not options:
        return False

    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if not await _is_safe_to_click(loc):
                continue
            ctrl_kind = await pacing.classify_control_kind(loc, sel)

            if ctrl_kind == "native_select":
                sel_fn = getattr(loc, "select_option", None)
                if callable(sel_fn):
                    for opt in options:
                        try:
                            await sel_fn(label=opt, timeout=timeout)
                            return True
                        except TypeError:
                            try:
                                await sel_fn(label=opt)
                                return True
                            except Exception:
                                pass
                        except Exception:
                            pass
                        try:
                            await sel_fn(value=opt, timeout=timeout)
                            return True
                        except TypeError:
                            try:
                                await sel_fn(value=opt)
                                return True
                            except Exception:
                                pass
                        except Exception:
                            pass
                continue

            if ctrl_kind == "text_input":
                if await _fill_first(page, [sel], options[0], timeout=timeout,
                                     pacing_ctrl=pacing_ctrl):
                    return True
                continue

            if ctrl_kind == "toggle":
                res, _ = await _set_toggle_first(page, [sel], desired=True, timeout=timeout)
                if res is not None:
                    return True
                continue

            # Non-input clickable (<button>, <div>, <span>, combobox, etc.):
            # NEVER call .fill() on it!
            labels = await _locator_labels(loc)
            await loc.click(timeout=timeout)
            # If the selector already pointed directly at the target option:
            if any(
                opt.lower() in lbl.lower()
                for opt in options
                for lbl in labels
            ):
                return True
            if pacing_ctrl is not None:
                await pacing_ctrl.pause(0.3, 0.7)
            else:
                await page.wait_for_timeout(600)
            if await _click_text(page, options, timeout=timeout):
                return True
            if allow_direct_click:
                haspopup = await _read_attr(loc, "aria-haspopup")
                role = (await _read_attr(loc, "role") or "").strip().lower()
                if not haspopup and role != "combobox":
                    return True
        except Exception:
            continue
    return False


async def _set_file(page, path: str, accept_hint: str = "", selectors=()) -> bool:
    """Set files on custom selectors first, then matching input[type=file]."""
    for sel in selectors:
        try:
            await page.locator(sel).first.set_input_files(path)
            return True
        except Exception:
            continue
    inputs = page.locator("input[type='file']")
    count = await inputs.count()
    fallback = None
    for i in range(count):
        loc = inputs.nth(i)
        accept = (await loc.get_attribute("accept")) or ""
        if accept_hint and accept_hint in accept:
            try:
                await loc.set_input_files(path)
                return True
            except Exception:
                continue
        if fallback is None:
            fallback = loc
    if fallback is not None:
        try:
            await fallback.set_input_files(path)
            return True
        except Exception:
            return False
    return False


STRONG_LOGIN_MARKERS = ("扫码登录", "请登录", "登录后", "Sign in to continue",
                        "Email or phone", "手机号登录", "验证码登录")


def classify_login(url: str, text: str, markers) -> bool | None:
    """True = probably signed out, False = looks signed in, None = page
    did not load, cannot tell.

    A strong sign-in marker (QR sign-in / "Sign in to continue" etc.)
    means signed out, and incidental "Upload / Create account" text on
    the page must not cancel it out (the YouTube sign-in page really
    does carry "Create account"). A near-empty body means the page did
    not render; report unknown honestly.
    """
    if any(k in url.lower() for k in ("login", "passport", "signin", "sign_in")):
        return True
    head = (text or "")[:4000]
    if any(m in head for m in STRONG_LOGIN_MARKERS):
        return True
    if len(head.strip()) < 30:
        return None
    if any(m in head for m in markers) and \
            not any(k in head for k in ("上传视频", "发布视频", "Upload video")):
        return True
    return False


async def _looks_logged_out(page, platform) -> bool:
    try:
        text = await page.inner_text("body", timeout=5000)
    except Exception:
        text = ""
    return classify_login(page.url, text, platform.login_markers) is True


class _ChallengeDetected(Exception):
    """Internal signal raised when upload polling hits a runtime challenge."""

    def __init__(self, hit: challenge.ChallengeHit):
        super().__init__(hit.kind)
        self.hit = hit


# ---------------------------------------------------------------- fill one platform

async def _fill_platform(
    page,
    platform,
    episode,
    meta,
    log,
    debug,
    lang="zh",
    steps_out=None,
    on_step=None,
    *,
    pacing_ctrl=None,
    card=None,
    auto_resume: bool = False,
    resume_poll_s: float = challenge.AUTO_RESUME_POLL_S,
    resume_timeout_s: float = challenge.AUTO_RESUME_TIMEOUT_S,
    resume_sleep=asyncio.sleep,
    resume_clock=time.monotonic,
    resume_rng=None,
):
    """Fill one platform in one page; return step results. Never publishes."""
    resolved = resolve_for_platform(meta, platform.id)
    results = steps_out if steps_out is not None else []
    with REGISTRY._lock:
        results.clear()

    pname = platform.localized_name(lang)
    resume_count = 0

    def record(step, status, note=""):
        label = localize_label(step.label, lang)
        entry = {"key": step.key, "label": label,
                 "label_zh": step.label_zh, "label_en": step.label_en,
                 "kind": step.kind, "status": status, "note": note}
        with REGISTRY._lock:
            results.append(entry)
        mark = {"done": "✓", "skip": "–", "fail": "✗"}[status]
        log(f"{mark} {label}" + (f" · {note}" if note else ""), pname)
        if on_step is not None:
            try:
                on_step(platform.id, entry)
            except Exception:
                pass

    async def handle_challenge(hit: challenge.ChallengeHit, remaining_steps) -> bool:
        """Stop automation on challenge hit.

        Returns True ONLY if C8 opt-in auto_resume is enabled, the challenge
        kind is eligible, resume_count < AUTO_RESUME_MAX, and read-only
        polling confirms the challenge cleared and form anchor appeared.
        Otherwise marks needs_human + skip remaining + cooldown and returns False.
        """
        nonlocal resume_count
        snap = await challenge.capture_redacted_snapshot(page, platform.id, hit.kind)
        hit.snapshot = snap
        await pacing.bring_page_to_front(page)

        if card is not None:
            with REGISTRY._lock:
                card["status_key"] = "needs_human"
                card["status"] = status_text("needs_human", lang)
                card["challenge"] = hit.to_card_dict()

        log(
            pick(
                lang,
                f"需要人工处理（{hit.kind}）：{hit.detail}",
                f"Needs human ({hit.kind}): {hit.detail}",
            ),
            pname,
        )

        if challenge.can_auto_resume(
            hit.kind, auto_resume=bool(auto_resume), resume_count=resume_count
        ):
            if card is not None:
                with REGISTRY._lock:
                    card["waiting"] = True
                    card["challenge"]["waiting"] = True
                    card["challenge"]["timeout_s"] = int(resume_timeout_s)
                    card["challenge"]["wait_started_at"] = (
                        datetime.now().astimezone().isoformat(timespec="seconds")
                    )
            log(
                pick(lang, AUTO_RESUME_WAIT_ZH, AUTO_RESUME_WAIT_EN),
                pname,
            )
            resumed = await challenge.wait_for_manual_verification(
                page,
                platform,
                lang=lang,
                poll_s=resume_poll_s,
                timeout_s=resume_timeout_s,
                sleep=resume_sleep,
                clock=resume_clock,
                rng=resume_rng,
            )
            if resumed:
                resume_count += 1
                if card is not None:
                    with REGISTRY._lock:
                        card["status_key"] = "running"
                        card["status"] = status_text("running", lang)
                        card.pop("waiting", None)
                        card.pop("challenge", None)
                log(
                    pick(
                        lang,
                        "手动验证完成，已自动继续填写 (resumed after manual verification)",
                        "Resumed after manual verification",
                    ),
                    pname,
                )
                return True
            # Timed out or hit a non-resumable challenge while waiting.
            if card is not None:
                with REGISTRY._lock:
                    card.pop("waiting", None)
                    if isinstance(card.get("challenge"), dict):
                        card["challenge"].pop("waiting", None)

        cooldown_until = challenge.record_cooldown(
            platform.id, hit.kind, detail=hit.detail
        )
        if card is not None:
            with REGISTRY._lock:
                card["status_key"] = "needs_human"
                card["status"] = status_text("needs_human", lang)
                card.pop("waiting", None)
                if isinstance(card.get("challenge"), dict):
                    card["challenge"].pop("waiting", None)
                card["cooldown_until"] = cooldown_until

        skip_note = pick(
            lang,
            f"需要人工处理（{hit.kind}），已暂停并切至前台（冷却至 {cooldown_until}）",
            f"Needs human ({hit.kind}); paused in front tab (cooldown until {cooldown_until})",
        )
        for rem_step in remaining_steps:
            record(rem_step, "skip", skip_note)
        return False

    log(pick(lang, f"打开上传页 {platform.upload_url}",
             f"Opening upload page {platform.upload_url}"), pname)
    await pacing.bring_page_to_front(page)
    try:
        await page.goto(platform.upload_url, wait_until="domcontentloaded", timeout=60000)
        if pacing_ctrl is not None:
            await pacing_ctrl.pause(1.5, 2.8)
        else:
            await page.wait_for_timeout(2500)
    except Exception as exc:
        for step in platform.steps:
            record(step, "fail", pick(lang, f"上传页打不开：{exc}",
                                      f"Could not open upload page: {exc}"))
        return results

    # Probe point (a): after page open / navigation
    hit = await challenge.detect(page, platform, lang=lang)
    if hit is not None:
        if not await handle_challenge(hit, platform.steps):
            return results

    critical_probe_kinds = set(CRITICAL_KINDS) | {"description"}

    async def probe_fn():
        return await challenge.detect(page, platform, lang=lang)

    steps = list(platform.steps)
    for idx, step in enumerate(steps):
        # Data-level pre-checks shared with readiness derivation: missing
        # fields/files skip/fail directly, without touching the page
        pre_status, pre_note = derive_step(platform, step, episode, resolved, lang=lang)
        if pre_status in ("skip", "fail"):
            record(step, pre_status, pre_note)
            continue

        # Probe point (c): before critical form fields
        if step.kind in critical_probe_kinds:
            hit = await challenge.detect(page, platform, lang=lang)
            if hit is not None:
                if not await handle_challenge(hit, steps[idx:]):
                    return results

        if pacing_ctrl is not None and idx > 0:
            await pacing_ctrl.before_step(page)

        retried_after_resume = False
        while True:
            try:
                ok, note = await _do_step(
                    page,
                    platform,
                    step,
                    episode,
                    resolved,
                    lang,
                    pacing_ctrl=pacing_ctrl,
                    probe_challenge=probe_fn if step.kind == "upload" else None,
                )
            except _ChallengeDetected as sig:
                # Probe point (b): challenge detected during upload-ready polling
                if not await handle_challenge(sig.hit, steps[idx:]):
                    return results
                # User resolved mid-upload challenge; file was already selected.
                fname = os.path.basename(episode.get("video") or "")
                ok = True
                note = pick(
                    lang,
                    f"已选择 {fname}（人工验证完成后继续）",
                    f"Selected {fname} (resumed after manual verification)",
                )
                break
            except Exception as exc:
                ok, note = False, pick(lang, f"填写出错：{exc}", f"Fill error: {exc}")

            if ok is False:
                # Probe point (d): before capturing failure snapshots
                hit = await challenge.detect(page, platform, lang=lang)
                if hit is not None:
                    if not await handle_challenge(hit, steps[idx:]):
                        return results
                    if not retried_after_resume:
                        retried_after_resume = True
                        continue
            break

        if ok is None:
            record(step, "skip", note or pick(
                lang, "需在平台页面手动完成",
                "Do this manually on the upload page"))
        elif ok:
            record(step, "done", note or pre_note)
        else:
            snap = await _snapshot(page, platform.id, step.key, lang) if debug else ""
            record(step, "fail", (note or pick(
                lang, "页面上没找到对应控件",
                "No matching control on the page")) + snap)
    return results


GENERIC_KINDS = {"opt_text", "opt_select", "opt_toggle", "opt_chips",
                 "reminder", "poll", "thread", "yt_chapters"}


def _topic_format_for(platform) -> str:
    fmt = getattr(platform, "topic_format", None)
    if fmt and "{tag}" in str(fmt):
        return str(fmt)
    if getattr(platform, "id", "") == "weibo":
        return "#{tag}#"
    return " #{tag}"


def _privacy_labels_for(platform) -> list[str]:
    labels = getattr(platform, "privacy_labels", None)
    if labels:
        return [str(x) for x in labels if str(x).strip()]
    return list(_PLATFORM_DEFAULT_PRIVACY_LABELS.get(
        getattr(platform, "id", ""), _DEFAULT_PRIVACY_LABELS
    ))


async def _do_generic_step(page, platform, step, meta, lang="zh", *,
                           pacing_ctrl=None):
    """Best-effort fill for a generic optional step -> (True/None, note).

    Only selectors declared in platform.selectors[step.key] (plus user
    overrides in selectors.json) are used: with a selector, try to
    fill/click and report done only on success; without a selector or a
    matching control, always return None (skipped) asking for manual
    completion, never a fake success. Fill only, never publish.
    """
    kind, key = step.kind, step.key
    selectors = _selectors_for(platform, key)
    value = meta.get(key)

    if kind == "reminder":
        return None, pick(lang, "需在平台页面手动完成",
                          "Do this manually on the upload page")
    if kind == "yt_chapters":
        return None, pick(
            lang, "章节时间戳已在说明中，发布后检查章节是否生效；未生效需在平台页面手动完成",
            "Chapter timestamps are in the description; check after "
            "publishing that chapters took effect, otherwise add them manually")
    if kind == "thread":
        body = (meta.get("description") or "").strip() or \
            (meta.get("title") or "").strip()
        try:
            limit = int(meta.get("x_char_limit") or 280)
        except (TypeError, ValueError):
            limit = 280
        if limit and len(body) > limit:
            n = -(-len(body) // limit)
            return None, pick(
                lang, f"正文超限需拆为 {n} 条，需在平台页面手动完成",
                f"Text is over the limit and needs {n} posts; do this manually on the upload page")
        return True, pick(lang, "正文未超限，无需拆分",
                          "Text is within the limit, no split needed")

    manual = pick(lang, f"已设置「{step.label}」，需在平台页面手动完成",
                  f"“{localize_label(step.label, lang)}” is set; "
                  f"do this manually on the upload page")
    if not selectors:
        return None, manual

    if kind == "opt_text":
        if await _fill_first(page, selectors, str(value or ""),
                             pacing_ctrl=pacing_ctrl):
            return True, str(value)
        return None, manual + pick(lang, "（页面上没找到对应输入框）", " (no matching input on the page)")

    if kind == "opt_select":
        text = str(value or "")
        if await _select_via_selectors(
            page, selectors, [text], pacing_ctrl=pacing_ctrl
        ):
            return True, text
        return None, manual + pick(lang, "（页面上没找到对应选项）", " (no matching option on the page)")

    if kind == "opt_toggle":
        desired = bool(value) if isinstance(value, bool) else (
            str(value).strip().lower() not in ("false", "0", "no", "off", "否", "关闭")
        )
        outcome, _ = await _set_toggle_first(page, selectors, desired=desired)
        if outcome == "already":
            return True, pick(
                lang,
                "已处于目标状态（未重复点击）",
                "Already in desired state (not clicked again)",
            )
        if outcome == "clicked":
            return True, pick(lang, "已开启（检查开关状态）",
                              "On (check the switch state)")
        return None, manual + pick(lang, "（页面上没找到对应开关）", " (no matching switch on the page)")

    if kind in ("opt_chips", "poll"):
        items = value if isinstance(value, (list, tuple)) else [value]
        items = [str(x) for x in items if str(x).strip()]
        for selector in selectors:
            try:
                loc = page.locator(selector).first
                if not await _is_safe_to_click(loc):
                    continue
                await loc.click(timeout=3000)
                for item in items:
                    await page.keyboard.insert_text(item)
                    await page.keyboard.press("Enter")
                    if pacing_ctrl is not None:
                        await pacing_ctrl.pause(0.2, 0.5)
                    else:
                        await page.wait_for_timeout(300)
                return True, pick(lang, "、".join(items) + "（检查已添加）",
                                  ", ".join(items) + " (check they were added)")
            except Exception:
                continue
        return None, manual + pick(lang, "（页面上没找到对应输入框）", " (no matching input on the page)")

    return None, manual


async def _do_step(page, platform, step, episode, meta, lang="zh", *,
                   pacing_ctrl=None, probe_challenge=None):
    """Actually fill one step on the page -> (success?, note).

    True = filled, False = failed, None = skipped, needs manual
    completion (generic optional steps). A missing control returns
    (False, reason); generic steps return (None, reason).
    """
    kind = step.kind

    if kind in GENERIC_KINDS:
        return await _do_generic_step(
            page, platform, step, meta, lang, pacing_ctrl=pacing_ctrl
        )

    if kind == "upload":
        upload_sels = _selectors_for(platform, "upload")
        selected = await _set_file(page, episode["video"], "video", upload_sels)
        if not selected:
            # Some platforms only show the file input after an upload click
            await _click_text(page, ["上传视频", "选择视频", "Upload video", "Select video"])
            if pacing_ctrl is not None:
                await pacing_ctrl.pause(0.8, 1.6)
            else:
                await page.wait_for_timeout(1500)
            selected = await _set_file(page, episode["video"], "video", upload_sels)
        if not selected:
            return False, pick(lang, "没找到视频文件选择框（input[type=file]）",
                               "No video file input found (input[type=file])")

        fname = os.path.basename(episode["video"])
        # Poll upload readiness driven by C6 `platform.upload_ready`
        # (NEVER calls wait_for_load_state("networkidle")).
        poll_kwargs: dict[str, Any] = {
            "profile": pacing_ctrl.profile if pacing_ctrl is not None else "safe",
            "probe_challenge": probe_challenge,
        }
        if pacing_ctrl is not None:
            poll_kwargs["sleep"] = pacing_ctrl._sleep
            poll_kwargs["clock"] = pacing_ctrl._clock
        elif not callable(getattr(page, "inner_text", None)) and not getattr(page, "url", ""):
            # Bare fake page without inner_text/url in standalone unit tests:
            # run a single readiness/challenge check without hanging.
            poll_kwargs["timeout"] = 0.0
        poll_res = await pacing.wait_for_upload_ready(page, platform, **poll_kwargs)
        if poll_res.status == "challenge" and poll_res.challenge is not None:
            raise _ChallengeDetected(poll_res.challenge)
        if poll_res.status == "error":
            return False, pick(
                lang,
                f"视频上传出错（{poll_res.detail}），请检查视频规格或手动重试",
                f"Video upload error ({poll_res.detail}); check file specs or retry manually",
            )
        if poll_res.status == "ready":
            return True, pick(
                lang,
                f"已选择 {fname}，上传就绪",
                f"Selected {fname}; upload ready",
            )
        return True, pick(
            lang, f"已选择 {fname}，等待平台处理中",
            f"Selected {fname}; waiting for the platform to process it")

    if kind in ("title", "short_title"):
        text = (meta.get("short_title") or meta.get("title")) if kind == "short_title" \
            else meta.get("title")
        selectors = _selectors_for(platform, kind, "title") + \
            ["input[placeholder*='标题']", "input[placeholder*='Title']",
             "textarea[placeholder*='标题']"]
        if await _fill_first(page, selectors, text or "", pacing_ctrl=pacing_ctrl):
            return True, ""
        return False, pick(lang, "没找到标题输入框", "No title input found")

    if kind in ("description", "body"):
        text = (meta.get("description") or "").strip() or (meta.get("title") or "")
        selectors = _selectors_for(platform, kind, "description", "body") + \
            ["div[contenteditable]", "textarea"]
        if await _fill_first(page, selectors, text, pacing_ctrl=pacing_ctrl):
            return True, ""
        return False, pick(lang, "没找到简介/正文输入框",
                           "No description/text input found")

    if kind in ("tags", "topics"):
        tags = meta.get("tags") or []
        if kind == "topics":
            topic_fmt = _topic_format_for(platform)
            selectors = _selectors_for(platform, "topics", "body", "description") + \
                ["div[contenteditable]", "textarea"]
            for selector in selectors:
                try:
                    loc = page.locator(selector).first
                    if not await _is_safe_to_click(loc):
                        continue
                    await loc.click(timeout=3000)
                    formatted_tags = []
                    for tag in tags:
                        clean_tag = str(tag).strip().strip("#")
                        if not clean_tag:
                            continue
                        rendered = topic_fmt.format(tag=clean_tag)
                        formatted_tags.append(rendered.strip())
                        await page.keyboard.insert_text(rendered)
                        if pacing_ctrl is not None:
                            await pacing_ctrl.pause(0.45, 0.9)
                        else:
                            await page.wait_for_timeout(600)
                        await page.keyboard.press("Enter")
                    return True, pick(
                        lang, "、".join(formatted_tags) + "（检查话题已挂上）",
                        ", ".join(formatted_tags) + " (check topics attached)")
                except Exception:
                    continue
            return False, pick(lang, "没找到可输入话题的正文框",
                               "No text box found for topics")
        selectors = _selectors_for(platform, "tags") + \
            ["input[placeholder*='标签']", "input[placeholder*='tag']"]
        for selector in selectors:
            try:
                loc = page.locator(selector).first
                if not await _is_safe_to_click(loc):
                    continue
                await loc.click(timeout=3000)
                for tag in tags:
                    await page.keyboard.insert_text(str(tag))
                    await page.keyboard.press("Enter")
                    if pacing_ctrl is not None:
                        await pacing_ctrl.pause(0.2, 0.45)
                    else:
                        await page.wait_for_timeout(300)
                return True, pick(lang, "、".join(tags), ", ".join(tags))
            except Exception:
                continue
        return False, pick(lang, "没找到标签输入框", "No tags input found")

    if kind == "cover":
        covers = episode.get("covers") or {}
        done, missing = [], []
        for ratio in step.ratios:
            path = covers.get(ratio)
            if not path:
                missing.append(ratio)
                continue
            await _click_text(page, ["编辑封面", "上传封面", "更换封面", "自定义封面",
                                     "Upload thumbnail", "封面"], timeout=2000)
            if pacing_ctrl is not None:
                await pacing_ctrl.pause(0.5, 1.0)
            else:
                await page.wait_for_timeout(800)
            if await _set_file(page, path, "image", _selectors_for(platform, "cover")):
                done.append(ratio.replace("x", ":"))
                if pacing_ctrl is not None:
                    await pacing_ctrl.pause(0.8, 1.5)
                else:
                    await page.wait_for_timeout(1200)
                await _click_text(page, ["确定", "完成", "保存", "Done", "Save"], timeout=2000)
            else:
                missing.append(ratio)
        if done and not missing:
            return True, pick(lang, f"已传 {'、'.join(done)}（检查裁剪）",
                              f"Uploaded {', '.join(done)}; check cropping")
        if done:
            return True, pick(
                lang, f"已传 {'、'.join(done)}；{'、'.join(missing)} 没传上，请手动补",
                f"Uploaded {', '.join(done)}; {', '.join(missing)} did not upload, add manually")
        return False, pick(lang, "没找到封面上传入口",
                           "No cover upload entry found")

    if kind == "type":
        sels = _selectors_for(platform, "type")
        if sels and await _select_via_selectors(
            page, sels, [meta["type"]], pacing_ctrl=pacing_ctrl,
            allow_direct_click=True,
        ):
            return True, localize_label(meta["type"], lang)
        if await _click_text(page, [meta["type"]]):
            return True, localize_label(meta["type"], lang)
        return False, pick(
            lang, f"页面上没找到「{meta['type']}」选项（新版投稿页可能已去掉类型）",
            f"No “{localize_label(meta['type'], lang)}” option on the page "
            f"(the new upload page may have dropped type)")

    if kind == "category":
        sels = _selectors_for(platform, "category")
        if sels and await _select_via_selectors(
            page, sels, [meta["category"]], pacing_ctrl=pacing_ctrl
        ):
            return True, localize_label(meta["category"], lang)
        if await _click_text(page, ["分区", "分类", "Category"]):
            if pacing_ctrl is not None:
                await pacing_ctrl.pause(0.5, 1.0)
            else:
                await page.wait_for_timeout(800)
            if await _click_text(page, [meta["category"]]):
                return True, localize_label(meta["category"], lang)
        return False, pick(
            lang, f"没能选上分区「{meta['category']}」，请手动选",
            f"Could not select category “{localize_label(meta['category'], lang)}”; select it manually")

    if kind == "decl_ai":
        decl = meta.get("declarations") or {}
        if not decl.get("ai_generated"):
            return True, pick(lang, "未设置 AI 声明（可选），保留平台默认",
                              "AI declaration not set (optional); keeping platform default")
        sels = _selectors_for(platform, "decl_ai")
        if sels:
            outcome, _ = await _set_toggle_first(page, sels, desired=True)
            if outcome is not None:
                return True, pick(lang, "已标注 AI 生成",
                                  "AI-generated content declared")
        if await _click_text(page, [
            "内容由AI生成", "含有AI生成内容", "AI 生成", "人工智能生成",
            "含 AI", "AI-generated", "Altered content",
        ]):
            return True, pick(lang, "已标注 AI 生成",
                              "AI-generated content declared")
        return False, pick(lang, "没找到 AI 生成声明选项，请手动标注",
                           "No AI declaration option found; declare it manually")

    if kind == "decl_original":
        sels = _selectors_for(platform, "decl_original")
        if sels:
            outcome, _ = await _set_toggle_first(page, sels, desired=True)
            if outcome is not None:
                return True, pick(lang, "已声明原创", "Declared original")
        if await _click_text(page, ["原创", "声明原创", "自制"]):
            return True, pick(lang, "已声明原创", "Declared original")
        return False, pick(lang, "没找到原创声明开关，请手动勾选",
                           "No original-declaration switch found; check it manually")

    if kind == "save_permission":
        sels = _selectors_for(platform, "save_permission")
        if sels and await _select_via_selectors(
            page, sels, [meta["save_permission"]], pacing_ctrl=pacing_ctrl
        ):
            return True, localize_label(meta["save_permission"], lang)
        if await _click_text(page, ["保存权限", "允许保存", "不允许保存"]):
            if pacing_ctrl is not None:
                await pacing_ctrl.pause(0.4, 0.8)
            else:
                await page.wait_for_timeout(600)
            if await _click_text(page, [meta["save_permission"]]):
                return True, localize_label(meta["save_permission"], lang)
        return False, pick(lang, "没找到保存权限设置，保留平台默认",
                           "No save-permission setting found; keeping platform default")

    if kind == "chapters":
        sels = _selectors_for(platform, "chapters")
        if sels and await _click_first(page, sels):
            return True, pick(lang, "已点「智能生成」",
                              "Clicked “Auto-generate”")
        if await _click_text(page, ["智能生成", "生成章节"]):
            return True, pick(lang, "已点「智能生成」",
                              "Clicked “Auto-generate”")
        return False, pick(lang, "无「智能生成」入口",
                           "No “Auto-generate” entry")

    if kind == "privacy":
        candidates = _PRIVACY_CANDIDATES.get(meta["privacy"], [meta["privacy"]])
        sels = _selectors_for(platform, "privacy")
        if sels and await _select_via_selectors(
            page, sels, candidates, pacing_ctrl=pacing_ctrl
        ):
            return True, localize_label(meta["privacy"], lang)
        trigger_labels = _privacy_labels_for(platform)
        if await _click_text(page, trigger_labels):
            if pacing_ctrl is not None:
                await pacing_ctrl.pause(0.4, 0.8)
            else:
                await page.wait_for_timeout(600)
            if await _click_text(page, candidates):
                return True, localize_label(meta["privacy"], lang)
        return False, pick(lang, "没找到隐私，保留平台默认",
                           "No privacy setting found; keeping platform default")

    if kind == "schedule":
        sched_sels = _selectors_for(platform, "schedule")
        input_only_sels = _selectors_for(platform, "schedule_input")
        toggle_opened = False
        direct_input_sels: list[str] = list(input_only_sels)

        # Check calibrated schedule selectors first (with strict safety gate)
        for sel in sched_sels:
            try:
                loc = page.locator(sel).first
                if not await _is_safe_to_click(loc, allow_schedule_toggle=True):
                    continue
                ctrl_kind = await pacing.classify_control_kind(loc, sel)
                if ctrl_kind == "text_input":
                    if sel not in direct_input_sels:
                        direct_input_sels.append(sel)
                    toggle_opened = True
                    continue
                state = await pacing.read_toggle_state(loc)
                if state is True:
                    toggle_opened = True
                    break
                await loc.click(timeout=3000)
                toggle_opened = True
                break
            except Exception:
                continue

        if not toggle_opened:
            toggle_opened = await _click_text(
                page, ["定时发布", "定时", "Schedule"], allow_schedule_toggle=True
            )

        if toggle_opened:
            if pacing_ctrl is not None:
                await pacing_ctrl.pause(0.5, 1.0)
            else:
                await page.wait_for_timeout(800)
            raw = str(meta.get("schedule") or "")
            m = re.search(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})", raw)
            if m:
                dt_val = f"{m.group(1)}T{m.group(2)}"
                fallback_inputs = (
                    "input[type='datetime-local']",
                    "input[placeholder*='日期']",
                    "input[placeholder*='时间']",
                )
                all_inputs = list(direct_input_sels)
                for s in fallback_inputs:
                    if s not in all_inputs:
                        all_inputs.append(s)
                for selector in all_inputs:
                    try:
                        loc = page.locator(selector).first
                        # Never fill/click a confirm-schedule or publish button!
                        if not await _is_safe_to_click(
                            loc, allow_schedule_toggle=False
                        ):
                            continue
                        ctrl_kind = await pacing.classify_control_kind(loc, selector)
                        if ctrl_kind != "text_input":
                            continue
                        await loc.fill(dt_val, timeout=2500)
                        return True, pick(
                            lang, f"定时 {m.group(1)} {m.group(2)}（检查）",
                            f"Scheduled {m.group(1)} {m.group(2)} (check)")
                    except Exception:
                        continue
            return False, pick(
                lang, "已打开定时开关，但日期时间没填上，请手动选时间",
                "Schedule switch is on but the date/time did not fill; pick it manually")
        return False, pick(lang, "没找到定时发布开关，请手动设置",
                           "No schedule switch found; set it manually")

    return False, pick(lang, f"未知步骤 {kind}", f"Unknown step {kind}")


# ---------------------------------------------------------------- public entry points (server thread, blocking)

def _record_browser_info(run: dict, settings, log, lang: str) -> None:
    eff = SESSION.effective_engine
    info = dict(SESSION.launch_info or {})
    req = str(getattr(settings, "engine", eff) or eff)
    reason = str(info.get("fallback_reason") or "")
    with REGISTRY._lock:
        run["browser_info"] = {
            **info,
            "requested_engine": req,
            "effective_engine": eff,
            "identity": getattr(settings, "identity", "passthrough"),
            "pacing": getattr(settings, "pacing", "safe"),
            "fallback_reason": reason,
        }
    if reason and eff != req:
        log(pick(
            lang,
            f"浏览器引擎：{eff}（从 {req} 回退：{reason}）",
            f"Browser engine: {eff} (fallback from {req}: {reason})",
        ))
    else:
        log(pick(
            lang,
            f"浏览器引擎：{eff}（节流模式：{getattr(settings, 'pacing', 'safe')}）",
            f"Browser engine: {eff} (pacing: {getattr(settings, 'pacing', 'safe')})",
        ))


def run_real_fill(run: dict, root, episode: dict,
                  on_progress=None, meta_override=None) -> None:
    """Fill platforms with browser-session settings, pacing concurrency cap,
    and runtime challenge circuit-breaker. Pages stay open afterwards."""
    from .engine import _finish_run
    lang = run.get("lang") or "zh"
    log = make_log(run)

    def _emit_progress(done_val, total_val, message):
        if on_progress is None:
            return
        try:
            on_progress(done_val, total_val, message)
        except Exception:
            pass

    ok, message = playwright_status(lang)
    if not ok:
        log(message)
        with REGISTRY._lock:
            for card in run["platforms"]:
                card["status_key"] = "failed"
                card["status"] = status_text("failed", lang)
                card["steps"] = [{"key": "env",
                                  "label": pick(lang, "环境", "Environment"),
                                  "kind": "env", "status": "fail", "note": message}]
            run["error"] = message
            run["status"] = "error"
            run["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        _emit_progress(1, 1, message)
        return
    meta = meta_override if meta_override is not None else load_meta(episode["path"], lang)
    settings = _load_browser_settings(run.get("browser"))
    profile = pacing.get_profile(getattr(settings, "pacing", "safe"))
    max_conc = pacing.effective_concurrency(
        profile, requested_parallel=bool(run.get("parallel", True))
    )
    auto_resume = bool(getattr(settings, "auto_resume", False))

    log(pick(lang, "填写中，不点击发布。",
             "Filling; Publish is never clicked."))

    prog_lock = threading.Lock()
    done_units = [0]
    total_units = max(1, sum(len(PLATFORMS[c["id"]].steps)
                             for c in run["platforms"] if c["id"] in PLATFORMS))

    def on_step(pid, entry):
        if on_progress is None:
            return
        pname = PLATFORMS[pid].localized_name(lang) if pid in PLATFORMS else pid
        with prog_lock:
            done_units[0] += 1
            cur = done_units[0]
        _emit_progress(cur, total_units,
                       f"{pname}: {entry.get('label', entry.get('key', ''))} ({entry.get('status', '')})")

    async def job():
        async with _session_job_lock():
            ctx = await SESSION.ensure_context(settings)
            _record_browser_info(run, settings, log, lang)

            controller = pacing.PacingController(
                profile=profile,
                engine=SESSION.effective_engine,
                humanize=bool(getattr(settings, "humanize", True)),
            )
            sem = asyncio.Semaphore(max_conc)

            async def one(card):
                platform = PLATFORMS[card["id"]]
                async with sem:
                    try:
                        page = SESSION.pages.get(card["id"])
                        if page is None or page.is_closed():
                            page = await ctx.new_page()
                            SESSION.pages[card["id"]] = page
                        await controller.before_platform(platform.id, page)
                        steps = card.setdefault("steps", [])
                        try:
                            await _fill_platform(
                                page,
                                platform,
                                episode,
                                meta,
                                log,
                                run["debug"],
                                lang,
                                steps_out=steps,
                                on_step=on_step,
                                pacing_ctrl=controller,
                                card=card,
                                auto_resume=auto_resume,
                            )
                        finally:
                            controller.mark_platform_done(platform.id)

                        if card.get("status_key") == "needs_human":
                            with REGISTRY._lock:
                                card["status"] = status_text("needs_human", lang)
                            log(pick(
                                lang,
                                f"已暂停：{card['status']}。请在前台浏览器标签页处理后重试。",
                                f"Paused: {card['status']}. Handle it in the front tab, then retry.",
                            ), platform.localized_name(lang))
                            return

                        critical = any(s["status"] == "fail" and s["kind"] in CRITICAL_KINDS
                                       for s in card["steps"])
                        with REGISTRY._lock:
                            card["status_key"] = "failed" if critical else "pending"
                            card["status"] = status_text(card["status_key"], lang)
                        log(pick(lang,
                                 f"完成：{card['status']}。页面保持打开，检查无误后请你自己点发布。",
                                 f"Done: {card['status']}. The page stays open; "
                                 f"click Publish yourself after checking."),
                            platform.localized_name(lang))
                    except Exception as exc:
                        err_note = pick(lang, f"填写异常：{exc}", f"Fill error: {exc}")
                        log(err_note, platform.localized_name(lang))
                        with REGISTRY._lock:
                            card.setdefault("steps", []).append({
                                "key": "error",
                                "label": pick(lang, "异常", "Error"),
                                "kind": "env",
                                "status": "fail",
                                "note": err_note,
                            })
                            card["status_key"] = "failed"
                            card["status"] = status_text("failed", lang)

            if max_conc > 1:
                await asyncio.gather(*(one(c) for c in run["platforms"]),
                                     return_exceptions=True)
            else:
                for card in run["platforms"]:
                    await one(card)

    try:
        SESSION.submit(job)
    except Exception as exc:
        err_msg = pick(lang, f"启动失败：{exc}", f"Failed to start: {exc}")
        log(err_msg)
        with REGISTRY._lock:
            for card in run["platforms"]:
                if card.get("status_key") == "running":
                    card["status_key"] = "failed"
                    card["status"] = status_text("failed", lang)
                    card.setdefault("steps", []).append({
                        "key": "launch",
                        "label": pick(lang, "启动浏览器", "Browser launch"),
                        "kind": "env",
                        "status": "fail",
                        "note": err_msg,
                    })
            run["error"] = err_msg
            run["status"] = "error"
            run["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        _emit_progress(max(done_units[0] + 1, total_units), total_units, err_msg)
        return
    _finish_run(run, root)


def retry_platform_real(run: dict, root, episode: dict, platform_id: str,
                        meta_override=None, *,
                        ignore_cooldown: bool = False) -> None:
    """Retry filling one platform.

    Refuses while a per-platform `cooldown_until` is still active unless the
    cooldown has expired or the caller explicitly passes `ignore_cooldown=True`.
    """
    lang = run.get("lang") or "zh"
    log = make_log(run)
    cards = [c for c in run["platforms"] if c["id"] == platform_id]
    primary_card = cards[0] if cards else None

    if not ignore_cooldown:
        active = challenge.get_active_cooldown(platform_id, card=primary_card)
        if active is not None:
            rem = active["remaining_seconds"]
            until = active["cooldown_until"]
            msg = pick(
                lang,
                f"平台处于风控冷却期（剩余 {rem} 秒，至 {until}），已拒绝重试；请等待冷却结束后再试",
                f"Platform is in cooldown ({rem}s remaining until {until}); retry refused until cooldown expires",
            )
            pname = PLATFORMS[platform_id].localized_name(lang) if platform_id in PLATFORMS else platform_id
            log(msg, pname)
            with REGISTRY._lock:
                for card in cards:
                    card["status_key"] = "needs_human"
                    card["status"] = status_text("needs_human", lang)
                    card["cooldown_until"] = until
                    card["retry_refused"] = {
                        "reason": "cooldown_active",
                        "cooldown_until": until,
                        "remaining_seconds": rem,
                        "message": msg,
                    }
                run["error"] = msg
                run["status"] = "error"
                run["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            return

    with REGISTRY._lock:
        sub = dict(run)
        sub["platforms"] = cards
        sub.pop("error", None)
        run.pop("error", None)
        for card in sub["platforms"]:
            card["status_key"] = "running"
            card["status"] = status_text("running", lang)
            card["steps"] = []
            card.pop("retry_refused", None)
            card.pop("challenge", None)
            card.pop("waiting", None)
            card.pop("cooldown_until", None)
    run_real_fill(sub, root, episode, meta_override=meta_override)
    with REGISTRY._lock:
        run["status"] = sub["status"]
        run["finished_at"] = sub.get("finished_at")
        if sub.get("error"):
            run["error"] = sub["error"]
        else:
            run.pop("error", None)
        if "browser_info" in sub:
            run["browser_info"] = sub["browser_info"]


def check_login(run: dict, platform_ids, on_progress=None) -> None:
    """Open each upload page and heuristically judge sign-in state."""
    lang = run.get("lang") or "zh"
    log = make_log(run)

    def _emit_progress(done_val, total_val, message):
        if on_progress is None:
            return
        try:
            on_progress(done_val, total_val, message)
        except Exception:
            pass

    ok, message = playwright_status(lang)
    if not ok:
        log(message)
        with REGISTRY._lock:
            run["login_results"] = {pid: {"logged_in": None, "note": message}
                                    for pid in platform_ids}
            run["error"] = message
            run["status"] = "error"
            run["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        _emit_progress(1, 1, message)
        return

    settings = _load_browser_settings(run.get("browser"))
    total = max(1, len(platform_ids))

    async def job():
        async with _session_job_lock():
            ctx = await SESSION.ensure_context(settings)
            _record_browser_info(run, settings, log, lang)
            for idx, pid in enumerate(platform_ids, start=1):
                platform = PLATFORMS[pid]
                page = SESSION.pages.get(pid)
                if page is None or page.is_closed():
                    page = await ctx.new_page()
                    SESSION.pages[pid] = page
                await pacing.bring_page_to_front(page)
                try:
                    await page.goto(platform.upload_url,
                                    wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    try:
                        text = await page.inner_text("body", timeout=5000)
                    except Exception:
                        text = ""
                    verdict = classify_login(page.url, text, platform.login_markers)
                    hit = await challenge.detect(page, platform, lang=lang)
                    notes = {True: pick(lang, "疑似未登录：请在打开的浏览器里扫码/登录",
                                        "Probably signed out: sign in in the opened browser"),
                             False: pick(lang, "看起来已登录（启发式判断，以页面实际为准）",
                                         "Looks signed in (heuristic; trust the page itself)"),
                             None: pick(lang, "登录状态未知", "Sign-in state unknown")}
                    entry = {
                        "logged_in": None if verdict is None else not verdict,
                        "note": notes[verdict],
                        "url": challenge.redact_url(page.url),
                    }
                    if hit is not None and hit.kind != "login_wall":
                        entry["challenge"] = hit.kind
                        entry["note"] = f"{entry['note']} ({hit.detail})"
                    with REGISTRY._lock:
                        run["login_results"][pid] = entry
                    log(entry["note"], platform.localized_name(lang))
                    _emit_progress(idx, total,
                                   f"{platform.localized_name(lang)}: {entry['note']}")
                except Exception as exc:
                    note = pick(lang, f"页面打不开：{exc}",
                                f"Could not open page: {exc}")
                    with REGISTRY._lock:
                        run["login_results"][pid] = {"logged_in": None, "note": note}
                    log(note, platform.localized_name(lang))
                    _emit_progress(idx, total,
                                   f"{platform.localized_name(lang)}: {note}")

    try:
        SESSION.submit(job)
        with REGISTRY._lock:
            run["status"] = "done"
            run["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    except Exception as exc:
        err_msg = pick(lang, f"启动失败：{exc}", f"Failed to start: {exc}")
        log(err_msg)
        with REGISTRY._lock:
            results = run.setdefault("login_results", {})
            for pid in platform_ids:
                results.setdefault(pid, {"logged_in": None, "note": err_msg})
            run["error"] = err_msg
            run["status"] = "error"
            run["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        _emit_progress(total, total, err_msg)


def bring_to_front(platform_id: str, lang="zh") -> dict:
    """View: bring that platform's tab to the front (thread-safe on browser loop)."""
    if not SESSION.is_running():
        return {"ok": False, "message": pick(lang, "页面未打开",
                                             "Page is not open")}

    async def job():
        page = SESSION.pages.get(platform_id)
        if page is None or (callable(getattr(page, "is_closed", None)) and page.is_closed()):
            SESSION.pages.pop(platform_id, None)
            return None
        await page.bring_to_front()
        return page.url

    try:
        url = SESSION.submit(job, timeout=30)
        if url is None:
            return {"ok": False, "message": pick(lang, "页面未打开",
                                                 "Page is not open")}
        name = PLATFORMS[platform_id].localized_name(lang)
        return {"ok": True,
                "message": pick(lang, f"已切到{name}标签页",
                                f"Switched to the {name} tab"),
                "url": url}
    except Exception as exc:
        return {"ok": False,
                "message": pick(lang, f"切换标签页失败：{exc}",
                                f"Could not switch tab: {exc}")}
