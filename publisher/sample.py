"""Generate two sample episodes.

Episode 1 (publish.json): faststart video + covers in all three ratios,
complete fields, no schedule, no Bilibili type.
Episode 2 (legacy 发布素材.md): missing the 3:4 cover, no category,
non-faststart video, schedule set.

Videos are made with ffmpeg (without it, a minimal mp4 box structure is
written as a placeholder: the faststart check still works, but it does not
play); covers are made with Pillow (without it, a 1x1 JPEG).
"""
from __future__ import annotations

import base64
import json
import shutil
import struct
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 1x1 white JPEG (fallback when Pillow is missing)
_TINY_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////"
    "2wBDAf//////////////////////////////////////////////////////////////////////////////////////wAARCAAQABADAREAAhEBAxEB"
    "/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/xAAUAQEAAAAAAAAAAAAAAAAAAAAA/8QAFBEB"
    "AAAAAAAAAAAAAAAAAAAAAP/aAAwDAQACEQMRAD8AvwH/2Q==")


def _make_cover(path: Path, size, color, text):
    try:
        from PIL import Image, ImageDraw
        img = Image.new("RGB", size, color)
        draw = ImageDraw.Draw(img)
        draw.rectangle([8, 8, size[0] - 9, size[1] - 9], outline="white", width=4)
        draw.text((24, 24), text, fill="white")
        img.save(path, "JPEG", quality=88)
    except ImportError:
        path.write_bytes(_TINY_JPEG)


def _minimal_mp4(path: Path, faststart: bool):
    """Placeholder without ffmpeg: ftyp/mdat/moov box headers only,
    enough for the faststart check."""
    def box(kind: bytes, payload: bytes) -> bytes:
        return struct.pack(">I4s", 8 + len(payload), kind) + payload
    ftyp = box(b"ftyp", b"isom\x00\x00\x02\x00isomiso2")
    mdat = box(b"mdat", b"\x00" * 256)
    moov = box(b"moov", box(b"mvhd", b"\x00" * 100))
    path.write_bytes(ftyp + (moov + mdat if faststart else mdat + moov))


def _make_video(path: Path, faststart: bool, label: str):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        _minimal_mp4(path, faststart)
        return "minimal-mp4-placeholder"
    cmd = [ffmpeg, "-y", "-f", "lavfi",
           "-i", "testsrc2=size=640x360:rate=24:duration=3",
           "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
           "-shortest"]
    if faststart:
        cmd += ["-movflags", "+faststart"]
    cmd.append(str(path))
    extra_kw = (
        {"creationflags": subprocess.CREATE_NO_WINDOW}
        if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW")
        else {}
    )
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=120,
            **extra_kw,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        _minimal_mp4(path, faststart)
        return "minimal-mp4-placeholder"
    if proc.returncode != 0 or not path.is_file():
        _minimal_mp4(path, faststart)
        return "minimal-mp4-placeholder"
    return "ffmpeg"


def make_sample(root) -> dict:
    """Generate the sample episodes root under root;
    return {root, episodes, notes}."""
    root = Path(root).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    notes = []

    # ---- episode 1 (publish.json) ----
    ep1 = root / "第01期-洱海骑行"
    ep1.mkdir(exist_ok=True)
    notes.append("第01期视频：" + _make_video(ep1 / "正片.mp4", faststart=True, label="ep1"))
    _make_cover(ep1 / "封面-4x3.jpg", (800, 600), (36, 86, 230), "4:3")
    _make_cover(ep1 / "封面-3x4.jpg", (600, 800), (16, 140, 90), "3:4")
    _make_cover(ep1 / "封面-16x9.jpg", (1280, 720), (90, 60, 180), "16:9")
    (ep1 / "publish.json").write_text(json.dumps({
        "title": "周末去大理：沿洱海骑行 40 公里",
        "short_title": "洱海骑行40公里",
        "description": "从才村码头出发，沿生态廊道骑到喜洲。路线、租车价格"
                       "和停靠点都在视频里，末尾附花费清单。",
        "tags": ["旅行", "大理", "洱海", "骑行"],
        "declarations": {"ai_generated": False, "original": True},
        "category": "生活",
        "save_permission": "允许保存",
        "chapters": "智能生成",
        "privacy": "公开",
        "platforms": {
            "xiaohongshu": {"title": "洱海骑行40公里"},
            "x": {"description": "周末去大理，沿洱海骑了 40 公里。路线和花费都在视频里。"},
        },
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- episode 2 (legacy 发布素材.md, missing the 3:4 cover) ----
    ep2 = root / "第02期-手工面馆"
    ep2.mkdir(exist_ok=True)
    notes.append("第02期视频：" + _make_video(ep2 / "正片.mp4", faststart=False, label="ep2"))
    _make_cover(ep2 / "封面-4x3.jpg", (800, 600), (200, 90, 40), "4:3")
    _make_cover(ep2 / "封面-16x9.jpg", (1280, 720), (60, 60, 60), "16:9")
    # deliberately no cover-3x4.jpg (legacy name)
    schedule = (datetime.now().astimezone() + timedelta(days=2)).replace(
        hour=20, minute=0, second=0, microsecond=0)
    (ep2 / "发布素材.md").write_text(
        "# 巷子里的手工面馆，一碗面做了三十年\n\n"
        "短标题：手工面馆探店\n"
        "标签：美食, 探店, 面馆\n"
        f"定时：{schedule.isoformat()}\n"
        "原创：是\n"
        "AI生成：否\n\n"
        "## 简介\n"
        "藏在老城区巷子里的面馆，面条现擀现切。点了招牌牛肉面和凉拌耳丝，人均 25 元。\n",
        encoding="utf-8")

    return {"root": str(root), "episodes": [ep1.name, ep2.name], "notes": notes}
