"""Tests for publisher.media_probe (ffprobe wrapper & platform media_spec checks)."""
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from publisher.media_probe import (check_media_against_platform,
                                   check_media_for_platforms, probe_duration,
                                   probe_media)
from publisher.platforms import PLATFORMS

CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]")


def _fake_proc(stdout="", stderr="", returncode=0):
    return subprocess.CompletedProcess(
        args=["ffprobe"], returncode=returncode, stdout=stdout, stderr=stderr)


class TestProbeDuration(unittest.TestCase):
    def test_missing_ffprobe_returns_none(self):
        with mock.patch("publisher.media_probe.shutil.which", return_value=None):
            self.assertIsNone(probe_duration("video.mp4"))

    def test_valid_duration_parsed(self):
        with mock.patch("publisher.media_probe.shutil.which", return_value="/usr/bin/ffprobe"), \
             mock.patch("publisher.media_probe.subprocess.run", return_value=_fake_proc("123.45\n")):
            self.assertAlmostEqual(probe_duration("video.mp4"), 123.45)

    def test_invalid_or_timeout_returns_none(self):
        with mock.patch("publisher.media_probe.shutil.which", return_value="/usr/bin/ffprobe"), \
             mock.patch("publisher.media_probe.subprocess.run", return_value=_fake_proc("N/A")):
            self.assertIsNone(probe_duration("video.mp4"))
        with mock.patch("publisher.media_probe.shutil.which", return_value="/usr/bin/ffprobe"), \
             mock.patch("publisher.media_probe.subprocess.run",
                        side_effect=subprocess.TimeoutExpired(cmd="ffprobe", timeout=8)):
            self.assertIsNone(probe_duration("video.mp4"))


class TestProbeMedia(unittest.TestCase):
    def test_graceful_degradation_when_ffprobe_missing(self):
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "clip.mp4"
            video.write_bytes(b"\x00" * 4096)
            with mock.patch("publisher.media_probe.shutil.which", return_value=None):
                info = probe_media(video)
            self.assertTrue(info["exists"])
            self.assertFalse(info["ffprobe_available"])
            self.assertEqual(info["size_bytes"], 4096)
            self.assertEqual(info["filename"], "clip.mp4")
            self.assertEqual(info["filename_length"], len("clip.mp4"))
            self.assertEqual(info["ext"], ".mp4")
            self.assertIsNone(info["duration"])
            self.assertIsNone(info["video_codec"])
            self.assertIsNone(info["has_video_stream"])
            self.assertIsNone(info["error"])

    def test_missing_file_never_crashes(self):
        info = probe_media("/nonexistent/path/video.mp4")
        self.assertFalse(info["exists"])
        self.assertEqual(info["error"], "file_not_found")
        self.assertIsNone(info["size_bytes"])

    def test_parses_ffprobe_json_h264_and_10bit_hevc(self):
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "hdr_test.mp4"
            video.write_bytes(b"\x00" * 2048)
            payload = {
                "format": {"duration": "95.5"},
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "hevc",
                        "pix_fmt": "yuv420p10le",
                        "width": 3840,
                        "height": 2160,
                    },
                    {"codec_type": "audio", "codec_name": "aac"},
                ],
            }
            with mock.patch("publisher.media_probe.shutil.which", return_value="/usr/bin/ffprobe"), \
                 mock.patch("publisher.media_probe.subprocess.run",
                            return_value=_fake_proc(json.dumps(payload))):
                info = probe_media(video)
            self.assertTrue(info["ffprobe_available"])
            self.assertTrue(info["has_video_stream"])
            self.assertAlmostEqual(info["duration"], 95.5)
            self.assertEqual(info["video_codec"], "hevc")
            self.assertEqual(info["audio_codec"], "aac")
            self.assertEqual(info["pix_fmt"], "yuv420p10le")
            self.assertEqual(info["bit_depth"], 10)
            self.assertEqual((info["width"], info["height"]), (3840, 2160))

    def test_audio_only_sets_has_video_stream_false(self):
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "audio_only.mp4"
            video.write_bytes(b"\x00" * 1024)
            payload = {
                "format": {"duration": "30.0"},
                "streams": [{"codec_type": "audio", "codec_name": "aac"}],
            }
            with mock.patch("publisher.media_probe.shutil.which", return_value="/usr/bin/ffprobe"), \
                 mock.patch("publisher.media_probe.subprocess.run",
                            return_value=_fake_proc(json.dumps(payload))):
                info = probe_media(video)
            self.assertIs(info["has_video_stream"], False)


