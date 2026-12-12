import json
import tempfile
import unittest
from pathlib import Path

from publisher.metadata import load_meta, resolve_for_platform, save_platform_override
from publisher.platforms import PLATFORMS, platform_readiness, public_platforms
from publisher.scan import describe_episode
from publisher.server import episode_detail

KNOWN_KEYS = {"title", "short_title", "description", "tags", "category",
              "type", "save_permission", "chapters", "privacy", "schedule",
              "declarations.ai_generated", "declarations.original", "cover",
              "collection", "location", "declaration", "linked_article",
              "topic", "source", "subtitles", "super_topic", "domain",
              "originality", "playlist", "yt_category", "made_for_kids",
              "license", "allow_comments", "allow_duet", "allow_stitch",
              "branded_content", "alt_text", "poll_duration",
              "mentions", "collab", "poll_options",
              "audience_subtitles", "sync_douyin", "ai_label",
              "crosspost", "thread"}
FIELD_TYPES = {"text", "textarea", "chips", "select", "toggle", "datetime", "cover"}


class TestFieldSchema(unittest.TestCase):
    def test_every_platform_has_real_fields(self):
        self.assertEqual(len(PLATFORMS), 13)
        for pid, p in PLATFORMS.items():
            self.assertTrue(p.fields, f"{pid} 没有字段 schema")
            for f in p.fields:
                self.assertIn(f.type, FIELD_TYPES, f"{pid}.{f.key}")
                self.assertIn(f.key, KNOWN_KEYS, f"{pid}.{f.key} 不是已知元数据键")
                if f.type == "select":
                    self.assertTrue(f.options, f"{pid}.{f.key} select 无选项")
                if f.type == "cover":
                    self.assertTrue(f.ratios, f"{pid} cover 无比例")

    def test_platform_specifics(self):
        def fields(pid):
            return {f.key: f for f in PLATFORMS[pid].fields}
        self.assertEqual(fields("xiaohongshu")["title"].limit, 20)
        self.assertEqual(fields("shipinhao")["short_title"].limit, 16)
        self.assertEqual(fields("bilibili")["title"].limit, 80)
        self.assertEqual(fields("bilibili")["tags"].max_items, 10)
        self.assertIn("科技", fields("bilibili")["category"].options)
        self.assertEqual(fields("douyin")["cover"].ratios, ("4x3", "3x4"))
        self.assertIn("chapters", fields("douyin"))
        self.assertIn("privacy", fields("youtube"))
        self.assertIn("privacy", fields("tiktok"))
        self.assertNotIn("schedule", fields("zhihu"))
        self.assertNotIn("schedule", fields("instagram"))
        self.assertEqual(fields("x")["description"].limit, 280)

    def test_expanded_fields_per_platform(self):
        def fields(pid):
            return {f.key: f for f in PLATFORMS[pid].fields}
        def steps(pid):
            return {st.key: st for st in PLATFORMS[pid].steps}
        decl_values = ["", "含有虚构演绎内容", "含有AI生成内容",
                       "含有营销信息", "内容为转载", "内容为个人观点",
                       "无需标注"]
        def decl_opts(pid):
            return [o[0] if isinstance(o, tuple) else o
                    for o in fields(pid)["declaration"].options]
        # Douyin
        self.assertEqual(fields("douyin")["description"].limit, 1000)
        self.assertEqual(fields("douyin")["tags"].max_items, 5)
        self.assertEqual(steps("douyin")["topics"].max_items, 5)
        for key in ("collection", "location", "declaration"):
            self.assertIn(key, fields("douyin"))
            self.assertIn(key, steps("douyin"))
        self.assertEqual(fields("douyin")["declaration"].label, "自主声明")
        self.assertEqual(decl_opts("douyin"), decl_values)
        # Xiaohongshu
        self.assertEqual(fields("xiaohongshu")["description"].limit, 1000)
        self.assertEqual(fields("xiaohongshu")["tags"].max_items, 10)
        for key in ("collection", "location", "mentions", "declaration"):
            self.assertIn(key, fields("xiaohongshu"))
        self.assertEqual(fields("xiaohongshu")["mentions"].type, "chips")
        self.assertEqual(decl_opts("xiaohongshu"), decl_values)
        # WeChat Channels
        for key in ("collection", "location", "linked_article",
                    "declaration"):
            self.assertIn(key, fields("shipinhao"))
        self.assertIn("粘贴已发布文章链接",
                      fields("shipinhao")["linked_article"].help)
        # Bilibili
        self.assertEqual(fields("bilibili")["description"].limit, 2000)
        for key in ("collection", "topic", "source", "subtitles",
                    "audience_subtitles", "declaration"):
            self.assertIn(key, fields("bilibili"), key)
            self.assertIn(key, steps("bilibili"), key)
        self.assertIn("投后不可改", fields("bilibili")["topic"].help)
        self.assertIn("转载时必填", fields("bilibili")["source"].help)
        self.assertIn("SRT/ASS", fields("bilibili")["subtitles"].help)
        self.assertEqual(fields("bilibili")["audience_subtitles"].type,
                         "toggle")
        # Kuaishou
        self.assertEqual(fields("kuaishou")["tags"].max_items, 4)
        self.assertEqual(steps("kuaishou")["topics"].max_items, 4)
        for key in ("collection", "location", "declaration"):
            self.assertIn(key, fields("kuaishou"))
        self.assertEqual(fields("kuaishou")["declaration"].label, "作者声明")
        # Weibo
        self.assertEqual(fields("weibo")["title"].limit, 30)
        self.assertEqual(steps("weibo")["title"].kind, "opt_text")
        self.assertEqual(steps("weibo")["title"].limit, 30)
        for key in ("super_topic", "collection", "location",
                    "poll_options", "declaration",
                    "declarations.original"):
            self.assertIn(key, fields("weibo"), key)
        self.assertEqual(fields("weibo")["poll_options"].max_items, 8)
        self.assertEqual(steps("weibo")["poll_options"].kind, "poll")
        self.assertEqual(steps("weibo")["poll_options"].max_items, 8)
        self.assertEqual(steps("weibo")["decl_original"].kind,
                         "decl_original")
        # Zhihu
        self.assertEqual(fields("zhihu")["description"].limit, 300)
        for key in ("domain", "originality", "declaration"):
            self.assertIn(key, fields("zhihu"))
        orig = [o[0] if isinstance(o, tuple) else o
                for o in fields("zhihu")["originality"].options]
        self.assertEqual(orig, ["", "原创", "转载"])
        # Xigua
        self.assertEqual(fields("xigua")["tags"].max_items, 5)
        for key in ("collection", "declarations.original", "sync_douyin"):
            self.assertIn(key, fields("xigua"), key)
        self.assertEqual(steps("xigua")["sync_douyin"].kind, "opt_toggle")
        # YouTube
        self.assertEqual(fields("youtube")["description"].limit, 5000)
        for key in ("playlist", "yt_category", "made_for_kids",
                    "license", "subtitles"):
            self.assertIn(key, fields("youtube"), key)
            self.assertIn(key, steps("youtube"), key)
        cats = [o[0] if isinstance(o, tuple) else o
                for o in fields("youtube")["yt_category"].options]
        self.assertEqual(cats[0], "")
        self.assertEqual(len(cats), 16)
        self.assertIn("Education", cats)
        self.assertIn("Nonprofits & Activism", cats)
        lic = [o[0] if isinstance(o, tuple) else o
               for o in fields("youtube")["license"].options]
        self.assertEqual(lic, ["", "标准 YouTube 许可",
                               "Creative Commons (CC BY)"])
        self.assertEqual(steps("youtube")["yt_chapters"].kind,
                         "yt_chapters")
        self.assertEqual(steps("youtube")["end_screen"].kind, "reminder")
        # TikTok
        self.assertEqual(fields("tiktok")["tags"].max_items, 5)
        self.assertIn("建议≤5", fields("tiktok")["tags"].help)
        for key in ("playlist", "allow_comments", "allow_duet",
                    "allow_stitch", "branded_content", "ai_label"):
            self.assertIn(key, fields("tiktok"), key)
        brand = [o[0] if isinstance(o, tuple) else o
                 for o in fields("tiktok")["branded_content"].options]
        self.assertEqual(brand, ["", "自己的品牌", "付费合作"])
        # X
        self.assertEqual(fields("x")["alt_text"].type, "textarea")
        self.assertEqual(fields("x")["alt_text"].limit, 1000)
        self.assertIn("仅图片", fields("x")["alt_text"].help)
        self.assertEqual(fields("x")["poll_options"].max_items, 4)
        self.assertEqual(steps("x")["poll_options"].kind, "poll")
        self.assertEqual(steps("x")["poll_options"].max_items, 4)
        self.assertEqual(steps("x")["poll_options"].limit, 25)
        dur = [o[0] if isinstance(o, tuple) else o
               for o in fields("x")["poll_duration"].options]
        self.assertEqual(dur, ["", "5分钟", "1小时", "6小时", "1天",
                               "3天", "7天"])
        self.assertEqual(fields("x")["thread"].type, "toggle")
        self.assertEqual(steps("x")["thread"].kind, "thread")
        # Instagram
        self.assertEqual(fields("instagram")["tags"].max_items, 5)
        self.assertEqual(fields("instagram")["collab"].max_items, 3)
        self.assertEqual(fields("instagram")["mentions"].max_items, 20)
        for key in ("collab", "location", "mentions", "ai_label"):
            self.assertIn(key, fields("instagram"), key)
        self.assertEqual(steps("instagram")["product_tags"].kind,
                         "reminder")
        # Facebook
        self.assertEqual(fields("facebook")["tags"].max_items, 5)
        self.assertEqual(steps("facebook")["tags"].kind, "opt_chips")
        for key in ("tags", "playlist", "subtitles", "crosspost"):
            self.assertIn(key, fields("facebook"), key)
            self.assertIn(key, steps("facebook"), key)

    def test_public_platforms_include_fields_and_brand(self):
        for p in public_platforms():
            self.assertTrue(p["fields"])
            self.assertTrue(p["letter"] and p["color"].startswith("#"))


