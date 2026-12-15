"""Unit tests for publisher.challenge: all 11 challenge kinds, redacted
snapshots, cooldown tracking, and C8 opt-in read-only auto-resume."""
import asyncio
import os
import random
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from publisher import challenge, engine, filler
from publisher.metadata import empty_meta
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


class _StrictReadOnlySpyPage:
    """Fake page whose state transitions over polls and fails loudly if ANY
    mutating interaction is attempted while waiting for manual verification."""

    def __init__(self, states, *, fail_on_mutation=True):
        """states: list of dicts {url, text, html, frames, selectors}."""
        self._states = list(states)
        self._state_idx = 0
        self._fail_on_mutation = fail_on_mutation
        self.mutations: list[str] = []
        self.brought_to_front = 0
        self.screenshots: list[str] = []

    def _cur(self) -> dict:
        return self._states[min(self._state_idx, len(self._states) - 1)]

    def advance(self):
        if self._state_idx + 1 < len(self._states):
            self._state_idx += 1

    @property
    def url(self) -> str:
        return self._cur().get("url", "https://creator.douyin.com/creator-micro/content/upload")

    @property
    def frames(self):
        return [SimpleNamespace(url=u) for u in self._cur().get("frames", ())]

    async def inner_text(self, selector, timeout=None):
        return self._cur().get("text", "")

    async def content(self):
        return self._cur().get("html", "<html><body>ok</body></html>")

    async def screenshot(self, path=None):
        self.screenshots.append(str(path))
        if path:
            Path(path).write_bytes(b"PNG")

    async def bring_to_front(self):
        self.brought_to_front += 1

    def locator(self, sel):
        page = self
        present = sel in self._cur().get("selectors", ())
        visible = self._cur().get("visible_map", {}).get(sel, present)

        class _SpyLoc:
            @property
            def first(self):
                return self

            async def count(self):
                return 1 if present else 0

            async def is_visible(self, timeout=None):
                return bool(visible)

            async def click(self, timeout=None):
                page._record_mutation(f"click:{sel}")

            async def fill(self, text, timeout=None):
                page._record_mutation(f"fill:{sel}")

            async def set_input_files(self, path):
                page._record_mutation(f"set_input_files:{sel}")

        return _SpyLoc()

    def _record_mutation(self, op: str):
        self.mutations.append(op)
        if self._fail_on_mutation:
            raise AssertionError(f"Forbidden mutating call during waiting: {op}")

    @property
    def keyboard(self):
        page = self

        class _SpyKb:
            async def press(self, key):
                page._record_mutation(f"keyboard.press:{key}")

            async def insert_text(self, text):
                page._record_mutation("keyboard.insert_text")

            async def type(self, text):
                page._record_mutation("keyboard.type")

        return _SpyKb()

    @property
    def mouse(self):
        page = self

        class _SpyMouse:
            async def click(self, x, y):
                page._record_mutation("mouse.click")

            async def move(self, x, y):
                page._record_mutation("mouse.move")

        return _SpyMouse()

    async def reload(self, **kwargs):
        self._record_mutation("reload")

    async def goto(self, url, **kwargs):
        self._record_mutation(f"goto:{url}")

    async def wait_for_timeout(self, ms):
        pass


