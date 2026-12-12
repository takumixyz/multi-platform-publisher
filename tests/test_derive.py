import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from publisher import engine
from publisher.metadata import load_meta
from publisher.metadata import empty_meta
from publisher.platforms import (DEFAULT_PLATFORMS, PLATFORMS, StepDef,
                               derive_platform_result, derive_step,
                               public_platforms)
from publisher.sample import make_sample
from publisher.scan import scan_root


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
        self.assertEqual(steps["category"]["status"], "done")      # category written: tech
        self.assertEqual(steps["type"]["status"], "skip")          # no type written
        self.assertEqual(steps["schedule"]["status"], "skip")      # no schedule set
        self.assertIn("未设定时", steps["schedule"]["note"])
        self.assertEqual(steps["cover"]["status"], "done")
        self.assertEqual(steps["decl_ai"]["status"], "skip")  # AI disclosure optional; unset does not block
        self.assertIn("可选", steps["decl_ai"]["note"])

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
        self.assertEqual(xhs["cover"]["status"], "fail")           # missing 3:4 and strict
        self.assertIn("cover-3x4", xhs["cover"]["note"])
        _, douyin = self._steps("第02期-手工面馆", "douyin")
        self.assertEqual(douyin["cover"]["status"], "done")        # has landscape, partially done
        self.assertIn("缺 3:4", douyin["cover"]["note"])
        _, bili = self._steps("第02期-手工面馆", "bilibili")
        self.assertEqual(bili["category"]["status"], "skip")
        self.assertIn("未设置", bili["category"]["note"])
        self.assertEqual(bili["schedule"]["status"], "done")       # future schedule set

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


class TestGenericKinds(unittest.TestCase):
    def derive(self, pid, key, meta):
        p = PLATFORMS[pid]
        step = next(st for st in p.steps if st.key == key)
        return derive_step(p, step, {}, meta)

    def test_opt_text_set_and_unset(self):
        meta = empty_meta()
        status, note = self.derive("douyin", "collection", meta)
        self.assertEqual(status, "skip")
        self.assertIn("未设置", note)
        meta["collection"] = "骑行合集"
        status, note = self.derive("douyin", "collection", meta)
        self.assertEqual((status, note), ("done", "骑行合集"))

    def test_opt_text_over_limit_fails(self):
        meta = empty_meta()
        meta["title"] = "长" * 31
        status, note = self.derive("weibo", "title", meta)
        self.assertEqual(status, "fail")
        self.assertIn("30", note)
        meta["title"] = ""          # Weibo title optional; empty does not fail
        self.assertEqual(self.derive("weibo", "title", meta)[0], "skip")

    def test_opt_select(self):
        meta = empty_meta()
        self.assertEqual(self.derive("bilibili", "declaration", meta)[0],
                         "skip")
        meta["declaration"] = "含有AI生成内容"
        status, note = self.derive("bilibili", "declaration", meta)
        self.assertEqual((status, note), ("done", "含有AI生成内容"))

    def test_opt_toggle(self):
        meta = empty_meta()
        self.assertEqual(self.derive("xigua", "sync_douyin", meta)[0],
                         "skip")
        meta["sync_douyin"] = True
        status, note = self.derive("xigua", "sync_douyin", meta)
        self.assertEqual((status, note), ("done", "已开启"))

    def test_opt_chips_and_max(self):
        meta = empty_meta()
        self.assertEqual(self.derive("instagram", "collab", meta)[0],
                         "skip")
        meta["collab"] = ["alice", "bob"]
        status, note = self.derive("instagram", "collab", meta)
        self.assertEqual(status, "done")
        self.assertIn("alice", note)
        meta["collab"] = ["a", "b", "c", "d"]
        status, note = self.derive("instagram", "collab", meta)
        self.assertEqual(status, "fail")
        self.assertIn("超过上限", note)

    def test_reminder_always_skip(self):
        meta = empty_meta()
        status, note = self.derive("youtube", "end_screen", meta)
        self.assertEqual(status, "skip")
        self.assertIn("手动完成", note)
        status, note = self.derive("instagram", "product_tags", meta)
        self.assertEqual(status, "skip")

    def test_tags_over_max_fails(self):
        meta = empty_meta()
        meta["tags"] = ["a", "b", "c", "d", "e", "f"]
        status, note = self.derive("douyin", "topics", meta)
        self.assertEqual(status, "fail")
        self.assertIn("超过上限", note)

    def test_description_over_limit_fails(self):
        meta = empty_meta()
        meta["description"] = "字" * 301
        status, note = self.derive("zhihu", "description", meta)
        self.assertEqual(status, "fail")
        self.assertIn("300", note)


