"""Tests for publisher.quota_guard (cooldown, failure burst, 24h duplicate guard)."""
import json
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from publisher.quota_guard import (check_quota, check_quota_for_platforms,
                                   compute_media_hash, load_cooldowns,
                                   load_history_records, record_cooldown)

CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]")
TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=TZ)


class TestQuotaGuardIO(unittest.TestCase):
    def test_missing_and_corrupt_files_degrade_gracefully(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            h_missing = d / "missing-history.json"
            c_missing = d / "missing-cooldowns.json"
            res = check_quota("douyin", episode_id="ep1",
                              history_path=h_missing, cooldown_path=c_missing,
                              now=NOW, lang="en")
            self.assertTrue(res["allowed"])
            self.assertFalse(res["blocked"])
            self.assertEqual(res["checks"], [])

            # Corrupt JSON files
            h_bad = d / "history.json"
            c_bad = d / "cooldowns.json"
            h_bad.write_text("{not valid json", encoding="utf-8")
            c_bad.write_text("[1, 2, 3]", encoding="utf-8")
            self.assertEqual(load_history_records(history_path=h_bad), [])
            self.assertEqual(load_cooldowns(cooldown_path=c_bad), {})
            res2 = check_quota("douyin", episode_id="ep1",
                               history_path=h_bad, cooldown_path=c_bad,
                               now=NOW, lang="en")
            self.assertTrue(res2["allowed"])
            self.assertEqual(res2["checks"], [])

    def test_record_cooldown_and_media_hash(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            cd_path = d / "cooldowns.json"
            until = NOW + timedelta(minutes=20)
            record_cooldown("bilibili", until, reason="rate_limit",
                            cooldown_path=cd_path)
            loaded = load_cooldowns(cd_path)
            self.assertIn("bilibili", loaded)
            self.assertEqual(loaded["bilibili"]["reason"], "rate_limit")

            vid = d / "sample.mp4"
            vid.write_bytes(b"hello-video-data" * 100)
            h1 = compute_media_hash(vid)
            h2 = compute_media_hash(vid)
            self.assertIsNotNone(h1)
            self.assertEqual(h1, h2)
            self.assertIsNone(compute_media_hash(d / "nope.mp4"))


class TestQuotaRules(unittest.TestCase):
    def test_active_cooldown_blocks_and_expired_allows(self):
        active_cd = {"douyin": {"cooldown_until": (NOW + timedelta(minutes=15)).isoformat(),
                                "reason": "captcha_slider"}}
        res = check_quota("douyin", history=[], cooldowns=active_cd,
                          now=NOW, lang="en")
        self.assertTrue(res["blocked"])
        self.assertFalse(res["allowed"])
        self.assertEqual(res["blockers"][0]["code"], "cooldown_active")
        self.assertIsNotNone(res["cooldown_until"])
        for c in res["checks"]:
            self.assertIsNone(CJK.search(c["label"]), c)
            self.assertIsNone(CJK.search(c["detail"]), c)

        # Embedded cooldown in history.json entry also blocks
        hist = [{
            "run_id": "r1",
            "kind": "fill",
            "finished_at": (NOW - timedelta(minutes=2)).isoformat(),
            "platforms": [{
                "id": "xhs",
                "status_key": "needs_human",
                "challenge": {
                    "kind": "rate_limit",
                    "cooldown_until": (NOW + timedelta(minutes=25)).isoformat(),
                },
            }],
        }]
        res_hist = check_quota("xhs", history=hist, cooldowns={}, now=NOW, lang="zh")
        self.assertTrue(res_hist["blocked"])

        # Expired cooldown does not block
        expired_cd = {"douyin": (NOW - timedelta(minutes=1)).isoformat()}
        res_exp = check_quota("douyin", history=[], cooldowns=expired_cd,
                              now=NOW, lang="en")
        self.assertFalse(res_exp["blocked"])
        self.assertTrue(res_exp["allowed"])

    def test_failure_burst_3_in_30m_warns(self):
        hist = [
            {
                "run_id": f"r{i}",
                "kind": "fill",
                "finished_at": (NOW - timedelta(minutes=5 * (i + 1))).isoformat(),
                "platforms": [{"id": "xiaohongshu", "status_key": "failed"}],
            }
            for i in range(3)
        ]
        res = check_quota("xiaohongshu", history=hist, cooldowns={}, now=NOW, lang="en")
        self.assertTrue(res["allowed"])
        self.assertEqual(res["recent_failures"], 3)
        self.assertEqual([w["code"] for w in res["warnings"]], ["failure_burst"])
        for c in res["checks"]:
            self.assertIsNone(CJK.search(c["label"]), c)
            self.assertIsNone(CJK.search(c["detail"]), c)

        # Failures older than 30 minutes are not counted
        old_hist = [
            {
                "run_id": f"old{i}",
                "kind": "fill",
                "finished_at": (NOW - timedelta(minutes=45 + i)).isoformat(),
                "platforms": [{"id": "xiaohongshu", "status_key": "failed"}],
            }
            for i in range(4)
        ]
        res_old = check_quota("xiaohongshu", history=old_hist, cooldowns={}, now=NOW)
        self.assertEqual(res_old["recent_failures"], 0)
        self.assertEqual(res_old["warnings"], [])

    def test_24h_duplicate_warns_by_episode_id_or_media_hash(self):
        hist = [
            {
                "run_id": "fill1",
                "kind": "fill",
                "mode": "fill",
                "episode_id": "ep01",
                "media_hash": "abc123",
                "finished_at": (NOW - timedelta(hours=3)).isoformat(),
                "platforms": [{"id": "bilibili", "status_key": "pending"}],
            },
            {
                "run_id": "dry1",
                "kind": "fill",
                "mode": "dry",
                "episode_id": "ep02",
                "finished_at": (NOW - timedelta(hours=1)).isoformat(),
                "platforms": [{"id": "bilibili", "status_key": "pending"}],
            },
            {
                "run_id": "old1",
                "kind": "fill",
                "mode": "fill",
                "episode_id": "ep03",
                "finished_at": (NOW - timedelta(hours=30)).isoformat(),
                "platforms": [{"id": "bilibili", "status_key": "pending"}],
            },
        ]
        # Match by episode_id within 24h
        res_ep = check_quota("bilibili", episode_id="ep01", history=hist,
                             cooldowns={}, now=NOW, lang="en")
        self.assertTrue(res_ep["duplicate_recent"])
        self.assertEqual([w["code"] for w in res_ep["warnings"]], ["recent_duplicate"])
        for c in res_ep["checks"]:
            self.assertIsNone(CJK.search(c["label"]), c)
            self.assertIsNone(CJK.search(c["detail"]), c)

        # Match by media_hash within 24h
        res_hash = check_quota("bilibili", episode_id="ep99", media_hash="abc123",
                               history=hist, cooldowns={}, now=NOW)
        self.assertTrue(res_hash["duplicate_recent"])

        # Dry-run ignored
        res_dry = check_quota("bilibili", episode_id="ep02", history=hist,
                              cooldowns={}, now=NOW)
        self.assertFalse(res_dry["duplicate_recent"])

        # Older than 24h ignored
        res_old = check_quota("bilibili", episode_id="ep03", history=hist,
                              cooldowns={}, now=NOW)
        self.assertFalse(res_old["duplicate_recent"])

    def test_check_quota_for_platforms_aggregates(self):
        cd = {"douyin": (NOW + timedelta(minutes=10)).isoformat()}
        hist = [{
            "run_id": "f1",
            "kind": "fill",
            "mode": "fill",
            "episode_id": "ep01",
            "finished_at": (NOW - timedelta(hours=2)).isoformat(),
            "platforms": [{"id": "youtube", "status_key": "pending"}],
        }]
        res = check_quota_for_platforms(
            ["douyin", "youtube", "bilibili"],
            episode_id="ep01", history=hist, cooldowns=cd, now=NOW, lang="en",
        )
        self.assertFalse(res["allowed"])
        self.assertEqual(res["blocked_platforms"], ["douyin"])
        self.assertEqual(len(res["blockers"]), 1)
        self.assertEqual(len(res["warnings"]), 1)
        self.assertTrue(res["by_platform"]["bilibili"]["allowed"])


if __name__ == "__main__":
    unittest.main()
