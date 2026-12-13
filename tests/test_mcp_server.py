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
        resp = rpc("initialize", {"protocolVersion": "2025-03-26"})
        self.assertEqual(resp["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(resp["result"]["serverInfo"]["name"], "fama")
        resp = rpc("initialize", {"protocolVersion": "1999-01-01"})
        self.assertEqual(resp["result"]["protocolVersion"], "2024-11-05")

    def test_tools_list_and_fill_defaults_dry_run(self):
        tools = rpc("tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertIn("fama_fill", names)
        self.assertIn("fama_plan", names)
        fill = next(t for t in tools if t["name"] == "fama_fill")
        self.assertTrue(
            fill["inputSchema"]["properties"]["dry_run"]["default"])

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


if __name__ == "__main__":
    unittest.main()