class TestYtChapters(unittest.TestCase):
    def derive(self, desc):
        meta = empty_meta()
        meta["description"] = desc
        p = PLATFORMS["youtube"]
        step = next(st for st in p.steps if st.key == "yt_chapters")
        return derive_step(p, step, {}, meta)

    def test_valid(self):
        status, note = self.derive(
            "00:00 开场\n01:30 路线\n05:00 总结")
        self.assertEqual((status, note), ("done", "章节 3 个"))

    def test_valid_hours(self):
        status, note = self.derive(
            "0:00 intro\n10:00 middle\n1:02:03 end")
        self.assertEqual(status, "done")
        self.assertIn("3", note)

    def test_none_skips(self):
        status, note = self.derive("没有时间戳的说明")
        self.assertEqual(status, "skip")
        self.assertIn("未设置章节", note)

    def test_first_not_zero_fails(self):
        status, note = self.derive("00:10 开场\n01:00 中\n02:00 尾")
        self.assertEqual(status, "fail")
        self.assertIn("00:00", note)

    def test_too_few_fails(self):
        status, note = self.derive("00:00 开场\n01:00 尾")
        self.assertEqual(status, "fail")
        self.assertIn("3", note)

    def test_gap_too_small_fails(self):
        status, note = self.derive("00:00 开场\n00:05 太近\n01:00 尾")
        self.assertEqual(status, "fail")
        self.assertIn("10", note)

    def test_not_ascending_fails(self):
        status, note = self.derive("00:00 开场\n02:00 中\n01:00 倒退")
        self.assertEqual(status, "fail")


class TestPollAndThread(unittest.TestCase):
    def derive(self, pid, key, meta):
        p = PLATFORMS[pid]
        step = next(st for st in p.steps if st.key == key)
        return derive_step(p, step, {}, meta)

    def test_poll_empty_skips(self):
        self.assertEqual(
            self.derive("x", "poll_options", empty_meta())[0], "skip")

    def test_poll_ok(self):
        meta = empty_meta()
        meta["poll_options"] = ["去", "不去"]
        status, note = self.derive("x", "poll_options", meta)
        self.assertEqual(status, "done")
        self.assertIn("去", note)

    def test_poll_single_fails(self):
        meta = empty_meta()
        meta["poll_options"] = ["只有一个"]
        self.assertEqual(
            self.derive("x", "poll_options", meta)[0], "fail")

    def test_poll_over_max_fails(self):
        meta = empty_meta()
        meta["poll_options"] = ["a", "b", "c", "d", "e"]
        status, note = self.derive("x", "poll_options", meta)
        self.assertEqual(status, "fail")
        self.assertIn("超过上限", note)
        # Weibo cap is 8; the same 5 options are legal
        self.assertEqual(
            self.derive("weibo", "poll_options", meta)[0], "done")

    def test_poll_option_too_long_fails_on_x(self):
        meta = empty_meta()
        meta["poll_options"] = ["长" * 26, "短"]
        status, note = self.derive("x", "poll_options", meta)
        self.assertEqual(status, "fail")
        self.assertIn("25", note)
        meta["poll_options"] = ["长" * 25, "短"]
        self.assertEqual(
            self.derive("x", "poll_options", meta)[0], "done")

    def test_thread_split(self):
        meta = empty_meta()
        meta["description"] = "字" * 600
        meta["thread"] = True
        status, note = self.derive("x", "thread", meta)
        self.assertEqual(status, "done")
        self.assertIn("拆为 3 条", note)
        # body step over limit but threading on -> no fail
        status, note = self.derive("x", "body", meta)
        self.assertEqual(status, "done")
        self.assertIn("拆为 3 条", note)

    def test_thread_off_body_over_limit_fails(self):
        meta = empty_meta()
        meta["description"] = "字" * 600
        self.assertEqual(self.derive("x", "body", meta)[0], "fail")
        self.assertEqual(self.derive("x", "thread", meta)[0], "skip")

    def test_thread_on_body_ok(self):
        meta = empty_meta()
        meta["description"] = "短正文"
        meta["thread"] = True
        self.assertEqual(self.derive("x", "thread", meta)[0], "done")
        self.assertEqual(self.derive("x", "body", meta)[0], "done")

    def test_ai_disclosure_unset_never_blocks(self):
        # AI/content declarations are optional: with all unset, those steps
        # may only skip, never fail, and platform status is unaffected
        # (the user decides whether to tick them).
        meta = empty_meta()
        meta["title"] = "标题"
        meta["description"] = "简介"
        for pid in PLATFORMS:
            result = derive_platform_result(pid, {"video": None}, meta)
            for step in result["steps"]:
                if step["key"] in ("decl_ai", "declaration", "ai_label"):
                    self.assertEqual(step["status"], "skip", (pid, step))

    def test_stepdef_defaults(self):
        step = StepDef("k", "标签", "opt_chips")
        self.assertEqual((step.max_items, step.limit), (0, 0))


if __name__ == "__main__":
    unittest.main()
