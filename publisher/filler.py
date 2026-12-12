"""Fill engine (Playwright, optional dependency).

Honest note: this layer is best-effort. Platform upload pages change
their DOM often, so selectors need a first calibration on your own
machine, signed in to your own account. Steps that cannot be filled are
reported as skipped/failed with a reason, and the debug log keeps a page
snapshot path (screenshot + HTML excerpt) so you can fix the selectors
in platforms.py from the snapshot.

Hard rules:
- Fill only; never click the final publish button (click_text has a
  publish-wording blacklist).
- You sign in yourself in the opened browser (QR/OAuth); the tool stores
  no passwords or cookies, login state lives only in the Playwright
  persistent profile directory.
- One step failing does not sink the whole platform; a missing element
  is reported as skipped/failed, never as a fake success.
"""
from __future__ import annotations

import asyncio
import os
import re
import threading
from datetime import datetime
from pathlib import Path

from .engine import app_home, make_log, profile_dir
from .i18n import localize_label, pick, status_text
from .metadata import load_meta, resolve_for_platform
from .platforms import CRITICAL_KINDS, PLATFORMS, derive_step

# Wording that is never clicked (exact match; the schedule toggle is exempt)
NEVER_CLICK = {"发布", "立即发布", "立即投稿", "投稿", "提交", "确认发布",
               "Post", "Publish", "Tweet", "Share", "分享"}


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


class _BrowserSession:
    """Resident browser session: pages stay open after filling so you can
    review and click publish yourself."""

    def __init__(self):
        self._loop = None
        self._thread = None
        self._context = None
        self.pages = {}          # platform_id -> page
        self._ready = threading.Event()
        self._error = None

    def ensure_started(self):
        if self._thread and self._thread.is_alive():
            return self._error
        self._ready.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=60)
        return self._error

    def _run_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._launch())
        except Exception as exc:  # launch failures must reach the caller too
            self._error = f"Browser failed to start / 浏览器启动失败：{exc}"
        self._ready.set()
        if not self._error:
            self._loop.run_forever()

    async def _launch(self):
        from playwright.async_api import async_playwright
        pw = await async_playwright().start()
        self._context = await pw.chromium.launch_persistent_context(
            str(profile_dir()), headless=False,
            viewport={"width": 1280, "height": 900})

    def submit(self, coro_factory):
        """Run a coroutine on the browser thread and block for its result
    (called from the server thread)."""
        err = self.ensure_started()
        if err:
            raise RuntimeError(err)
        future = asyncio.run_coroutine_threadsafe(coro_factory(), self._loop)
        return future.result(timeout=1800)


SESSION = _BrowserSession()


# ---------------------------------------------------------------- page helpers

async def _snapshot(page, platform_id: str, step_key: str, lang="zh") -> str:
    """On failure, save a page snapshot (screenshot + HTML) and return a
    note for the log."""
    try:
        snap_dir = app_home() / "snapshots"
        snap_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = snap_dir / f"{platform_id}-{step_key}-{stamp}"
        await page.screenshot(path=str(base) + ".png")
        html = await page.content()
        Path(str(base) + ".html").write_text(html[:200_000], encoding="utf-8")
        return pick(lang, f"（页面快照：{base}.png / .html，照着它校准选择器）",
                    f" (page snapshot: {base}.png / .html; calibrate selectors from it)")
    except Exception as exc:
        return pick(lang, f"（快照保存失败：{exc}）",
                    f" (snapshot failed: {exc})")


async def _click_text(page, texts, timeout=3000) -> bool:
    for text in texts:
        if text.strip() in NEVER_CLICK:
            continue
        try:
            loc = page.get_by_text(text, exact=False).first
            await loc.click(timeout=timeout)
            return True
        except Exception:
            continue
    return False


async def _fill_first(page, selectors, text, timeout=4000) -> bool:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            await loc.click(timeout=timeout)
            await loc.fill(text, timeout=timeout)
            return True
        except Exception:
            try:
                loc = page.locator(sel).first
                await loc.click(timeout=timeout)
                await page.keyboard.insert_text(text)
                return True
            except Exception:
                continue
    return False


