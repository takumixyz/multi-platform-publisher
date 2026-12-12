"""填写引擎（Playwright，可选依赖）。

诚实说明：这一层是 best-effort。各平台上传页的 DOM 经常改版，选择器
需要在你自己的机器上、登录你自己的账号后做首次校准；填不上的步骤会
如实报「跳过/失败 + 原因」，并在调试日志里留下页面快照路径（截图 +
HTML 片段），照着快照改 platforms.py 里的 selectors 即可。

铁律：
- 只填写，永远不点最终发布按钮（click_text 有发布类文案黑名单）。
- 登录由你在打开的浏览器里自己扫码/OAuth；工具不存密码、不存 Cookie，
  登录态只在 Playwright 持久 profile 目录里。
- 单步失败不拖垮整个平台；找不到元素就报跳过/失败，绝不假报成功。
"""
from __future__ import annotations

import asyncio
import os
import re
import threading
from datetime import datetime
from pathlib import Path

from .engine import app_home, make_log, profile_dir
from .metadata import load_meta, resolve_for_platform
from .platforms import CRITICAL_KINDS, PLATFORMS, derive_step

# 绝不点击的文案（精确匹配；「定时发布」是开关不在此列）
NEVER_CLICK = {"发布", "立即发布", "立即投稿", "投稿", "提交", "确认发布",
               "Post", "Publish", "Tweet", "Share", "分享"}


def playwright_status():
    """(可用?, 说明)。"""
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False, ("未安装 Playwright。填写需要 "
                       "pip install playwright && playwright install chromium")
    return True, "Playwright 已安装"


class _BrowserSession:
    """常驻浏览器会话：填完不关页面，留给你检查并自己点发布。"""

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
        except Exception as exc:  # 启动失败也要让调用方知道
            self._error = f"浏览器启动失败：{exc}"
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
        """在浏览器线程里跑一个协程，阻塞等结果（供 server 线程调用）。"""
        err = self.ensure_started()
        if err:
            raise RuntimeError(err)
        future = asyncio.run_coroutine_threadsafe(coro_factory(), self._loop)
        return future.result(timeout=1800)


SESSION = _BrowserSession()


# ---------------------------------------------------------------- 页面小工具

