"""Agent CLI contract: JSON envelopes, schemas, exit codes, stdin."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from publisher.cli import main


def run_cli(argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch("sys.stdin", io.StringIO(stdin)), \
            redirect_stdout(out), redirect_stderr(err):
        rc = main(argv)
    return rc, out.getvalue(), err.getvalue()


def run_json(argv, stdin=""):
    rc, out, err = run_cli(argv, stdin)
    return rc, json.loads(out), err


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = base / "videos"
        ep = self.root / "ep01"
        ep.mkdir(parents=True)
        (ep / "video.mp4").write_bytes(b"\x00" * 64)
        (ep / "cover-4x3.jpg").write_bytes(b"jpg")
        (ep / "cover-3x4.jpg").write_bytes(b"jpg")
        (ep / "publish.json").write_text(json.dumps({
            "title": "Erhai ride", "short_title": "Erhai",
            "description": "Around the lake.", "tags": ["travel"],
        }), encoding="utf-8")
        self.env = mock.patch.dict(
            os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(self.home)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_platforms_envelope_and_order(self):
        rc, data, _ = run_json(["platforms", "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])
        self.assertEqual(data["schema"], "fama.platforms/v1")
        ids = [p["id"] for p in data["data"]["platforms"]]
        self.assertEqual(len(ids), 13)
        self.assertEqual(ids[:2], ["douyin", "xiaohongshu"])
        self.assertNotIn("fields", data["data"]["platforms"][0])

    def test_platforms_fields_and_single(self):
        rc, data, _ = run_json(["platforms", "bilibili", "--json"])
        self.assertEqual(rc, 0)
        p = data["data"]["platforms"][0]
        self.assertEqual(p["id"], "bilibili")
        self.assertTrue(p["fields"])
        self.assertTrue(all("key" in f and "type" in f for f in p["fields"]))

    def test_global_json_flag_before_subcommand(self):
        rc, data, _ = run_json(["--json", "platforms"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])

    def test_unknown_platform_error_envelope_exit2(self):
        rc, data, _ = run_json(["plan", "ep01", "--root", str(self.root),
                                "--platforms", "nope", "--json"])
        self.assertEqual(rc, 2)
        self.assertFalse(data["ok"])
        self.assertEqual(data["schema"], "fama.error/v1")
        self.assertEqual(data["error"]["code"], "unknown_platform")
        self.assertIn("bilibili", data["error"]["hint"])

    def test_scan_show_validate_plan_copy(self):
        rc, data, _ = run_json(["scan", str(self.root), "--json"])
        self.assertEqual((rc, data["data"]["count"]), (0, 1))
        self.assertEqual(data["data"]["episodes"][0]["id"], "ep01")

        rc, data, _ = run_json(["show", "ep01", "--root", str(self.root),
                                "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["meta"]["title"], "Erhai ride")

        rc, data, _ = run_json(["validate", "ep01", "--root", str(self.root),
                                "--json"])
        self.assertIn(rc, (0, 4))
        self.assertIn("checks", data["data"])

        rc, data, _ = run_json(["plan", "ep01", "--root", str(self.root),
                                "--all", "--json"])
        self.assertEqual(data["data"]["count"], 13)
        self.assertEqual(rc, 0 if data["data"]["ready_count"] == 13 else 4)
        for plan in data["data"]["plans"]:
            self.assertTrue(plan["steps"])

        rc, data, _ = run_json(["copy", "ep01", "--root", str(self.root),
                                "--platforms", "bilibili", "--json"])
        self.assertEqual(rc, 0)
        bundle = data["data"]["bundles"][0]
        self.assertEqual(bundle["title"], "Erhai ride")
        self.assertIn("#travel", bundle["text"])

    def test_episode_from_stdin(self):
        rc, data, _ = run_json(
            ["show", "-", "--root", str(self.root), "--json"], stdin="ep01\n")
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["episode"]["id"], "ep01")

    def test_episode_not_found_exit3(self):
        rc, data, _ = run_json(["show", "nope", "--root", str(self.root),
                                "--json"])
        self.assertEqual(rc, 3)
        self.assertEqual(data["error"]["code"], "episode_not_found")

    def test_fill_dry_run_never_publishes(self):
        rc, data, _ = run_json(["fill", "ep01", "--root", str(self.root),
                                "--platforms", "bilibili", "--dry-run",
                                "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["data"]["dry_run"])
        self.assertFalse(data["data"]["publish_clicked"])

    def test_links_set_get_stdin_clear(self):
        rc, data, _ = run_json(
            ["links", "ep01", "set", "--root", str(self.root), "--stdin",
             "--json"], stdin='{"bilibili": "https://example.com/v"}')
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["links"]["bilibili"]["url"],
                         "https://example.com/v")
        rc, data, _ = run_json(["links", "ep01", "get", "--root",
                                str(self.root), "--json"])
        self.assertIn("bilibili", data["data"]["links"])
        rc, data, _ = run_json(["links", "ep01", "set", "--root",
                                str(self.root), "--clear", "bilibili",
                                "--json"])
        self.assertEqual(rc, 0)
        self.assertNotIn("bilibili", data["data"]["links"])

    def test_workspace_switch_migrate_and_config(self):
        rc, data, _ = run_json(["workspace", "show", "--json"])
        self.assertEqual(rc, 0)
        self.assertIsNone(data["data"]["root"])
        rc, data, _ = run_json(["workspace", "switch", str(self.root),
                                "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["episode_count"], 1)
        other = Path(self.tmp.name) / "videos2"
        other.mkdir()
        rc, data, _ = run_json(["workspace", "switch", str(other), "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["data"]["migrated"])  # default, like the UI
        self.assertTrue((other / "ep01" / "publish.json").is_file())
        rc, data, _ = run_json(["config", "get", "root", "--json"])
        self.assertEqual(data["data"]["value"], str(other.resolve()))
        rc, data, _ = run_json(["config", "set", "lang", "zh", "--json"])
        self.assertEqual(data["data"]["value"], "zh")
        rc, data, _ = run_json(["config", "unset", "lang", "--json"])
        self.assertNotIn("lang", data["data"]["config"])

    def test_doctor_and_schema(self):
        run_json(["workspace", "switch", str(self.root), "--no-migrate",
                  "--json"])
        rc, data, _ = run_json(["doctor", "--json"])
        self.assertIn(rc, (0, 5))  # Playwright may be absent
        names = [c["name"] for c in data["data"]["checks"]]
        self.assertIn("playwright", names)
        rc, data, _ = run_json(["schema", "plan", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["schema"], "fama.plan/v1")

    def test_human_output_is_not_json(self):
        rc, out, _ = run_cli(["platforms"])
        self.assertEqual(rc, 0)
        self.assertIn("douyin", out)
        with self.assertRaises(ValueError):
            json.loads(out)

    def test_init_scaffolds_and_refuses_overwrite(self):
        ep = Path(self.tmp.name) / "new-ep"
        rc, data, _ = run_json(["init", str(ep), "--title", "T", "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])
        meta = json.loads((ep / "publish.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["title"], "T")
        self.assertFalse(meta["declarations"]["ai_generated"])
        rc, data, _ = run_json(["init", str(ep), "--json"])
        self.assertEqual(rc, 2)
        self.assertEqual(data["error"]["code"], "already_exists")
        rc, data, _ = run_json(["init", str(ep), "--force", "--json"])
        self.assertEqual(rc, 0)

    def test_mcp_subcommand_delegates_to_mcp_server(self):
        with mock.patch("publisher.mcp_server.main",
                        return_value=0) as mcp_main:
            rc, _, _ = run_cli(["mcp"])
        self.assertEqual(rc, 0)
        mcp_main.assert_called_once_with()

    def test_check_login_without_playwright_exit5(self):
        with mock.patch("publisher.filler.playwright_status",
                        return_value=(False, "no playwright")):
            rc, data, _ = run_json(["check-login", "--platforms", "bilibili",
                                    "--json"])
        self.assertEqual(rc, 5)
        self.assertIsNone(
            data["data"]["results"]["bilibili"]["logged_in"])

    def test_json_parser_error_returns_envelope_exit2(self):
        for argv in (["--json", "plan"], ["plan", "--json"], ["--json", "nope"]):
            rc, data, err = run_json(argv)
            self.assertEqual(rc, 2, argv)
            self.assertFalse(data["ok"])
            self.assertEqual(data["schema"], "fama.error/v1")
            self.assertEqual(data["error"]["code"], "usage_error")
            self.assertEqual(err, "")

    def test_override_command(self):
        rc, data, _ = run_json([
            "override", "ep01", "bilibili",
            "title=Bili Title", "category=科技",
            "declarations.ai_generated=true", "--root", str(self.root), "--json"])
        self.assertEqual(rc, 0, data)
        self.assertEqual(data["data"]["resolved"]["title"], "Bili Title")
        self.assertTrue(data["data"]["resolved"]["declarations"]["ai_generated"])

        rc, bad, _ = run_json([
            "override", "ep01", "bilibili", "nope=1",
            "--root", str(self.root), "--json"])
        self.assertEqual(rc, 2)
        self.assertEqual(bad["error"]["code"], "invalid_field")

        rc, data, _ = run_json([
            "override", "ep01", "bilibili", "--clear", "title",
            "--root", str(self.root), "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["resolved"]["title"], "Erhai ride")

        rc, data, _ = run_json([
            "override", "ep01", "bilibili", "--stdin",
            "--root", str(self.root), "--json"],
            stdin='{"title": "From Stdin"}')
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["resolved"]["title"], "From Stdin")

        rc, data, _ = run_json([
            "override", "ep01", "bilibili", "--reset",
            "--root", str(self.root), "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["resolved"]["title"], "Erhai ride")

    def test_batch_plan_command(self):
        # Missing 16:9 cover fails youtube readiness -> exit 4
        rc, data, _ = run_json([
            "batch-plan", str(self.root), "--platforms", "youtube", "--json"])
        self.assertEqual(rc, 4)
        self.assertFalse(data["data"]["all_ready"])
        # 4:3 and 3:4 covers are present -> douyin/bilibili ready -> exit 0
        rc, data, _ = run_json([
            "batch-plan", str(self.root), "--platforms", "douyin,bilibili", "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["data"]["all_ready"])

    def test_history_and_selectors_commands(self):
        from publisher import engine
        engine.append_history(self.root, {
            "kind": "fill", "episode_id": "ep01", "started_at": "2026-12-14T10:00:00"})
        rc, hist, _ = run_json(["history", "--root", str(self.root), "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(hist["data"]["total"], 1)

        rc, data, _ = run_json([
            "selectors", "set", "x",
            "body=div[data-testid='tweetTextarea_0']", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(
            data["data"]["custom"]["body"],
            ["div[data-testid='tweetTextarea_0']"])

        rc, got, _ = run_json(["selectors", "get", "x", "--json"])
        self.assertEqual(rc, 0)
        self.assertIn("body", got["data"]["custom"])

        rc, cleared, _ = run_json([
            "selectors", "set", "x", "--clear", "body", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(cleared["data"]["custom"], {})

        run_json(["selectors", "set", "x", "body=input.a", "--json"])
        rc, reset, _ = run_json(["selectors", "set", "x", "--reset", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(reset["data"]["custom"], {})

    def test_fill_idempotency_key_and_force(self):
        calls = []

        def fake_fill(run, root, episode):
            calls.append(run["id"])
            run["status"] = "done"
            for p in run["platforms"]:
                p["status_key"] = "pending"

        with mock.patch("publisher.filler.playwright_status",
                        return_value=(True, "ok")), \
                mock.patch("publisher.filler.run_real_fill", fake_fill):
            rc, first, _ = run_json([
                "fill", "ep01", "--root", str(self.root),
                "--platforms", "douyin", "--idempotency-key", "k-cli",
                "--no-hold", "--json"])
            self.assertEqual(rc, 0, first)
            self.assertEqual(len(calls), 1)
            rc, second, _ = run_json([
                "fill", "ep01", "--root", str(self.root),
                "--platforms", "douyin", "--idempotency-key", "k-cli",
                "--no-hold", "--json"])
            self.assertEqual(rc, 0)
            self.assertTrue(second["data"]["deduplicated"])
            self.assertEqual(len(calls), 1)
            rc, forced, _ = run_json([
                "fill", "ep01", "--root", str(self.root),
                "--platforms", "douyin", "--idempotency-key", "k-cli",
                "--force", "--no-hold", "--json"])
            self.assertEqual(rc, 0)
            self.assertEqual(len(calls), 2)

    def test_links_clear_rejects_unknown_platform(self):
        rc, data, _ = run_json([
            "links", "ep01", "set", "--clear", "nope",
            "--root", str(self.root), "--json"])
        self.assertEqual(rc, 2)
        self.assertEqual(data["error"]["code"], "unknown_platform")

    def test_browser_status_set_install_and_c8_auto_resume(self):
        rc, st, _ = run_json(["browser", "status", "--json"])
        self.assertEqual(rc, 0, st)
        self.assertEqual(st["schema"], "fama.browser/v1")
        self.assertEqual(st["data"]["settings"]["engine"], "camoucat")
        self.assertFalse(st["data"]["settings"]["auto_resume"])

        rc, upd, _ = run_json([
            "browser", "set", "--engine", "chrome", "--pacing", "normal",
            "--cdp-url", "http://127.0.0.1:9222", "--json"])
        self.assertEqual(rc, 0, upd)
        self.assertEqual(upd["data"]["settings"]["engine"], "chrome")
        self.assertEqual(upd["data"]["settings"]["pacing"], "normal")
        self.assertEqual(upd["data"]["settings"]["cdp_url"], "http://127.0.0.1:9222")

        # Reject non-loopback CDP URL
        rc, bad, _ = run_json([
            "browser", "set", "--cdp-url", "http://example.com:9222", "--json"])
        self.assertEqual(rc, 2)
        self.assertEqual(bad["error"]["code"], "invalid_argument")

        # C8: --auto-resume on without --accept-risk fails with exit 2
        rc, no_risk, _ = run_json(["browser", "set", "--auto-resume", "on", "--json"])
        self.assertEqual(rc, 2)
        self.assertEqual(no_risk["error"]["code"], "risk_not_accepted")

        # C8: --auto-resume on WITH --accept-risk succeeds
        rc, ok_risk, _ = run_json([
            "browser", "set", "--auto-resume", "on", "--accept-risk", "--json"])
        self.assertEqual(rc, 0, ok_risk)
        self.assertTrue(ok_risk["data"]["settings"]["auto_resume"])
        self.assertTrue(ok_risk["data"]["auto_resume_accepted_at"])

        # Turning off needs no --accept-risk
        rc, off, _ = run_json(["browser", "set", "--auto-resume", "off", "--json"])
        self.assertEqual(rc, 0)
        self.assertFalse(off["data"]["settings"]["auto_resume"])

        # browser install: python_too_old -> exit 5, ok -> exit 0
        with mock.patch("publisher.browser_install.install_camoucat",
                        return_value={"ok": False, "steps": [], "error": "python_too_old"}):
            rc, err, _ = run_json(["browser", "install", "--target", "camoucat", "--json"])
            self.assertEqual(rc, 5)
            self.assertEqual(err["error"]["code"], "python_too_old")

        def fake_inst(python_exe=None, on_progress=None):
            if on_progress:
                on_progress("Installing camoucat")
            return {"ok": True, "steps": [{"step": "pip_install", "ok": True}], "error": ""}

        with mock.patch("publisher.browser_install.install_camoucat", side_effect=fake_inst):
            rc, ok, _ = run_json(["browser", "install", "--target", "camoucat", "--json"])
            self.assertEqual(rc, 0, ok)
            self.assertTrue(ok["data"]["ok"])
            self.assertEqual(ok["data"]["logs"], ["Installing camoucat"])

    def test_fill_browser_flags_and_needs_human_exit6(self):
        rc, dry, _ = run_json([
            "fill", "ep01", "--root", str(self.root), "--platforms", "douyin",
            "--browser", "chrome", "--pacing", "fast", "--dry-run", "--json"])
        self.assertEqual(rc, 0, dry)
        self.assertEqual(dry["data"]["browser"]["settings"]["engine"], "chrome")
        self.assertEqual(dry["data"]["browser"]["settings"]["pacing"], "fast")

        rc, bad, _ = run_json([
            "fill", "ep01", "--root", str(self.root), "--platforms", "douyin",
            "--browser", "cdp", "--cdp-url", "http://10.0.0.1:9222",
            "--dry-run", "--json"])
        self.assertEqual(rc, 2)

        seen = []

        def fake_fill(run, root, episode):
            seen.append(dict(run))
            run["status"] = "done"
            for p in run["platforms"]:
                p["status_key"] = "needs_human"
                p["challenge"] = {"kind": "qr_verify", "detail": "Scan QR", "snapshot": None}

        with mock.patch("publisher.filler.playwright_status", return_value=(True, "ok")), \
                mock.patch("publisher.filler.run_real_fill", fake_fill):
            rc, res, _ = run_json([
                "fill", "ep01", "--root", str(self.root), "--platforms", "douyin",
                "--browser", "chrome", "--no-auto-resume", "--no-hold", "--json"])
            self.assertEqual(rc, 6)
            self.assertEqual(seen[0]["browser"], {"engine": "chrome", "auto_resume": False})
            self.assertEqual(res["data"]["needs_human_platforms"], ["douyin"])
            self.assertEqual(res["data"]["platforms"][0]["challenge"]["kind"], "qr_verify")


if __name__ == "__main__":
    unittest.main()
