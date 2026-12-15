import json
import tempfile
import unittest
from pathlib import Path

from publisher.metadata import (clear_platform_override, empty_meta,
                                load_meta, parse_publish_json,
                                parse_publish_md, resolve_for_platform,
                                save_platform_override)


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
        self.assertEqual(meta["source"], "metadata.md")

    def test_platform_sections(self):
        meta = parse_publish_md(self.MD)
        self.assertEqual(resolve_for_platform(meta, "xiaohongshu")["title"],
                         "小红书专用标题")
        self.assertEqual(resolve_for_platform(meta, "bilibili")["category"], "知识")
        self.assertEqual(resolve_for_platform(meta, "douyin")["category"], "科技")

    def test_explicit_title_wins_over_heading(self):
        meta = parse_publish_md("# 大标题\n标题：正式标题\n")
        self.assertEqual(meta["title"], "正式标题")

    def test_long_keys_and_case_insensitive_sections(self):
        md = """# English Title

Save permission: Allow saving
linked_article: https://mp.weixin.qq.com/s/abc
audience_subtitles: true
poll_options: Option A, Option B
altered_content: false
二级分区：231
粉丝动态：欢迎三连
绑定问题：https://www.zhihu.com/question/12345
自主声明（多选）：含有虚构演绎内容, 含有营销信息

## WeChat Channels
Short title: Short WC

## Xigua Video
sync_douyin: true

## douyin
collection: Trip Series
"""
        meta = parse_publish_md(md)
        self.assertEqual(meta["save_permission"], "Allow saving")
        self.assertEqual(meta["linked_article"], "https://mp.weixin.qq.com/s/abc")
        self.assertTrue(meta["audience_subtitles"])
        self.assertEqual(meta["poll_options"], ["Option A", "Option B"])
        self.assertIs(meta["altered_content"], False)
        self.assertEqual(meta["sub_category"], "231")
        self.assertEqual(meta["dynamic"], "欢迎三连")
        self.assertEqual(meta["bind_question"], "https://www.zhihu.com/question/12345")
        self.assertEqual(meta["content_declarations"],
                         ["含有虚构演绎内容", "含有营销信息"])
        self.assertEqual(
            resolve_for_platform(meta, "shipinhao")["short_title"], "Short WC")
        self.assertTrue(resolve_for_platform(meta, "xigua")["sync_douyin"])
        self.assertEqual(
            resolve_for_platform(meta, "douyin")["collection"], "Trip Series")


class TestLoadMeta(unittest.TestCase):
    def test_metadata_md_primary_and_legacy_fallback(self):
        # metadata.md is the primary name; the legacy name still loads,
        # and metadata.md wins when both exist.
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "发布素材.md").write_text("# 旧名标题\n", encoding="utf-8")
            meta = load_meta(d)
            self.assertEqual(meta["title"], "旧名标题")
            self.assertEqual(meta["source"], "发布素材.md")
            (d / "metadata.md").write_text("# 新名标题\n", encoding="utf-8")
            meta = load_meta(d)
            self.assertEqual(meta["title"], "新名标题")
            self.assertEqual(meta["source"], "metadata.md")

    def test_missing_dir(self):
        meta = load_meta("/nonexistent-dir-xyz")
        self.assertIsNone(meta["source"])
        self.assertEqual(meta["title"], "")


