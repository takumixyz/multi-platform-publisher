"""Regression tests for critical, high, and medium/low audit fixes."""
from __future__ import annotations

import asyncio
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from publisher import agent_api
from publisher import browser_install as bi
from publisher import browser_session as bs
from publisher import challenge
from publisher import engine
from publisher import filler
from publisher import media_probe
from publisher import metadata
from publisher import platforms
from publisher import quota_guard
from publisher import sample
from publisher import scan
from publisher.server import App, _etag_matches, make_handler

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestSubprocessUtf8AndNoWindow(unittest.TestCase):
    """C1: ffprobe/ffmpeg UTF-8 decoding with Chinese paths and Windows flags."""

    def tearDown(self):
        media_probe.clear_probe_cache()

    def test_probe_media_passes_utf8_and_handles_chinese_path(self):
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "第02期-手工面馆" / "正片.mp4"
            video.parent.mkdir(parents=True)
            video.write_bytes(b"\x00\x00\x00\x18ftypisom")
            seen_kwargs = {}

            def fake_run(cmd, **kwargs):
                seen_kwargs.update(kwargs)
                payload = {
                    "streams": [{
                        "codec_type": "video",
                        "width": 1920,
                        "height": 1080,
                        "codec_name": "h264",
                        "duration": "42.5",
                    }],
                    "format": {
                        "duration": "42.5",
                        "filename": str(video),
                    },
                }
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps(payload, ensure_ascii=False), stderr=""
                )

            with mock.patch.object(media_probe.shutil, "which", return_value="ffprobe"), \
                 mock.patch.object(media_probe.subprocess, "run", side_effect=fake_run):
                info = media_probe.probe_media(video)

            self.assertEqual(seen_kwargs.get("encoding"), "utf-8")
            self.assertEqual(seen_kwargs.get("errors"), "replace")
            self.assertIsNone(info["error"])
            self.assertTrue(info["has_video_stream"])
            self.assertEqual(info["width"], 1920)
            self.assertEqual(info["duration"], 42.5)

    def test_probe_media_catches_unicode_error(self):
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "中文.mp4"
            video.write_bytes(b"\x00\x00\x00\x18ftypisom")
            with mock.patch.object(media_probe.shutil, "which", return_value="ffprobe"), \
                 mock.patch.object(
                     media_probe.subprocess,
                     "run",
                     side_effect=UnicodeDecodeError("gbk", b"\xff", 0, 1, "bad"),
                 ):
                info = media_probe.probe_media(video)
                dur = media_probe.probe_duration(video)
            self.assertIsNotNone(info["error"])
            self.assertIsNone(dur)

    def test_sample_make_video_passes_utf8_and_falls_back_on_unicode_error(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "第01期-测试" / "正片.mp4"
            out.parent.mkdir(parents=True)
            seen_kwargs = {}

            def fake_run(cmd, **kwargs):
                seen_kwargs.update(kwargs)
                raise UnicodeDecodeError("cp1252", b"\xff", 0, 1, "bad")

            with mock.patch.object(sample.shutil, "which", return_value="ffmpeg"), \
                 mock.patch.object(sample.subprocess, "run", side_effect=fake_run):
                sample._make_video(out, True, "test")

            self.assertEqual(seen_kwargs.get("encoding"), "utf-8")
            self.assertEqual(seen_kwargs.get("errors"), "replace")
            self.assertTrue(out.exists())
            self.assertGreater(out.stat().st_size, 0)


class TestBrowserSessionLockingAndFallback(unittest.TestCase):
    """C2 & H19: _BrowserSession locking/cleanup, stale POSIX locks, chrome fallback."""

    def test_browser_session_concurrent_start_and_close(self):
        session = filler._BrowserSession()
        starts = []

        def worker():
            err = session.ensure_started()
            self.assertIsNone(err)
            starts.append((id(session._loop), id(session._thread)))

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        self.assertEqual(len(starts), 8)
        self.assertIsNotNone(session._loop)
        self.assertIsNotNone(session._thread)
        self.assertTrue(session._thread.is_alive())
        self.assertEqual(len(set(starts)), 1)
        self.assertEqual(starts[0], (id(session._loop), id(session._thread)))

        # Submit timeout should cancel the pending coroutine cleanly.
        cancelled = threading.Event()

        async def slow():
            try:
                await asyncio.sleep(5)
                return "never"
            except asyncio.CancelledError:
                cancelled.set()
                raise

        import concurrent.futures
        with self.assertRaises(concurrent.futures.TimeoutError):
            session.submit(slow, timeout=0.05)
        self.assertTrue(cancelled.wait(timeout=2), "timed-out future was not cancelled")

        session.close(timeout=5)
        self.assertIsNone(session._loop)
        self.assertIsNone(session._thread)

    def test_stale_posix_lock_symlink_is_cleaned(self):
        with tempfile.TemporaryDirectory() as td:
            profile = Path(td)
            local_host = socket.gethostname()
            with mock.patch.object(bs.os.path, "lexists", side_effect=lambda p: str(p).endswith("SingletonLock")), \
                 mock.patch.object(bs.os.path, "islink", return_value=True), \
                 mock.patch.object(bs.os, "readlink", return_value=f"{local_host}-999999"), \
                 mock.patch.object(bs, "_pid_is_alive", return_value=False), \
                 mock.patch.object(Path, "unlink") as unlink_mock:
                bs.check_profile_lock(profile, "chromium")
            unlink_mock.assert_called_once()

    def test_live_posix_lock_symlink_raises(self):
        with tempfile.TemporaryDirectory() as td:
            profile = Path(td)
            local_host = socket.gethostname()
            with mock.patch.object(bs.os.path, "lexists", side_effect=lambda p: str(p).endswith("SingletonLock")), \
                 mock.patch.object(bs.os.path, "islink", return_value=True), \
                 mock.patch.object(bs.os, "readlink", return_value=f"{local_host}-{os.getpid()}"), \
                 mock.patch.object(bs, "_pid_is_alive", return_value=True):
                with self.assertRaisesRegex(RuntimeError, "profile_locked"):
                    bs.check_profile_lock(profile, "chromium")

    def test_launch_context_chrome_runtime_failure_falls_back_to_chromium(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            calls = []

            class FakeChromium:
                async def launch_persistent_context(self, profile_dir, **kwargs):
                    calls.append(dict(kwargs))
                    if kwargs.get("channel") == "chrome":
                        raise RuntimeError("Chrome binary failed to launch")
                    return "CHROMIUM_CTX"

            class FakePW:
                chromium = FakeChromium()

            settings = bs.BrowserSettings(engine="chrome")
            with mock.patch.object(bs, "resolve_engine", return_value=("chrome", "")), \
                 mock.patch.object(bs._engine, "profile_dir", return_value=base / "prof"), \
                 mock.patch.object(bs, "check_profile_lock"):
                handle = asyncio.run(bs.launch_context(FakePW(), settings))

            self.assertEqual(handle.context, "CHROMIUM_CTX")
            self.assertEqual(handle.engine, "chromium")
            self.assertEqual(handle.info["fallback_reason"], "chrome_launch_failed")
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0].get("channel"), "chrome")
            self.assertNotIn("channel", calls[1])


