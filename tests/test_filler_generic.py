"""Filler behavior for generic optional steps: a missing control is
reported as skipped/manual, never as a fake success."""
import asyncio
import unittest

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


if __name__ == "__main__":
    unittest.main()
