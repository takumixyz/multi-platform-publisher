import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from publisher import agent_api
from publisher.sample import make_sample


class AgentApiCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "episodes"
        make_sample(self.root)
        # Keep config/profile reads inside the sandbox.
        env = mock.patch.dict(os.environ, {
            "MULTI_PLATFORM_PUBLISHER_HOME": str(Path(self.tmp.name) / "home")})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.tmp.cleanup)
        scanned = agent_api.scan(str(self.root))
        assert scanned["ok"], scanned
        self.episode_id = scanned["data"]["episodes"][0]["id"]

    def test_envelope_shape(self):
        result = agent_api.platforms()
        self.assertTrue(result["ok"])
        self.assertEqual(result["schema_version"], "1")
        self.assertEqual(len(result["data"]["platforms"]), 13)

    def test_scan_and_plan(self):
        scanned = agent_api.scan(str(self.root))
        self.assertGreaterEqual(scanned["data"]["episode_count"], 1)
        planned = agent_api.plan(str(self.root), self.episode_id)
        self.assertTrue(planned["ok"], planned)
        data = planned["data"]
        self.assertIn("douyin", data["platforms"])
        self.assertIn("steps", data["platforms"]["douyin"])
        self.assertIn("checks", data)
        json.dumps(planned)  # fully JSON-serializable

    def test_unknown_platform_is_error_not_silent_drop(self):
        result = agent_api.plan(str(self.root), self.episode_id,
                                ["douyin", "myspace"])
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "unknown_platform")
        self.assertEqual(result["error"]["details"]["unknown"], ["myspace"])

    def test_missing_root_and_episode_codes(self):
        self.assertEqual(agent_api.scan("/nonexistent-xyz")["error"]["code"],
                         "root_missing")
        result = agent_api.plan(str(self.root), "no-such-episode")
        self.assertEqual(result["error"]["code"], "episode_not_found")

    def test_fill_dry_run_default_touches_nothing(self):
        result = agent_api.fill(str(self.root), self.episode_id)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["data"]["dry_run"])
        self.assertFalse(
            (self.root / ".multi-platform-publisher" / "agent-runs.json")
            .exists())

    def test_fill_idempotency_dedupes(self):
        fake_run = {"id": "abc123", "status": "done",
                    "started_at": "t0", "finished_at": "t1",
                    "platforms": [], "log": []}

        def fake_fill(run, root, episode):
            run.update(fake_run)
            run["platforms"] = [{"id": p["id"], "status_key": "pending",
                                 "steps": []} for p in run["platforms"]]

        with mock.patch("publisher.filler.run_real_fill", fake_fill):
            first = agent_api.fill(str(self.root), self.episode_id,
                                   ["douyin"], dry_run=False,
                                   idempotency_key="k1")
            self.assertTrue(first["ok"], first)
            self.assertFalse(first["data"].get("deduplicated"))
            second = agent_api.fill(str(self.root), self.episode_id,
                                    ["douyin"], dry_run=False,
                                    idempotency_key="k1")
            self.assertTrue(second["data"]["deduplicated"])
            self.assertEqual(second["data"]["prior_result"]["run_id"],
                             "abc123")
            forced = agent_api.fill(str(self.root), self.episode_id,
                                    ["douyin"], dry_run=False,
                                    idempotency_key="k1", force=True)
            self.assertFalse(forced["data"].get("deduplicated"))

    def test_links_round_trip_idempotent(self):
        links = {"douyin": "https://example.com/v/1"}
        first = agent_api.links_set(str(self.root), self.episode_id, links)
        self.assertTrue(first["ok"], first)
        again = agent_api.links_set(str(self.root), self.episode_id, links)
        self.assertEqual(again["data"]["links"]["douyin"]["url"],
                         links["douyin"])
        got = agent_api.links_get(str(self.root), self.episode_id)
        self.assertEqual(got["data"]["links"]["douyin"]["url"],
                         links["douyin"])
        planned = agent_api.plan(str(self.root), self.episode_id, ["douyin"])
        self.assertTrue(
            planned["data"]["platforms"]["douyin"]["already_linked"])
        self.assertTrue(planned["warnings"])

    def test_set_override_and_validate_batch_doctor_history(self):
        result = agent_api.set_override(str(self.root), self.episode_id,
                                        "douyin", {"title": "Short"})
        self.assertTrue(result["ok"], result)
        planned = agent_api.plan(str(self.root), self.episode_id, ["douyin"])
        self.assertEqual(
            planned["data"]["platforms"]["douyin"]["resolved"]["title"],
            "Short")
        self.assertTrue(agent_api.validate(str(self.root),
                                           self.episode_id)["ok"])
        batch = agent_api.batch_plan(str(self.root), "all")
        self.assertTrue(batch["ok"], batch)
        self.assertEqual(len(batch["data"]["platforms"]), 13)
        doctor = agent_api.doctor(str(self.root))
        self.assertTrue(doctor["ok"])
        self.assertIn("checks", doctor["data"])
        self.assertTrue(agent_api.history(str(self.root))["ok"])

    def test_call_dispatch_unknown_operation(self):
        result = agent_api.call("explode")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "invalid_argument")

    def test_show_copy_init_workspace_selectors(self):
        shown = agent_api.show(str(self.root), self.episode_id)
        self.assertTrue(shown["ok"], shown)
        self.assertEqual(shown["data"]["episode"]["id"], self.episode_id)

        copied = agent_api.copy(str(self.root), self.episode_id, ["douyin", "x"])
        self.assertTrue(copied["ok"], copied)
        self.assertEqual(
            [b["platform"] for b in copied["data"]["bundles"]], ["douyin", "x"])

        new_ep = Path(self.tmp.name) / "ep_new"
        created = agent_api.init(str(new_ep), title="New Ep")
        self.assertTrue(created["ok"], created)
        dup = agent_api.init(str(new_ep), title="Again")
        self.assertFalse(dup["ok"])
        self.assertEqual(dup["error"]["code"], "already_exists")
        forced = agent_api.init(str(new_ep), title="Forced", force=True)
        self.assertTrue(forced["ok"], forced)

        root2 = Path(self.tmp.name) / "episodes2"
        root2.mkdir()
        agent_api.workspace_switch(str(self.root), migrate=False)
        sw = agent_api.workspace_switch(str(root2), migrate=True)
        self.assertTrue(sw["ok"], sw)
        self.assertTrue(sw["data"]["migrated"])
        ws = agent_api.workspace_show()
        self.assertTrue(ws["ok"])
        self.assertEqual(ws["data"]["root"], str(root2.resolve()))

        sel_set = agent_api.selectors_set("douyin", {"title": ["input.custom"]})
        self.assertTrue(sel_set["ok"], sel_set)
        self.assertEqual(sel_set["data"]["custom"]["title"], ["input.custom"])
        sel_get = agent_api.selectors_get("douyin")
        self.assertEqual(sel_get["data"]["custom"]["title"], ["input.custom"])

    def test_links_set_with_clear_and_override_validation(self):
        agent_api.links_set(str(self.root), self.episode_id,
                            {"douyin": "https://a", "bilibili": "https://b"})
        cleared = agent_api.links_set(str(self.root), self.episode_id,
                                      clear=["douyin"])
        self.assertTrue(cleared["ok"])
        self.assertNotIn("douyin", cleared["data"]["links"])
        self.assertIn("bilibili", cleared["data"]["links"])

        bad = agent_api.set_override(str(self.root), self.episode_id,
                                     "douyin", {"not_a_field": "x"})
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["error"]["code"], "invalid_argument")

        agent_api.set_override(str(self.root), self.episode_id,
                               "douyin", {"title": "Short"})
        clr = agent_api.set_override(str(self.root), self.episode_id,
                                     "douyin", clear=["title"])
        self.assertTrue(clr["ok"], clr)
        rst = agent_api.set_override(str(self.root), self.episode_id,
                                     "douyin", reset=True)
        self.assertTrue(rst["ok"], rst)


if __name__ == "__main__":
    unittest.main()
