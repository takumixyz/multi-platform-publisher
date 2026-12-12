import json
import os
import struct
import tempfile
import time
import unittest
from pathlib import Path

from publisher.sample import make_sample
from publisher.scan import classify_cover, resolve_episode, scan_root
from publisher.validate import check_faststart, validate_episode


def _box(kind, payload):
    return struct.pack(">I4s", 8 + len(payload), kind) + payload


class TestClassifyCover(unittest.TestCase):
    def test_ratios(self):
        self.assertEqual(classify_cover("封面-4x3.jpg"), "4x3")
        self.assertEqual(classify_cover("封面-3x4.png"), "3x4")
        self.assertEqual(classify_cover("cover-16x9.jpg"), "16x9")
        self.assertEqual(classify_cover("Cover_4:3.jpeg"), "4x3")
        self.assertEqual(classify_cover("封面.jpg"), "any")
        self.assertIsNone(classify_cover("截图-4x3.jpg"))
        self.assertIsNone(classify_cover("封面-4x3.mp4"))


class TestFaststart(unittest.TestCase):
    def _write(self, name, data):
        p = Path(self.tmp) / name
        p.write_bytes(data)
        return str(p)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ftyp = _box(b"ftyp", b"isom\x00\x00\x02\x00isom")
        self.mdat = _box(b"mdat", b"\x00" * 64)
        self.moov = _box(b"moov", b"\x00" * 32)

    def test_faststart(self):
        self.assertEqual(check_faststart(
            self._write("a.mp4", self.ftyp + self.moov + self.mdat)), "faststart")

    def test_slow(self):
        self.assertEqual(check_faststart(
            self._write("b.mp4", self.ftyp + self.mdat + self.moov)), "slow")

    def test_garbage(self):
        self.assertEqual(check_faststart(self._write("c.mp4", b"hello")), "unknown")


class TestScanAndValidate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        make_sample(self.tmp)

    def test_scan_finds_two_episodes_sorted(self):
        episodes = scan_root(self.tmp)
        self.assertEqual(len(episodes), 2)
        self.assertGreaterEqual(episodes[0]["mtime"], episodes[1]["mtime"])
        names = {e["name"] for e in episodes}
        self.assertEqual(names, {"第01期-洱海骑行", "第02期-手工面馆"})

    def test_episode_files(self):
        episodes = {e["name"]: e for e in scan_root(self.tmp)}
        ep1 = episodes["第01期-洱海骑行"]
        self.assertTrue(ep1["video"].endswith("正片.mp4"))
        self.assertIsNotNone(ep1["covers"]["4x3"])
        self.assertIsNotNone(ep1["covers"]["3x4"])
        self.assertIsNotNone(ep1["covers"]["16x9"])
        self.assertEqual(ep1["meta_source"], "publish.json")
        ep2 = episodes["第02期-手工面馆"]
        self.assertIsNone(ep2["covers"]["3x4"])
        self.assertEqual(ep2["meta_source"], "发布素材.md")

    def test_root_loose_files_episode(self):
        root = Path(tempfile.mkdtemp())
        (root / "散文件.mp4").write_bytes(b"\x00" * 16)
        (root / "publish.json").write_text(
            json.dumps({"title": "根目录一期"}), encoding="utf-8")
        episodes = scan_root(root)
        self.assertEqual(len(episodes), 1)
        self.assertTrue(episodes[0]["is_root"])
        self.assertEqual(episodes[0]["name"], "根目录一期")

    def test_resolve_episode_blocks_traversal(self):
        self.assertIsNone(resolve_episode(self.tmp, "../.."))
        ep = resolve_episode(self.tmp, "第01期-洱海骑行")
        self.assertIsNotNone(ep)

    def test_validate_ep2_warns(self):
        episodes = {e["name"]: e for e in scan_root(self.tmp)}
        checks = validate_episode(episodes["第02期-手工面馆"],
                                  ["douyin", "xiaohongshu", "bilibili"])
        labels = {(c["label"], c["level"]) for c in checks}
        self.assertIn(("封面 3:4", "warn"), labels)
        # episode 2 video is deliberately not faststart
        self.assertIn(("faststart", "warn"), labels)

    def test_validate_duplicate_warning(self):
        episodes = {e["name"]: e for e in scan_root(self.tmp)}
        ep1 = episodes["第01期-洱海骑行"]
        Path(ep1["path"], "links.json").write_text(json.dumps(
            {"bilibili": {"url": "https://example.com/v", "saved_at": "x"}}),
            encoding="utf-8")
        checks = validate_episode(ep1, ["bilibili"])
        self.assertTrue(any(c["label"] == "防重复发布" for c in checks))


if __name__ == "__main__":
    unittest.main()
