"""Safety & robustness tests for publisher.filler."""
import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from publisher import engine, filler
from publisher.metadata import empty_meta
from publisher.platforms import PLATFORMS


class _RecordingLocator:
    def __init__(self, text="", aria_label=None, value=None, fail_click=False):
        self._text = text
        self._aria = aria_label
        self._value = value
        self._fail_click = fail_click
        self.clicked = False
        self.filled = None

    @property
    def first(self):
        return self

    async def inner_text(self, timeout=None):
        return self._text

    async def get_attribute(self, name, timeout=None):
        if name == "aria-label":
            return self._aria
        if name == "value":
            return self._value
        return None

    async def click(self, timeout=None):
        if self._fail_click:
            raise RuntimeError("click failed")
        self.clicked = True

    async def fill(self, text, timeout=None):
        self.filled = text


class _MultiGroup:
    def __init__(self, items):
        self._items = items

    @property
    def first(self):
        return self._items[0]

    async def count(self):
        return len(self._items)

    def nth(self, idx):
        return self._items[idx]


class _SafetyFakePage:
    def __init__(self, text_groups=None, locators=None):
        self._text_groups = text_groups or {}
        self._locators = locators or {}
        self.clicked_texts = []

    def get_by_text(self, text, exact=False):
        if text in self._text_groups:
            return self._text_groups[text]
        return _RecordingLocator(fail_click=True)

    def locator(self, sel):
        if sel in self._locators:
            return self._locators[sel]
        return _RecordingLocator(fail_click=True)

    async def wait_for_timeout(self, ms):
        pass


class TestPublishClickGuard(unittest.TestCase):
    def test_blocks_cn_and_en_publish_wording(self):
        blocked = [
            "发布", "立即发布", "立即投稿", "投稿", "提交", "确认发布",
            "发布视频", "发布笔记", "发微博", "发表", "立即发表", "确定发布",
            "保存并发布", "Post", "post", "Publish", "Publish now",
            "Post now", "Post video", "Post reel", "Tweet", "Submit",
            "Share", "Share now", "Schedule post", "Confirm schedule",
            "Save and publish",
        ]
        for label in blocked:
            self.assertTrue(
                filler.is_publish_action_text(label),
                f"Expected publish action blocked: {label!r}",
            )

    def test_schedule_toggle_allowed_only_when_opted_in(self):
        for label in ("定时发布", "定时", "Schedule", "schedule"):
            self.assertTrue(filler.is_publish_action_text(label))
            self.assertFalse(
                filler.is_publish_action_text(label, allow_schedule_toggle=True),
                f"Expected schedule toggle allowed: {label!r}",
            )
        # Schedule confirmation button remains blocked even with allow_schedule_toggle=True
        self.assertTrue(
            filler.is_publish_action_text("Schedule post", allow_schedule_toggle=True))
        self.assertTrue(
            filler.is_publish_action_text("Confirm schedule", allow_schedule_toggle=True))

    def test_allows_non_publish_controls(self):
        allowed = [
            "Repost", "Reposted content", "Crosspost", "Post as thread",
            "Allow comments", "Done", "Save", "确定", "保存", "完成",
            "公开", "私享", "不公开", "仅自己可见", "好友可见",
        ]
        for label in allowed:
            self.assertFalse(
                filler.is_publish_action_text(label),
                f"Unexpected false positive on: {label!r}",
            )

    def test_click_text_refuses_publish_element_and_picks_safe_match(self):
        publish_btn = _RecordingLocator(text="保存并发布")
        safe_btn = _RecordingLocator(text="保存")
        page = _SafetyFakePage(text_groups={
            "保存": _MultiGroup([publish_btn, safe_btn]),
            "确定": _RecordingLocator(text="确定发布"),
        })
        ok_save = asyncio.run(filler._click_text(page, ["保存"]))
        self.assertTrue(ok_save)
        self.assertFalse(publish_btn.clicked)
        self.assertTrue(safe_btn.clicked)

        ok_confirm = asyncio.run(filler._click_text(page, ["确定"]))
        self.assertFalse(ok_confirm)


