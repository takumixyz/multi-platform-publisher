"""Bilingual (en/zh) labels, notes and validation messages.

Guard: every English display string the web UI can show from the
platform registry must contain no CJK, legacy (no-lang) API output
stays Chinese, and lang="en" localizes notes/status/validation.
"""
import re
import unittest

from publisher.i18n import en_label, norm_lang, pick
from publisher.platforms import (PLATFORMS, derive_platform_result,
                               platform_readiness, public_platforms)
from publisher.validate import validate_episode

CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]")


class TestI18nLabels(unittest.TestCase):
    def test_norm_and_pick(self):
        self.assertEqual(norm_lang("zh-CN"), "zh")
        self.assertEqual(norm_lang("en"), "en")
        self.assertEqual(norm_lang(None), "en")
        self.assertEqual(pick("zh", "中文", "English"), "中文")
        self.assertEqual(pick("en", "中文", "English"), "English")

    def test_en_label_passthrough_for_user_text(self):
        self.assertEqual(en_label("my own category"), "my own category")
        self.assertEqual(en_label(""), "")

    def test_public_platforms_en_has_no_cjk(self):
        for p in public_platforms():
            values = [p["name_en"], p["group_en"], p["url_note_en"],
                      p["letter"]] + p["steps_en"]
            for f in p["fields"]:
                values += [f["label_en"], f["help_en"], f["placeholder_en"]]
                values += [o["label_en"] for o in f["options"]]
            for v in values:
                self.assertIsNone(CJK.search(v or ""), (p["id"], v))
            # zh variants keep the canonical Chinese labels
            self.assertEqual(p["name_zh"], PLATFORMS[p["id"]].name)
            self.assertTrue(p["icon"].endswith(f"/{p['id']}.svg"))

    def test_public_platforms_legacy_default_is_zh(self):
        legacy = {p["id"]: p for p in public_platforms()}
        self.assertEqual(legacy["douyin"]["name"], "抖音")
        self.assertEqual(legacy["douyin"]["steps"][0], "上传视频")
        english = {p["id"]: p for p in public_platforms("en")}
        self.assertEqual(english["douyin"]["name"], "Douyin")
        self.assertEqual(english["douyin"]["steps"][0], "Upload video")
        self.assertEqual(english["douyin"]["fields"][0]["label"], "Title")

    def test_derive_result_en_and_zh(self):
        en = derive_platform_result("douyin", {"video": None}, {}, lang="en")
        self.assertEqual((en["name"], en["status"], en["status_key"]),
                         ("Douyin", "Failed", "failed"))
        for s in en["steps"]:
            self.assertIsNone(CJK.search(s["label"]), s)
            self.assertIsNone(CJK.search(s["note"]), s)
        zh = derive_platform_result("douyin", {"video": None}, {})
        self.assertEqual((zh["name"], zh["status"]), ("抖音", "失败"))

    def test_readiness_en_notes_no_cjk(self):
        meta = {"title": "x" * 200, "category": "科技", "type": "自制",
                "privacy": "公开", "schedule": "2000-01-01 00:00"}
        readiness = platform_readiness({"video": None, "covers": {}}, meta,
                                       lang="en")
        for pid, r in readiness.items():
            for issue in r["issues"]:
                self.assertIsNone(CJK.search(issue["label"]), (pid, issue))
                # notes may quote the user's own title text only
                self.assertIsNone(CJK.search(issue["note"]), (pid, issue))

    def test_validate_en_no_cjk(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            ep = {"path": d, "video": None, "covers": {}}
            checks = validate_episode(ep, ["douyin", "youtube"], lang="en")
            self.assertTrue(checks)
            for c in checks:
                self.assertIsNone(CJK.search(c["label"]), c)
                self.assertIsNone(CJK.search(c["detail"]), c)
            zh = validate_episode(ep, ["douyin"])
            self.assertTrue(any(CJK.search(c["label"]) for c in zh))


if __name__ == "__main__":
    unittest.main()