class TestCover6x7AndHttpCaching(unittest.TestCase):
    """H1 & H15: 6x7 cover scanning, detail API, /api/cover ETag/304."""

    def test_scan_classifies_6x7_and_colon_variant(self):
        self.assertIn("6x7", scan.COVER_RATIOS)
        self.assertEqual(scan.classify_cover("cover-6x7.jpg"), "6x7")
        self.assertEqual(scan.classify_cover("封面-6:7.png"), "6x7")
        self.assertEqual(scan.classify_cover("封面6x7.webp"), "6x7")

    def test_server_exposes_6x7_cover_and_etag_304(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            ep_dir = base / "episodes" / "ep01"
            ep_dir.mkdir(parents=True)
            (ep_dir / "video.mp4").write_bytes(b"\x00\x00\x00\x18ftypisom")
            (ep_dir / "cover-6x7.jpg").write_bytes(b"\xff\xd8\xff\xe0fakejpg")
            (ep_dir / "publish.json").write_text(
                json.dumps({"title": "测试6x7"}), encoding="utf-8"
            )
            with mock.patch.dict(
                os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(base / "home")}
            ):
                app = App(root=str(base / "episodes"))
                httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
                port = httpd.server_address[1]
                t = threading.Thread(target=httpd.serve_forever, daemon=True)
                t.start()
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/api/episode?episode_id=ep01&lang=en",
                        timeout=5,
                    ) as resp:
                        detail = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(detail["ok"])
                    covers_by_ratio = {
                        c["ratio"]: c for c in detail["assets"]["covers"]
                    }
                    self.assertIn("6x7", covers_by_ratio)
                    self.assertIsNotNone(covers_by_ratio["6x7"]["url"])

                    cover_url = f"http://127.0.0.1:{port}/api/cover?episode_id=ep01&ratio=6x7"
                    with urllib.request.urlopen(cover_url, timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        etag = resp.headers.get("ETag")
                        self.assertTrue(etag)
                        self.assertEqual(resp.read(), b"\xff\xd8\xff\xe0fakejpg")

                    req304 = urllib.request.Request(
                        cover_url, headers={"If-None-Match": etag}
                    )
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(req304, timeout=5)
                    self.assertEqual(ctx.exception.code, 304)
                finally:
                    httpd.shutdown()
                    httpd.server_close()
                    t.join(timeout=2)


class TestFillerErrorFinalization(unittest.TestCase):
    """H2: error branches set error, finished_at, and fail stuck running cards."""

    def test_run_real_fill_browser_launch_failure_finalizes_cards(self):
        with tempfile.TemporaryDirectory() as td:
            ep_dir = Path(td) / "ep01"
            ep_dir.mkdir()
            (ep_dir / "video.mp4").write_bytes(b"\x00\x00\x00\x18ftypisom")
            (ep_dir / "publish.json").write_text(
                json.dumps({"title": "Demo"}), encoding="utf-8"
            )
            ep = scan.scan_root(Path(td))[0]
            run = engine.REGISTRY.create(
                {
                    "id": "test-err-run",
                    "status": "running",
                    "lang": "en",
                    "parallel": False,
                    "platforms": [
                        {"id": "bilibili", "status": "Running", "status_key": "running", "steps": []}
                    ],
                    "log": [],
                }
            )

            async def boom(*args, **kwargs):
                raise RuntimeError("boom launch")

            with mock.patch.object(filler, "playwright_status", return_value=(True, "")), \
                 mock.patch.object(filler.SESSION, "ensure_context", side_effect=boom):
                filler.run_real_fill(run, Path(td), ep)
            filler.SESSION.close(timeout=5)
            self.assertEqual(run["status"], "error")
            self.assertIn("boom launch", run.get("error", ""))
            self.assertTrue(run.get("finished_at"))
            self.assertEqual(run["platforms"][0]["status_key"], "failed")


class TestCachingAtomicityAndConcurrency(unittest.TestCase):
    """H15, H16, H17, H18: caches, RunRegistry, atomic JSON, install single-flight, ISO Z."""

    def tearDown(self):
        media_probe.clear_probe_cache()
        with quota_guard._HASH_CACHE_LOCK:
            quota_guard._HASH_CACHE.clear()

    def test_iso_z_timestamps_python_310_compat(self):
        dt1 = platforms.parse_schedule("2027-01-15T20:00:00Z")
        self.assertIsNotNone(dt1)
        self.assertIsNotNone(dt1.tzinfo)
        dt2 = challenge._parse_iso("2027-01-15T20:00:00Z")
        self.assertIsNotNone(dt2)
        self.assertIsNotNone(dt2.tzinfo)

    def test_media_probe_and_quota_hash_cache_invalidation(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "clip.mp4"
            f.write_bytes(b"first-content")
            h1 = quota_guard.compute_media_hash(f)
            h2 = quota_guard.compute_media_hash(f)
            self.assertEqual(h1, h2)
            # Modify file size so stat key changes.
            f.write_bytes(b"second-different-content")
            h3 = quota_guard.compute_media_hash(f)
            self.assertNotEqual(h1, h3)

            calls = {"n": 0}

            def fake_run(cmd, **kwargs):
                calls["n"] += 1
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps({"streams": [], "format": {"duration": "12.0"}}),
                    stderr="",
                )

            with mock.patch.object(media_probe.shutil, "which", return_value="ffprobe"), \
                 mock.patch.object(media_probe.subprocess, "run", side_effect=fake_run):
                media_probe.probe_media(f)
                media_probe.probe_media(f)
                # probe_duration should reuse cached duration from probe_media!
                self.assertEqual(media_probe.probe_duration(f), 12.0)
                self.assertEqual(calls["n"], 1)

    def test_run_registry_snapshot_isolation_and_eviction(self):
        reg = engine.RunRegistry(max_runs=10)
        for i in range(13):
            reg.create({"id": f"r{i}", "status": "done", "log": [f"line-{i}"]})
        reg.create({"id": "active", "status": "running", "log": ["live"]})
        self.assertLessEqual(len(reg._runs), 10)
        self.assertIsNotNone(reg.get("active"))
        snap = reg.snapshot("active")
        snap["log"].append("mutated")
        self.assertEqual(reg.get("active")["log"], ["live"])

    def test_write_json_atomic_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "sub" / "data.json"
            engine.write_json_atomic(target, {"中文": [1, 2, 3]})
            self.assertEqual(
                json.loads(target.read_text(encoding="utf-8")),
                {"中文": [1, 2, 3]},
            )

    def test_browser_install_single_flight_and_timeout(self):
        gate = threading.Event()
        entered = threading.Event()

        class BlockingPopen:
            def __init__(self):
                self.killed = False
                self.stdout = self._iter()

            def _iter(self):
                entered.set()
                gate.wait(timeout=5)
                yield "done\n"

            def poll(self):
                return None if not self.killed and not gate.is_set() else 0

            def wait(self, timeout=None):
                if not gate.wait(timeout=timeout or 0.05):
                    raise subprocess.TimeoutExpired("cmd", timeout or 0.05)
                return 0

            def terminate(self):
                self.killed = True
                gate.set()

            def kill(self):
                self.killed = True
                gate.set()

        results = {}

        def run_first():
            with mock.patch.object(bi.sys, "version_info", (3, 12, 0, "final", 0)), \
                 mock.patch.object(bi.subprocess, "Popen", return_value=BlockingPopen()):
                results["first"] = bi.install_camoucat(timeout=5.0)

        t = threading.Thread(target=run_first)
        t.start()
        self.assertTrue(entered.wait(timeout=3))
        second = bi.install_camoucat()
        self.assertFalse(second["ok"])
        self.assertEqual(second["error"], "install_in_progress")
        gate.set()
        t.join(timeout=5)

    def test_browser_install_timeout_kills_hung_subprocess(self):
        proc_box = {}

        class HungPopen:
            def __init__(self):
                self.terminated = False
                self.gate = threading.Event()
                self.stdout = self._iter()
                proc_box["p"] = self

            def _iter(self):
                self.gate.wait(timeout=5)
                return iter(())

            def poll(self):
                return None if not self.terminated else -15

            def wait(self, timeout=None):
                if not self.terminated:
                    self.gate.wait(timeout=timeout or 0.05)
                return -15 if self.terminated else 0

            def terminate(self):
                self.terminated = True
                self.gate.set()

            def kill(self):
                self.terminated = True
                self.gate.set()

        with mock.patch.object(bi.sys, "version_info", (3, 12, 0, "final", 0)), \
             mock.patch.object(bi.subprocess, "Popen", return_value=HungPopen()):
            res = bi.install_camoucat(timeout=0.1)

        self.assertFalse(res["ok"])
        self.assertTrue(proc_box["p"].terminated)


class TestPackagingWebAndFlutterStaticGuards(unittest.TestCase):
    """H3, H6, H7, H22, H23, H24 and Flutter static invariants."""

    def test_windows_installer_bom_and_deleteuserdata_param(self):
        raw = (REPO_ROOT / "packaging" / "windows" / "installer.iss").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "installer.iss must have UTF-8 BOM")
        text = raw.decode("utf-8-sig")
        self.assertIn("HasDeleteUserDataParam", text)
        self.assertIn("/DELETEUSERDATA", text)

    def test_unix_uninstall_scripts_no_15char_comm_bug_and_lf(self):
        for rel in [
            "packaging/linux/uninstall.sh",
            "packaging/macos/uninstall.command",
            "packaging/macos/make-dmg.sh",
            "start-macos.command",
        ]:
            raw = (REPO_ROOT / rel).read_bytes()
            self.assertNotIn(b"\r\n", raw, f"{rel} must use LF line endings")
        linux_text = (REPO_ROOT / "packaging/linux/uninstall.sh").read_text(encoding="utf-8")
        self.assertNotIn('pkill -x "multi_platform_publisher"', linux_text)
        mac_text = (REPO_ROOT / "packaging/macos/uninstall.command").read_text(encoding="utf-8")
        self.assertNotIn('pgrep -x "multi_platform_publisher"', mac_text)
        dmg_text = (REPO_ROOT / "packaging/macos/make-dmg.sh").read_text(encoding="utf-8")
        self.assertIn("trap ", dmg_text)

    def test_web_css_and_js_invariants(self):
        css = (REPO_ROOT / "web/style.css").read_text(encoding="utf-8")
        self.assertIn("color-scheme:", css)
        self.assertIn(".status.pending::before", css)
        self.assertIn(".status.failed::before", css)
        self.assertIn(".status.running::before", css)
        self.assertIn("-webkit-backdrop-filter", css)
        js = (REPO_ROOT / "web/app.js").read_text(encoding="utf-8")
        self.assertIn("isComposing", js)
        self.assertNotIn("setInterval(", js)
        html = (REPO_ROOT / "web/index.html").read_text(encoding="utf-8")
        self.assertNotIn('id="set-cdp-url" class="link-input"', html)

    def test_flutter_shader_entitlements_manifest_and_radius_guard(self):
        # 1. Shader smoothstep must never have edge0 > edge1 and must clamp radius.
        frag = (REPO_ROOT / "app/shaders/liquid_glass.frag").read_text(encoding="utf-8")
        self.assertIn("IMPELLER_TARGET_OPENGLES", frag)
        self.assertIn("clamp(uRadius", frag)
        for m in re.finditer(r"smoothstep\(\s*([0-9.]+)\s*(?:\*\s*\w+\s*)?,\s*([0-9.]+)", frag):
            self.assertLess(float(m.group(1)), float(m.group(2)), m.group(0))

        # 2. Release.entitlements & runner.exe.manifest valid XML with required keys.
        ent = ET.parse(REPO_ROOT / "app/macos/Runner/Release.entitlements").getroot()
        keys = [el.text for el in ent.findall(".//key")]
        self.assertIn("com.apple.security.network.server", keys)
        self.assertIn("com.apple.security.cs.allow-jit", keys)

        man_text = (REPO_ROOT / "app/windows/runner/runner.exe.manifest").read_text(encoding="utf-8")
        ET.fromstring(man_text)
        self.assertIn("longPathAware", man_text)
        self.assertIn("UTF-8", man_text)

        # 3. Mirror app/test/radius_guard_test.dart across app/lib/**/*.dart.
        patterns = [
            re.compile(r"BorderRadius\.circular\(\s*[0-9]"),
            re.compile(r"Radius\.circular\(\s*[0-9]"),
            re.compile(r"Radius\.elliptical\(\s*[0-9]"),
            re.compile(r"\bborderRadius:\s*[0-9]"),
            re.compile(r"\bcornerRadius:\s*[0-9]"),
            re.compile(r"\bradius:\s*[0-9]"),
        ]
        offenders = []
        for dart_file in (REPO_ROOT / "app/lib").rglob("*.dart"):
            src = dart_file.read_text(encoding="utf-8")
            for pat in patterns:
                for m in pat.finditer(src):
                    ls = src.rfind("\n", 0, m.start()) + 1
                    le = src.find("\n", m.start())
                    if le < 0:
                        le = len(src)
                    line = src[ls:le]
                    if "CupertinoActivityIndicator" in line:
                        continue
                    offenders.append(f"{dart_file.name}: {line.strip()}")
        self.assertEqual(offenders, [], f"Stray radius literals: {offenders}")

        # 4. logo.svg must not contain heavy feGaussianBlur filters.
        logo = (REPO_ROOT / "app/assets/logo.svg").read_text(encoding="utf-8")
        ET.fromstring(logo)
        self.assertNotIn("feGaussianBlur", logo)

        # 5. MaterialApp with non-English supportedLocales must provide localizationsDelegates.
        main_dart = (REPO_ROOT / "app/lib/main.dart").read_text(encoding="utf-8")
        self.assertIn("localizationsDelegates:", main_dart)
        self.assertIn("_AnyLocaleMaterialLocalizationsDelegate", main_dart)
        self.assertIn("_AnyLocaleCupertinoLocalizationsDelegate", main_dart)

        # 6. Reusable leaf buttons/popups must guard Flexible with maxWidth.isFinite.
        glass_dart = (REPO_ROOT / "app/lib/src/glass.dart").read_text(encoding="utf-8")
        widgets_dart = (REPO_ROOT / "app/lib/src/widgets.dart").read_text(encoding="utf-8")
        self.assertIn("constraints.maxWidth.isFinite", glass_dart)
        self.assertIn("constraints.maxWidth.isFinite", widgets_dart)

    def test_retry_platform_real_propagates_and_clears_error(self):
        with tempfile.TemporaryDirectory() as td:
            ep_dir = Path(td) / "ep01"
            ep_dir.mkdir()
            (ep_dir / "video.mp4").write_bytes(b"\x00\x00\x00\x18ftypisom")
            (ep_dir / "publish.json").write_text(
                json.dumps({"title": "Demo"}), encoding="utf-8"
            )
            ep = scan.scan_root(Path(td))[0]
            run = engine.REGISTRY.create(
                {
                    "id": "test-retry-err",
                    "status": "error",
                    "error": "stale error",
                    "lang": "en",
                    "parallel": False,
                    "platforms": [
                        {"id": "bilibili", "status": "Failed", "status_key": "failed", "steps": []}
                    ],
                    "log": [],
                }
            )
            # 1. Cooldown refusal sets run["error"] and finishes cleanly.
            with mock.patch.object(
                filler.challenge,
                "get_active_cooldown",
                return_value={"remaining_seconds": 42, "cooldown_until": "2099-01-01T00:00:00+00:00"},
            ):
                filler.retry_platform_real(run, Path(td), ep, "bilibili")
            self.assertEqual(run["status"], "error")
            self.assertIn("cooldown", run.get("error", "").lower())
            self.assertTrue(run.get("finished_at"))

            # 2. Failed sub-fill propagates sub["error"] onto parent run.
            def fake_fail(sub, *a, **kw):
                with engine.REGISTRY._lock:
                    sub["status"] = "error"
                    sub["error"] = "retry_boom"
                    sub["finished_at"] = "2026-12-16T00:00:00+00:00"

            with mock.patch.object(filler.challenge, "get_active_cooldown", return_value=None), \
                 mock.patch.object(filler, "run_real_fill", side_effect=fake_fail):
                filler.retry_platform_real(run, Path(td), ep, "bilibili")
            self.assertEqual(run["status"], "error")
            self.assertEqual(run.get("error"), "retry_boom")

            # 3. Successful retry clears stale run["error"].
            def fake_ok(sub, *a, **kw):
                with engine.REGISTRY._lock:
                    sub["status"] = "done"
                    sub["finished_at"] = "2026-12-16T00:00:05+00:00"

            with mock.patch.object(filler.challenge, "get_active_cooldown", return_value=None), \
                 mock.patch.object(filler, "run_real_fill", side_effect=fake_ok):
                filler.retry_platform_real(run, Path(td), ep, "bilibili")
            self.assertEqual(run["status"], "done")
            self.assertNotIn("error", run)

    def test_install_failure_sets_run_error_and_snapshot_is_race_free(self):
        # Verify /api/browser/install failure surfaces top-level run["error"].
        with tempfile.TemporaryDirectory() as td:
            app = App(root=td)
            handler_cls = make_handler(app)
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            try:
                with mock.patch.object(
                    bi,
                    "install_camoucat",
                    return_value={"ok": False, "steps": [], "error": "python_too_old"},
                ):
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/browser/install",
                        data=json.dumps({"target": "camoucat"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        start = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(start["ok"])
                    run_id = start["run_id"]
                    deadline = time.monotonic() + 5.0
                    snap = None
                    while time.monotonic() < deadline:
                        with urllib.request.urlopen(
                            f"http://127.0.0.1:{port}/api/run?id={run_id}", timeout=5
                        ) as r:
                            snap = json.loads(r.read().decode("utf-8"))["run"]
                        if snap["status"] != "running":
                            break
                        time.sleep(0.05)
                    self.assertEqual(snap["status"], "error")
                    self.assertEqual(snap["error"], "python_too_old")
            finally:
                httpd.shutdown()
                httpd.server_close()
                t.join(timeout=2)

        # Concurrent mutations under REGISTRY._lock + REGISTRY.snapshot must not race.
        run = engine.REGISTRY.create(
            {
                "id": "race-check-run",
                "status": "running",
                "platforms": [{"id": "bilibili", "status_key": "running", "steps": []}],
                "login_results": {},
                "log": [],
            }
        )
        errors = []
        stop = threading.Event()

        def mutator():
            for i in range(150):
                with engine.REGISTRY._lock:
                    card = run["platforms"][0]
                    card["steps"].append({"key": f"s{i}", "status": "done"})
                    card["challenge"] = {"kind": "captcha", "i": i}
                    card.pop("challenge", None)
                    run["login_results"][f"p{i % 10}"] = {"logged_in": True}
            stop.set()

        def reader():
            while not stop.is_set():
                try:
                    snap = engine.REGISTRY.snapshot("race-check-run")
                    self.assertIsNotNone(snap)
                except Exception as exc:
                    errors.append(exc)

        tm = threading.Thread(target=mutator)
        tr = threading.Thread(target=reader)
        tm.start()
        tr.start()
        tm.join()
        tr.join()
        self.assertEqual(errors, [])


class TestRound2AuditFixes(unittest.TestCase):
    """Regression tests for Round 2 concurrency, lock, POSIX/Win32, and hygiene fixes."""

    def test_concurrent_save_platform_override_preserves_all_platforms(self):
        with tempfile.TemporaryDirectory() as td:
            ep_dir = Path(td)
            (ep_dir / "publish.json").write_text(
                json.dumps({"title": "Base", "platforms": {}}), encoding="utf-8"
            )
            pids = ["douyin", "xiaohongshu", "bilibili", "youtube", "tiktok", "kuaishou"]
            errors = []

            def writer(pid: str):
                try:
                    for i in range(5):
                        metadata.save_platform_override(
                            ep_dir, pid, {"title": f"{pid}-title-{i}"}, lang="en"
                        )
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=writer, args=(p,)) for p in pids]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=10)

            self.assertEqual(errors, [])
            raw = json.loads((ep_dir / "publish.json").read_text(encoding="utf-8"))
            for pid in pids:
                self.assertIn(pid, raw["platforms"])
                self.assertEqual(raw["platforms"][pid]["title"], f"{pid}-title-4")

    def test_unified_cooldown_lock_and_lowercase_z_parsing(self):
        # Lowercase 'z' timestamp must normalize in quota_guard._parse_iso.
        dt = quota_guard._parse_iso("2027-01-15T20:00:00z")
        self.assertIsNotNone(dt)
        self.assertIsNotNone(dt.tzinfo)

        # challenge.record_cooldown and quota_guard.record_cooldown must share engine._FILE_LOCK.
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": td}):
                errors = []

                def from_challenge():
                    try:
                        for pid in ("douyin", "bilibili", "weibo", "zhihu"):
                            challenge.record_cooldown(pid, "rate_limit", seconds=120)
                    except Exception as exc:
                        errors.append(exc)

                def from_quota():
                    try:
                        for pid in ("xiaohongshu", "youtube", "tiktok", "kuaishou"):
                            quota_guard.record_cooldown(
                                pid, "2099-01-01T00:00:00z", reason="burst"
                            )
                    except Exception as exc:
                        errors.append(exc)

                t1 = threading.Thread(target=from_challenge)
                t2 = threading.Thread(target=from_quota)
                t1.start()
                t2.start()
                t1.join(timeout=10)
                t2.join(timeout=10)

                self.assertEqual(errors, [])
                data = json.loads((Path(td) / "cooldowns.json").read_text(encoding="utf-8"))
                expected = {
                    "douyin", "bilibili", "weibo", "zhihu",
                    "xiaohongshu", "youtube", "tiktok", "kuaishou",
                }
                self.assertTrue(expected.issubset(set(data.keys())), f"Missing keys: {expected - set(data.keys())}")

    def test_posix_stale_parent_lock_and_win32_access_denied_pid_alive(self):
        # On POSIX, unlocked 0-byte parent.lock does not brick Camoucat profile; locked does.
        with tempfile.TemporaryDirectory() as td:
            profile = Path(td)
            parent_lock = profile / "parent.lock"
            parent_lock.write_text("", encoding="utf-8")
            with mock.patch.object(bs.sys, "platform", "linux"), \
                 mock.patch.object(bs, "_is_posix_file_locked", return_value=False):
                bs.check_profile_lock(profile, "camoucat")
            with mock.patch.object(bs.sys, "platform", "linux"), \
                 mock.patch.object(bs, "_is_posix_file_locked", return_value=True):
                with self.assertRaisesRegex(RuntimeError, r"^profile_locked:"):
                    bs.check_profile_lock(profile, "camoucat")

        # On Windows, ERROR_ACCESS_DENIED (5) from OpenProcess means process is alive.
        import ctypes
        fake_kernel32 = mock.MagicMock()
        fake_kernel32.OpenProcess.return_value = 0
        with mock.patch.object(bs.sys, "platform", "win32"), \
             mock.patch.object(ctypes, "WinDLL", return_value=fake_kernel32, create=True), \
             mock.patch.object(ctypes, "get_last_error", return_value=5, create=True):
            self.assertTrue(bs._pid_is_alive(4))
        with mock.patch.object(bs.sys, "platform", "win32"), \
             mock.patch.object(ctypes, "WinDLL", return_value=fake_kernel32, create=True), \
             mock.patch.object(ctypes, "get_last_error", return_value=87, create=True):
            self.assertFalse(bs._pid_is_alive(999999))

        # On real Windows, an exited child whose handle is still open must report dead.
        if sys.platform.startswith("win"):
            proc = subprocess.Popen([sys.executable, "-c", "pass"])
            proc.wait(timeout=10)
            try:
                self.assertFalse(bs._pid_is_alive(proc.pid))
            finally:
                proc.stdout and proc.stdout.close()

        # On real POSIX, exercise real child-process flock, lockf, 0444 read-only lockf, and ENOENT.
        if not sys.platform.startswith("win"):
            with tempfile.TemporaryDirectory() as td:
                lock_path = Path(td) / "parent.lock"
                lock_path.write_text("", encoding="utf-8")
                self.assertFalse(bs._is_posix_file_locked(lock_path))
                self.assertFalse(bs._is_posix_file_locked(Path(td) / "missing.lock"))

                for code in (
                    "import fcntl, sys, time; f=open(sys.argv[1], 'r+'); "
                    "fcntl.flock(f, fcntl.LOCK_EX); print('READY', flush=True); time.sleep(10)",
                    "import fcntl, sys, time; f=open(sys.argv[1], 'r+'); "
                    "fcntl.lockf(f, fcntl.LOCK_EX); print('READY', flush=True); time.sleep(10)",
                    "import fcntl, os, sys, time; f=open(sys.argv[1], 'r+'); "
                    "fcntl.lockf(f, fcntl.LOCK_EX); os.chmod(sys.argv[1], 0o444); "
                    "print('READY', flush=True); time.sleep(10)",
                ):
                    os.chmod(lock_path, 0o644)
                    proc = subprocess.Popen(
                        [sys.executable, "-c", code, str(lock_path)],
                        stdout=subprocess.PIPE,
                        text=True,
                    )
                    try:
                        self.assertEqual(proc.stdout.readline().strip(), "READY")
                        self.assertTrue(bs._is_posix_file_locked(lock_path))
                    finally:
                        proc.kill()
                        proc.wait(timeout=5)
                        if proc.stdout:
                            proc.stdout.close()
                        os.chmod(lock_path, 0o644)

    def test_browser_status_data_no_double_probe(self):
        cam_calls = [0]
        chrome_calls = [0]

        def fake_cam():
            cam_calls[0] += 1
            return {
                "installed": False,
                "browser_fetched": False,
                "version": "",
                "python_ok": True,
                "reason": "not_installed",
            }

        def fake_chrome():
            chrome_calls[0] += 1
            return True

        with tempfile.TemporaryDirectory() as td, \
             mock.patch.dict(os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": td}), \
             mock.patch.object(bs, "camoucat_status", side_effect=fake_cam), \
             mock.patch.object(bs, "chrome_available", side_effect=fake_chrome):
            data, _ = agent_api.browser_status_data()

        self.assertEqual(data["effective_engine"], "chrome")
        self.assertEqual(cam_calls[0], 1, "camoucat_status() probed more than once")
        self.assertEqual(chrome_calls[0], 1, "chrome_available() probed more than once")

    def test_browser_session_job_lock_serializes_concurrent_jobs(self):
        session = filler._BrowserSession()
        active = [0]
        max_active = [0]
        order = []

        async def job(name: str, delay: float):
            async with session.job_lock():
                active[0] += 1
                max_active[0] = max(max_active[0], active[0])
                order.append(f"start:{name}")
                await asyncio.sleep(delay)
                order.append(f"end:{name}")
                active[0] -= 1
                return name

        try:
            results = []
            t1 = threading.Thread(target=lambda: results.append(session.submit(lambda: job("a", 0.08))))
            t2 = threading.Thread(target=lambda: results.append(session.submit(lambda: job("b", 0.05))))
            t1.start()
            t2.start()
            t1.join(timeout=5)
            t2.join(timeout=5)
        finally:
            session.close(timeout=5)

        self.assertEqual(sorted(results), ["a", "b"])
        self.assertEqual(max_active[0], 1, f"Jobs overlapped: {order}")
        self.assertEqual(len(order), 4)
        self.assertEqual(order[0].split(":")[1], order[1].split(":")[1])
        self.assertEqual(order[2].split(":")[1], order[3].split(":")[1])

    def test_etag_matches_comma_separated_and_wildcard(self):
        etag = 'W/"abc-123"'
        self.assertTrue(_etag_matches(etag, etag))
        self.assertTrue(_etag_matches('"abc-123"', etag))
        self.assertTrue(_etag_matches('W/"other", W/"abc-123", "zzz"', etag))
        self.assertTrue(_etag_matches("*", etag))
        self.assertFalse(_etag_matches('W/"other", "zzz"', etag))
        self.assertFalse(_etag_matches("", etag))

    def test_browser_install_bounds_output_lines(self):
        class NoisyPopen:
            def __init__(self):
                self.stdout = (f"line-{i}\n" for i in range(2500))
                self.returncode = 0

            def poll(self):
                return 0

            def wait(self, timeout=None):
                return 0

            def terminate(self):
                pass

            def kill(self):
                pass

        with mock.patch.object(bi.subprocess, "Popen", return_value=NoisyPopen()):
            res = bi._run_streaming(["python", "-c", "pass"], "noisy", None, timeout=5.0)
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["lines"]), bi._MAX_OUTPUT_LINES)
        self.assertEqual(res["lines"][0], "line-500")
        self.assertEqual(res["lines"][-1], "line-2499")

    def test_challenge_snapshot_prunes_old_files(self):
        with tempfile.TemporaryDirectory() as td:
            snap_dir = Path(td)
            for i in range(105):
                p = snap_dir / f"old-{i:03d}.html"
                p.write_text("x", encoding="utf-8")

            class FakePage:
                url = "https://example.com/upload"

                async def content(self):
                    return "<html><body>captcha</body></html>"

            saved = asyncio.run(
                challenge.capture_redacted_snapshot(
                    FakePage(), "douyin", "captcha_slider", base_dir=snap_dir
                )
            )
            self.assertTrue(saved)
            remaining = [p for p in snap_dir.iterdir() if p.is_file()]
            self.assertLessEqual(len(remaining), challenge._SNAPSHOT_MAX_FILES)

    def test_line_endings_match_gitattributes_and_round2_static_guards(self):
        # Verify lf-mapped modified files have pure LF endings and CRLF files stay CRLF.
        lf_paths = [
            "publisher/filler.py",
            "publisher/metadata.py",
            "publisher/challenge.py",
            "publisher/quota_guard.py",
            "publisher/browser_session.py",
            "publisher/agent_api.py",
            "publisher/server.py",
            "publisher/browser_install.py",
            "skills/fama/scripts/fama.py",
            "web/app.js",
            "web/style.css",
            "web/index.html",
            "app/lib/src/fs_io.dart",
            "app/lib/src/home.dart",
            "app/lib/src/detail.dart",
            "app/lib/src/store.dart",
            "app/lib/src/sheets.dart",
            "app/lib/src/workspace.dart",
            "app/lib/src/fs_web.dart",
            "app/web/index.html",
            "app/web/manifest.json",
        ]
        for rel in lf_paths:
            raw = (REPO_ROOT / rel).read_bytes()
            self.assertNotIn(b"\r\n", raw, f"{rel} must use LF line endings")

        bat_raw = (REPO_ROOT / "start-windows.bat").read_bytes()
        self.assertIn(b"\r\n", bat_raw, "start-windows.bat must keep CRLF")
        iss_raw = (REPO_ROOT / "packaging/windows/installer.iss").read_bytes()
        self.assertTrue(iss_raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"\r\n", iss_raw, "installer.iss must keep CRLF")

        # Static checks for critical Round 2 Flutter & Web fixes.
        fs_io = (REPO_ROOT / "app/lib/src/fs_io.dart").read_text(encoding="utf-8")
        self.assertIn("Future<List<Episode>> _runScanIsolate(", fs_io)
        self.assertIn("_engineGen", fs_io)
        self.assertIn("'-WindowStyle',\n            'Hidden',\n            '-STA'", fs_io)
        self.assertNotIn("listSync(followLinks: false)", fs_io)

        app_js = (REPO_ROOT / "web/app.js").read_text(encoding="utf-8")
        self.assertIn("networkError: true", app_js)
        self.assertNotIn('includes("Network")', app_js)
        self.assertIn("_effectiveCardStatusKey(run, c)", app_js)


if __name__ == "__main__":
    unittest.main()
