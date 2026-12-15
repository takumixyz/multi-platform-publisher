import io
import json
import tempfile
import unittest
from pathlib import Path

from publisher import mcp_server
from publisher.sample import make_sample


def rpc(method, params=None, msg_id=1):
    return mcp_server.handle_message(
        {"jsonrpc": "2.0", "id": msg_id, "method": method,
         "params": params or {}})


class TestMcpServer(unittest.TestCase):
    def test_initialize_negotiates_protocol(self):
        for proto in ("2026-07-28", "2025-11-25", "2025-03-26"):
            resp = rpc("initialize", {"protocolVersion": proto})
            self.assertEqual(resp["result"]["protocolVersion"], proto)
            self.assertEqual(resp["result"]["serverInfo"]["name"], "fama")
        resp = rpc("initialize", {"protocolVersion": "1999-01-01"})
        self.assertEqual(resp["result"]["protocolVersion"], "2024-11-05")

    def test_tools_list_and_fill_defaults_dry_run(self):
        from publisher import __version__
        self.assertEqual(mcp_server.SERVER_VERSION, __version__)
        tools = rpc("tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}
        expected = {
            "fama_platforms", "fama_doctor", "fama_scan", "fama_show",
            "fama_plan", "fama_validate", "fama_copy", "fama_batch_plan",
            "fama_init", "fama_fill", "fama_check_login", "fama_links_get",
            "fama_links_set", "fama_set_override", "fama_workspace_show",
            "fama_workspace_switch", "fama_selectors_get",
            "fama_selectors_set", "fama_selectors_snapshots",
            "fama_selectors_inspect", "fama_selectors_test", "fama_history",
            "fama_browser_status", "fama_browser_set", "fama_browser_install",
        }
        self.assertEqual(len(tools), 25)
        self.assertEqual(names, expected)
        for t in tools:
            self.assertIn("annotations", t, t["name"])
            ann = t["annotations"]
            self.assertIsInstance(ann.get("readOnlyHint"), bool, t["name"])
            self.assertIsInstance(ann.get("destructiveHint"), bool, t["name"])
        fill = next(t for t in tools if t["name"] == "fama_fill")
        self.assertTrue(
            fill["inputSchema"]["properties"]["dry_run"]["default"])
        for param in ("browser", "identity", "pacing", "cdp_url", "auto_resume"):
            self.assertIn(param, fill["inputSchema"]["properties"])
        self.assertFalse(fill["annotations"]["readOnlyHint"])
        self.assertFalse(fill["annotations"]["idempotentHint"])
        b_stat = next(t for t in tools if t["name"] == "fama_browser_status")
        self.assertTrue(b_stat["annotations"]["readOnlyHint"])
        b_set = next(t for t in tools if t["name"] == "fama_browser_set")
        self.assertFalse(b_set["annotations"]["readOnlyHint"])
        self.assertTrue(b_set["annotations"]["idempotentHint"])
        b_inst = next(t for t in tools if t["name"] == "fama_browser_install")
        self.assertTrue(b_inst["annotations"]["openWorldHint"])
        plan = next(t for t in tools if t["name"] == "fama_plan")
        self.assertTrue(plan["annotations"]["readOnlyHint"])

    def test_new_mcp_tools_round_trip(self):
        import os
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            root = Path(tmp) / "episodes"
            make_sample(root)
            ep_dir = Path(tmp) / "new-ep"
            with mock.patch.dict(os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(home)}):
                init_resp = rpc("tools/call", {
                    "name": "fama_init",
                    "arguments": {"path": str(ep_dir), "title": "MCP Ep"}})
                self.assertFalse(init_resp["result"]["isError"])

                scan_resp = rpc("tools/call", {
                    "name": "fama_scan", "arguments": {"root": str(root)}})
                ep_id = scan_resp["result"]["structuredContent"]["data"]["episodes"][0]["id"]

                show_resp = rpc("tools/call", {
                    "name": "fama_show",
                    "arguments": {"root": str(root), "episode_id": ep_id}})
                self.assertFalse(show_resp["result"]["isError"])

                copy_resp = rpc("tools/call", {
                    "name": "fama_copy",
                    "arguments": {"root": str(root), "episode_id": ep_id,
                                  "platform_ids": ["douyin"]}})
                self.assertFalse(copy_resp["result"]["isError"])
                self.assertEqual(
                    copy_resp["result"]["structuredContent"]["data"]["bundles"][0]["platform"],
                    "douyin")

                s_set = rpc("tools/call", {
                    "name": "fama_selectors_set",
                    "arguments": {"platform_id": "x", "selectors": {"body": ["div.custom"]}}})
                self.assertFalse(s_set["result"]["isError"])
                s_get = rpc("tools/call", {
                    "name": "fama_selectors_get",
                    "arguments": {"platform_id": "x"}})
                self.assertEqual(
                    s_get["result"]["structuredContent"]["data"]["custom"]["body"],
                    ["div.custom"])

    def test_tools_call_plan_and_error_envelope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "episodes"
            make_sample(root)
            resp = rpc("tools/call", {
                "name": "fama_scan", "arguments": {"root": str(root)}})
            envelope = resp["result"]["structuredContent"]
            self.assertTrue(envelope["ok"], envelope)
            self.assertFalse(resp["result"]["isError"])
            episode_id = envelope["data"]["episodes"][0]["id"]
            resp = rpc("tools/call", {
                "name": "fama_fill",
                "arguments": {"root": str(root), "episode_id": episode_id}})
            envelope = resp["result"]["structuredContent"]
            self.assertTrue(envelope["data"]["dry_run"])
            resp = rpc("tools/call", {
                "name": "fama_plan",
                "arguments": {"root": str(root), "episode_id": "nope"}})
            self.assertTrue(resp["result"]["isError"])
            self.assertEqual(
                resp["result"]["structuredContent"]["error"]["code"],
                "episode_not_found")

    def test_unknown_tool_and_method_and_notification(self):
        resp = rpc("tools/call", {"name": "fama_explode", "arguments": {}})
        self.assertEqual(resp["error"]["code"], -32602)
        resp = rpc("resources/list")
        self.assertEqual(resp["error"]["code"], -32601)
        self.assertIsNone(mcp_server.handle_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_stdio_round_trip(self):
        lines = "\n".join(json.dumps(m) for m in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            "not json at all",
        ]) + "\n"
        out = io.StringIO()
        # The malformed line is a string in the list above only if
        # json.dumps quoted it; feed raw text instead:
        raw = lines.replace('"not json at all"', "not json at all")
        mcp_server.serve(io.StringIO(raw), out)
        responses = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([r["id"] for r in responses], [1, 2, None])
        self.assertEqual(responses[2]["error"]["code"], -32700)

    def test_progress_notifications_emitted_with_progress_token(self):
        import os
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            root = Path(tmp) / "episodes"
            make_sample(root)
            ep_id = "第01期-洱海骑行"

            def fake_fill(run, r, ep, on_progress=None):
                if on_progress:
                    on_progress(1, 2, "Step 1")
                    on_progress(1, 2, "Duplicate tick should strictly advance")
                    on_progress(2, 2, "Step 2")
                run["status"] = "done"

            req = json.dumps({
                "jsonrpc": "2.0", "id": 7, "method": "tools/call",
                "params": {
                    "name": "fama_fill",
                    "arguments": {"root": str(root), "episode_id": ep_id,
                                  "platform_ids": ["bilibili"], "dry_run": False},
                    "_meta": {"progressToken": "tok-42"},
                },
            }) + "\n"
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(home)}):
                with mock.patch("publisher.filler.run_real_fill", side_effect=fake_fill):
                    mcp_server.serve(io.StringIO(req), out)

            msgs = [json.loads(line) for line in out.getvalue().splitlines()]
            self.assertEqual(len(msgs), 4)
            notes = msgs[:3]
            final = msgs[3]
            for n in notes:
                self.assertEqual(n["method"], "notifications/progress")
                self.assertEqual(n["params"]["progressToken"], "tok-42")
            progress_vals = [n["params"]["progress"] for n in notes]
            self.assertEqual(progress_vals, sorted(progress_vals))
            self.assertEqual(len(set(progress_vals)), len(progress_vals))
            self.assertEqual(final["id"], 7)
            self.assertFalse(final["result"]["isError"])

    def test_selector_calibration_mcp_tools(self):
        import os
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            snaps = home / "snapshots"
            snaps.mkdir(parents=True)
            (snaps / "youtube-title-20261214-120000.html").write_text(
                "<input placeholder='标题' data-testid='ytTitle'><button>发布</button>",
                encoding="utf-8")
            with mock.patch.dict(os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(home)}):
                r1 = rpc("tools/call", {"name": "fama_selectors_snapshots", "arguments": {}})
                self.assertFalse(r1["result"]["isError"])
                self.assertEqual(len(r1["result"]["structuredContent"]["data"]["snapshots"]), 1)

                r2 = rpc("tools/call", {
                    "name": "fama_selectors_inspect",
                    "arguments": {"snapshot": "youtube-title-20261214-120000.html"}})
                self.assertFalse(r2["result"]["isError"])
                self.assertGreaterEqual(
                    r2["result"]["structuredContent"]["data"]["filtered_publish_count"], 1)

                with mock.patch("publisher.calibrate.calibrate_live", return_value={
                    "ok": True, "playwright": True, "platform": "youtube",
                    "url": "https://studio.youtube.com", "logged_in": True,
                    "steps": {}, "suggestions": {},
                }):
                    r3 = rpc("tools/call", {
                        "name": "fama_selectors_test",
                        "arguments": {"platform_id": "youtube"}})
                    self.assertFalse(r3["result"]["isError"])

    def test_browser_mcp_tools_and_install_progress(self):
        import os
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            with mock.patch.dict(os.environ, {"MULTI_PLATFORM_PUBLISHER_HOME": str(home)}):
                st = rpc("tools/call", {"name": "fama_browser_status", "arguments": {}})
                self.assertFalse(st["result"]["isError"])
                data = st["result"]["structuredContent"]["data"]
                self.assertEqual(data["settings"]["engine"], "camoucat")
                self.assertEqual(data["settings"]["identity"], "passthrough")
                self.assertEqual(data["settings"]["pacing"], "safe")
                self.assertFalse(data["settings"]["auto_resume"])

                # Non-loopback cdp_url rejected
                bad_cdp = rpc("tools/call", {
                    "name": "fama_browser_set",
                    "arguments": {"engine": "cdp", "cdp_url": "http://192.168.1.9:9222"}})
                self.assertTrue(bad_cdp["result"]["isError"])
                self.assertEqual(
                    bad_cdp["result"]["structuredContent"]["error"]["code"],
                    "invalid_argument")

                # Edge rejected
                bad_eng = rpc("tools/call", {
                    "name": "fama_browser_set",
                    "arguments": {"engine": "msedge"}})
                self.assertTrue(bad_eng["result"]["isError"])

                # C8: auto_resume=True without accept_risk rejected
                no_risk = rpc("tools/call", {
                    "name": "fama_browser_set",
                    "arguments": {"auto_resume": True}})
                self.assertTrue(no_risk["result"]["isError"])
                self.assertEqual(
                    no_risk["result"]["structuredContent"]["error"]["code"],
                    "risk_not_accepted")

                # C8: auto_resume=True WITH accept_risk=True succeeds
                ok_risk = rpc("tools/call", {
                    "name": "fama_browser_set",
                    "arguments": {"engine": "chrome", "pacing": "normal",
                                  "auto_resume": True, "accept_risk": True}})
                self.assertFalse(ok_risk["result"]["isError"])
                ok_data = ok_risk["result"]["structuredContent"]["data"]
                self.assertEqual(ok_data["settings"]["engine"], "chrome")
                self.assertEqual(ok_data["settings"]["pacing"], "normal")
                self.assertTrue(ok_data["settings"]["auto_resume"])
                self.assertTrue(ok_data["auto_resume_accepted_at"])

                # Turning auto_resume off needs no accept_risk
                off_res = rpc("tools/call", {
                    "name": "fama_browser_set",
                    "arguments": {"auto_resume": False}})
                self.assertFalse(off_res["result"]["isError"])
                self.assertFalse(
                    off_res["result"]["structuredContent"]["data"]["settings"]["auto_resume"])

                # Progress streaming for fama_browser_install
                def fake_install(python_exe=None, on_progress=None):
                    if on_progress:
                        on_progress("Checking Python >= 3.11")
                        on_progress("Installing camoucat")
                        on_progress("Fetching browser")
                    return {"ok": True, "steps": [{"step": "pip_install", "ok": True}], "error": ""}

                req = json.dumps({
                    "jsonrpc": "2.0", "id": 99, "method": "tools/call",
                    "params": {
                        "name": "fama_browser_install",
                        "arguments": {"target": "camoucat"},
                        "_meta": {"progressToken": "inst-1"},
                    },
                }) + "\n"
                out = io.StringIO()
                with mock.patch("publisher.browser_install.install_camoucat",
                                side_effect=fake_install):
                    mcp_server.serve(io.StringIO(req), out)
                msgs = [json.loads(line) for line in out.getvalue().splitlines()]
                self.assertEqual(len(msgs), 4)
                for n in msgs[:3]:
                    self.assertEqual(n["method"], "notifications/progress")
                    self.assertEqual(n["params"]["progressToken"], "inst-1")
                self.assertEqual(msgs[3]["id"], 99)
                self.assertFalse(msgs[3]["result"]["isError"])

                # Failed install (python_too_old) returns install_failed error
                with mock.patch("publisher.browser_install.install_camoucat",
                                return_value={"ok": False, "steps": [], "error": "python_too_old"}):
                    fail_r = rpc("tools/call", {
                        "name": "fama_browser_install",
                        "arguments": {"target": "camoucat"}})
                    self.assertTrue(fail_r["result"]["isError"])
                    self.assertEqual(
                        fail_r["result"]["structuredContent"]["error"]["code"],
                        "install_failed")


if __name__ == "__main__":
    unittest.main()
