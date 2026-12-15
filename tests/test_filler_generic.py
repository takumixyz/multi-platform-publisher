"""Filler behavior for generic optional steps: a missing control is
reported as skipped/manual, never as a fake success."""
import asyncio
import os
import tempfile
import unittest
from unittest import mock

from publisher import engine
from publisher.filler import _do_step
from publisher.metadata import empty_meta
from publisher.platforms import PLATFORMS


class _FailingLocator:
    @property
    def first(self):
        return self

    async def click(self, timeout=None):
        raise RuntimeError("no such element")

    async def fill(self, text, timeout=None):
        raise RuntimeError("no such element")


class _FakePage:
    """A page where no selector matches anything."""
    def locator(self, selector):
        return _FailingLocator()

    async def wait_for_timeout(self, ms):
        pass


def run_step(pid, key, meta):
    platform = PLATFORMS[pid]
    step = next(st for st in platform.steps if st.key == key)
    return asyncio.run(_do_step(_FakePage(), platform, step, {}, meta))


class TestGenericFiller(unittest.TestCase):
    def test_no_selector_skips_manual(self):
        meta = empty_meta()
        meta["declaration"] = "含有AI生成内容"
        ok, note = run_step("douyin", "declaration", meta)
        self.assertIsNone(ok)
        self.assertIn("手动完成", note)

    def test_selector_not_found_skips_manual_not_success(self):
        meta = empty_meta()
        meta["collection"] = "骑行合集"
        # douyin.collection has a placeholder selector, but nothing matches
        ok, note = run_step("douyin", "collection", meta)
        self.assertIsNone(ok)
        self.assertIn("手动完成", note)

    def test_reminder_skips_manual(self):
        ok, note = run_step("youtube", "end_screen", empty_meta())
        self.assertIsNone(ok)
        self.assertIn("手动完成", note)

    def test_yt_chapters_skips_with_note(self):
        meta = empty_meta()
        meta["description"] = "00:00 开场\n01:00 中\n02:00 尾"
        ok, note = run_step("youtube", "yt_chapters", meta)
        self.assertIsNone(ok)
        self.assertIn("手动完成", note)

    def test_thread_over_limit_skips_manual(self):
        meta = empty_meta()
        meta["description"] = "字" * 600
        meta["thread"] = True
        ok, note = run_step("x", "thread", meta)
        self.assertIsNone(ok)
        self.assertIn("拆为 3 条", note)

    def test_thread_within_limit_is_noop_done(self):
        meta = empty_meta()
        meta["description"] = "短正文"
        meta["thread"] = True
        ok, note = run_step("x", "thread", meta)
        self.assertTrue(ok)


class _ElementLocator:
    def __init__(
        self,
        *,
        tag_name="button",
        attrs=None,
        text="",
        is_checked_val=None,
        forbid_fill=False,
    ):
        self._tag_name = tag_name
        self._attrs = dict(attrs or {})
        self._text = text
        self._is_checked_val = is_checked_val
        self._forbid_fill = forbid_fill
        self.clicks = 0
        self.fills = []
        self.selected = []

    @property
    def first(self):
        return self

    async def inner_text(self, timeout=None):
        return self._text

    async def get_attribute(self, name, timeout=None):
        return self._attrs.get(name)

    async def evaluate(self, script, timeout=None):
        return self._tag_name

    async def is_checked(self, timeout=None):
        if self._is_checked_val is None:
            raise RuntimeError("not checkable")
        return self._is_checked_val

    async def click(self, timeout=None):
        self.clicks += 1

    async def fill(self, text, timeout=None):
        if self._forbid_fill:
            raise AssertionError(f"fill() must NOT be called on <{self._tag_name}>")
        self.fills.append(text)

    async def select_option(self, label=None, value=None, timeout=None):
        self.selected.append(label if label is not None else value)


class _ElementFakePage:
    def __init__(self, locators=None, text_groups=None):
        self._locators = dict(locators or {})
        self._text_groups = dict(text_groups or {})

    def locator(self, selector):
        if selector in self._locators:
            return self._locators[selector]
        return _FailingLocator()

    def get_by_text(self, text, exact=False):
        if text in self._text_groups:
            return self._text_groups[text]
        return _FailingLocator()

    async def wait_for_timeout(self, ms):
        pass


