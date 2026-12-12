import unittest

from onefish.metadata import (load_meta, parse_publish_json, parse_publish_md,
                              resolve_for_platform)


class TestPublishJson(unittest.TestCase):
    def test_basic(self):
        meta = parse_publish_json(
            '{"title": "标题", "description": "简介", "tags": ["a", "#b", "a"],'
            ' "schedule": "2026-12-13T20:00:00+08:00",'
            ' "declarations": {"original": true, "ai_generated": false},'
            ' "category": "科技"}')
        self.assertEqual(meta["title"], "标题")
        self.assertEqual(meta["tags"], ["a", "b"])
        self.assertEqual(meta["schedule"], "2026-12-13T20:00:00+08:00")
        self.assertTrue(meta["declarations"]["original"])
        self.assertFalse(meta["declarations"]["ai_generated"])
        self.assertEqual(meta["category"], "科技")
        self.assertEqual(meta["source"], "publish.json")

    def test_platform_override_section(self):
        meta = parse_publish_json(
            '{"title": "全局", "bilibili": {"category": "游戏"},'
            ' "platforms": {"xiaohongshu": {"title": "小红书版", "tags": "x, y"}}}')
        bili = resolve_for_platform(meta, "bilibili")
        self.assertEqual(bili["category"], "游戏")
        self.assertEqual(bili["title"], "全局")
        xhs = resolve_for_platform(meta, "xiaohongshu")
        self.assertEqual(xhs["title"], "小红书版")
        self.assertEqual(xhs["tags"], ["x", "y"])

    def test_top_level_declaration_flags(self):
        meta = parse_publish_json('{"title": "t", "original": "是", "ai_generated": "否"}')
        self.assertTrue(meta["declarations"]["original"])
        self.assertFalse(meta["declarations"]["ai_generated"])


class TestPublishMd(unittest.TestCase):
    MD = """# 我的视频标题

短标题：短版
标签：效率, 工具 #一鱼多吃
定时：2026-12-13 20:00
分区：科技
原创：是
AI生成：否
保存权限：允许保存

## 简介
第一行简介。
第二行。

## 小红书
标题：小红书专用标题

## B站
分区：知识
"""

    def test_parse(self):
        meta = parse_publish_md(self.MD)
        self.assertEqual(meta["title"], "我的视频标题")
        self.assertEqual(meta["short_title"], "短版")
        self.assertEqual(meta["tags"], ["效率", "工具", "一鱼多吃"])
        self.assertEqual(meta["schedule"], "2026-12-13 20:00")
        self.assertEqual(meta["category"], "科技")
        self.assertTrue(meta["declarations"]["original"])
        self.assertFalse(meta["declarations"]["ai_generated"])
        self.assertEqual(meta["save_permission"], "允许保存")
        self.assertIn("第一行简介", meta["description"])
        self.assertEqual(meta["source"], "发布素材.md")

    def test_platform_sections(self):
        meta = parse_publish_md(self.MD)
        self.assertEqual(resolve_for_platform(meta, "xiaohongshu")["title"],
                         "小红书专用标题")
        self.assertEqual(resolve_for_platform(meta, "bilibili")["category"], "知识")
        self.assertEqual(resolve_for_platform(meta, "douyin")["category"], "科技")

    def test_explicit_title_wins_over_heading(self):
        meta = parse_publish_md("# 大标题\n标题：正式标题\n")
        self.assertEqual(meta["title"], "正式标题")


class TestLoadMeta(unittest.TestCase):
    def test_missing_dir(self):
        meta = load_meta("/nonexistent-dir-xyz")
        self.assertIsNone(meta["source"])
        self.assertEqual(meta["title"], "")


if __name__ == "__main__":
    unittest.main()