async def _set_file(page, path: str, accept_hint: str = "") -> bool:
    """Set files on the matching input[type=file]; accept_hint is
    'video'/'image'."""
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


# ---------------------------------------------------------------- fill one platform

async def _fill_platform(page, platform, episode, meta, log, debug, lang="zh"):
    """Fill one platform in one page; return step results. Never publishes."""
    resolved = resolve_for_platform(meta, platform.id)
    results = []

    pname = platform.localized_name(lang)

    def record(step, status, note=""):
        label = localize_label(step.label, lang)
        results.append({"key": step.key, "label": label,
                        "label_zh": step.label_zh, "label_en": step.label_en,
                        "kind": step.kind, "status": status, "note": note})
        mark = {"done": "✓", "skip": "–", "fail": "✗"}[status]
        log(f"{mark} {label}" + (f" · {note}" if note else ""), pname)

    log(pick(lang, f"打开上传页 {platform.upload_url}",
             f"Opening upload page {platform.upload_url}"), pname)
    try:
        await page.goto(platform.upload_url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2500)
    except Exception as exc:
        for step in platform.steps:
            record(step, "fail", pick(lang, f"上传页打不开：{exc}",
                                      f"Could not open upload page: {exc}"))
        return results

    if await _looks_logged_out(page, platform):
        note = pick(lang, "看起来还没登录（登录墙）：请在这个浏览器里扫码/登录后点「重试」",
                    "Looks signed out (sign-in wall): sign in in this browser, then retry")
        for step in platform.steps:
            record(step, "fail", note)
        return results

    for step in platform.steps:
        # Data-level pre-checks shared with readiness derivation: missing
        # fields/files skip/fail directly, without touching the page
        pre_status, pre_note = derive_step(platform, step, episode, resolved, lang=lang)
        if pre_status in ("skip", "fail"):
            record(step, pre_status, pre_note)
            continue
        try:
            ok, note = await _do_step(page, platform, step, episode, resolved, lang)
        except Exception as exc:
            ok, note = False, pick(lang, f"填写出错：{exc}", f"Fill error: {exc}")
        if ok is None:
            # Generic optional step with no control/selector: report skipped
            # and ask for manual completion; not a failure, never a fake
            # success (see _do_generic_step)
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


async def _click_first(page, selectors, timeout=3000) -> bool:
    for sel in selectors:
        try:
            await page.locator(sel).first.click(timeout=timeout)
            return True
        except Exception:
            continue
    return False


async def _do_generic_step(page, platform, step, meta, lang="zh"):
    """Best-effort fill for a generic optional step -> (True/None, note).

    Only selectors declared in platform.selectors[step.key] are used
    (placeholders, need on-device calibration): with a selector, try to
    fill/click and report done only on success; without a selector or a
    matching control, always return None (skipped) asking for manual
    completion, never a fake success. Fill only, never publish.
    """
    kind, key = step.kind, step.key
    selectors = list((platform.selectors or {}).get(key) or [])
    value = meta.get(key)

    if kind == "reminder":
        return None, pick(lang, "需在平台页面手动完成",
                          "Do this manually on the upload page")
    if kind == "yt_chapters":
        # Chapter timestamps went in with the description; YouTube generates
        # chapters from them, but whether they took effect needs a check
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
        if await _fill_first(page, selectors, str(value or "")):
            return True, str(value)
        return None, manual + pick(lang, "（页面上没找到对应输入框）", " (no matching input on the page)")

    if kind == "opt_select":
        text = str(value or "")
        if await _fill_first(page, selectors, text):
            return True, text
        if await _click_first(page, selectors):
            await page.wait_for_timeout(600)
            if await _click_text(page, [text]):
                return True, text
        return None, manual + pick(lang, "（页面上没找到对应选项）", " (no matching option on the page)")

    if kind == "opt_toggle":
        if await _click_first(page, selectors):
            return True, pick(lang, "已开启（检查开关状态）",
                              "On (check the switch state)")
        return None, manual + pick(lang, "（页面上没找到对应开关）", " (no matching switch on the page)")

    if kind in ("opt_chips", "poll"):
        items = value if isinstance(value, (list, tuple)) else [value]
        items = [str(x) for x in items if str(x).strip()]
        for selector in selectors:
            try:
                loc = page.locator(selector).first
                await loc.click(timeout=3000)
                for item in items:
                    await page.keyboard.insert_text(item)
                    await page.keyboard.press("Enter")
                    await page.wait_for_timeout(300)
                return True, pick(lang, "、".join(items) + "（检查已添加）",
                                  ", ".join(items) + " (check they were added)")
            except Exception:
                continue
        return None, manual + pick(lang, "（页面上没找到对应输入框）", " (no matching input on the page)")

    return None, manual


