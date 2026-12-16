"""Video media probing (ffprobe, optional) and per-platform spec preflight checks.

Gracefully degrades when ``ffprobe`` is not installed: file size, extension
and filename length are still checked; codec/duration/pixel-format checks
only run when ``ffprobe`` returns valid stream metadata.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from collections import OrderedDict
from pathlib import Path

from .i18n import pick
from .platforms import PLATFORMS, PlatformDef

_HIGH_BIT_RE = re.compile(r"(?:^|[a-z0-9_])(10|12|16)(?:le|be)?$|p(10|12|16)", re.IGNORECASE)
_CACHE_MAX = 128
_CACHE_LOCK = threading.Lock()
_PROBE_CACHE: OrderedDict[tuple, dict] = OrderedDict()
_DURATION_CACHE: OrderedDict[tuple, float] = OrderedDict()


def _win_no_window_kwargs() -> dict:
    if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def _stat_cache_key(path, exe: str) -> tuple | None:
    try:
        p = Path(str(path))
        st = p.stat()
        return (os.path.abspath(str(p)), st.st_mtime_ns, st.st_size, exe)
    except OSError:
        return None


def clear_probe_cache() -> None:
    """Clear cached ffprobe results (useful for tests)."""
    with _CACHE_LOCK:
        _PROBE_CACHE.clear()
        _DURATION_CACHE.clear()


def _fmt_bytes(n: int | float) -> str:
    val = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024 or unit == "GB":
            return f"{val:.0f} {unit}" if unit == "B" else f"{val:.1f} {unit}"
        val /= 1024
    return f"{val:.1f} GB"


def _fmt_duration(seconds: float) -> str:
    total = int(round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h{minutes:02d}m{secs:02d}s"
    if minutes:
        return f"{minutes}m{secs:02d}s"
    return f"{secs}s"


def _infer_bit_depth(stream: dict) -> int | None:
    raw_bits = stream.get("bits_per_raw_sample")
    if raw_bits not in (None, "", "N/A"):
        try:
            b = int(raw_bits)
            if b > 0:
                return b
        except (TypeError, ValueError):
            pass
    pix = str(stream.get("pix_fmt") or "").strip().lower()
    if not pix:
        return None
    m = _HIGH_BIT_RE.search(pix)
    if m:
        digits = m.group(1) or m.group(2)
        if digits:
            return int(digits)
    return 8


def probe_duration(path) -> float | None:
    """Probe video duration (seconds) with ffprobe; None if unavailable/failed."""
    exe = shutil.which("ffprobe")
    if not exe or not path:
        return None
    cache_key = _stat_cache_key(path, exe)
    if cache_key is not None:
        with _CACHE_LOCK:
            if cache_key in _DURATION_CACHE:
                _DURATION_CACHE.move_to_end(cache_key)
                return _DURATION_CACHE[cache_key]
            cached_media = _PROBE_CACHE.get(cache_key)
            if cached_media is not None:
                _PROBE_CACHE.move_to_end(cache_key)
                return cached_media.get("duration")
    try:
        out = subprocess.run(
            [exe, "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(path)],
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=8,
            **_win_no_window_kwargs())
        dur = float((out.stdout or "").strip())
    except (ValueError, UnicodeError, OSError, subprocess.TimeoutExpired):
        return None
    if cache_key is not None:
        with _CACHE_LOCK:
            _DURATION_CACHE[cache_key] = dur
            _DURATION_CACHE.move_to_end(cache_key)
            while len(_DURATION_CACHE) > _CACHE_MAX:
                _DURATION_CACHE.popitem(last=False)
    return dur


def probe_media(path) -> dict:
    """Inspect a local media file with ffprobe (graceful when ffprobe is missing).

    Always returns file-level fields (size_bytes, filename, filename_length,
    ext, exists) even when ffprobe is unavailable or the file cannot be probed.
    """
    raw_path = str(path) if path else ""
    p = Path(raw_path) if raw_path else None
    filename = p.name if p else ""
    ext = p.suffix.lower() if p else ""
    exists = bool(p and p.is_file())
    size_bytes = None
    st = None
    if exists:
        try:
            st = p.stat()
            size_bytes = st.st_size
        except OSError:
            size_bytes = None

    exe = shutil.which("ffprobe")
    cache_key = None
    if exists and exe and st is not None:
        try:
            cache_key = (os.path.abspath(str(p)), st.st_mtime_ns, st.st_size, exe)
        except OSError:
            cache_key = None
    if cache_key is not None:
        with _CACHE_LOCK:
            cached = _PROBE_CACHE.get(cache_key)
            if cached is not None:
                _PROBE_CACHE.move_to_end(cache_key)
                result = dict(cached)
                result["path"] = raw_path
                return result

    info = {
        "path": raw_path,
        "exists": exists,
        "filename": filename,
        "filename_length": len(filename),
        "ext": ext,
        "size_bytes": size_bytes,
        "ffprobe_available": bool(exe),
        "duration": None,
        "video_codec": None,
        "audio_codec": None,
        "pix_fmt": None,
        "bit_depth": None,
        "width": None,
        "height": None,
        "has_video_stream": None,
        "error": None,
    }
    if not exists:
        info["error"] = "file_not_found"
        return info
    if not exe:
        return info

    try:
        proc = subprocess.run(
            [exe, "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", str(p)],
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=8,
            **_win_no_window_kwargs())
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
        info["error"] = str(exc)
        return info

    if proc.returncode != 0 or not (proc.stdout or "").strip():
        info["error"] = (proc.stderr or "").strip() or f"ffprobe exit {proc.returncode}"
        return info

    try:
        data = json.loads(proc.stdout)
    except ValueError as exc:
        info["error"] = f"invalid ffprobe json: {exc}"
        return info

    if not isinstance(data, dict):
        info["error"] = "unexpected ffprobe output"
        return info

    fmt = data.get("format") if isinstance(data.get("format"), dict) else {}
    streams = data.get("streams") if isinstance(data.get("streams"), list) else []

    raw_dur = fmt.get("duration")
    if raw_dur not in (None, "", "N/A"):
        try:
            info["duration"] = float(raw_dur)
        except (TypeError, ValueError):
            pass

    video_stream = next((s for s in streams if isinstance(s, dict)
                         and s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if isinstance(s, dict)
                         and s.get("codec_type") == "audio"), None)

    info["has_video_stream"] = video_stream is not None
    if video_stream:
        codec = str(video_stream.get("codec_name") or "").strip().lower()
        info["video_codec"] = codec or None
        pix = str(video_stream.get("pix_fmt") or "").strip()
        info["pix_fmt"] = pix or None
        info["bit_depth"] = _infer_bit_depth(video_stream)
        for dim in ("width", "height"):
            val = video_stream.get(dim)
            if val is not None:
                try:
                    info[dim] = int(val)
                except (TypeError, ValueError):
                    pass
        if info["duration"] is None and video_stream.get("duration") not in (None, "", "N/A"):
            try:
                info["duration"] = float(video_stream["duration"])
            except (TypeError, ValueError):
                pass
    if audio_stream:
        acodec = str(audio_stream.get("codec_name") or "").strip().lower()
        info["audio_codec"] = acodec or None

    if cache_key is not None:
        with _CACHE_LOCK:
            _PROBE_CACHE[cache_key] = dict(info)
            _PROBE_CACHE.move_to_end(cache_key)
            while len(_PROBE_CACHE) > _CACHE_MAX:
                _PROBE_CACHE.popitem(last=False)
            if info["duration"] is not None:
                _DURATION_CACHE[cache_key] = info["duration"]
                _DURATION_CACHE.move_to_end(cache_key)
                while len(_DURATION_CACHE) > _CACHE_MAX:
                    _DURATION_CACHE.popitem(last=False)

    return info


def _resolve_platform(platform) -> PlatformDef | None:
    if isinstance(platform, PlatformDef):
        return platform
    if isinstance(platform, str):
        return PLATFORMS.get(platform)
    return None


def _issue(level: str, label: str, detail: str, code: str, platform_id: str) -> dict:
    return {
        "level": level,
        "label": label,
        "detail": detail,
        "code": code,
        "platform": platform_id,
    }


def check_media_against_platform(media_info: dict, platform,
                                 lang: str = "zh") -> list[dict]:
    """Validate probed media_info against a platform's media_spec."""
    if not isinstance(media_info, dict):
        return []
    p = _resolve_platform(platform)
    if p is None:
        return []
    spec = getattr(p, "media_spec", None) or {}
    pname = p.localized_name(lang)
    issues: list[dict] = []

    if media_info.get("has_video_stream") is False:
        issues.append(_issue(
            "error",
            pick(lang, "视频轨检查", "Video stream"),
            pick(lang, "文件未检测到视频轨（可能仅含音频或文件损坏）",
                 "No video stream detected (audio-only or corrupted file)"),
            "no_video_stream", p.id,
        ))

    ext = str(media_info.get("ext") or "").lower()
    allowed_containers = spec.get("allowed_containers") or ()
    if ext and allowed_containers and ext not in tuple(c.lower() for c in allowed_containers):
        allowed_str = "/".join(allowed_containers)
        issues.append(_issue(
            "warn",
            pick(lang, f"{p.name} · 视频容器", f"{pname} · Video container"),
            pick(lang, f"当前格式 {ext} 可能不受{p.name}支持（推荐 {allowed_str}）",
                 f"Container {ext} may not be supported by {pname} (recommended: {allowed_str})"),
            "container_unsupported", p.id,
        ))

    size_bytes = media_info.get("size_bytes")
    if isinstance(size_bytes, (int, float)):
        min_bytes = spec.get("min_bytes")
        max_bytes = spec.get("max_bytes")
        soft_max_bytes = spec.get("soft_max_bytes")
        if min_bytes and size_bytes < min_bytes:
            issues.append(_issue(
                "warn",
                pick(lang, f"{p.name} · 文件体积", f"{pname} · File size"),
                pick(lang,
                     f"视频体积 {_fmt_bytes(size_bytes)}，低于{p.name}建议下限 {_fmt_bytes(min_bytes)}",
                     f"Video is {_fmt_bytes(size_bytes)}, below {pname}'s minimum of {_fmt_bytes(min_bytes)}"),
                "file_too_small", p.id,
            ))
        if max_bytes and size_bytes > max_bytes:
            issues.append(_issue(
                "error",
                pick(lang, f"{p.name} · 文件体积", f"{pname} · File size"),
                pick(lang,
                     f"视频体积 {_fmt_bytes(size_bytes)}，超过{p.name}上限 {_fmt_bytes(max_bytes)}",
                     f"Video is {_fmt_bytes(size_bytes)}, over {pname}'s limit of {_fmt_bytes(max_bytes)}"),
                "file_too_large", p.id,
            ))
        elif soft_max_bytes and size_bytes > soft_max_bytes:
            issues.append(_issue(
                "warn",
                pick(lang, f"{p.name} · 文件体积", f"{pname} · File size"),
                pick(lang,
                     f"视频体积 {_fmt_bytes(size_bytes)}，超过{p.name}常规上限 {_fmt_bytes(soft_max_bytes)}（高权重/付费账号可放宽）",
                     f"Video is {_fmt_bytes(size_bytes)}, over {pname}'s standard limit of {_fmt_bytes(soft_max_bytes)} (higher tiers may allow more)"),
                "file_over_soft_limit", p.id,
            ))

    duration = media_info.get("duration")
    if isinstance(duration, (int, float)):
        max_seconds = spec.get("max_seconds")
        soft_max_seconds = spec.get("soft_max_seconds")
        if max_seconds and duration > max_seconds:
            issues.append(_issue(
                "error",
                pick(lang, f"{p.name} · 视频时长", f"{pname} · Video duration"),
                pick(lang,
                     f"视频时长 {_fmt_duration(duration)}，超过{p.name}上限 {_fmt_duration(max_seconds)}",
                     f"Video duration {_fmt_duration(duration)} exceeds {pname}'s limit of {_fmt_duration(max_seconds)}"),
                "duration_too_long", p.id,
            ))
        elif soft_max_seconds and duration > soft_max_seconds:
            issues.append(_issue(
                "warn",
                pick(lang, f"{p.name} · 视频时长", f"{pname} · Video duration"),
                pick(lang,
                     f"视频时长 {_fmt_duration(duration)}，超过{p.name}常规/推荐上限 {_fmt_duration(soft_max_seconds)}",
                     f"Video duration {_fmt_duration(duration)} exceeds {pname}'s standard/recommended limit of {_fmt_duration(soft_max_seconds)}"),
                "duration_over_soft_limit", p.id,
            ))

    video_codec = str(media_info.get("video_codec") or "").strip().lower()
    forbidden = tuple(str(c).lower() for c in (spec.get("forbidden_codecs") or ()))
    if video_codec and video_codec in forbidden:
        issues.append(_issue(
            "error",
            pick(lang, f"{p.name} · 视频编码", f"{pname} · Video codec"),
            pick(lang,
                 f"{p.name}不支持 {video_codec.upper()} 编码，请先转码为 H.264（ffmpeg -i in.mp4 -c:v libx264 -pix_fmt yuv420p -c:a aac out.mp4）",
                 f"{pname} rejects {video_codec.upper()} video codec; transcode to H.264 (ffmpeg -i in.mp4 -c:v libx264 -pix_fmt yuv420p -c:a aac out.mp4)"),
            "forbidden_codec", p.id,
        ))

    filename_max = spec.get("filename_max")
    fname_len = media_info.get("filename_length")
    if filename_max and isinstance(fname_len, int) and fname_len > filename_max:
        issues.append(_issue(
            "error",
            pick(lang, f"{p.name} · 文件名长度", f"{pname} · Filename length"),
            pick(lang,
                 f"文件名长度 {fname_len} 字符，超过{p.name}上限 {filename_max} 字符（易触发上传拒收）",
                 f"Filename is {fname_len} characters, over {pname}'s limit of {filename_max} (may be rejected on upload)"),
            "filename_too_long", p.id,
        ))

    bit_depth = media_info.get("bit_depth")
    pix_fmt = str(media_info.get("pix_fmt") or "")
    is_high_bit = (isinstance(bit_depth, int) and bit_depth >= 10) or bool(
        pix_fmt and _HIGH_BIT_RE.search(pix_fmt))
    if is_high_bit:
        pix_desc = pix_fmt or f"{bit_depth}-bit"
        issues.append(_issue(
            "warn",
            pick(lang, "像素格式 (10-bit)", "Pixel format (10-bit)"),
            pick(lang,
                 f"检测到高色深像素格式 {pix_desc}，部分平台网页端转码易偏色或失败，建议转为 8-bit yuv420p",
                 f"High bit-depth pixel format ({pix_desc}) detected; some web uploaders fail or shift colors, consider converting to 8-bit yuv420p"),
            "high_bit_depth", p.id,
        ))

    return issues


def check_media_for_platforms(path_or_info, platform_ids,
                              lang: str = "zh") -> tuple[dict, list[dict]]:
    """Probe once (if path) and run media checks for all given platform_ids.

    Deduplicates file-global checks (no_video_stream, high_bit_depth) so they
    appear only once even when checking multiple platforms.
    """
    media_info = (path_or_info if isinstance(path_or_info, dict)
                  else probe_media(path_or_info))
    all_issues: list[dict] = []
    seen_global: set[str] = set()
    for pid in platform_ids:
        for item in check_media_against_platform(media_info, pid, lang=lang):
            code = item.get("code")
            if code in ("no_video_stream", "high_bit_depth"):
                if code in seen_global:
                    continue
                seen_global.add(code)
            all_issues.append(item)
    return media_info, all_issues
