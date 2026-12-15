"""Unit tests for publisher.pacing: concurrency caps, family cooldowns,
foreground focus, Camoucat-aware typing, toggle state, control classification,
and upload-ready polling."""
import asyncio
import random
import unittest
from types import SimpleNamespace

from publisher import pacing
from publisher.platforms import PLATFORMS


class _FakeClock:
    def __init__(self, start: float = 0.0):
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(float(seconds))
        self.now += float(seconds)


class _FakeKeyboard:
    def __init__(self):
        self.inserted: list[str] = []
        self.pressed: list[str] = []

    async def insert_text(self, text: str):
        self.inserted.append(text)

    async def press(self, key: str):
        self.pressed.append(key)


class _TypingLocator:
    def __init__(self, *, fail_fill: bool = False):
        self.clicks = 0
        self.scrolled = 0
        self.fills: list[str] = []
        self._fail_fill = fail_fill

    async def scroll_into_view_if_needed(self, timeout=None):
        self.scrolled += 1

    async def click(self, timeout=None):
        self.clicks += 1

    async def fill(self, text: str, timeout=None):
        if self._fail_fill:
            raise RuntimeError("contenteditable cannot fill")
        self.fills.append(text)


class _TypingPage:
    def __init__(self, *, with_keyboard: bool = True):
        self.brought_to_front = 0
        if with_keyboard:
            self.keyboard = _FakeKeyboard()

    async def bring_to_front(self):
        self.brought_to_front += 1


class _AttrLocator:
    def __init__(self, attrs=None, *, tag_name="", is_checked_val=None, visible=True, count_val=1):
        self._attrs = dict(attrs or {})
        self._tag_name = tag_name
        self._is_checked_val = is_checked_val
        self._visible = visible
        self._count_val = count_val

    @property
    def first(self):
        return self

    async def count(self):
        return self._count_val

    async def is_visible(self, timeout=None):
        return self._visible

    async def get_attribute(self, name, timeout=None):
        return self._attrs.get(name)

    async def is_checked(self, timeout=None):
        if self._is_checked_val is None:
            raise RuntimeError("not a checkable element")
        return self._is_checked_val

    async def evaluate(self, script, timeout=None):
        if not self._tag_name:
            raise RuntimeError("no tag")
        return self._tag_name


class _UploadFakePage:
    def __init__(self, bodies=None, urls=None, visible_selectors=None):
        self._bodies = list(bodies or [""])
        self._urls = list(urls or ["https://creator.douyin.com/upload"])
        self._visible_selectors = set(visible_selectors or ())
        self._idx = 0
        self.load_state_called = False

    @property
    def url(self):
        return self._urls[min(self._idx, len(self._urls) - 1)]

    async def inner_text(self, selector, timeout=None):
        val = self._bodies[min(self._idx, len(self._bodies) - 1)]
        self._idx += 1
        return val

    def locator(self, sel):
        is_vis = sel in self._visible_selectors
        return _AttrLocator(visible=is_vis, count_val=1 if is_vis else 0)

    async def wait_for_load_state(self, state="load", timeout=None):
        self.load_state_called = True
        raise AssertionError(f"wait_for_load_state({state!r}) must never be called")


class TestPacingProfilesAndConcurrency(unittest.TestCase):
    def test_profile_lookup_and_defaults(self):
        self.assertEqual(pacing.get_profile("safe").max_concurrency, 1)
        self.assertEqual(pacing.get_profile("normal").max_concurrency, 2)
        self.assertEqual(pacing.get_profile("fast").max_concurrency, 3)
        self.assertEqual(pacing.get_profile("invalid").name, "safe")
        self.assertEqual(pacing.get_profile(None).name, "safe")

    def test_effective_concurrency_caps_parallel(self):
        self.assertEqual(pacing.effective_concurrency("safe", True), 1)
        self.assertEqual(pacing.effective_concurrency("normal", True), 2)
        self.assertEqual(pacing.effective_concurrency("fast", True), 3)
        self.assertEqual(pacing.effective_concurrency("fast", False), 1)
        self.assertEqual(pacing.effective_concurrency("normal", False), 1)

    def test_platform_families(self):
        self.assertEqual(pacing.platform_family("douyin"), "bytedance")
        self.assertEqual(pacing.platform_family("xigua"), "bytedance")
        self.assertEqual(pacing.platform_family("tiktok"), "bytedance")
        self.assertEqual(pacing.platform_family("instagram"), "meta")
        self.assertEqual(pacing.platform_family("facebook"), "meta")
        self.assertEqual(pacing.platform_family("shipinhao"), "tencent")
        self.assertEqual(pacing.platform_family("youtube"), "google")