class TestCheckMediaAgainstPlatform(unittest.TestCase):
    def _base_info(self, **overrides):
        info = {
            "path": "/tmp/demo.mp4",
            "exists": True,
            "filename": "demo.mp4",
            "filename_length": 8,
            "ext": ".mp4",
            "size_bytes": 50 * 1024 * 1024,
            "ffprobe_available": True,
            "duration": 60.0,
            "video_codec": "h264",
            "audio_codec": "aac",
            "pix_fmt": "yuv420p",
            "bit_depth": 8,
            "width": 1920,
            "height": 1080,
            "has_video_stream": True,
            "error": None,
        }
        info.update(overrides)
        return info

    def test_shipinhao_2gb_and_60min_hard_limits(self):
        big = self._base_info(size_bytes=3 * 1024**3, duration=3700.0)
        issues = check_media_against_platform(big, "shipinhao", lang="en")
        codes = {i["code"]: i["level"] for i in issues}
        self.assertEqual(codes["file_too_large"], "error")
        self.assertEqual(codes["duration_too_long"], "error")
        for i in issues:
            self.assertIsNone(CJK.search(i["label"]), i)
            self.assertIsNone(CJK.search(i["detail"]), i)

        ok_info = self._base_info(size_bytes=1 * 1024**3, duration=1200.0)
        self.assertEqual(check_media_against_platform(ok_info, "shipinhao"), [])

    def test_x_forbids_hevc_and_warns_free_tier_limits(self):
        hevc = self._base_info(video_codec="hevc", size_bytes=600 * 1024**2, duration=200.0)
        issues = check_media_against_platform(hevc, PLATFORMS["x"], lang="en")
        codes = {i["code"]: i["level"] for i in issues}
        self.assertEqual(codes["forbidden_codec"], "error")
        self.assertEqual(codes["file_over_soft_limit"], "warn")
        self.assertEqual(codes["duration_over_soft_limit"], "warn")
        for i in issues:
            self.assertIsNone(CJK.search(i["label"]), i)
            self.assertIsNone(CJK.search(i["detail"]), i)

        h264 = self._base_info(video_codec="h264", size_bytes=100 * 1024**2, duration=60.0)
        self.assertEqual(check_media_against_platform(h264, "x"), [])

    def test_bilibili_filename_over_80_chars_errors(self):
        long_name = "a" * 81 + ".mp4"
        info = self._base_info(filename=long_name, filename_length=len(long_name))
        issues = check_media_against_platform(info, "bilibili", lang="zh")
        codes = {i["code"]: i["level"] for i in issues}
        self.assertEqual(codes["filename_too_long"], "error")

    def test_ten_bit_pix_fmt_and_no_video_stream_deduplicated_across_platforms(self):
        info = self._base_info(pix_fmt="yuv420p10le", bit_depth=10, has_video_stream=False)
        _, issues = check_media_for_platforms(info, ["douyin", "bilibili", "youtube"], lang="en")
        high_bit = [i for i in issues if i["code"] == "high_bit_depth"]
        no_vid = [i for i in issues if i["code"] == "no_video_stream"]
        self.assertEqual(len(high_bit), 1)
        self.assertEqual(high_bit[0]["level"], "warn")
        self.assertEqual(len(no_vid), 1)
        self.assertEqual(no_vid[0]["level"], "error")
        for i in issues:
            self.assertIsNone(CJK.search(i["label"]), i)
            self.assertIsNone(CJK.search(i["detail"]), i)

    def test_unsupported_container_warning(self):
        info = self._base_info(filename="clip.mkv", ext=".mkv")
        issues = check_media_against_platform(info, "shipinhao", lang="en")
        self.assertEqual([i["code"] for i in issues], ["container_unsupported"])
        self.assertEqual(issues[0]["level"], "warn")


if __name__ == "__main__":
    unittest.main()
