"""Tests for selector calibration tooling and built-in platform selector fallbacks."""
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from publisher import agent_api, calibrate, cli, engine
from publisher.platforms import PLATFORMS
from publisher.server import App, make_handler

SAMPLE_HTML = """<!doctype html>
<html>
<body>
  <input type="file" accept="video/mp4,video/*" data-testid="videoInput">
  <input type="file" accept="image/png,image/jpeg" id="cover-upload">
  <div id="title-textarea"><div id="textbox" contenteditable="true" aria-label="Title (required)"></div></div>
  <div id="description-textarea"><div id="textbox" contenteditable="true" aria-label="Tell viewers about your video Description"></div></div>
  <textarea placeholder="发表你的看法" data-testid="cnCaptionBox"></textarea>
  <button type="submit" id="saveBtn">发布</button>
  <button data-testid="tweetButton">Post</button>
  <input type="submit" value="Publish now">
  <button aria-label="Schedule post">Schedule post</button>
  <button aria-label="定时发布">定时发布</button>
</body>
</html>
"""


def _cli_json(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.main(argv)
    return rc, json.loads(buf.getvalue())


class TestCalibrate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.snap_dir = self.home / "snapshots"
        self.snap_dir.mkdir(parents=True, exist_ok=True)
        self.snap_file = self.snap_dir / "youtube-title-20261214-120000.html"
        self.snap_file.write_text(SAMPLE_HTML, encoding="utf-8")
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(self.home)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_builtin_selectors_enriched_across_platforms(self):
        self.assertIn("#title-textarea #textbox", PLATFORMS["youtube"].selectors["title"])
        self.assertIn("div.public-DraftEditor-content[contenteditable='true']",
                      PLATFORMS["tiktok"].selectors["body"])
        self.assertIn("div[data-testid='tweetTextarea_0']", PLATFORMS["x"].selectors["body"])
        self.assertIn("title", PLATFORMS["weibo"].selectors)
        self.assertIn("tags", PLATFORMS["xigua"].selectors)

    def test_inspect_snapshot_filters_publish_buttons_and_keeps_text_inputs(self):
        report = calibrate.inspect_snapshot(SAMPLE_HTML, platform_id="youtube")
        self.assertGreaterEqual(report["filtered_publish_count"], 5)
        all_sels = [el["selector"] for el in report["elements"]]
        joined = "\n".join(all_sels)
        for forbidden in ("tweetButton", "saveBtn", "Publish now", "Schedule post"):
            self.assertNotIn(forbidden, joined)
        # Normal textarea whose placeholder contains "发表" must NOT be falsely filtered
        self.assertIn("textarea[data-testid='cnCaptionBox']", all_sels)
        suggs = report["suggestions"]
        self.assertIn("upload", suggs)
        self.assertIn("title", suggs)
        self.assertIn("description", suggs)
        self.assertIn("cover", suggs)
        self.assertEqual(suggs["upload"][0]["selector"],
                         "input[data-testid='videoInput']")

    def test_list_snapshots_and_traversal_guard(self):
        snaps = calibrate.list_snapshots(platform_id="youtube")
        self.assertEqual(len(snaps), 1)
        self.assertEqual(snaps[0]["platform"], "youtube")
        self.assertEqual(snaps[0]["step"], "title")
        self.assertEqual(calibrate.list_snapshots(platform_id="x"), [])

        outside = Path(self.tmp.name) / "outside.html"
        outside.write_text(SAMPLE_HTML, encoding="utf-8")
        self.assertIsNone(calibrate.resolve_snapshot_path(
            "../outside.html", snapshots_only=True))
        with self.assertRaises(FileNotFoundError):
            calibrate.inspect_snapshot_file(str(outside), snapshots_only=True)

        ok_report = calibrate.inspect_snapshot_file(
            self.snap_file.name, snapshots_only=True)
        self.assertEqual(ok_report["platform"], "youtube")
        self.assertIn("title", ok_report["suggestions"])

    def test_cli_snapshots_inspect_apply_and_agent_api(self):
        rc, res_snaps = _cli_json(["selectors", "snapshots", "youtube", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(res_snaps["data"]["snapshots"]), 1)

        rc, res_insp = _cli_json([
            "selectors", "inspect", self.snap_file.name, "--platform", "youtube", "--json"])
        self.assertEqual(rc, 0)
        self.assertIn("title", res_insp["data"]["suggestions"])

        # Preview only (no --write) must NOT persist selectors.json
        rc, res_dry = _cli_json([
            "selectors", "apply", "youtube", self.snap_file.name,
            "--steps", "title,description", "--json"])
        self.assertEqual(rc, 0)
        self.assertFalse(res_dry["data"]["applied"])
        self.assertEqual(engine.load_selector_overrides(), {})

        # With --write: persists proposed selectors safely
        rc, res_wr = _cli_json([
            "selectors", "apply", "youtube", self.snap_file.name,
            "--steps", "title,description", "--write", "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(res_wr["data"]["applied"])
        saved = engine.load_selector_overrides().get("youtube", {})
        self.assertIn("title", saved)
        self.assertIn("description", saved)

        # Agent API parity
        api_snaps = agent_api.call("selectors_snapshots", platform_id="youtube")
        self.assertTrue(api_snaps["ok"])
        api_insp = agent_api.call("selectors_inspect", snapshot=self.snap_file.name)
        self.assertTrue(api_insp["ok"])
        with mock.patch("publisher.calibrate.calibrate_live", return_value={
            "ok": True, "playwright": True, "platform": "youtube",
            "url": "https://studio.youtube.com", "logged_in": True,
            "login_note": "Looks signed in", "steps": {"title": {"matched": True}},
            "suggestions": {},
        }):
            api_test = agent_api.call("selectors_test", platform_id="youtube")
            self.assertTrue(api_test["ok"])
            self.assertEqual(api_test["data"]["platform"], "youtube")

        with mock.patch("publisher.calibrate.calibrate_live", return_value={
            "ok": False, "playwright": False, "platform": "youtube",
            "message": "Playwright missing", "steps": {}, "suggestions": {},
        }):
            api_missing = agent_api.call("selectors_test", platform_id="youtube")
            self.assertFalse(api_missing["ok"])
            self.assertEqual(api_missing["error"]["code"], agent_api.ERR_FILL_FAILED)

    def test_http_calibration_endpoints(self):
        app = App(root="")
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        port = httpd.server_address[1]
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            def call(path, data=None):
                url = f"http://127.0.0.1:{port}{path}"
                if data is None:
                    req = urllib.request.Request(url, method="GET")
                else:
                    req = urllib.request.Request(
                        url, data=json.dumps(data).encode("utf-8"),
                        headers={"Content-Type": "application/json"}, method="POST")
                try:
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return resp.status, json.loads(resp.read().decode("utf-8"))
                except urllib.error.HTTPError as err:
                    return err.code, json.loads(err.read().decode("utf-8"))

            st, snaps = call("/api/snapshots")
            self.assertEqual(st, 200)
            self.assertEqual(len(snaps["snapshots"]), 1)

            st, bad = call("/api/snapshots/inspect", {"snapshot": "../../etc/passwd"})
            self.assertEqual(st, 404)
            self.assertFalse(bad["ok"])

            st, insp = call("/api/snapshots/inspect", {"snapshot": self.snap_file.name})
            self.assertEqual(st, 200)
            self.assertIn("title", insp["suggestions"])

            st, saved = call("/api/selectors", {
                "platform": "youtube", "selectors": {"title": ["#title-textarea #textbox"]}})
            self.assertEqual(st, 200)
            self.assertEqual(saved["custom"]["title"], ["#title-textarea #textbox"])

            st, got = call("/api/selectors?platform=youtube")
            self.assertEqual(st, 200)
            self.assertEqual(got["custom"]["title"], ["#title-textarea #textbox"])
        finally:
            httpd.shutdown()
            httpd.server_close()
            th.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