class TestPacingController(unittest.TestCase):
    def test_before_platform_focuses_and_enforces_family_cooldown(self):
        clock = _FakeClock()
        ctrl = pacing.PacingController(
            "safe", engine="chrome", sleep=clock.sleep, clock=clock, rng=random.Random(1)
        )
        p1, p2, p3 = _TypingPage(), _TypingPage(), _TypingPage()

        async def run():
            w1 = await ctrl.before_platform("douyin", p1)
            ctrl.mark_platform_done("douyin")
            # Sibling ByteDance platform right after -> must wait >= 8.0s family cooldown
            w2 = await ctrl.before_platform("xigua", p2)
            ctrl.mark_platform_done("xigua")
            # Unrelated family -> only inter_platform_delay (2.5..5.5s)
            w3 = await ctrl.before_platform("youtube", p3)
            return w1, w2, w3

        w1, w2, w3 = asyncio.run(run())
        self.assertEqual(w1, 0.0)
        self.assertGreaterEqual(w2, 8.0)
        self.assertGreaterEqual(w3, 2.5)
        self.assertLessEqual(w3, 5.5)
        self.assertEqual(p1.brought_to_front, 1)
        self.assertEqual(p2.brought_to_front, 1)
        self.assertEqual(p3.brought_to_front, 1)

    def test_chrome_short_text_types_with_char_jitter(self):
        clock = _FakeClock()
        ctrl = pacing.PacingController(
            "safe", engine="chrome", humanize=True,
            sleep=clock.sleep, clock=clock, rng=random.Random(42),
        )
        self.assertFalse(ctrl.native_humanize_active)
        page = _TypingPage(with_keyboard=True)
        loc = _TypingLocator()

        ok = asyncio.run(ctrl.type_text(page, loc, "Hello"))
        self.assertTrue(ok)
        self.assertEqual(page.keyboard.inserted, ["H", "e", "l", "l", "o"])
        self.assertEqual(len(clock.sleeps), 4)
        self.assertEqual(loc.scrolled, 1)
        self.assertEqual(loc.clicks, 1)

    def test_chrome_long_text_types_in_chunks(self):
        clock = _FakeClock()
        ctrl = pacing.PacingController(
            "normal", engine="chrome",
            sleep=clock.sleep, clock=clock, rng=random.Random(7),
        )
        page = _TypingPage(with_keyboard=True)
        loc = _TypingLocator()
        long_text = "A" * 160

        ok = asyncio.run(ctrl.type_text(page, loc, long_text))
        self.assertTrue(ok)
        self.assertEqual("".join(page.keyboard.inserted), long_text)
        self.assertGreaterEqual(len(page.keyboard.inserted), 3)
        self.assertLess(len(page.keyboard.inserted), 10)
        self.assertEqual(len(clock.sleeps), len(page.keyboard.inserted) - 1)

    def test_camoucat_humanize_does_not_stack_per_keystroke_jitter(self):
        clock = _FakeClock()
        ctrl = pacing.PacingController(
            "safe", engine="camoucat", humanize=True,
            sleep=clock.sleep, clock=clock, rng=random.Random(3),
        )
        self.assertTrue(ctrl.native_humanize_active)
        page = _TypingPage(with_keyboard=True)
        loc = _TypingLocator()

        ok = asyncio.run(ctrl.type_text(page, loc, "Hello world title"))
        self.assertTrue(ok)
        # Uses direct fill + only ONE light inter-field pause, zero per-char typing
        self.assertEqual(loc.fills, ["Hello world title"])
        self.assertEqual(page.keyboard.inserted, [])
        self.assertEqual(len(clock.sleeps), 1)
        self.assertGreaterEqual(clock.sleeps[0], 0.25)
        self.assertLessEqual(clock.sleeps[0], 0.60)

    def test_camoucat_humanize_contenteditable_fallback_single_insert(self):
        clock = _FakeClock()
        ctrl = pacing.PacingController(
            "safe", engine="camoucat", humanize=True,
            sleep=clock.sleep, clock=clock, rng=random.Random(3),
        )
        page = _TypingPage(with_keyboard=True)
        loc = _TypingLocator(fail_fill=True)

        ok = asyncio.run(ctrl.type_text(page, loc, "Caption text"))
        self.assertTrue(ok)
        self.assertEqual(page.keyboard.inserted, ["Caption text"])
        self.assertEqual(len(clock.sleeps), 1)

    def test_minimal_fake_page_without_keyboard_uses_fill(self):
        clock = _FakeClock()
        ctrl = pacing.PacingController(
            "safe", engine="chrome", sleep=clock.sleep, clock=clock
        )
        page = _TypingPage(with_keyboard=False)
        loc = _TypingLocator()

        ok = asyncio.run(ctrl.type_text(page, loc, "Direct Fill"))
        self.assertTrue(ok)
        self.assertEqual(loc.fills, ["Direct Fill"])


