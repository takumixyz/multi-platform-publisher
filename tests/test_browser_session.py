"""Unit tests for publisher.browser_session and engine C1/C8 config helpers.

All Camoucat tests mock ``camoucat`` via ``sys.modules`` so this suite runs
and passes on Python 3.10 with no Camoucat package installed, as well as on
Python 3.11+ with real Camoucat installed.
"""
from __future__ import annotations

import inspect
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from publisher import browser_session as bs
from publisher import engine


def _make_fake_camoucat(
    *,
    version: str = "0.5.12",
    fetched: bool = True,
    fp_generator=None,
    async_new_browser=None,
):
    """Build isolated fake ``camoucat`` module tree for ``sys.modules``."""
    root_mod = types.ModuleType("camoucat")
    root_mod.__version__ = version

    pkgman_mod = types.ModuleType("camoucat.pkgman")
    if fetched:
        pkgman_mod.camoucat_path = lambda download_if_missing=True: Path("/fake/camoucat")
        pkgman_mod.launch_path = lambda root=None: "/fake/camoucat/camoucat.exe"
    else:
        def _missing(download_if_missing=True):
            raise FileNotFoundError("not fetched")
        pkgman_mod.camoucat_path = _missing
        pkgman_mod.launch_path = _missing

    fp_mod = types.ModuleType("camoucat.fingerprints")
    if fp_generator is None:
        fp_mod.generate_fingerprint = lambda os=None: {
            "navigator": {
                "userAgent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:158.0) Gecko/20100101 Firefox/158.0",
                "platform": "Win32",
            },
            "screen": {"width": 1920, "height": 1080},
        }
    else:
        fp_mod.generate_fingerprint = fp_generator

    async_mod = types.ModuleType("camoucat.async_api")
    if async_new_browser is not None:
        async_mod.AsyncNewBrowser = async_new_browser

    root_mod.pkgman = pkgman_mod
    root_mod.fingerprints = fp_mod
    root_mod.async_api = async_mod
    if async_new_browser is not None:
        root_mod.AsyncNewBrowser = async_new_browser

    return {
        "camoucat": root_mod,
        "camoucat.pkgman": pkgman_mod,
        "camoucat.fingerprints": fp_mod,
        "camoucat.async_api": async_mod,
    }


class EngineDirsAndSettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(self.home)}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_profile_dir_backward_compat_and_camoucat_isolation(self):
        self.assertEqual(engine.profile_dir(), self.home / "browser-profile")
        self.assertEqual(engine.profile_dir("chromium"), self.home / "browser-profile")
        self.assertEqual(engine.profile_dir("chrome"), self.home / "browser-profile")
        self.assertEqual(engine.profile_dir("cdp"), self.home / "browser-profile")
        self.assertEqual(
            engine.profile_dir("camoucat"),
            self.home / "browser-profile-camoucat",
        )
        self.assertTrue((self.home / "browser-profile").is_dir())
        self.assertTrue((self.home / "browser-profile-camoucat").is_dir())

    def test_camoucat_identity_file_path(self):
        self.assertEqual(
            engine.camoucat_identity_file(),
            self.home / "camoucat" / "identity.json",
        )

    def test_load_settings_defaults_and_invalid_fallbacks(self):
        s = bs.load_settings()
        self.assertEqual(s.engine, "camoucat")
        self.assertEqual(s.identity, "passthrough")
        self.assertEqual(s.pacing, "safe")
        self.assertEqual(s.cdp_url, "")
        self.assertTrue(s.humanize)
        self.assertFalse(s.auto_resume)

        engine.save_config({
            "browser_engine": "bogus",
            "camoucat_identity": "invalid",
            "pacing": "ludicrous",
            "cdp_url": "http://192.168.1.50:9222",
            "humanize": "yes",
            "auto_resume_after_verify": "true",
        })
        s2 = bs.load_settings()
        self.assertEqual(s2.engine, "camoucat")
        self.assertEqual(s2.identity, "passthrough")
        self.assertEqual(s2.pacing, "safe")
        self.assertEqual(s2.cdp_url, "")
        self.assertTrue(s2.humanize)
        self.assertFalse(s2.auto_resume)

    def test_load_settings_merges_config_and_overrides(self):
        engine.save_config({
            "browser_engine": "chrome",
            "camoucat_identity": "pinned",
            "pacing": "normal",
            "cdp_url": "http://127.0.0.1:9222",
            "humanize": False,
        })
        s = bs.load_settings({"engine": None, "pacing": "fast"})
        self.assertEqual(s.engine, "chrome")
        self.assertEqual(s.identity, "pinned")
        self.assertEqual(s.pacing, "fast")
        self.assertEqual(s.cdp_url, "http://127.0.0.1:9222")
        self.assertFalse(s.humanize)

    def test_c8_auto_resume_override_can_only_turn_off_never_on(self):
        # Default persisted=False: overrides attempting True MUST stay False.
        self.assertFalse(bs.load_settings({"auto_resume": True}).auto_resume)
        self.assertFalse(
            bs.load_settings({"auto_resume_after_verify": True}).auto_resume
        )

        # Persisted=True: stays True unless override explicitly turns it OFF.
        engine.save_config({
            "auto_resume_after_verify": True,
            "auto_resume_accepted_at": "2026-12-15T10:00:00+00:00",
        })
        self.assertTrue(bs.load_settings().auto_resume)
        self.assertTrue(bs.load_settings({"auto_resume": True}).auto_resume)
        self.assertFalse(bs.load_settings({"auto_resume": False}).auto_resume)
        self.assertFalse(
            bs.load_settings({"auto_resume_after_verify": False}).auto_resume
        )