async def _do_step(page, platform, step, episode, meta, lang="zh"):
    """Actually fill one step on the page -> (success?, note).

    True = filled, False = failed, None = skipped, needs manual
    completion (generic optional steps). A missing control returns
    (False, reason); generic steps return (None, reason).
    """
    kind = step.kind
    sel = platform.selectors or {}

    if kind in GENERIC_KINDS:
        return await _do_generic_step(page, platform, step, meta, lang)

    if kind == "upload":
        if await _set_file(page, episode["video"], "video"):
            await page.wait_for_timeout(3000)
            return True, pick(
                lang, f"已选择 {os.path.basename(episode['video'])}，等待平台处理中",
                f"Selected {os.path.basename(episode['video'])}; waiting for the platform to process it")
        # Some platforms only show the file input after an upload click
        await _click_text(page, ["上传视频", "选择视频", "Upload video", "Select video"])
        await page.wait_for_timeout(1500)
        if await _set_file(page, episode["video"], "video"):
            return True, pick(lang, f"已选择 {os.path.basename(episode['video'])}",
                              f"Selected {os.path.basename(episode['video'])}")
        return False, pick(lang, "没找到视频文件选择框（input[type=file]）",
                           "No video file input found (input[type=file])")

    if kind in ("title", "short_title"):
        text = (meta.get("short_title") or meta.get("title")) if kind == "short_title" \
            else meta.get("title")
        selectors = list(sel.get(kind) or sel.get("title") or []) + \
            ["input[placeholder*='标题']", "input[placeholder*='Title']",
             "textarea[placeholder*='标题']"]
        if await _fill_first(page, selectors, text or ""):
            return True, ""
        return False, pick(lang, "没找到标题输入框", "No title input found")

    if kind in ("description", "body"):
        text = (meta.get("description") or "").strip() or (meta.get("title") or "")
        selectors = list(sel.get(kind) or sel.get("description") or sel.get("body") or []) + \
            ["div[contenteditable]", "textarea"]
        if await _fill_first(page, selectors, text):
            return True, ""
        return False, pick(lang, "没找到简介/正文输入框",
                           "No description/text input found")

    if kind in ("tags", "topics"):
        tags = meta.get("tags") or []
        if kind == "topics":
            # Topics usually go straight into the body/description box: type each
        # #topic and press Enter to pick the first suggestion
            selectors = list(sel.get("body") or sel.get("description") or []) + \
                ["div[contenteditable]", "textarea"]
            for selector in selectors:
                try:
                    loc = page.locator(selector).first
                    await loc.click(timeout=3000)
                    for tag in tags:
                        await page.keyboard.insert_text(f" #{tag}")
                        await page.wait_for_timeout(600)
                        await page.keyboard.press("Enter")
                    return True, pick(
                        lang, "、".join("#" + t for t in tags) + "（检查话题已挂上）",
                        ", ".join("#" + t for t in tags) + " (check topics attached)")
                except Exception:
                    continue
            return False, pick(lang, "没找到可输入话题的正文框",
                               "No text box found for topics")
        selectors = list(sel.get("tags") or []) + \
            ["input[placeholder*='标签']", "input[placeholder*='tag']"]
        for selector in selectors:
            try:
                loc = page.locator(selector).first
                await loc.click(timeout=3000)
                for tag in tags:
                    await page.keyboard.insert_text(tag)
                    await page.keyboard.press("Enter")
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
            # The cover entry often needs an edit/upload-cover click first
            await _click_text(page, ["编辑封面", "上传封面", "更换封面", "自定义封面",
                                     "Upload thumbnail", "封面"], timeout=2000)
            await page.wait_for_timeout(800)
            if await _set_file(page, path, "image"):
                done.append(ratio.replace("x", ":"))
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
        if await _click_text(page, [meta["type"]]):
            return True, localize_label(meta["type"], lang)
        return False, pick(
            lang, f"页面上没找到「{meta['type']}」选项（新版投稿页可能已去掉类型）",
            f"No “{localize_label(meta['type'], lang)}” option on the page "
            f"(the new upload page may have dropped type)")

    if kind == "category":
        if await _click_text(page, ["分区", "分类", "Category"]):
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
        if await _click_text(page, ["AI 生成", "人工智能生成", "含 AI", "AI-generated"]):
            return True, pick(lang, "已标注 AI 生成",
                              "AI-generated content declared")
        return False, pick(lang, "没找到 AI 生成声明选项，请手动标注",
                           "No AI declaration option found; declare it manually")

    if kind == "decl_original":
        if await _click_text(page, ["原创", "声明原创", "自制"]):
            return True, pick(lang, "已声明原创", "Declared original")
        return False, pick(lang, "没找到原创声明开关，请手动勾选",
                           "No original-declaration switch found; check it manually")

    if kind == "save_permission":
        if await _click_text(page, ["保存权限", "允许保存", "不允许保存"]):
            await page.wait_for_timeout(600)
            if await _click_text(page, [meta["save_permission"]]):
                return True, localize_label(meta["save_permission"], lang)
        return False, pick(lang, "没找到保存权限设置，保留平台默认",
                           "No save-permission setting found; keeping platform default")

    if kind == "chapters":
        if await _click_text(page, ["智能生成", "生成章节"]):
            return True, pick(lang, "已点「智能生成」",
                              "Clicked “Auto-generate”")
        return False, pick(lang, "无「智能生成」入口",
                           "No “Auto-generate” entry")

    if kind == "privacy":
        if await _click_text(page, ["隐私", "谁可以看", "Privacy"]):
            await page.wait_for_timeout(600)
            if await _click_text(page, [meta["privacy"], "Everyone", "Public"]):
                return True, localize_label(meta["privacy"], lang)
        return False, pick(lang, "没找到隐私，保留平台默认",
                           "No privacy setting found; keeping platform default")

    if kind == "schedule":
        if await _click_text(page, ["定时发布", "定时", "Schedule"]):
            await page.wait_for_timeout(800)
            # Datetime inputs vary wildly per platform: fill if possible,
        # report honestly if not
            raw = str(meta.get("schedule") or "")
            m = re.search(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})", raw)
            if m:
                for selector in ("input[type='datetime-local']", "input[placeholder*='日期']",
                                 "input[placeholder*='时间']"):
                    try:
                        await page.locator(selector).first.fill(
                            f"{m.group(1)}T{m.group(2)}", timeout=2500)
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