class TestPrivacyAndSelectors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_privacy_never_falls_back_to_public_for_private_values(self):
        step = next(s for s in PLATFORMS["youtube"].steps if s.key == "privacy")
        for val in ("私享", "不公开", "仅自己可见", "好友可见"):
            seen_texts = []

            async def fake_click_text(page, texts, timeout=3000,
                                      allow_schedule_toggle=False):
                seen_texts.append(list(texts))
                return False

            meta = empty_meta()
            meta["privacy"] = val
            with mock.patch("publisher.filler._click_text", fake_click_text):
                # First call is for opening the privacy dropdown; make that succeed
                calls = []

                async def click_seq(page, texts, timeout=3000,
                                    allow_schedule_toggle=False):
                    calls.append(list(texts))
                    return len(calls) == 1

                with mock.patch("publisher.filler._click_text", click_seq):
                    ok, _ = asyncio.run(
                        filler._do_step(_SafetyFakePage(), PLATFORMS["youtube"],
                                        step, {}, meta, lang="en"))
                self.assertFalse(ok)
                self.assertEqual(len(calls), 2)
                self.assertNotIn("Public", calls[1])
                self.assertNotIn("Everyone", calls[1])

    def test_public_privacy_checks_public_and_everyone(self):
        step = next(s for s in PLATFORMS["youtube"].steps if s.key == "privacy")
        calls = []

        async def click_seq(page, texts, timeout=3000,
                            allow_schedule_toggle=False):
            calls.append(list(texts))
            return True

        meta = empty_meta()
        meta["privacy"] = "公开"
        with mock.patch("publisher.filler._click_text", click_seq):
            ok, _ = asyncio.run(
                filler._do_step(_SafetyFakePage(), PLATFORMS["youtube"],
                                step, {}, meta, lang="en"))
        self.assertTrue(ok)
        self.assertEqual(calls[1], ["公开", "Public", "Everyone"])

    def test_custom_selector_overrides_used_first(self):
        engine.save_selector_overrides(
            "douyin", {"title": ["input[data-custom='my-title']"],
                       "collection": ["input[data-custom='my-col']"]})
        sels = filler._selectors_for(PLATFORMS["douyin"], "title")
        self.assertEqual(sels[0], "input[data-custom='my-title']")
        self.assertIn("input[placeholder*='标题']", sels)

        title_loc = _RecordingLocator()
        col_loc = _RecordingLocator()
        page = _SafetyFakePage(locators={
            "input[data-custom='my-title']": title_loc,
            "input[data-custom='my-col']": col_loc,
        })
        meta = empty_meta()
        meta["title"] = "Custom Title"
        meta["collection"] = "Series A"
        title_step = next(s for s in PLATFORMS["douyin"].steps if s.key == "title")
        col_step = next(s for s in PLATFORMS["douyin"].steps if s.key == "collection")

        ok_t, _ = asyncio.run(
            filler._do_step(page, PLATFORMS["douyin"], title_step, {}, meta, lang="en"))
        ok_c, _ = asyncio.run(
            filler._do_step(page, PLATFORMS["douyin"], col_step, {}, meta, lang="en"))
        self.assertTrue(ok_t)
        self.assertEqual(title_loc.filled, "Custom Title")
        self.assertTrue(ok_c)
        self.assertEqual(col_loc.filled, "Series A")