class TestClassifyAll11Challenges(unittest.TestCase):
    def test_all_11_kinds_detected(self):
        cases = [
            (
                "login_wall",
                dict(url="https://passport.bilibili.com/login", text="请登录账号"),
            ),
            (
                "google_insecure_browser",
                dict(
                    url="https://accounts.google.com/v3/signin/rejected",
                    text="Couldn't sign you in. This browser or app may not be secure.",
                ),
            ),
            (
                "captcha_slider",
                dict(
                    url="https://creator.douyin.com/creator-micro/content/upload",
                    text="请拖动滑块完成拼图验证",
                ),
            ),
            (
                "captcha_click",
                dict(
                    url="https://www.zhihu.com/zvideo/upload",
                    text="请依次点击下图中的汉字完成人机验证",
                ),
            ),
            (
                "captcha_turnstile",
                dict(
                    url="https://x.com/compose/post",
                    text="Just a moment... Verify you are human",
                    frame_urls=["https://challenges.cloudflare.com/turnstile/v0/api"],
                ),
            ),
            (
                "captcha_arkose",
                dict(
                    url="https://x.com/compose/post",
                    text="Authenticate your account",
                    frame_urls=["https://client-api.arkoselabs.com/fc/gc/"],
                ),
            ),
            (
                "sms_or_2fa",
                dict(
                    url="https://www.instagram.com/challenge/ipp/",
                    text="Enter the verification code sent to your phone",
                ),
            ),
            (
                "qr_verify",
                dict(
                    url="https://channels.weixin.qq.com/platform/post/create",
                    text="请使用手机微信扫码验证身份后继续操作",
                ),
            ),
            (
                "rate_limit",
                dict(
                    url="https://member.bilibili.com/platform/upload/video/frame",
                    text="操作过于频繁，触发风控 -352 v_voucher 请稍后再试",
                ),
            ),
            (
                "account_restricted",
                dict(
                    url="https://x.com/account/access",
                    text="Your account is locked due to unusual activity",
                ),
            ),
            (
                "browser_unsupported",
                dict(
                    url="https://creator.douyin.com/creator-micro/content/upload",
                    text="当前浏览器不支持该功能，请使用谷歌浏览器 Chrome 访问",
                ),
            ),
        ]

        seen = set()
        for expected_kind, kwargs in cases:
            hit_zh = challenge.classify_challenge(lang="zh", **kwargs)
            hit_en = challenge.classify_challenge(lang="en", **kwargs)
            self.assertIsNotNone(hit_zh, f"Expected {expected_kind}")
            self.assertEqual(hit_zh.kind, expected_kind)
            self.assertEqual(hit_en.kind, expected_kind)
            self.assertTrue(hit_zh.detail)
            self.assertTrue(hit_en.detail)
            card_dict = hit_en.to_card_dict()
            self.assertEqual(set(card_dict.keys()), {"kind", "detail", "snapshot"})
            seen.add(expected_kind)

        self.assertEqual(seen, set(challenge.CHALLENGE_KINDS))
        self.assertEqual(len(challenge.CHALLENGE_KINDS), 11)

    def test_browser_unsupported_advises_chrome_in_both_languages(self):
        zh = challenge.classify_challenge(
            "https://studio.example.com", "Your browser is not supported", lang="zh"
        )
        en = challenge.classify_challenge(
            "https://studio.example.com", "Your browser is not supported", lang="en"
        )
        self.assertEqual(zh.kind, "browser_unsupported")
        self.assertIn("chrome", zh.detail.lower())
        self.assertIn("chrome", en.detail.lower())

    def test_normal_upload_page_with_passive_script_is_not_flagged(self):
        html = (
            "<html><head>"
            "<script src='https://www.google.com/recaptcha/api.js'></script>"
            "</head><body><h1>上传视频</h1><input placeholder='填写标题'></body></html>"
        )
        hit = challenge.classify_challenge(
            "https://creator.douyin.com/creator-micro/content/upload",
            "上传视频 标题 简介 话题 封面 创作者中心 立即发布",
            html=html,
            login_markers=PLATFORMS["douyin"].login_markers,
        )
        self.assertIsNone(hit)

    def test_async_detect_ignores_hidden_captcha_selector(self):
        page = _StrictReadOnlySpyPage([{
            "url": "https://creator.douyin.com/creator-micro/content/upload",
            "text": "上传视频 标题 简介 话题 封面 创作者中心 作品管理",
            "selectors": {".g-recaptcha"},
            "visible_map": {".g-recaptcha": False},
        }])
        self.assertIsNone(asyncio.run(challenge.detect(page, PLATFORMS["douyin"])))

    def test_async_detect_catches_visible_slider_selector(self):
        page = _StrictReadOnlySpyPage([{
            "url": "https://creator.douyin.com/creator-micro/content/upload",
            "text": "加载中",
            "selectors": {".secsdk-captcha-wrapper"},
            "visible_map": {".secsdk-captcha-wrapper": True},
        }])
        hit = asyncio.run(challenge.detect(page, PLATFORMS["douyin"]))
        self.assertIsNotNone(hit)
        self.assertEqual(hit.kind, "captcha_slider")


