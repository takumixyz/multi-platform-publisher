import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from onefish import engine
from onefish.metadata import load_meta
from onefish.platforms import (DEFAULT_PLATFORMS, PLATFORMS,
                               derive_platform_result, public_platforms)
from onefish.sample import make_sample
from onefish.scan import scan_root


class TestRegistry(unittest.TestCase):
    def test_thirteen_platforms(self):
        self.assertEqual(len(PLATFORMS), 13)
        groups = {p.group for p in PLATFORMS.values()}
        self.assertEqual(groups, {"国内", "海外"})
        for pid in ("douyin", "xiaohongshu", "shipinhao", "bilibili", "kuaishou",
                    "weibo", "zhihu", "xigua", "youtube", "tiktok", "x",
                    "instagram", "facebook"):
            self.assertIn(pid, PLATFORMS)
            self.assertTrue(PLATFORMS[pid].upload_url.startswith("https://"))
            self.assertTrue(PLATFORMS[pid].steps)

    def test_defaults_are_original_five(self):
        self.assertEqual(set(DEFAULT_PLATFORMS),
                         {"douyin", "xiaohongshu", "shipinhao", "bilibili", "youtube"})
        defaults = {p["id"] for p in public_platforms() if p["default"]}
        self.assertEqual(defaults, set(DEFAULT_PLATFORMS))


class TestDerivation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        make_sample(self.tmp)
        self.episodes = {e["name"]: e for e in scan_root(self.tmp)}

    def _steps(self, ep_name, platform_id):
        ep = self.episodes[ep_name]
        result = derive_platform_result(platform_id, ep, load_meta(ep["path"]))
        return result, {s["key"]: s for s in result["steps"]}

    def test_ep1_bilibili(self):
        result, steps = self._steps("第01期-洱海骑行", "bilibili")
        self.assertEqual(result["status"], "待发布")
        self.assertEqual(steps["upload"]["status"], "done")
        self.assertEqual(steps["title"]["status"], "done")
        self.assertEqual(steps["category"]["status"], "done")      # 写了分区：科技
        self.assertEqual(steps["type"]["status"], "skip")          # 没写类型
        self.assertEqual(steps["schedule"]["status"], "skip")      # 没设定时
        self.assertIn("未设定时", steps["schedule"]["note"])
        self.assertEqual(steps["cover"]["status"], "done")
        self.assertEqual(steps["decl_ai"]["note"], "无需标注")

    def test_ep1_all_thirteen_platforms(self):
        ep = self.episodes["第01期-洱海骑行"]
        meta = load_meta(ep["path"])
        for pid in PLATFORMS:
            result = derive_platform_result(pid, ep, meta)
            self.assertEqual(result["status"], "待发布", pid)
            self.assertTrue(all(s["status"] in ("done", "skip")
                                for s in result["steps"]), pid)

    def test_ep2_missing_cover_and_category(self):
        _, xhs = self._steps("第02期-手工面馆", "xiaohongshu")
        self.assertEqual(xhs["cover"]["status"], "fail")           # 缺 3:4 且严格
        self.assertIn("封面-3x4", xhs["cover"]["note"])
        _, douyin = self._steps("第02期-手工面馆", "douyin")
        self.assertEqual(douyin["cover"]["status"], "done")        # 有横版，部分完成
        self.assertIn("缺 3:4", douyin["cover"]["note"])
        _, bili = self._steps("第02期-手工面馆", "bilibili")
        self.assertEqual(bili["category"]["status"], "skip")
        self.assertIn("未设置", bili["category"]["note"])
        self.assertEqual(bili["schedule"]["status"], "done")       # 设了将来定时

    def test_removing_cover_changes_result(self):
        ep = self.episodes["第01期-洱海骑行"]
        os.remove(ep["covers"]["3x4"])
        ep = {e["name"]: e for e in scan_root(self.tmp)}["第01期-洱海骑行"]
        result = derive_platform_result("xiaohongshu", ep, load_meta(ep["path"]))
        cover = {s["key"]: s for s in result["steps"]}["cover"]
        self.assertEqual(cover["status"], "fail")

    def test_title_too_long_fails(self):
        ep = dict(self.episodes["第01期-洱海骑行"])
        meta = load_meta(ep["path"])
        meta["title"] = "长" * 30
        meta["platforms"] = {}
        result = derive_platform_result("xiaohongshu", ep, meta)
        title = {s["key"]: s for s in result["steps"]}["title"]
        self.assertEqual(title["status"], "fail")
        self.assertIn("20", title["note"])
        self.assertEqual(result["status"], "失败")

    def test_past_schedule_fails(self):
        ep = self.episodes["第01期-洱海骑行"]
        meta = load_meta(ep["path"])
        meta["schedule"] = (datetime.now().astimezone()
                            - timedelta(days=1)).isoformat()
        result = derive_platform_result("bilibili", ep, meta)
        sched = {s["key"]: s for s in result["steps"]}["schedule"]
        self.assertEqual(sched["status"], "fail")

    def test_missing_video_fails_platform(self):
        ep = dict(self.episodes["第01期-洱海骑行"])
        ep["video"] = None
        result = derive_platform_result("douyin", ep, load_meta(ep["path"]))
        self.assertEqual(result["status"], "失败")


class TestEngineLinksHistory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        make_sample(self.tmp)
        self.ep = {e["name"]: e for e in scan_root(self.tmp)}["第01期-洱海骑行"]

    def test_history_roundtrip(self):
        engine.append_history(self.tmp, {
            "kind": "fill", "episode_name": self.ep["name"],
            "platforms": [{"id": "douyin", "name": "抖音", "status": "待发布"}],
        })
        history = engine.load_history(self.tmp)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["episode_name"], self.ep["name"])

    def test_links_roundtrip(self):
        saved = engine.save_links(self.ep["path"],
                                  {"bilibili": "https://www.bilibili.com/video/BV1xx",
                                   "unknown": "https://example.com"})
        self.assertIn("bilibili", saved)
        self.assertNotIn("unknown", saved)
        loaded = engine.load_links(self.ep["path"])
        self.assertEqual(loaded["bilibili"]["url"],
                         "https://www.bilibili.com/video/BV1xx")
        self.assertTrue(Path(self.ep["path"], "links.json").is_file())


if __name__ == "__main__":
    unittest.main()