class TestExpandedKeys(unittest.TestCase):
    def test_empty_defaults(self):
        meta = empty_meta()
        for key in ("collection", "location", "declaration",
                    "linked_article", "topic", "subtitles", "super_topic",
                    "domain", "originality", "playlist", "yt_category",
                    "made_for_kids", "license", "alt_text", "poll_duration",
                    "sub_category", "dynamic", "channel", "bind_question",
                    "douyin_title", "language", "allow_remix", "comments_mode",
                    "community", "video_title", "reply_setting",
                    "restricted_audience"):
            self.assertEqual(meta[key], "", key)
        for key in ("mentions", "collab", "poll_options", "content_declarations"):
            self.assertEqual(meta[key], [], key)
        for key in ("audience_subtitles", "sync_douyin", "ai_label",
                    "crosspost", "thread", "allow_comments", "allow_duet",
                    "allow_stitch", "brand_organic", "branded_content",
                    "sync_toutiao", "sync_xigua", "allow_danmaku",
                    "allow_repost", "no_reprint", "commercial",
                    "altered_content", "paid_promotion", "age_restricted",
                    "premiere", "auto_chapters", "copyright_check",
                    "auto_captions", "sensitive_media", "trial_reel",
                    "hide_likes", "turn_off_comments", "paid_partnership",
                    "share_to_feed"):
            self.assertIs(meta[key], False, key)

    def test_normalize_new_keys_and_legacy_bool_compat(self):
        meta = parse_publish_json(json.dumps({
            "title": "t", "collection": " 合集A ", "location": "大理",
            "declaration": "含有AI生成内容", "playlist": "骑行",
            "yt_category": "Travel & Events", "made_for_kids": "否",
            "license": "Creative Commons (CC BY)",
            "allow_comments": "允许", "allow_duet": "不允许",
            "allow_stitch": True, "branded_content": "自己的品牌",
            "alt_text": "替代文本", "poll_duration": "1天",
            "mentions": ["@alice", "bob", "@alice"],
            "collab": "@carol, dave",
            "poll_options": ["去 大理", "不去"],
            "content_declarations": ["含有虚构演绎内容", "含有营销信息"],
            "ai_label": True, "thread": "是", "sync_douyin": False,
            "crosspost": True, "audience_subtitles": True,
            "altered_content": True, "no_reprint": True,
        }, ensure_ascii=False))
        self.assertEqual(meta["collection"], "合集A")
        self.assertEqual(meta["declaration"], "含有AI生成内容")
        self.assertEqual(meta["yt_category"], "Travel & Events")
        self.assertIs(meta["allow_comments"], True)
        self.assertIs(meta["allow_duet"], False)
        self.assertIs(meta["allow_stitch"], True)
        # Legacy "自己的品牌" maps to brand_organic=True, branded_content=False
        self.assertIs(meta["brand_organic"], True)
        self.assertIs(meta["branded_content"], False)
        self.assertEqual(meta["mentions"], ["alice", "bob"])   # @ stripped
        self.assertEqual(meta["collab"], ["carol", "dave"])
        self.assertEqual(meta["poll_options"], ["去 大理", "不去"])
        self.assertEqual(meta["content_declarations"],
                         ["含有虚构演绎内容", "含有营销信息"])
        self.assertTrue(meta["ai_label"])
        self.assertTrue(meta["thread"])
        self.assertFalse(meta["sync_douyin"])
        self.assertTrue(meta["crosspost"])
        self.assertTrue(meta["audience_subtitles"])
        self.assertTrue(meta["altered_content"])
        self.assertTrue(meta["no_reprint"])
        # source is the source marker; the repost source must not overwrite it
        self.assertEqual(meta["source"], "publish.json")

    def test_tiktok_dual_branded_booleans_and_legacy_paid_string(self):
        meta_paid = parse_publish_json(json.dumps({
            "title": "t",
            "platforms": {"tiktok": {"branded_content": "付费合作"}},
        }, ensure_ascii=False))
        tt_paid = resolve_for_platform(meta_paid, "tiktok")
        self.assertIs(tt_paid["branded_content"], True)
        self.assertIs(tt_paid["brand_organic"], False)

        meta_both = parse_publish_json(json.dumps({
            "title": "t",
            "platforms": {"tiktok": {"brand_organic": True, "branded_content": True}},
        }, ensure_ascii=False))
        tt_both = resolve_for_platform(meta_both, "tiktok")
        self.assertIs(tt_both["brand_organic"], True)
        self.assertIs(tt_both["branded_content"], True)

    def test_resolve_override_preserves_types(self):
        meta = parse_publish_json(json.dumps({
            "title": "t", "collection": "全局合集",
            "platforms": {
                "bilibili": {"source": "转载自 UP 主甲",
                             "audience_subtitles": True,
                             "declaration": "内容为转载",
                             "no_reprint": True},
                "x": {"poll_options": ["甲", "乙"], "thread": True,
                      "poll_duration": "6小时", "sensitive_media": True},
                "instagram": {"mentions": ["@alice"],
                              "collab": ["@bob"], "ai_label": True,
                              "trial_reel": True},
            }}, ensure_ascii=False))
        bili = resolve_for_platform(meta, "bilibili")
        self.assertEqual(bili["source"], "转载自 UP 主甲")
        self.assertIs(bili["audience_subtitles"], True)
        self.assertIs(bili["no_reprint"], True)
        self.assertEqual(bili["collection"], "全局合集")
        x = resolve_for_platform(meta, "x")
        self.assertEqual(x["poll_options"], ["甲", "乙"])
        self.assertIs(x["thread"], True)
        self.assertIs(x["sensitive_media"], True)
        self.assertEqual(x["poll_duration"], "6小时")
        ig = resolve_for_platform(meta, "instagram")
        self.assertEqual(ig["mentions"], ["alice"])
        self.assertEqual(ig["collab"], ["bob"])
        self.assertIs(ig["ai_label"], True)
        self.assertIs(ig["trial_reel"], True)

    def test_save_override_round_trip_new_keys(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "publish.json").write_text(
                json.dumps({"title": "t"}, ensure_ascii=False),
                encoding="utf-8")
            save_platform_override(d, "instagram", {
                "collab": ["@alice", "bob"], "mentions": "@carol",
                "ai_label": True, "location": "大理", "trial_reel": True})
            save_platform_override(d, "x", {
                "poll_options": ["去", "不去"], "thread": True,
                "alt_text": "图片说明", "reply_setting": "认证账号"})
            save_platform_override(d, "weibo", {
                "declarations.original": True,
                "poll_options": ["甲", "乙", "丙"]})
            meta = load_meta(d)
            ig = resolve_for_platform(meta, "instagram")
            self.assertEqual(ig["collab"], ["alice", "bob"])
            self.assertEqual(ig["mentions"], ["carol"])
            self.assertIs(ig["ai_label"], True)
            self.assertIs(ig["trial_reel"], True)
            self.assertEqual(ig["location"], "大理")
            x = resolve_for_platform(meta, "x")
            self.assertEqual(x["poll_options"], ["去", "不去"])
            self.assertIs(x["thread"], True)
            self.assertEqual(x["alt_text"], "图片说明")
            self.assertEqual(x["reply_setting"], "认证账号")
            weibo = resolve_for_platform(meta, "weibo")
            self.assertTrue(weibo["declarations"]["original"])
            self.assertEqual(weibo["poll_options"], ["甲", "乙", "丙"])

    def test_clear_platform_override_and_md_precedence_note(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # Without publish.json, clear is a safe no-op that creates nothing
            res_noop = clear_platform_override(d, "douyin", keys=["title"], lang="en")
            self.assertFalse(res_noop["changed"])
            self.assertFalse((d / "publish.json").exists())

            (d / "metadata.md").write_text("# MD Title\n", encoding="utf-8")
            created = save_platform_override(d, "douyin", {
                "title": "Override", "declarations.ai_generated": True}, lang="en")
            self.assertTrue(created["created"])
            self.assertIn("metadata.md", created["note"])

            res = clear_platform_override(
                d, "douyin", keys=["title", "declarations.ai_generated"], lang="en")
            self.assertTrue(res["changed"])
            self.assertEqual(
                resolve_for_platform(load_meta(d), "douyin")["title"], "MD Title")

            save_platform_override(d, "bilibili", {"title": "B"}, lang="en")
            res_all = clear_platform_override(d, "bilibili", reset=True, lang="en")
            self.assertTrue(res_all["changed"])
            raw = json.loads((d / "publish.json").read_text(encoding="utf-8"))
            self.assertNotIn("bilibili", raw.get("platforms", {}))


if __name__ == "__main__":
    unittest.main()
