import json
import tempfile
import unittest
from pathlib import Path

from onefish.metadata import load_meta, resolve_for_platform, save_platform_override
from onefish.platforms import PLATFORMS, platform_readiness, public_platforms
from onefish.scan import describe_episode
from onefish.server import episode_detail

KNOWN_KEYS = {"title", "short_title", "description", "tags", "category",
              "type", "save_permission", "chapters", "privacy", "schedule",
              "declarations.ai_generated", "declarations.original", "cover"}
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
