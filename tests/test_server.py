"""HTTP integration tests for the local Web UI server."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from publisher.sample import make_sample
from publisher.server import App, make_handler


class TestLocalServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = base / "episodes"
        make_sample(self.root)
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(self.home)})
        self.env.start()
        self.app = App(root=str(self.root))
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        self.env.stop()
        self.tmp.cleanup()

    def _req(self, path, data=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        if data is not None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                url, data=body,
                headers={"Content-Type": "application/json"},
                method="POST")
        else:
            req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.headers.get("Content-Type", ""), resp.read()
        except urllib.error.HTTPError as err:
            return err.code, err.headers.get("Content-Type", ""), err.read()

    def _json(self, path, data=None):
        status, _, raw = self._req(path, data=data)
        return status, json.loads(raw.decode("utf-8"))

    def test_static_and_icons(self):
        status, ctype, raw = self._req("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn("Fama", raw.decode("utf-8"))

        status, ctype, _ = self._req("/icons/bilibili.svg")
        self.assertEqual(status, 200)
        self.assertIn("image/svg+xml", ctype)

        status, payload = self._json("/icons/nope.svg")
        self.assertEqual(status, 404)
        self.assertFalse(payload["ok"])

    def test_state_episode_cover_and_copy(self):
        status, st = self._json("/api/state?lang=en")
        self.assertEqual(status, 200)
        self.assertTrue(st["ok"])
        ep_id = st["episodes"][0]["id"]
        ep1 = next(e["id"] for e in st["episodes"] if "第01期" in e["name"])

        from urllib.parse import quote
        status, detail = self._json(f"/api/episode?episode_id={quote(ep1)}&lang=en")
        self.assertEqual(status, 200)
        self.assertTrue(detail["ok"])
        self.assertIn("bilibili", detail["resolved"])

        status, ctype, raw = self._req(f"/api/cover?episode_id={quote(ep1)}&ratio=4x3")
        self.assertEqual(status, 200)
        self.assertIn("image/jpeg", ctype)
        self.assertTrue(len(raw) > 0)

        status, _ = self._json(f"/api/cover?episode_id={quote(ep1)}&ratio=bad")
        self.assertEqual(status, 404)

        status, _ = self._json("/api/episode?episode_id=../../etc&lang=en")
        self.assertEqual(status, 404)

        status, cp = self._json(
            f"/api/copy?episode_id={quote(ep1)}&platforms=bilibili,x&lang=en")
        self.assertEqual(status, 200)
        self.assertEqual([b["platform"] for b in cp["bundles"]], ["bilibili", "x"])

        status, bad = self._json(
            f"/api/copy?episode_id={quote(ep_id)}&platforms=nope&lang=en")
        self.assertEqual(status, 400)
        self.assertFalse(bad["ok"])

    def test_validate_platform_config_links_history_and_root(self):
        ep1 = "第01期-洱海骑行"
        status, val = self._json("/api/validate", {
            "episode_id": ep1, "platforms": ["bilibili", "x"], "lang": "en"})
        self.assertEqual(status, 200)
        self.assertTrue(val["checks"])

        # x_char_limit must be accepted by /api/platform-config
        status, cfg = self._json("/api/platform-config", {
            "episode_id": ep1, "platform": "x",
            "values": {"x_char_limit": 500, "thread": True}, "lang": "en"})
        self.assertEqual(status, 200)
        self.assertEqual(cfg["resolved"]["x"]["x_char_limit"], 500)
        self.assertTrue(cfg["resolved"]["x"]["thread"])

        # links merge then replace=True clears omitted platform
        status, lnk = self._json("/api/links", {
            "episode_id": ep1,
            "links": {"bilibili": "https://b23.tv/1", "youtube": "https://youtu.be/1"},
        })
        self.assertEqual(status, 200)
        self.assertEqual(set(lnk["links"]), {"bilibili", "youtube"})

        status, lnk2 = self._json("/api/links", {
            "episode_id": ep1,
            "links": {"bilibili": "https://b23.tv/1"},
            "replace": True,
        })
        self.assertEqual(status, 200)
        self.assertEqual(set(lnk2["links"]), {"bilibili"})

        status, hist = self._json("/api/history")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(hist["history"]), 2)

        new_root = Path(self.tmp.name) / "episodes_v2"
        new_root.mkdir()
        status, switched = self._json("/api/root", {
            "path": str(new_root), "migrate": True, "lang": "en"})
        self.assertEqual(status, 200)
        self.assertTrue((new_root / ep1 / "publish.json").is_file())

    def test_fill_meta_override_retry_and_shutdown(self):
        ep1 = "第01期-洱海骑行"
        captured = {}
        done_ev = threading.Event()

        def fake_fill(run, root, episode, meta_override=None):
            captured["meta"] = meta_override
            captured["root"] = str(root)
            run["status"] = "done"
            done_ev.set()

        retry_captured = {}
        retry_ev = threading.Event()

        def fake_retry(run, root, episode, pid, meta_override=None):
            retry_captured["pid"] = pid
            retry_captured["meta"] = meta_override
            run["status"] = "done"
            retry_ev.set()

        with mock.patch("publisher.filler.run_real_fill", side_effect=fake_fill):
            status, payload = self._json("/api/fill", {
                "episode_id": ep1,
                "root": str(self.root),
                "platforms": ["bilibili"],
                "lang": "en",
                "meta": {"title": "Unsaved Draft Title"},
            })
            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertTrue(done_ev.wait(timeout=3))
            self.assertEqual(captured["meta"]["title"], "Unsaved Draft Title")

        run_id = payload["run_id"]
        with mock.patch("publisher.filler.retry_platform_real", side_effect=fake_retry):
            status, r_payload = self._json("/api/retry", {
                "run_id": run_id, "platform": "bilibili", "lang": "en",
            })
            self.assertEqual(status, 200)
            self.assertTrue(r_payload["ok"])
            self.assertTrue(retry_ev.wait(timeout=3))
            self.assertEqual(retry_captured["pid"], "bilibili")
            self.assertEqual(retry_captured["meta"]["title"], "Unsaved Draft Title")

        # Shutdown callback endpoint
        shut = threading.Event()
        srv2 = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(self.app, shutdown_cb=shut.set))
        t2 = threading.Thread(target=srv2.serve_forever, daemon=True)
        t2.start()
        try:
            url = f"http://127.0.0.1:{srv2.server_address[1]}/api/shutdown"
            req = urllib.request.Request(
                url, data=b"{}", headers={"Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(req, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
            self.assertTrue(shut.wait(timeout=2))
        finally:
            srv2.shutdown()
            srv2.server_close()
            t2.join(timeout=2)

    def test_serve_ephemeral_port_and_parent_stdin_eof(self):
        env = dict(os.environ, MULTI_PLATFORM_PUBLISHER_HOME=str(self.home))
        proc = subprocess.Popen(
            [sys.executable, "-m", "publisher", "serve",
             "--port", "0", "--no-open", "--root", str(self.root), "--parent-stdin"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", env=env)
        try:
            url_line = proc.stdout.readline().strip()
            self.assertRegex(url_line, r"^http://127\.0\.0\.1:\d+$")
            with urllib.request.urlopen(f"{url_line}/api/state?lang=en", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                state = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(state["ok"])
            proc.stdin.close()
            rc = proc.wait(timeout=8)
            self.assertEqual(rc, 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)
            for pipe in (proc.stdin, proc.stdout, proc.stderr):
                try:
                    pipe.close()
                except Exception:
                    pass

    def test_web_asset_package_fallback(self):
        from publisher import server
        fake_pkg = Path(self.tmp.name) / "site_pkg"
        web_root = fake_pkg / "publisher" / "_web"
        (web_root / "icons").mkdir(parents=True, exist_ok=True)
        (fake_pkg / "publisher" / "__init__.py").write_text("", encoding="utf-8")
        (web_root / "index.html").write_text("<title>Packaged Fama</title>", encoding="utf-8")
        (web_root / "icons" / "bilibili.svg").write_text("<svg/>", encoding="utf-8")

        # Point WEB_DIR to a non-existent dir and verify importlib.resources fallback works.
        with mock.patch.object(server, "WEB_DIR", Path(self.tmp.name) / "missing-web"):
            with mock.patch("importlib.resources.files", return_value=fake_pkg / "publisher"):
                self.assertIn(b"Packaged Fama", server._read_web_asset("index.html"))
                self.assertEqual(server._read_web_asset("icons/bilibili.svg"), b"<svg/>")
                self.assertIsNone(server._read_web_asset("../../etc/passwd"))


if __name__ == "__main__":
    unittest.main()
