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


if __name__ == "__main__":
    unittest.main()