class ChromeAndCdpValidationTest(unittest.TestCase):
    def test_chromium_launch_kwargs_chrome_vs_chromium(self):
        s = bs.BrowserSettings()
        chrome_kw = bs.chromium_launch_kwargs(s, "chrome")
        self.assertEqual(chrome_kw["channel"], "chrome")
        self.assertEqual(chrome_kw["ignore_default_args"], ["--enable-automation"])
        self.assertTrue(chrome_kw["no_viewport"])
        self.assertFalse(chrome_kw["headless"])
        self.assertNotIn("locale", chrome_kw)
        self.assertNotIn("timezone_id", chrome_kw)
        self.assertNotIn("viewport", chrome_kw)

        chromium_kw = bs.chromium_launch_kwargs(s, "chromium")
        self.assertNotIn("channel", chromium_kw)
        self.assertEqual(chromium_kw["ignore_default_args"], ["--enable-automation"])
        self.assertTrue(chromium_kw["no_viewport"])
        self.assertFalse(chromium_kw["headless"])
        self.assertNotIn("locale", chromium_kw)
        self.assertNotIn("timezone_id", chromium_kw)
        self.assertNotIn("viewport", chromium_kw)

    def test_no_msedge_in_chrome_paths_or_module_source(self):
        for plat in ("win32", "darwin", "linux"):
            for path in bs._chrome_candidate_paths(plat):
                self.assertNotIn("msedge", str(path).lower())
        src = inspect.getsource(bs).lower()
        self.assertNotIn("msedge", src)

    def test_loopback_cdp_url_validation(self):
        for ok_url in (
            "http://127.0.0.1:9222",
            "https://127.0.0.1:9222",
            "http://localhost:9222",
            "http://[::1]:9222",
            "ws://127.0.0.1:9222/devtools/browser/abc",
            "wss://localhost:9222/devtools/browser/abc",
        ):
            self.assertTrue(bs.is_loopback_cdp_url(ok_url), ok_url)

        for bad_url in (
            "",
            "   ",
            "http://192.168.1.10:9222",
            "http://10.0.0.5:9222",
            "http://0.0.0.0:9222",
            "http://[::]:9222",
            "http://example.com:9222",
            "http://localhost.evil.com:9222",
            "http://user:pass@127.0.0.1:9222",
            "file:///tmp/x",
            "127.0.0.1:9222",
        ):
            self.assertFalse(bs.is_loopback_cdp_url(bad_url), bad_url)


class CamoucatKwargsAndIdentityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(self.home)}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def _assert_safe_camoucat_kwargs(self, kw: dict):
        self.assertIs(kw["telemetry"], False)
        self.assertIs(kw["persistent_context"], True)
        self.assertIs(kw["headless"], False)
        self.assertEqual(kw["user_data_dir"], str(engine.profile_dir("camoucat")))
        for forbidden in ("disable_coop", "proxy", "proxy_dns", "geoip", "geoip_db"):
            self.assertNotIn(forbidden, kw)

    def test_passthrough_default_mode(self):
        s = bs.BrowserSettings(engine="camoucat", identity="passthrough", humanize=True)
        kw = bs.camoucat_launch_kwargs(s)
        self._assert_safe_camoucat_kwargs(kw)
        self.assertIs(kw["passthrough"], True)
        self.assertIs(kw["humanize"], True)
        for forbidden_with_passthrough in ("os", "fingerprint", "i_know_what_im_doing"):
            self.assertNotIn(forbidden_with_passthrough, kw)
        self.assertFalse(engine.camoucat_identity_file().exists())

    def test_pinned_creates_once_and_reuses_identity_file(self):
        calls = []

        def fake_gen(os=None):
            calls.append(os)
            return {
                "navigator": {"userAgent": f"Firefox-fake-{len(calls)}", "platform": "Win32"},
                "screen": {"width": 1920, "height": 1080},
                "draw_index": len(calls),
            }

        fake_mods = _make_fake_camoucat(fp_generator=fake_gen)
        with mock.patch.dict(sys.modules, fake_mods):
            s = bs.BrowserSettings(engine="camoucat", identity="pinned", humanize=False)
            kw1 = bs.camoucat_launch_kwargs(s)
            kw2 = bs.camoucat_launch_kwargs(s)

        self._assert_safe_camoucat_kwargs(kw1)
        self.assertIs(kw1["humanize"], False)
        self.assertNotIn("passthrough", kw1)
        self.assertEqual(kw1["os"], bs._host_camoucat_os())
        self.assertIs(kw1["i_know_what_im_doing"], True)
        self.assertEqual(len(calls), 1)
        self.assertEqual(kw1["fingerprint"], kw2["fingerprint"])
        self.assertEqual(kw1["fingerprint"]["draw_index"], 1)

        id_file = engine.camoucat_identity_file()
        self.assertTrue(id_file.is_file())
        saved = json.loads(id_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["os"], bs._host_camoucat_os())
        self.assertTrue(saved["created_at"])
        self.assertEqual(saved["fingerprint"], kw1["fingerprint"])

    def test_rotate_mode_uses_host_os_without_identity_file(self):
        # Even if identity.json exists, rotate must NOT read or pass fingerprint.
        id_file = engine.camoucat_identity_file()
        id_file.parent.mkdir(parents=True, exist_ok=True)
        id_file.write_text(
            json.dumps({
                "version": 1,
                "created_at": "2026-12-15T00:00:00+00:00",
                "os": bs._host_camoucat_os(),
                "fingerprint": {"navigator": {"platform": "Win32"}},
            }),
            encoding="utf-8",
        )
        s = bs.BrowserSettings(engine="camoucat", identity="rotate")
        kw = bs.camoucat_launch_kwargs(s)
        self._assert_safe_camoucat_kwargs(kw)
        self.assertEqual(kw["os"], bs._host_camoucat_os())
        self.assertNotIn("fingerprint", kw)
        self.assertNotIn("passthrough", kw)
        self.assertNotIn("i_know_what_im_doing", kw)