def make_episode(root: Path, name="ep1", meta=None, covers=("4x3", "3x4", "16x9")):
    d = root / name
    d.mkdir(parents=True)
    (d / "正片.mp4").write_bytes(b"\x00" * 2048)
    for r in covers:
        (d / f"封面-{r}.jpg").write_bytes(b"\xff\xd8\xff\xe0fakejpeg")
    if meta is not None:
        (d / "publish.json").write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return d


class TestOverrideSave(unittest.TestCase):
    def test_round_trip_and_preserves_other_keys(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            d = make_episode(root, meta={"title": "原标题", "custom": "别动我",
                                         "platforms": {"douyin": {"title": "抖标题"}}})
            save_platform_override(d, "bilibili", {
                "title": "B站专属标题", "category": "科技", "tags": ["a", "#b"],
                "declarations.ai_generated": True, "cover": "ignored"})
            raw = json.loads((d / "publish.json").read_text(encoding="utf-8"))
            self.assertEqual(raw["custom"], "别动我")
            self.assertEqual(raw["platforms"]["douyin"]["title"], "抖标题")
            self.assertNotIn("cover", raw["platforms"]["bilibili"])
            meta = load_meta(d)
            resolved = resolve_for_platform(meta, "bilibili")
            self.assertEqual(resolved["title"], "B站专属标题")
            self.assertEqual(resolved["tags"], ["a", "b"])
            self.assertTrue(resolved["declarations"]["ai_generated"])

    def test_md_only_creates_publish_json_without_touching_md(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            d = make_episode(root, meta=None)
            md = "# 我的标题\n\n标签：甲, 乙\n"
            (d / "发布素材.md").write_text(md, encoding="utf-8")
            result = save_platform_override(d, "xiaohongshu", {"title": "小红书标题"})
            self.assertTrue(result["created"])
            self.assertEqual((d / "发布素材.md").read_text(encoding="utf-8"), md)
            meta = load_meta(d)
            self.assertEqual(meta["source"], "publish.json")
            self.assertEqual(resolve_for_platform(meta, "xiaohongshu")["title"],
                             "小红书标题")
            self.assertEqual(meta["title"], "我的标题")

    def test_chapters_bool_conversion(self):
        with tempfile.TemporaryDirectory() as td:
            d = make_episode(Path(td), meta={"title": "t"})
            save_platform_override(d, "douyin", {"chapters": True})
            self.assertEqual(resolve_for_platform(load_meta(d), "douyin")["chapters"],
                             "智能生成")
            save_platform_override(d, "douyin", {"chapters": False})
            self.assertEqual(resolve_for_platform(load_meta(d), "douyin")["chapters"], "")


class TestReadinessAndDetail(unittest.TestCase):
    def test_readiness_flags_overlong_and_missing_cover(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            d = make_episode(root, meta={"title": "这是一个明显超过二十个字的小红书标题啊啊啊啊"},
                             covers=("4x3",))
            ep = describe_episode(d, root)
            readiness = platform_readiness(ep, load_meta(d))
            self.assertFalse(readiness["xiaohongshu"]["ready"])
            kinds = {i["kind"] for i in readiness["xiaohongshu"]["issues"]}
            self.assertIn("title", kinds)
            self.assertIn("cover", kinds)
            self.assertTrue(readiness["bilibili"]["ready"])

    def test_episode_detail_assets_and_resolved(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            d = make_episode(root, meta={
                "title": "标题", "platforms": {"xiaohongshu": {"title": "红书标题"}}})
            detail = episode_detail(describe_episode(d, root))
            self.assertEqual(detail["assets"]["video"]["name"], "正片.mp4")
            cover_urls = {c["ratio"]: c["url"] for c in detail["assets"]["covers"]}
            self.assertIn("/api/cover?", cover_urls["3x4"])
            self.assertEqual(detail["resolved"]["xiaohongshu"]["title"], "红书标题")
            self.assertEqual(detail["overrides"], ["xiaohongshu"])


if __name__ == "__main__":
    unittest.main()