def run_real_fill(run: dict, root, episode: dict) -> None:
    """Fill: parallel = many tabs at once, serial = one by one. Pages stay
    open afterwards."""
    from .engine import _finish_run
    lang = run.get("lang") or "zh"
    log = make_log(run)
    ok, message = playwright_status(lang)
    if not ok:
        log(message)
        for card in run["platforms"]:
            card["status_key"] = "failed"
            card["status"] = status_text("failed", lang)
            card["steps"] = [{"key": "env",
                              "label": pick(lang, "环境", "Environment"),
                              "kind": "env", "status": "fail", "note": message}]
        run["status"] = "error"
        return
    meta = load_meta(episode["path"])
    log(pick(lang, "填写中，不点击发布。",
             "Filling; Publish is never clicked."))

    async def job():
        ctx = SESSION._context
        async def one(card):
            platform = PLATFORMS[card["id"]]
            page = SESSION.pages.get(card["id"])
            if page is None or page.is_closed():
                page = await ctx.new_page()
                SESSION.pages[card["id"]] = page
            card["steps"] = await _fill_platform(
                page, platform, episode, meta, log, run["debug"], lang)
            critical = any(s["status"] == "fail" and s["kind"] in CRITICAL_KINDS
                           for s in card["steps"])
            card["status_key"] = "failed" if critical else "pending"
            card["status"] = status_text(card["status_key"], lang)
            log(pick(lang,
                     f"完成：{card['status']}。页面保持打开，检查无误后请你自己点发布。",
                     f"Done: {card['status']}. The page stays open; "
                     f"click Publish yourself after checking."),
                platform.localized_name(lang))
        if run["parallel"]:
            await asyncio.gather(*(one(c) for c in run["platforms"]))
        else:
            for card in run["platforms"]:
                await one(card)

    try:
        SESSION.submit(job)
    except Exception as exc:
        log(pick(lang, f"启动失败：{exc}", f"Failed to start: {exc}"))
        run["status"] = "error"
        return
    _finish_run(run, root)