class TestToggleAndControlClassification(unittest.TestCase):
    def test_read_toggle_state_variants(self):
        cases = [
            (_AttrLocator({"aria-checked": "true"}), True),
            (_AttrLocator({"aria-checked": "false"}), False),
            (_AttrLocator({"aria-pressed": "true"}), True),
            (_AttrLocator({"data-state": "checked"}), True),
            (_AttrLocator({"data-state": "unchecked"}), False),
            (_AttrLocator({}, is_checked_val=True), True),
            (_AttrLocator({}, is_checked_val=False), False),
            (_AttrLocator({"checked": ""}), True),
            (_AttrLocator({"checked": "false"}), False),
            (_AttrLocator({"class": "ant-switch ant-switch-checked"}), True),
            (_AttrLocator({"class": "el-switch el-switch--checked"}), True),
            (_AttrLocator({"class": "toggle unchecked"}), False),
            (_AttrLocator({"class": "switch-off"}), False),
            (_AttrLocator({}), None),
        ]
        for loc, expected in cases:
            self.assertIs(asyncio.run(pacing.read_toggle_state(loc)), expected, loc._attrs)

    def test_classify_control_kind(self):
        self.assertEqual(
            asyncio.run(pacing.classify_control_kind(_AttrLocator(tag_name="select"))),
            "native_select",
        )
        for tag in ("button", "div", "span"):
            self.assertEqual(
                asyncio.run(pacing.classify_control_kind(_AttrLocator(tag_name=tag))),
                "clickable",
                tag,
            )
        self.assertEqual(
            asyncio.run(pacing.classify_control_kind(
                _AttrLocator({"contenteditable": "true"}, tag_name="div")
            )),
            "text_input",
        )
        self.assertEqual(
            asyncio.run(pacing.classify_control_kind(_AttrLocator(tag_name="input"))),
            "text_input",
        )
        self.assertEqual(
            asyncio.run(pacing.classify_control_kind(
                _AttrLocator({"type": "checkbox"}, tag_name="input")
            )),
            "toggle",
        )
        self.assertEqual(
            asyncio.run(pacing.classify_control_kind(
                _AttrLocator({"role": "combobox"})
            )),
            "clickable",
        )
        self.assertEqual(
            asyncio.run(pacing.classify_control_kind(_AttrLocator(), "button.dropdown")),
            "clickable",
        )
        self.assertEqual(
            asyncio.run(pacing.classify_control_kind(_AttrLocator(), "input.search")),
            "text_input",
        )