class TestSessionAndRetry(unittest.TestCase):
    def test_retry_propagates_error_status(self):
        run = engine.new_run("fill", "fill", {"id": "ep1", "name": "ep1", "path": "."},
                             ["douyin"], lang="en")
        with mock.patch("publisher.filler.playwright_status",
                        return_value=(False, "missing")):
            filler.retry_platform_real(run, None, {"path": "."}, "douyin")
        self.assertEqual(run["status"], "error")

    def test_browser_session_recovers_after_context_close(self):
        session = filler._BrowserSession()
        fake_ctx = object()
        session._context = fake_ctx
        session.pages["douyin"] = object()
        session._on_context_closed()
        self.assertIsNone(session._context)
        self.assertEqual(session.pages, {})

        async def fake_launch():
            session._context = "recreated"

        session._launch = fake_launch
        ctx = asyncio.run(session.ensure_context())
        self.assertEqual(ctx, "recreated")


class _RichFakeLocator:
    def __init__(
        self,
        *,
        text="",
        aria_label=None,
        value=None,
        title=None,
        testid=None,
        tag_name="input",
        attrs=None,
        fail_click=False,
        fail_fill=False,
        forbid_fill=False,
    ):
        self._text = text
        self._attrs = dict(attrs or {})
        if aria_label is not None:
            self._attrs["aria-label"] = aria_label
        if value is not None:
            self._attrs["value"] = value
        if title is not None:
            self._attrs["title"] = title
        if testid is not None:
            self._attrs["data-testid"] = testid
        self._tag_name = tag_name
        self._fail_click = fail_click
        self._fail_fill = fail_fill
        self._forbid_fill = forbid_fill
        self.clicks = 0
        self.fills = []
        self.files = []

    @property
    def first(self):
        return self

    async def inner_text(self, timeout=None):
        return self._text

    async def get_attribute(self, name, timeout=None):
        return self._attrs.get(name)

    async def evaluate(self, script, timeout=None):
        return self._tag_name

    async def click(self, timeout=None):
        if self._fail_click:
            raise RuntimeError("click failed")
        self.clicks += 1

    async def fill(self, text, timeout=None):
        if self._forbid_fill:
            raise AssertionError("fill() must not be called on this element")
        if self._fail_fill:
            raise RuntimeError("fill failed")
        self.fills.append(text)

    async def set_input_files(self, path):
        self.files.append(path)


class _RichKeyboard:
    def __init__(self):
        self.inserted = []
        self.pressed = []

    async def insert_text(self, text):
        self.inserted.append(text)

    async def press(self, key):
        self.pressed.append(key)


class _RichFakePage:
    def __init__(self, locators=None, text_groups=None, *, body="", url="https://example.test/upload"):
        self._locators = dict(locators or {})
        self._text_groups = dict(text_groups or {})
        self.body = body
        self.url = url
        self.keyboard = _RichKeyboard()
        self.brought_to_front = 0
        self.screenshots = []

    def locator(self, sel):
        if sel in self._locators:
            return self._locators[sel]
        return _RichFakeLocator(fail_click=True, fail_fill=True)

    def get_by_text(self, text, exact=False):
        if text in self._text_groups:
            return self._text_groups[text]
        return _RichFakeLocator(fail_click=True, fail_fill=True)

    async def inner_text(self, sel, timeout=None):
        return self.body

    async def content(self):
        return f"<html><body>{self.body}</body></html>"

    async def screenshot(self, path=None):
        self.screenshots.append(str(path))
        if path:
            Path(path).write_bytes(b"PNG")

    async def goto(self, url, **kwargs):
        self.url = url

    async def bring_to_front(self):
        self.brought_to_front += 1

    async def wait_for_timeout(self, ms):
        pass