async def _snapshot(page, platform_id: str, step_key: str) -> str:
    """失败时留页面快照（截图 + HTML），返回说明文字给日志。"""
    try:
        snap_dir = app_home() / "snapshots"
        snap_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = snap_dir / f"{platform_id}-{step_key}-{stamp}"
        await page.screenshot(path=str(base) + ".png")
        html = await page.content()
        Path(str(base) + ".html").write_text(html[:200_000], encoding="utf-8")
        return f"（页面快照：{base}.png / .html，照着它校准选择器）"
    except Exception as exc:
        return f"（快照保存失败：{exc}）"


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
    """给匹配的 input[type=file] 塞文件；accept_hint 如 'video'/'image'。"""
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
    """True=疑似未登录，False=看起来已登录，None=页面没加载出来、判断不了。

    强登录标记（扫码登录/Sign in to continue 等）出现即判未登录——
    不能被页面上顺带出现的「上传/Create account」字样抵消（实测 YouTube
    登录页就带 Create account）。正文几乎为空说明页面没渲染出来，如实报未知。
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


# ---------------------------------------------------------------- 单平台填写

async def _fill_platform(page, platform, episode, meta, log, debug):
    """在一个页面里填一个平台，返回步骤结果列表。绝不点发布。"""
    resolved = resolve_for_platform(meta, platform.id)
    results = []

    def record(step, status, note=""):
        results.append({"key": step.key, "label": step.label, "kind": step.kind,
                        "status": status, "note": note})
        mark = {"done": "✓", "skip": "–", "fail": "✗"}[status]
        log(f"{mark} {step.label}" + (f" · {note}" if note else ""), platform.name)

    log(f"打开上传页 {platform.upload_url}", platform.name)
    try:
        await page.goto(platform.upload_url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2500)
    except Exception as exc:
        for step in platform.steps:
            record(step, "fail", f"上传页打不开：{exc}")
        return results

    if await _looks_logged_out(page, platform):
        note = "看起来还没登录（登录墙）：请在这个浏览器里扫码/登录后点「重试」"
        for step in platform.steps:
            record(step, "fail", note)
        return results

    for step in platform.steps:
        # 数据层面前置判断与就绪推导共用：缺字段/缺文件直接 skip/fail，不碰页面
        pre_status, pre_note = derive_step(platform, step, episode, resolved)
        if pre_status in ("skip", "fail"):
            record(step, pre_status, pre_note)
            continue
        try:
            ok, note = await _do_step(page, platform, step, episode, resolved)
        except Exception as exc:
            ok, note = False, f"填写出错：{exc}"
        if ok is None:
            # 通用可选步骤没找到控件/无选择器：如实跳过，提示手动完成，
            # 不算失败、更不假报成功（见 _do_generic_step）
            record(step, "skip", note or "需在平台页面手动完成")
        elif ok:
            record(step, "done", note or pre_note)
        else:
            snap = await _snapshot(page, platform.id, step.key) if debug else ""
            record(step, "fail", (note or "页面上没找到对应控件") + snap)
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


async def _do_generic_step(page, platform, step, meta):
    """通用可选步骤的 best-effort 填写 -> (True/None, 说明)。

    只认 platform.selectors[step.key] 里声明的选择器（占位，需真机校准）：
    有选择器就试着填/点，成功才报 done；没有选择器或没找到控件，一律
    返回 None（跳过）并提示需手动完成，绝不假报成功。只填写，不发布。
    """
    kind, key = step.kind, step.key
    selectors = list((platform.selectors or {}).get(key) or [])
    value = meta.get(key)

    if kind == "reminder":
        return None, "需在平台页面手动完成"
    if kind == "yt_chapters":
        # 章节时间戳已随说明一起填入，YouTube 会自动生成；是否生效需检查
        return None, ("章节时间戳已在说明中，发布后检查章节是否生效；"
                      "未生效需在平台页面手动完成")
    if kind == "thread":
        body = (meta.get("description") or "").strip() or \
            (meta.get("title") or "").strip()
        try:
            limit = int(meta.get("x_char_limit") or 280)
        except (TypeError, ValueError):
            limit = 280
        if limit and len(body) > limit:
            n = -(-len(body) // limit)
            return None, f"正文超限需拆为 {n} 条，需在平台页面手动完成"
        return True, "正文未超限，无需拆分"

    manual = f"已设置「{step.label}」，需在平台页面手动完成"
    if not selectors:
        return None, manual

    if kind == "opt_text":
        if await _fill_first(page, selectors, str(value or "")):
            return True, str(value)
        return None, manual + "（页面上没找到对应输入框）"

    if kind == "opt_select":
        text = str(value or "")
        if await _fill_first(page, selectors, text):
            return True, text
        if await _click_first(page, selectors):
            await page.wait_for_timeout(600)
            if await _click_text(page, [text]):
                return True, text
        return None, manual + "（页面上没找到对应选项）"

    if kind == "opt_toggle":
        if await _click_first(page, selectors):
            return True, "已开启（检查开关状态）"
        return None, manual + "（页面上没找到对应开关）"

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
                return True, "、".join(items) + "（检查已添加）"
            except Exception:
                continue
        return None, manual + "（页面上没找到对应输入框）"

    return None, manual


async def _do_step(page, platform, step, episode, meta):
    """真正往页面里填一步 -> (成功?, 说明)。

    True=已填，False=失败，None=跳过需手动完成（通用可选步骤）。
    找不到控件返回 (False, 原因)，通用步骤返回 (None, 原因)。
    """
    kind = step.kind
    sel = platform.selectors or {}

    if kind in GENERIC_KINDS:
        return await _do_generic_step(page, platform, step, meta)

    if kind == "upload":
        if await _set_file(page, episode["video"], "video"):
            await page.wait_for_timeout(3000)
            return True, f"已选择 {os.path.basename(episode['video'])}，等待平台处理中"
        # 有些平台要先点「上传视频」才出现 file input
        await _click_text(page, ["上传视频", "选择视频", "Upload video", "Select video"])
        await page.wait_for_timeout(1500)
        if await _set_file(page, episode["video"], "video"):
            return True, f"已选择 {os.path.basename(episode['video'])}"
        return False, "没找到视频文件选择框（input[type=file]）"

    if kind in ("title", "short_title"):
        text = (meta.get("short_title") or meta.get("title")) if kind == "short_title" \
            else meta.get("title")
        selectors = list(sel.get(kind) or sel.get("title") or []) + \
            ["input[placeholder*='标题']", "input[placeholder*='Title']",
             "textarea[placeholder*='标题']"]
        if await _fill_first(page, selectors, text or ""):
            return True, ""
        return False, "没找到标题输入框"

    if kind in ("description", "body"):
        text = (meta.get("description") or "").strip() or (meta.get("title") or "")
        selectors = list(sel.get(kind) or sel.get("description") or sel.get("body") or []) + \
            ["div[contenteditable]", "textarea"]
        if await _fill_first(page, selectors, text):
            return True, ""
        return False, "没找到简介/正文输入框"

    if kind in ("tags", "topics"):
        tags = meta.get("tags") or []
        if kind == "topics":
            # 话题通常直接打进正文/简介框：#话题 逐个输入并回车选第一个联想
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
                    return True, "、".join("#" + t for t in tags) + "（检查话题已挂上）"
                except Exception:
                    continue
            return False, "没找到可输入话题的正文框"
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
                return True, "、".join(tags)
            except Exception:
                continue
        return False, "没找到标签输入框"

    if kind == "cover":
        covers = episode.get("covers") or {}
        done, missing = [], []
        for ratio in step.ratios:
            path = covers.get(ratio)
            if not path:
                missing.append(ratio)
                continue
            # 封面入口常要先点「编辑封面/上传封面」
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
            return True, f"已传 {'、'.join(done)}（检查裁剪）"
        if done:
            return True, f"已传 {'、'.join(done)}；{'、'.join(missing)} 没传上，请手动补"
        return False, "没找到封面上传入口"

    if kind == "type":
        if await _click_text(page, [meta["type"]]):
            return True, meta["type"]
        return False, f"页面上没找到「{meta['type']}」选项（新版投稿页可能已去掉类型）"

    if kind == "category":
        if await _click_text(page, ["分区", "分类", "Category"]):
            await page.wait_for_timeout(800)
            if await _click_text(page, [meta["category"]]):
                return True, meta["category"]
        return False, f"没能选上分区「{meta['category']}」，请手动选"

    if kind == "decl_ai":
        decl = meta.get("declarations") or {}
        if not decl.get("ai_generated"):
            return True, "未设置 AI 声明（可选），保留平台默认"
        if await _click_text(page, ["AI 生成", "人工智能生成", "含 AI", "AI-generated"]):
            return True, "已标注 AI 生成"
        return False, "没找到 AI 生成声明选项，请手动标注"

    if kind == "decl_original":
        if await _click_text(page, ["原创", "声明原创", "自制"]):
            return True, "已声明原创"
        return False, "没找到原创声明开关，请手动勾选"

    if kind == "save_permission":
        if await _click_text(page, ["保存权限", "允许保存", "不允许保存"]):
            await page.wait_for_timeout(600)
            if await _click_text(page, [meta["save_permission"]]):
                return True, meta["save_permission"]
        return False, "没找到保存权限设置，保留平台默认"

    if kind == "chapters":
        if await _click_text(page, ["智能生成", "生成章节"]):
            return True, "已点「智能生成」"
        return False, "无「智能生成」入口"

    if kind == "privacy":
        if await _click_text(page, ["隐私", "谁可以看", "Privacy"]):
            await page.wait_for_timeout(600)
            if await _click_text(page, [meta["privacy"], "Everyone", "Public"]):
                return True, meta["privacy"]
        return False, "没找到隐私，保留平台默认"

    if kind == "schedule":
        if await _click_text(page, ["定时发布", "定时", "Schedule"]):
            await page.wait_for_timeout(800)
            # 日期时间输入框各平台差异极大：能填就填，填不上如实报
            raw = str(meta.get("schedule") or "")
            m = re.search(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})", raw)
            if m:
                for selector in ("input[type='datetime-local']", "input[placeholder*='日期']",
                                 "input[placeholder*='时间']"):
                    try:
                        await page.locator(selector).first.fill(
                            f"{m.group(1)}T{m.group(2)}", timeout=2500)
                        return True, f"定时 {m.group(1)} {m.group(2)}（检查）"
                    except Exception:
                        continue
            return False, "已打开定时开关，但日期时间没填上，请手动选时间"
        return False, "没找到定时发布开关，请手动设置"

    return False, f"未知步骤 {kind}"


# ---------------------------------------------------------------- 对外入口（server 线程调用，阻塞）

def run_real_fill(run: dict, root, episode: dict) -> None:
    """填写：并行=多标签页同时填，串行=逐个填。填完页面保持打开。"""
    from .engine import _finish_run
    log = make_log(run)
    ok, message = playwright_status()
    if not ok:
        log(message)
        for card in run["platforms"]:
            card["status"] = "失败"
            card["steps"] = [{"key": "env", "label": "环境", "kind": "env",
                              "status": "fail", "note": message}]
        run["status"] = "error"
        return
    meta = load_meta(episode["path"])
    log("填写中，不点击发布。")

    async def job():
        ctx = SESSION._context
        async def one(card):
            platform = PLATFORMS[card["id"]]
            page = SESSION.pages.get(card["id"])
            if page is None or page.is_closed():
                page = await ctx.new_page()
                SESSION.pages[card["id"]] = page
            card["steps"] = await _fill_platform(
                page, platform, episode, meta, log, run["debug"])
            critical = any(s["status"] == "fail" and s["kind"] in CRITICAL_KINDS
                           for s in card["steps"])
            card["status"] = "失败" if critical else "待发布"
            log(f"完成：{card['status']}。页面保持打开，检查无误后请你自己点发布。",
                card["name"])
        if run["parallel"]:
            await asyncio.gather(*(one(c) for c in run["platforms"]))
        else:
            for card in run["platforms"]:
                await one(card)

    try:
        SESSION.submit(job)
    except Exception as exc:
        log(f"启动失败：{exc}")
        run["status"] = "error"
        return
    _finish_run(run, root)


def retry_platform_real(run: dict, root, episode: dict, platform_id: str) -> None:
    sub = dict(run)
    sub["platforms"] = [c for c in run["platforms"] if c["id"] == platform_id]
    for card in sub["platforms"]:
        card["status"] = "填写中"
        card["steps"] = []
    run_real_fill(sub, root, episode)
    run["status"] = "done"


def check_login(run: dict, platform_ids) -> None:
    """逐个打开上传页，启发式判断是否已登录。"""
    log = make_log(run)
    ok, message = playwright_status()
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
                notes = {True: "疑似未登录：请在打开的浏览器里扫码/登录",
                         False: "看起来已登录（启发式判断，以页面实际为准）",
                         None: "登录状态未知"}
                run["login_results"][pid] = {
                    "logged_in": None if verdict is None else not verdict,
                    "note": notes[verdict],
                    "url": page.url,
                }
                log(notes[verdict], platform.name)
            except Exception as exc:
                run["login_results"][pid] = {"logged_in": None,
                                             "note": f"页面打不开：{exc}"}
                log(f"页面打不开：{exc}", platform.name)

    try:
        SESSION.submit(job)
        run["status"] = "done"
    except Exception as exc:
        log(f"启动失败：{exc}")
        run["status"] = "error"


def bring_to_front(platform_id: str) -> dict:
    """「查看」：把该平台标签页带到前面。"""
    page = SESSION.pages.get(platform_id)
    if page is None:
        return {"ok": False, "message": "页面未打开"}
    async def job():
        await page.bring_to_front()
        return page.url
    try:
        url = SESSION.submit(job)
        return {"ok": True, "message": f"已切到{PLATFORMS[platform_id].name}标签页", "url": url}
    except Exception as exc:
        return {"ok": False, "message": f"切换标签页失败：{exc}"}