class StatusAndFallbackTest(unittest.TestCase):
    def test_fallback_python_too_old(self):
        with mock.patch.object(bs.sys, "version_info", (3, 10, 14, "final", 0)):
            st = bs.camoucat_status()
            self.assertEqual(st, {
                "installed": False,
                "browser_fetched": False,
                "version": "",
                "python_ok": False,
                "reason": "python_too_old",
            })
            with mock.patch.object(bs, "chrome_available", return_value=True):
                self.assertEqual(
                    bs.resolve_engine(bs.BrowserSettings(engine="camoucat")),
                    ("chrome", "python_too_old"),
                )
            with mock.patch.object(bs, "chrome_available", return_value=False):
                self.assertEqual(
                    bs.resolve_engine(bs.BrowserSettings(engine="camoucat")),
                    ("chromium", "python_too_old"),
                )

    def test_fallback_not_installed(self):
        real_import = bs.importlib.import_module

        def fake_import(name, *a, **kw):
            if name == "camoucat" or name.startswith("camoucat."):
                raise ModuleNotFoundError("No module named 'camoucat'")
            return real_import(name, *a, **kw)

        with mock.patch.object(bs.sys, "version_info", (3, 12, 5, "final", 0)), \
             mock.patch.object(bs.importlib, "import_module", side_effect=fake_import):
            st = bs.camoucat_status()
            self.assertTrue(st["python_ok"])
            self.assertFalse(st["installed"])
            self.assertFalse(st["browser_fetched"])
            self.assertEqual(st["reason"], "not_installed")
            with mock.patch.object(bs, "chrome_available", return_value=True):
                self.assertEqual(
                    bs.resolve_engine(bs.BrowserSettings(engine="camoucat")),
                    ("chrome", "not_installed"),
                )
            with mock.patch.object(bs, "chrome_available", return_value=False):
                self.assertEqual(
                    bs.resolve_engine(bs.BrowserSettings(engine="camoucat")),
                    ("chromium", "not_installed"),
                )

    def test_fallback_browser_not_fetched(self):
        fake_mods = _make_fake_camoucat(version="0.5.12", fetched=False)
        with mock.patch.object(bs.sys, "version_info", (3, 12, 5, "final", 0)), \
             mock.patch.dict(sys.modules, fake_mods), \
             mock.patch.dict(os.environ, {"CAMOUCAT_EXECUTABLE_PATH": "", "CAMOUFOX_EXECUTABLE_PATH": ""}), \
             mock.patch.object(bs.importlib.metadata, "version", return_value="0.5.12"):
            st = bs.camoucat_status()
            self.assertTrue(st["python_ok"])
            self.assertTrue(st["installed"])
            self.assertFalse(st["browser_fetched"])
            self.assertEqual(st["version"], "0.5.12")
            self.assertEqual(st["reason"], "browser_not_fetched")
            with mock.patch.object(bs, "chrome_available", return_value=True):
                self.assertEqual(
                    bs.resolve_engine(bs.BrowserSettings(engine="camoucat")),
                    ("chrome", "browser_not_fetched"),
                )
            with mock.patch.object(bs, "chrome_available", return_value=False):
                self.assertEqual(
                    bs.resolve_engine(bs.BrowserSettings(engine="camoucat")),
                    ("chromium", "browser_not_fetched"),
                )

    def test_camoucat_ready_and_explicit_engines(self):
        fake_mods = _make_fake_camoucat(version="0.5.12", fetched=True)
        with mock.patch.object(bs.sys, "version_info", (3, 12, 5, "final", 0)), \
             mock.patch.dict(sys.modules, fake_mods), \
             mock.patch.object(bs.importlib.metadata, "version", return_value="0.5.12"):
            st = bs.camoucat_status()
            self.assertEqual(st["reason"], "")
            self.assertTrue(st["browser_fetched"])
            self.assertEqual(
                bs.resolve_engine(bs.BrowserSettings(engine="camoucat")),
                ("camoucat", ""),
            )

        with mock.patch.object(bs, "chrome_available", return_value=False):
            self.assertEqual(
                bs.resolve_engine(bs.BrowserSettings(engine="chrome")),
                ("chromium", "chrome_not_found"),
            )
        self.assertEqual(
            bs.resolve_engine(bs.BrowserSettings(engine="chromium")),
            ("chromium", ""),
        )
        self.assertEqual(
            bs.resolve_engine(bs.BrowserSettings(engine="cdp")),
            ("cdp", ""),
        )


class ProfileLockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "profile"
        self.dir.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean_profile_does_not_raise(self):
        bs.check_profile_lock(self.dir, "chromium")
        bs.check_profile_lock(self.dir, "chrome")
        bs.check_profile_lock(self.dir, "camoucat")

    def test_chromium_singleton_lock_raises(self):
        (self.dir / "SingletonLock").write_text("1234", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, r"^profile_locked:"):
            bs.check_profile_lock(self.dir, "chromium")
        with self.assertRaisesRegex(RuntimeError, r"^profile_locked:"):
            bs.check_profile_lock(self.dir, "chrome")

    def test_firefox_parent_lock_and_lock_raise(self):
        parent_lock = self.dir / "parent.lock"
        # Non-empty or actively OS-locked parent.lock raises on all platforms.
        parent_lock.write_text("locked", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, r"^profile_locked:"):
            bs.check_profile_lock(self.dir, "camoucat")

        # Empty 0-byte unlocked parent.lock on Windows is Firefox's clean-exit
        # artifact and must NOT false-positive, while an active OS lock MUST raise.
        parent_lock.write_text("", encoding="utf-8")
        if sys.platform.startswith("win"):
            bs.check_profile_lock(self.dir, "camoucat")
            with mock.patch.object(bs, "_is_windows_file_locked", return_value=True):
                with self.assertRaisesRegex(RuntimeError, r"^profile_locked:"):
                    bs.check_profile_lock(self.dir, "camoucat")
        else:
            with self.assertRaisesRegex(RuntimeError, r"^profile_locked:"):
                bs.check_profile_lock(self.dir, "camoucat")
        parent_lock.unlink()

        (self.dir / "lock").write_text("127.0.1.1:+9999", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, r"^profile_locked:"):
            bs.check_profile_lock(self.dir, "camoucat")


class LaunchContextAsyncTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(self.home)}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    async def test_cdp_rejects_non_loopback(self):
        pw = mock.MagicMock()
        pw.chromium.connect_over_cdp = mock.AsyncMock()
        for bad in ("", "http://192.168.1.5:9222", "http://evil.com:9222"):
            with self.assertRaises(ValueError):
                await bs.launch_context(
                    pw, bs.BrowserSettings(engine="cdp", cdp_url=bad)
                )
        pw.chromium.connect_over_cdp.assert_not_called()

    async def test_cdp_reuses_contexts_zero_and_close_never_closes_tabs(self):
        fake_page = mock.MagicMock()
        fake_page.close = mock.AsyncMock()
        fake_ctx = mock.MagicMock()
        fake_ctx.pages = [fake_page]
        fake_ctx.close = mock.AsyncMock()

        fake_browser = mock.MagicMock()
        fake_browser.contexts = [fake_ctx]
        fake_browser.close = mock.AsyncMock()

        pw = mock.MagicMock()
        pw.chromium.connect_over_cdp = mock.AsyncMock(return_value=fake_browser)

        launched = await bs.launch_context(
            pw, bs.BrowserSettings(engine="cdp", cdp_url="http://127.0.0.1:9222")
        )
        self.assertIs(launched.context, fake_ctx)
        self.assertEqual(launched.engine, "cdp")
        self.assertFalse(launched.owns_context)
        pw.chromium.connect_over_cdp.assert_awaited_once_with("http://127.0.0.1:9222")

        await launched.close()
        fake_browser.close.assert_awaited_once()
        fake_ctx.close.assert_not_called()
        fake_page.close.assert_not_called()

    async def test_camoucat_launch_enforces_telemetry_false_and_profile_lock(self):
        captured = {}
        fake_ctx = mock.MagicMock()
        fake_ctx.close = mock.AsyncMock()

        async def fake_async_new_browser(pw_arg, **kwargs):
            captured["pw"] = pw_arg
            captured["kwargs"] = kwargs
            return fake_ctx

        fake_mods = _make_fake_camoucat(
            fetched=True, async_new_browser=fake_async_new_browser
        )
        pw = mock.MagicMock()
        with mock.patch.object(bs.sys, "version_info", (3, 12, 5, "final", 0)), \
             mock.patch.dict(sys.modules, fake_mods), \
             mock.patch.object(bs.importlib.metadata, "version", return_value="0.5.12"):
            launched = await bs.launch_context(
                pw, bs.BrowserSettings(engine="camoucat", identity="passthrough")
            )
            self.assertEqual(launched.engine, "camoucat")
            self.assertTrue(launched.owns_context)
            self.assertIs(captured["pw"], pw)
            self.assertIs(captured["kwargs"]["telemetry"], False)
            self.assertIs(captured["kwargs"]["passthrough"], True)
            self.assertIs(captured["kwargs"]["persistent_context"], True)
            for forbidden in ("disable_coop", "proxy", "geoip"):
                self.assertNotIn(forbidden, captured["kwargs"])

            await launched.close()
            fake_ctx.close.assert_awaited_once()

            # Locked profile raises profile_locked before launching.
            (engine.profile_dir("camoucat") / "lock").write_text("127.0.1.1:+1", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, r"^profile_locked:"):
                await bs.launch_context(
                    pw, bs.BrowserSettings(engine="camoucat", identity="passthrough")
                )

    async def test_chrome_fallback_launch_and_profile_lock(self):
        fake_ctx = mock.MagicMock()
        fake_ctx.close = mock.AsyncMock()
        pw = mock.MagicMock()
        pw.chromium.launch_persistent_context = mock.AsyncMock(return_value=fake_ctx)

        with mock.patch.object(bs.sys, "version_info", (3, 10, 14, "final", 0)), \
             mock.patch.object(bs, "chrome_available", return_value=True):
            launched = await bs.launch_context(
                pw, bs.BrowserSettings(engine="camoucat")
            )
            self.assertEqual(launched.engine, "chrome")
            self.assertTrue(launched.owns_context)
            self.assertEqual(launched.info["fallback_reason"], "python_too_old")
            pw.chromium.launch_persistent_context.assert_awaited_once_with(
                str(engine.profile_dir("chrome")),
                headless=False,
                no_viewport=True,
                ignore_default_args=["--enable-automation"],
                channel="chrome",
            )
            await launched.close()
            fake_ctx.close.assert_awaited_once()

            (engine.profile_dir("chrome") / "SingletonLock").write_text("x", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, r"^profile_locked:"):
                await bs.launch_context(
                    pw, bs.BrowserSettings(engine="camoucat")
                )


if __name__ == "__main__":
    unittest.main()