class TestRedactionAndCooldown(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": self.tmp.name}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_redact_url_and_html_scrub_secrets(self):
        raw_url = "https://alice:hunter2@example.com/auth?token=abc123&code=999&page=1#access_token=xyz"
        safe_url = challenge.redact_url(raw_url)
        self.assertNotIn("hunter2", safe_url)
        self.assertNotIn("abc123", safe_url)
        self.assertNotIn("999", safe_url)
        self.assertNotIn("xyz", safe_url)
        self.assertIn("page=1", safe_url)

        raw_html = (
            '<input type="password" value="mySecretPass!">'
            '<input value="otherSecret" type="password">'
            '<input name="csrf_token" value="csrf98765">'
            '<script>const cfg={"access_token":"tok_live_999","cookie":"sid=verysecret"};'
            'const jwt="eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3OCJ9.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c";'
            'const hdr="Bearer secretBearerValue123456";</script>'
            '<a href="https://foo.test/cb?ticket=TKT999&ok=1">link</a>'
        )
        redacted = challenge.redact_html(raw_html)
        for secret in (
            "mySecretPass!", "otherSecret", "csrf98765", "tok_live_999",
            "sid=verysecret", "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
            "secretBearerValue123456", "TKT999",
        ):
            self.assertNotIn(secret, redacted, f"Secret leaked: {secret}")

    def test_capture_redacted_snapshot_writes_clean_files(self):
        page = _StrictReadOnlySpyPage([{
            "url": "https://example.com/verify?token=LEAKME",
            "html": '<input type="password" value="TOPSECRET"><div>captcha</div>',
        }])
        snap_path = asyncio.run(
            challenge.capture_redacted_snapshot(page, "douyin", "captcha_slider")
        )
        self.assertTrue(snap_path)
        self.assertEqual(len(page.screenshots), 1)
        html_file = Path(snap_path).with_suffix(".html")
        self.assertTrue(html_file.is_file())
        content = html_file.read_text(encoding="utf-8")
        self.assertNotIn("LEAKME", content)
        self.assertNotIn("TOPSECRET", content)

    def test_cooldown_record_active_and_expiry(self):
        now = datetime(2026, 12, 15, 12, 0, 0).astimezone()
        until = challenge.record_cooldown(
            "douyin", "rate_limit", detail="throttled", seconds=60, now=now
        )
        self.assertTrue(until)
        active = challenge.get_active_cooldown(
            "douyin", now=now + timedelta(seconds=10)
        )
        self.assertIsNotNone(active)
        self.assertGreaterEqual(active["remaining_seconds"], 49)
        expired = challenge.get_active_cooldown(
            "douyin", now=now + timedelta(seconds=61)
        )
        self.assertIsNone(expired)


class TestAutoResumeC8(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": self.tmp.name}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_c8_constants_and_eligibility(self):
        self.assertEqual(challenge.AUTO_RESUME_POLL_S, 3)
        self.assertEqual(challenge.AUTO_RESUME_TIMEOUT_S, 600)
        self.assertEqual(challenge.AUTO_RESUME_MAX, 2)
        for kind in ("rate_limit", "account_restricted", "browser_unsupported"):
            self.assertFalse(
                challenge.can_auto_resume(kind, auto_resume=True, resume_count=0),
                kind,
            )
        for kind in (
            "login_wall", "captcha_slider", "captcha_click", "captcha_turnstile",
            "captcha_arkose", "sms_or_2fa", "qr_verify", "google_insecure_browser",
        ):
            self.assertFalse(
                challenge.can_auto_resume(kind, auto_resume=False, resume_count=0)
            )
            self.assertTrue(
                challenge.can_auto_resume(kind, auto_resume=True, resume_count=0)
            )
            self.assertTrue(
                challenge.can_auto_resume(kind, auto_resume=True, resume_count=1)
            )
            self.assertFalse(
                challenge.can_auto_resume(kind, auto_resume=True, resume_count=2)
            )

    def test_wait_for_manual_verification_is_strictly_read_only_and_resumes(self):
        clock = _FakeClock()
        page = _StrictReadOnlySpyPage([
            {"text": "请拖动滑块验证", "selectors": {".secsdk-captcha-wrapper"}},
            {"text": "请拖动滑块验证", "selectors": {".secsdk-captcha-wrapper"}},
            {"text": "加载中...", "selectors": set()},  # cleared but no anchor yet
            {
                "text": "上传视频 填写作品标题 简介 话题 封面 创作中心",
                "selectors": {"input[placeholder*='标题']"},
            },
        ], fail_on_mutation=True)

        async def stepping_sleep(sec):
            await clock.sleep(sec)
            if sec == challenge.AUTO_RESUME_POLL_S:
                page.advance()

        resumed = asyncio.run(
            challenge.wait_for_manual_verification(
                page,
                PLATFORMS["douyin"],
                poll_s=challenge.AUTO_RESUME_POLL_S,
                timeout_s=challenge.AUTO_RESUME_TIMEOUT_S,
                sleep=stepping_sleep,
                clock=clock,
                rng=random.Random(1),
            )
        )
        self.assertTrue(resumed)
        # Zero mutating interactions during waiting!
        self.assertEqual(page.mutations, [])
        # Last sleep must be the 2-5s random human settle delay
        self.assertGreaterEqual(clock.sleeps[-1], 2.0)
        self.assertLessEqual(clock.sleeps[-1], 5.0)
        # Preceding sleeps were 3s read-only poll intervals
        self.assertTrue(all(s == 3.0 for s in clock.sleeps[:-1]))

    def test_fill_platform_auto_resume_off_skips_immediately(self):
        page = _StrictReadOnlySpyPage(
            [{"text": "请拖动滑块完成验证", "selectors": {".secsdk-captcha-wrapper"}}],
            fail_on_mutation=False,
        )
        card = {"id": "douyin", "status_key": "running", "status": "填写中", "steps": []}
        logs = []
        meta = empty_meta()
        meta["title"] = "Test Title"

        steps = asyncio.run(
            filler._fill_platform(
                page, PLATFORMS["douyin"], {"video": None, "covers": {}}, meta,
                lambda m, p="": logs.append(m), False, lang="en",
                steps_out=card["steps"], card=card, auto_resume=False,
            )
        )
        self.assertEqual(card["status_key"], "needs_human")
        self.assertEqual(card["challenge"]["kind"], "captcha_slider")
        self.assertFalse(card.get("waiting"))
        self.assertFalse(card["challenge"].get("waiting"))
        self.assertTrue(card.get("cooldown_until"))
        self.assertTrue(all(s["status"] == "skip" for s in steps))
        self.assertGreaterEqual(page.brought_to_front, 1)
        self.assertEqual(len(page.screenshots), 1)
        # Only goto happened; zero click/fill/press/mouse mutations!
        non_goto = [m for m in page.mutations if not m.startswith("goto:")]
        self.assertEqual(non_goto, [])

    def test_fill_platform_auto_resume_on_resumes_and_completes(self):
        clock = _FakeClock()
        ready_state = {
            "url": "https://creator.douyin.com/creator-micro/content/upload",
            "text": "上传视频 填写作品标题 简介 话题 封面 创作中心",
            "selectors": {"input[placeholder*='标题']"},
        }
        page = _StrictReadOnlySpyPage([
            {"text": "请拖动滑块完成验证", "selectors": {".secsdk-captcha-wrapper"}},
            ready_state,
        ], fail_on_mutation=False)

        async def stepping_sleep(sec):
            await clock.sleep(sec)
            if sec == challenge.AUTO_RESUME_POLL_S:
                page.advance()

        card = {"id": "douyin", "status_key": "running", "status": "填写中", "steps": []}
        logs = []
        meta = empty_meta()
        meta["title"] = "After Verify Title"

        with mock.patch("publisher.filler._do_step", return_value=(True, "ok")) as mock_step:
            steps = asyncio.run(
                filler._fill_platform(
                    page, PLATFORMS["douyin"], {"video": "v.mp4", "covers": {}}, meta,
                    lambda m, p="": logs.append(m), False, lang="en",
                    steps_out=card["steps"], card=card,
                    auto_resume=True,
                    resume_poll_s=3, resume_timeout_s=60,
                    resume_sleep=stepping_sleep, resume_clock=clock,
                    resume_rng=random.Random(2),
                )
            )
        self.assertTrue(mock_step.called)
        self.assertEqual(card["status_key"], "running")
        self.assertNotIn("waiting", card)
        self.assertNotIn("challenge", card)
        self.assertTrue(
            any("resumed after manual verification" in m.lower() for m in logs), logs
        )
        self.assertTrue(any(s["status"] == "done" for s in steps))

    def test_fill_platform_auto_resume_timeout_skips_and_sets_cooldown(self):
        clock = _FakeClock()
        page = _StrictReadOnlySpyPage([
            {"text": "请拖动滑块完成验证", "selectors": {".secsdk-captcha-wrapper"}},
        ], fail_on_mutation=False)
        card = {"id": "douyin", "status_key": "running", "status": "填写中", "steps": []}
        logs = []

        steps = asyncio.run(
            filler._fill_platform(
                page, PLATFORMS["douyin"], {"video": "v.mp4", "covers": {}}, empty_meta(),
                lambda m, p="": logs.append(m), False, lang="en",
                steps_out=card["steps"], card=card,
                auto_resume=True,
                resume_poll_s=3, resume_timeout_s=9,
                resume_sleep=clock.sleep, resume_clock=clock,
                resume_rng=random.Random(2),
            )
        )
        self.assertEqual(card["status_key"], "needs_human")
        self.assertFalse(card.get("waiting"))
        self.assertFalse(card["challenge"].get("waiting"))
        self.assertTrue(card.get("cooldown_until"))
        self.assertTrue(all(s["status"] == "skip" for s in steps))
        # Zero click/fill/press/mouse during waiting
        non_goto = [m for m in page.mutations if not m.startswith("goto:")]
        self.assertEqual(non_goto, [])

    def test_fill_platform_auto_resume_stops_on_3rd_challenge(self):
        clock = _FakeClock()
        card = {"id": "douyin", "status_key": "running", "status": "填写中", "steps": []}
        logs = []
        meta = empty_meta()
        meta["title"] = "Title"
        meta["description"] = "Desc"

        page = _StrictReadOnlySpyPage([
            {"text": "上传视频 填写作品标题 简介 话题 封面", "selectors": {"input[placeholder*='标题']"}},
        ], fail_on_mutation=False)

        hit = challenge.ChallengeHit(kind="captcha_slider", detail="slider")
        # 3 consecutive challenges: after goto (#1), before upload (#2), before title (#3 -> STOP!)
        detect_seq = [hit, hit, hit]
        detect_calls = [0]

        async def fake_detect(p, plat=None, *, lang="zh"):
            idx = detect_calls[0]
            detect_calls[0] += 1
            if idx < len(detect_seq):
                return detect_seq[idx]
            return None

        wait_calls = [0]

        async def fake_wait(*args, **kwargs):
            wait_calls[0] += 1
            return True

        with mock.patch("publisher.challenge.detect", side_effect=fake_detect), \
             mock.patch("publisher.challenge.wait_for_manual_verification", side_effect=fake_wait), \
             mock.patch("publisher.filler._do_step", return_value=(True, "ok")):
            steps = asyncio.run(
                filler._fill_platform(
                    page, PLATFORMS["douyin"], {"video": "v.mp4", "covers": {}}, meta,
                    lambda m, p="": logs.append(m), False, lang="en",
                    steps_out=card["steps"], card=card,
                    auto_resume=True,
                    resume_poll_s=3, resume_timeout_s=60,
                    resume_sleep=clock.sleep, resume_clock=clock,
                )
            )
        # Only 2 resumes allowed; 3rd challenge stopped immediately without waiting!
        self.assertEqual(wait_calls[0], 2)
        self.assertEqual(card["status_key"], "needs_human")
        self.assertTrue(card.get("cooldown_until"))
        # Upload succeeded after 2nd resume; title and remaining steps skipped on 3rd challenge
        self.assertEqual(steps[0]["status"], "done")
        self.assertTrue(all(s["status"] == "skip" for s in steps[1:]))

    def test_rate_limit_never_auto_resumes(self):
        clock = _FakeClock()
        page = _StrictReadOnlySpyPage([
            {"text": "操作过于频繁，触发风控 -352 请稍后再试"},
        ], fail_on_mutation=False)
        card = {"id": "bilibili", "status_key": "running", "status": "填写中", "steps": []}

        with mock.patch("publisher.challenge.wait_for_manual_verification") as mock_wait:
            steps = asyncio.run(
                filler._fill_platform(
                    page, PLATFORMS["bilibili"], {"video": "v.mp4", "covers": {}}, empty_meta(),
                    lambda m, p="": None, False, lang="en",
                    steps_out=card["steps"], card=card,
                    auto_resume=True,
                    resume_poll_s=3, resume_timeout_s=60,
                    resume_sleep=clock.sleep, resume_clock=clock,
                )
            )
        mock_wait.assert_not_called()
        self.assertEqual(card["status_key"], "needs_human")
        self.assertEqual(card["challenge"]["kind"], "rate_limit")
        self.assertTrue(card.get("cooldown_until"))
        self.assertTrue(all(s["status"] == "skip" for s in steps))

    def test_run_override_can_only_disable_auto_resume_never_enable(self):
        engine.save_config({"auto_resume_after_verify": False})
        s1 = filler._load_browser_settings({"auto_resume": True})
        self.assertFalse(s1.auto_resume)

        engine.save_config({"auto_resume_after_verify": True})
        s2 = filler._load_browser_settings(None)
        self.assertTrue(s2.auto_resume)
        s3 = filler._load_browser_settings({"auto_resume": False})
        self.assertFalse(s3.auto_resume)


if __name__ == "__main__":
    unittest.main()