class TestUploadReadyPolling(unittest.TestCase):
    def test_upload_ready_by_text_never_calls_networkidle(self):
        clock = _FakeClock()
        page = _UploadFakePage(bodies=["正在上传 45%", "上传成功，请填写标题"])
        res = asyncio.run(
            pacing.wait_for_upload_ready(
                page, PLATFORMS["douyin"],
                profile="safe", sleep=clock.sleep, clock=clock,
                timeout=5.0, poll_interval=1.0,
            )
        )
        self.assertEqual(res.status, "ready")
        self.assertEqual(res.attempts, 2)
        self.assertFalse(page.load_state_called)

    def test_upload_ready_detects_error_text_fast(self):
        clock = _FakeClock()
        page = _UploadFakePage(bodies=["上传失败，请重新上传"])
        res = asyncio.run(
            pacing.wait_for_upload_ready(
                page, PLATFORMS["douyin"],
                profile="safe", sleep=clock.sleep, clock=clock,
                timeout=10.0, poll_interval=1.0,
            )
        )
        self.assertEqual(res.status, "error")
        self.assertEqual(res.attempts, 1)

    def test_upload_ready_by_visible_selector(self):
        clock = _FakeClock()
        plat = SimpleNamespace(
            id="demo",
            upload_ready={"ready_selectors": ["input.video-title"]},
            selectors={},
        )
        page = _UploadFakePage(bodies=["processing"], visible_selectors=["input.video-title"])
        res = asyncio.run(
            pacing.wait_for_upload_ready(
                page, plat, sleep=clock.sleep, clock=clock, timeout=5.0, poll_interval=1.0
            )
        )
        self.assertEqual(res.status, "ready")
        self.assertEqual(res.detail, "input.video-title")

    def test_upload_ready_by_url_pattern(self):
        clock = _FakeClock()
        plat = SimpleNamespace(
            id="douyin",
            upload_ready={"url_contains": ["/content/post/video"]},
            selectors={},
        )
        page = _UploadFakePage(
            bodies=["loading", "loading"],
            urls=[
                "https://creator.douyin.com/creator-micro/content/upload",
                "https://creator.douyin.com/creator-micro/content/post/video",
            ],
        )
        res = asyncio.run(
            pacing.wait_for_upload_ready(
                page, plat, sleep=clock.sleep, clock=clock, timeout=5.0, poll_interval=1.0
            )
        )
        self.assertEqual(res.status, "ready")
        self.assertIn("url:", res.detail)

    def test_upload_ready_aborts_on_mid_upload_challenge(self):
        clock = _FakeClock()
        page = _UploadFakePage(bodies=["uploading..."])
        fake_hit = SimpleNamespace(kind="captcha_slider", detail="slider")

        async def probe():
            return fake_hit

        res = asyncio.run(
            pacing.wait_for_upload_ready(
                page, PLATFORMS["douyin"],
                probe_challenge=probe, sleep=clock.sleep, clock=clock,
                timeout=10.0, poll_interval=1.0,
            )
        )
        self.assertEqual(res.status, "challenge")
        self.assertIs(res.challenge, fake_hit)
        self.assertEqual(res.attempts, 1)

    def test_upload_ready_timeout(self):
        clock = _FakeClock()
        page = _UploadFakePage(bodies=["still uploading"])
        res = asyncio.run(
            pacing.wait_for_upload_ready(
                page, SimpleNamespace(id="x", upload_ready={}, selectors={}),
                sleep=clock.sleep, clock=clock, timeout=2.0, poll_interval=1.0,
            )
        )
        self.assertEqual(res.status, "timeout")
        self.assertGreaterEqual(res.attempts, 2)


if __name__ == "__main__":
    unittest.main()