class TestFillSafetyAndHardening(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": self.tmp.name}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_fill_first_blocks_publish_elements(self):
        pub_text = _RichFakeLocator(text="立即发布")
        pub_aria = _RichFakeLocator(aria_label="Publish now")
        pub_testid = _RichFakeLocator(testid="tweetButton")
        safe_input = _RichFakeLocator(text="", tag_name="input")
        page = _RichFakePage(locators={
            "#pub1": pub_text,
            "#pub2": pub_aria,
            "#pub3": pub_testid,
            "#safe": safe_input,
        })
        ok = asyncio.run(
            filler._fill_first(page, ["#pub1", "#pub2", "#pub3", "#safe"], "Safe text")
        )
        self.assertTrue(ok)
        self.assertEqual(pub_text.clicks, 0)
        self.assertEqual(pub_text.fills, [])
        self.assertEqual(pub_aria.clicks, 0)
        self.assertEqual(pub_testid.clicks, 0)
        self.assertEqual(safe_input.clicks, 1)
        self.assertEqual(safe_input.fills, ["Safe text"])

    def test_schedule_blocks_confirm_schedule_and_uses_custom_selectors(self):
        confirm_btn = _RichFakeLocator(text="Confirm schedule", tag_name="button", forbid_fill=True)
        toggle_btn = _RichFakeLocator(
            text="定时发布", tag_name="button", attrs={"aria-checked": "false"}, forbid_fill=True
        )
        dt_input = _RichFakeLocator(tag_name="input", attrs={"type": "datetime-local"})
        engine.save_selector_overrides("douyin", {
            "schedule": ["#confirm-btn", "#sched-toggle"],
            "schedule_input": ["#confirm-btn", "#sched-dt"],
        })
        page = _RichFakePage(locators={
            "#confirm-btn": confirm_btn,
            "#sched-toggle": toggle_btn,
            "#sched-dt": dt_input,
        })
        meta = empty_meta()
        meta["schedule"] = "2027-01-15 18:30"
        step = next(s for s in PLATFORMS["douyin"].steps if s.key == "schedule")

        ok, note = asyncio.run(
            filler._do_step(page, PLATFORMS["douyin"], step, {}, meta, lang="en")
        )
        self.assertTrue(ok, note)
        self.assertEqual(confirm_btn.clicks, 0)
        self.assertEqual(toggle_btn.clicks, 1)
        self.assertEqual(dt_input.fills, ["2027-01-15T18:30"])

    def test_all_8_core_steps_consult_selectors_json_first(self):
        # 1. type (bilibili)
        type_btn = _RichFakeLocator(text="自制", tag_name="button", forbid_fill=True)
        # 2. category (bilibili)
        cat_btn = _RichFakeLocator(text="分区选择", tag_name="button", forbid_fill=True)
        cat_opt = _RichFakeLocator(text="科技", tag_name="div", forbid_fill=True)
        # 3. decl_ai (douyin)
        ai_sw = _RichFakeLocator(tag_name="button", attrs={"aria-checked": "false"}, forbid_fill=True)
        # 4. decl_original (xiaohongshu)
        orig_sw = _RichFakeLocator(tag_name="button", attrs={"aria-checked": "false"}, forbid_fill=True)
        # 5. save_permission (douyin)
        save_btn = _RichFakeLocator(text="保存设置", tag_name="button", forbid_fill=True)
        save_opt = _RichFakeLocator(text="允许保存", tag_name="div", forbid_fill=True)
        # 6. chapters (douyin)
        chap_btn = _RichFakeLocator(text="章节", tag_name="button", forbid_fill=True)
        # 7. privacy (youtube)
        priv_btn = _RichFakeLocator(text="Visibility", tag_name="button", forbid_fill=True)
        priv_opt = _RichFakeLocator(text="Unlisted", tag_name="div", forbid_fill=True)
        # 8. schedule (douyin)
        sched_sw = _RichFakeLocator(text="定时", tag_name="button", attrs={"aria-checked": "false"}, forbid_fill=True)
        sched_in = _RichFakeLocator(tag_name="input", attrs={"type": "datetime-local"})

        engine.save_selector_overrides("bilibili", {
            "type": ["#cal-type"],
            "category": ["#cal-cat"],
        })
        engine.save_selector_overrides("douyin", {
            "decl_ai": ["#cal-ai"],
            "save_permission": ["#cal-save"],
            "chapters": ["#cal-chap"],
            "schedule": ["#cal-sched"],
            "schedule_input": ["#cal-sched-in"],
        })
        engine.save_selector_overrides("xiaohongshu", {"decl_original": ["#cal-orig"]})
        engine.save_selector_overrides("youtube", {"privacy": ["#cal-priv"]})

        page = _RichFakePage(
            locators={
                "#cal-type": type_btn,
                "#cal-cat": cat_btn,
                "#cal-ai": ai_sw,
                "#cal-orig": orig_sw,
                "#cal-save": save_btn,
                "#cal-chap": chap_btn,
                "#cal-priv": priv_btn,
                "#cal-sched": sched_sw,
                "#cal-sched-in": sched_in,
            },
            text_groups={
                "科技": cat_opt,
                "允许保存": save_opt,
                "Unlisted": priv_opt,
            },
        )

        meta = empty_meta()
        meta["type"] = "自制"
        meta["category"] = "科技"
        meta["declarations"] = {"ai_generated": True, "original": True}
        meta["save_permission"] = "允许保存"
        meta["chapters"] = True
        meta["privacy"] = "不公开"
        meta["schedule"] = "2027-02-01 09:00"

        def do(pid, key):
            st = next(s for s in PLATFORMS[pid].steps if s.key == key)
            return asyncio.run(filler._do_step(page, PLATFORMS[pid], st, {}, meta, lang="en"))

        self.assertTrue(do("bilibili", "type")[0])
        self.assertEqual(type_btn.clicks, 1)

        self.assertTrue(do("bilibili", "category")[0])
        self.assertEqual(cat_btn.clicks, 1)
        self.assertEqual(cat_opt.clicks, 1)

        self.assertTrue(do("douyin", "decl_ai")[0])
        self.assertEqual(ai_sw.clicks, 1)

        self.assertTrue(do("xiaohongshu", "decl_original")[0])
        self.assertEqual(orig_sw.clicks, 1)

        self.assertTrue(do("douyin", "save_permission")[0])
        self.assertEqual(save_btn.clicks, 1)
        self.assertEqual(save_opt.clicks, 1)

        self.assertTrue(do("douyin", "chapters")[0])
        self.assertEqual(chap_btn.clicks, 1)

        self.assertTrue(do("youtube", "privacy")[0])
        self.assertEqual(priv_btn.clicks, 1)
        self.assertEqual(priv_opt.clicks, 1)

        self.assertTrue(do("douyin", "schedule")[0])
        self.assertEqual(sched_sw.clicks, 1)
        self.assertEqual(sched_in.fills, ["2027-02-01T09:00"])

    def test_decl_ai_remains_strictly_opt_in(self):
        ai_sw = _RichFakeLocator(tag_name="button", attrs={"aria-checked": "false"})
        engine.save_selector_overrides("douyin", {"decl_ai": ["#cal-ai"]})
        page = _RichFakePage(locators={"#cal-ai": ai_sw})
        meta = empty_meta()  # declarations.ai_generated defaults to False
        step = next(s for s in PLATFORMS["douyin"].steps if s.key == "decl_ai")
        ok, _ = asyncio.run(filler._do_step(page, PLATFORMS["douyin"], step, {}, meta))
        self.assertTrue(ok)
        self.assertEqual(ai_sw.clicks, 0)

    def test_weibo_topic_format_includes_trailing_hash(self):
        box = _RichFakeLocator(tag_name="textarea")
        engine.save_selector_overrides("weibo", {"topics": ["#wb-box"]})
        page = _RichFakePage(locators={"#wb-box": box})
        meta = empty_meta()
        meta["tags"] = ["科技", "#Vlog#"]
        step = next(s for s in PLATFORMS["weibo"].steps if s.key == "topics")
        ok, note = asyncio.run(filler._do_step(page, PLATFORMS["weibo"], step, {}, meta))
        self.assertTrue(ok)
        self.assertEqual(page.keyboard.inserted, ["#科技#", "#Vlog#"])
        self.assertIn("#科技#", note)

    def test_youtube_and_tiktok_privacy_labels(self):
        yt_labels = filler._privacy_labels_for(PLATFORMS["youtube"])
        self.assertIn("Visibility", yt_labels)
        self.assertIn("公开范围", yt_labels)
        tt_labels = filler._privacy_labels_for(PLATFORMS["tiktok"])
        self.assertIn("Who can watch", tt_labels)

    def test_i18n_needs_human_status_text(self):
        from publisher import i18n
        self.assertEqual(i18n.status_text("needs_human", "zh"), "需要人工处理")
        self.assertEqual(i18n.status_text("needs_human", "en"), "Needs human")
        self.assertEqual(i18n.STATUS_KEY_BY_TEXT["需要人工处理"], "needs_human")


class TestBrowserSessionWiringAndConcurrency(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": self.tmp.name}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_session_relaunches_on_settings_change_and_cdp_never_closes_user_tabs(self):
        from publisher import browser_session

        session = filler._BrowserSession()
        session._pw = object()
        events = []

        class _FakeCtx:
            def __init__(self, name):
                self.name = name
                self.closed = False

            def on(self, ev, cb):
                pass

            async def close(self):
                self.closed = True
                events.append(f"ctx.close:{self.name}")

        class _UserPage:
            def __init__(self):
                self.closed = False

            async def close(self):
                self.closed = True
                events.append("user_page.close")

        cdp_ctx = _FakeCtx("cdp")
        chrome_ctx = _FakeCtx("chrome")
        user_page = _UserPage()

        async def fake_launch_context(pw, settings):
            events.append(f"launch:{settings.engine}:{settings.identity}")
            if settings.engine == "cdp":
                async def disconnect():
                    events.append("cdp.disconnect_only")

                return browser_session.LaunchedContext(
                    context=cdp_ctx,
                    engine="cdp",
                    info={"requested_engine": "cdp", "effective_engine": "cdp", "fallback_reason": ""},
                    close=disconnect,
                    owns_context=False,
                )
            async def close_chrome():
                await chrome_ctx.close()

            return browser_session.LaunchedContext(
                context=chrome_ctx,
                engine="chrome",
                info={"requested_engine": settings.engine, "effective_engine": "chrome", "fallback_reason": ""},
                close=close_chrome,
                owns_context=True,
            )

        s_cdp = browser_session.BrowserSettings(engine="cdp", cdp_url="http://127.0.0.1:9222", pacing="safe")
        s_cdp_fast = browser_session.BrowserSettings(engine="cdp", cdp_url="http://127.0.0.1:9222", pacing="fast")
        s_chrome = browser_session.BrowserSettings(engine="chrome", pacing="safe")

        async def run():
            with mock.patch("publisher.browser_session.launch_context", side_effect=fake_launch_context):
                ctx1 = await session.ensure_context(s_cdp)
                session.pages["douyin"] = user_page
                # Changing ONLY pacing must NOT relaunch browser
                ctx2 = await session.ensure_context(s_cdp_fast)
                self.assertIs(ctx1, ctx2)
                # Switching engine away from CDP disconnects ONLY; never closes cdp_ctx or user_page!
                ctx3 = await session.ensure_context(s_chrome)
                self.assertIs(ctx3, chrome_ctx)

        asyncio.run(run())
        self.assertFalse(cdp_ctx.closed)
        self.assertFalse(user_page.closed)
        self.assertEqual(
            events,
            ["launch:cdp:passthrough", "cdp.disconnect_only", "launch:chrome:passthrough"],
        )

    def test_run_real_fill_enforces_pacing_concurrency_cap_and_records_browser_info(self):
        for pace, expected_cap in (("safe", 1), ("normal", 2), ("fast", 3)):
            active = [0]
            peak = [0]

            class _MiniPage:
                def is_closed(self):
                    return False

                async def bring_to_front(self):
                    pass

            class _MiniCtx:
                async def new_page(self):
                    return _MiniPage()

            async def fake_fill_platform(
                page, platform, episode, meta, log, debug, lang="zh",
                steps_out=None, on_step=None, **kwargs
            ):
                active[0] += 1
                peak[0] = max(peak[0], active[0])
                await asyncio.sleep(0.03)
                active[0] -= 1
                if steps_out is not None:
                    steps_out.append({
                        "key": "upload", "label": "Upload", "kind": "upload",
                        "status": "done", "note": "ok",
                    })
                return steps_out

            class _LocalSession:
                def __init__(self):
                    self.pages = {}
                    self.effective_engine = "chrome"
                    self.launch_info = {
                        "requested_engine": "camoucat",
                        "effective_engine": "chrome",
                        "fallback_reason": "python_too_old",
                    }

                async def ensure_context(self, settings=None):
                    return _MiniCtx()

                def submit(self, coro_factory):
                    return asyncio.run(coro_factory())

            run = engine.new_run(
                "fill", "real", {"id": "ep1", "name": "ep1", "path": self.tmp.name},
                ["douyin", "xiaohongshu", "bilibili", "youtube"],
                parallel=True, lang="en",
            )
            run["browser"] = {"engine": "camoucat", "pacing": pace}

            local_session = _LocalSession()
            orig_pc = filler.pacing.PacingController

            def fast_pc(*args, **kwargs):
                async def no_sleep(_s):
                    pass
                kwargs["sleep"] = no_sleep
                return orig_pc(*args, **kwargs)

            with mock.patch.object(filler, "SESSION", local_session), \
                 mock.patch.object(filler, "playwright_status", return_value=(True, "ok")), \
                 mock.patch.object(filler, "_fill_platform", side_effect=fake_fill_platform), \
                 mock.patch.object(filler.pacing, "PacingController", side_effect=fast_pc):
                filler.run_real_fill(
                    run, None, {"id": "ep1", "path": self.tmp.name, "video": "v.mp4", "covers": {}},
                    meta_override=empty_meta(),
                )

            self.assertEqual(run["status"], "done")
            self.assertLessEqual(peak[0], expected_cap, f"pace={pace} peak={peak[0]}")
            if expected_cap > 1:
                self.assertEqual(peak[0], expected_cap, f"pace={pace} should utilize concurrency")
            self.assertEqual(run["browser_info"]["effective_engine"], "chrome")
            self.assertEqual(run["browser_info"]["fallback_reason"], "python_too_old")


class TestChallengeProbesAndCooldownRetry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": self.tmp.name}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_probe_b_during_upload_ready_polling_stops_platform(self):
        from publisher import challenge
        file_loc = _RichFakeLocator(tag_name="input")
        page = _RichFakePage(
            locators={"input[type='file']": file_loc},
            body="上传视频 填写标题 简介 创作中心 作品管理",
            url="https://creator.douyin.com/creator-micro/content/upload",
        )
        # Fake input[type='file'] locator with count/nth
        class _FileGroup:
            @property
            def first(self):
                return file_loc

            async def count(self):
                return 1

            def nth(self, i):
                return file_loc

        page._locators["input[type='file']"] = _FileGroup()
        card = {"id": "douyin", "status_key": "running", "status": "填写中", "steps": []}
        meta = empty_meta()
        meta["title"] = "My Video"
        # Detect returns None after goto (#1), None before upload (#2), slider DURING upload polling (#3)!
        slider_hit = challenge.ChallengeHit(kind="captcha_slider", detail="slider mid-upload")
        calls = [0]

        async def fake_detect(p, plat=None, *, lang="zh"):
            calls[0] += 1
            if calls[0] >= 3:
                return slider_hit
            return None

        with mock.patch("publisher.challenge.detect", side_effect=fake_detect):
            steps = asyncio.run(
                filler._fill_platform(
                    page, PLATFORMS["douyin"], {"video": "demo.mp4", "covers": {}},
                    meta, lambda m, p="": None, True, lang="en",
                    steps_out=card["steps"], card=card, auto_resume=False,
                )
            )
        self.assertEqual(card["status_key"], "needs_human")
        self.assertEqual(card["challenge"]["kind"], "captcha_slider")
        self.assertTrue(all(s["status"] == "skip" for s in steps))
        self.assertEqual(len(page.screenshots), 1)

    def test_probe_c_before_critical_field_and_probe_d_before_failure_snapshot(self):
        from publisher import challenge
        page = _RichFakePage(body="上传视频 填写标题 简介 创作中心")
        card = {"id": "douyin", "status_key": "running", "status": "填写中", "steps": []}
        meta = empty_meta()
        meta["title"] = "Title"
        # Probe (d): upload succeeds, title fails with False -> probe before failure snapshot catches rate_limit!
        rl_hit = challenge.ChallengeHit(kind="rate_limit", detail="too many requests")
        step_calls = [0]

        async def fake_do_step(p, plat, step, ep, m, lang="zh", **kwargs):
            step_calls[0] += 1
            if step.kind == "upload":
                return True, "uploaded"
            return False, "missing control"

        detect_calls = [0]

        async def fake_detect(p, plat=None, *, lang="zh"):
            detect_calls[0] += 1
            # Return rate_limit only on probe (d) after title fails (4th detect call: goto, pre-upload, pre-title, post-fail)
            if detect_calls[0] == 4:
                return rl_hit
            return None

        with mock.patch("publisher.filler._do_step", side_effect=fake_do_step), \
             mock.patch("publisher.challenge.detect", side_effect=fake_detect):
            steps = asyncio.run(
                filler._fill_platform(
                    page, PLATFORMS["douyin"], {"video": "demo.mp4", "covers": {}},
                    meta, lambda m, p="": None, True, lang="en",
                    steps_out=card["steps"], card=card, auto_resume=False,
                )
            )
        self.assertEqual(card["status_key"], "needs_human")
        self.assertEqual(card["challenge"]["kind"], "rate_limit")
        # Upload completed, then title + all remaining steps skipped (no fail + no extra failure snapshot!)
        self.assertEqual(steps[0]["status"], "done")
        self.assertTrue(all(s["status"] == "skip" for s in steps[1:]))
        self.assertEqual(len(page.screenshots), 1)

    def test_retry_platform_real_refuses_during_active_cooldown_and_allows_after(self):
        from publisher import challenge
        until = challenge.record_cooldown("douyin", "rate_limit", detail="limit", seconds=300)
        run = engine.new_run(
            "fill", "real", {"id": "ep1", "name": "ep1", "path": self.tmp.name},
            ["douyin"], lang="en",
        )
        run["platforms"][0]["status_key"] = "needs_human"
        run["platforms"][0]["cooldown_until"] = until

        with mock.patch("publisher.filler.run_real_fill") as mock_fill:
            filler.retry_platform_real(run, None, {"path": self.tmp.name}, "douyin")
        mock_fill.assert_not_called()
        self.assertEqual(run["status"], "error")
        self.assertEqual(run["platforms"][0]["status_key"], "needs_human")
        self.assertEqual(run["platforms"][0]["retry_refused"]["reason"], "cooldown_active")

        # Explicit ignore_cooldown=True allows retry
        with mock.patch("publisher.filler.run_real_fill") as mock_fill:
            filler.retry_platform_real(
                run, None, {"path": self.tmp.name}, "douyin", ignore_cooldown=True
            )
        mock_fill.assert_called_once()

        # After cooldown cleared/expired, default retry succeeds
        challenge.clear_cooldown("douyin")
        run["platforms"][0].pop("cooldown_until", None)
        with mock.patch("publisher.filler.run_real_fill") as mock_fill:
            filler.retry_platform_real(run, None, {"path": self.tmp.name}, "douyin")
        mock_fill.assert_called_once()


if __name__ == "__main__":
    unittest.main()