class TestStateAwareToggleAndNonInputSelect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": self.tmp.name}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_opt_toggle_does_not_invert_already_on_switch(self):
        engine.save_selector_overrides("xigua", {"sync_douyin": ["#sync-sw"]})
        step = next(s for s in PLATFORMS["xigua"].steps if s.key == "sync_douyin")
        meta = empty_meta()
        meta["sync_douyin"] = True

        for attrs in (
            {"aria-checked": "true"},
            {"data-state": "checked"},
            {"checked": ""},
            {"class": "semi-switch semi-switch-checked"},
        ):
            sw = _ElementLocator(tag_name="button", attrs=attrs)
            page = _ElementFakePage(locators={"#sync-sw": sw})
            ok, _ = asyncio.run(_do_step(page, PLATFORMS["xigua"], step, {}, meta, lang="en"))
            self.assertTrue(ok)
            self.assertEqual(sw.clicks, 0, f"Already-on toggle must not be clicked: {attrs}")

    def test_opt_toggle_clicks_when_off(self):
        engine.save_selector_overrides("xigua", {"sync_douyin": ["#sync-sw"]})
        step = next(s for s in PLATFORMS["xigua"].steps if s.key == "sync_douyin")
        meta = empty_meta()
        meta["sync_douyin"] = True

        sw = _ElementLocator(tag_name="button", attrs={"aria-checked": "false"})
        page = _ElementFakePage(locators={"#sync-sw": sw})
        ok, _ = asyncio.run(_do_step(page, PLATFORMS["xigua"], step, {}, meta, lang="en"))
        self.assertTrue(ok)
        self.assertEqual(sw.clicks, 1)

    def test_opt_select_never_calls_fill_on_button_div_span(self):
        step = next(s for s in PLATFORMS["douyin"].steps if s.key == "declaration")
        meta = empty_meta()
        meta["declaration"] = "内容为个人观点"

        for tag in ("button", "div", "span"):
            engine.save_selector_overrides("douyin", {"declaration": [f"{tag}.decl-trigger"]})
            trigger = _ElementLocator(tag_name=tag, text="请选择", forbid_fill=True)
            option = _ElementLocator(tag_name="div", text="内容为个人观点", forbid_fill=True)
            page = _ElementFakePage(
                locators={f"{tag}.decl-trigger": trigger},
                text_groups={"内容为个人观点": option},
            )
            ok, note = asyncio.run(_do_step(page, PLATFORMS["douyin"], step, {}, meta))
            self.assertTrue(ok, f"tag={tag} note={note}")
            self.assertEqual(trigger.clicks, 1)
            self.assertEqual(option.clicks, 1)
            self.assertEqual(trigger.fills, [])

    def test_opt_select_uses_select_option_on_native_select(self):
        step = next(s for s in PLATFORMS["douyin"].steps if s.key == "declaration")
        meta = empty_meta()
        meta["declaration"] = "内容为个人观点"
        engine.save_selector_overrides("douyin", {"declaration": ["select#decl"]})
        sel_el = _ElementLocator(tag_name="select", forbid_fill=True)
        page = _ElementFakePage(locators={"select#decl": sel_el})
        ok, _ = asyncio.run(_do_step(page, PLATFORMS["douyin"], step, {}, meta))
        self.assertTrue(ok)
        self.assertEqual(sel_el.selected, ["内容为个人观点"])
        self.assertEqual(sel_el.fills, [])

    def test_opt_chips_refuses_publish_button(self):
        step = next(s for s in PLATFORMS["xiaohongshu"].steps if s.key == "mentions")
        meta = empty_meta()
        meta["mentions"] = ["alice"]
        engine.save_selector_overrides("xiaohongshu", {"mentions": ["#pub-btn"]})
        pub = _ElementLocator(tag_name="button", text="立即发布")
        page = _ElementFakePage(locators={"#pub-btn": pub})
        ok, _ = asyncio.run(_do_step(page, PLATFORMS["xiaohongshu"], step, {}, meta))
        self.assertIsNone(ok)
        self.assertEqual(pub.clicks, 0)


if __name__ == "__main__":
    unittest.main()