def retry_platform_real(run: dict, root, episode: dict, platform_id: str) -> None:
    sub = dict(run)
    sub["platforms"] = [c for c in run["platforms"] if c["id"] == platform_id]
    for card in sub["platforms"]:
        card["status_key"] = "running"
        card["status"] = status_text("running", run.get("lang") or "zh")
        card["steps"] = []
    run_real_fill(sub, root, episode)
    run["status"] = "done"


def check_login(run: dict, platform_ids) -> None:
    """Open each upload page and heuristically judge sign-in state."""
    lang = run.get("lang") or "zh"
    log = make_log(run)
    ok, message = playwright_status(lang)
    if not ok:
        log(message)
        run["login_results"] = {pid: {"logged_in": None, "note": message}
                                for pid in platform_ids}
        run["status"] = "error"
        return

    async def job():
        ctx = SESSION._context
        for pid in platform_ids:
            platform = PLATFORMS[pid]
            page = SESSION.pages.get(pid)
            if page is None or page.is_closed():
                page = await ctx.new_page()
                SESSION.pages[pid] = page
            try:
                await page.goto(platform.upload_url,
                                wait_until="domcontentloaded", timeout=60000)
                await page.wait_for_timeout(2500)
                try:
                    text = await page.inner_text("body", timeout=5000)
                except Exception:
                    text = ""
                verdict = classify_login(page.url, text, platform.login_markers)
                notes = {True: pick(lang, "疑似未登录：请在打开的浏览器里扫码/登录",
                                    "Probably signed out: sign in in the opened browser"),
                         False: pick(lang, "看起来已登录（启发式判断，以页面实际为准）",
                                     "Looks signed in (heuristic; trust the page itself)"),
                         None: pick(lang, "登录状态未知", "Sign-in state unknown")}
                run["login_results"][pid] = {
                    "logged_in": None if verdict is None else not verdict,
                    "note": notes[verdict],
                    "url": page.url,
                }
                log(notes[verdict], platform.localized_name(lang))
            except Exception as exc:
                note = pick(lang, f"页面打不开：{exc}",
                            f"Could not open page: {exc}")
                run["login_results"][pid] = {"logged_in": None, "note": note}
                log(note, platform.localized_name(lang))

    try:
        SESSION.submit(job)
        run["status"] = "done"
    except Exception as exc:
        log(pick(lang, f"启动失败：{exc}", f"Failed to start: {exc}"))
        run["status"] = "error"


def bring_to_front(platform_id: str, lang="zh") -> dict:
    """View: bring that platform's tab to the front."""
    page = SESSION.pages.get(platform_id)
    if page is None:
        return {"ok": False, "message": pick(lang, "页面未打开",
                                             "Page is not open")}
    async def job():
        await page.bring_to_front()
        return page.url
    try:
        url = SESSION.submit(job)
        name = PLATFORMS[platform_id].localized_name(lang)
        return {"ok": True,
                "message": pick(lang, f"已切到{name}标签页",
                                f"Switched to the {name} tab"),
                "url": url}
    except Exception as exc:
        return {"ok": False,
                "message": pick(lang, f"切换标签页失败：{exc}",
                                f"Could not switch tab: {exc}")}
