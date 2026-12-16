"""Preflight quota, cooldown, failure-burst, and 24h duplicate guard.

Reads ``~/.multi-platform-publisher/history.json`` (and optional workspace
``<root>/.multi-platform-publisher/history.json`` and ``cooldowns.json``)
safely: missing or corrupt files degrade gracefully to empty state.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from collections import OrderedDict
from datetime import datetime, timedelta
from pathlib import Path

from .engine import _FILE_LOCK, app_home, write_json_atomic
from .i18n import pick
from .platforms import PLATFORMS

FAILURE_BURST_WINDOW = timedelta(minutes=30)
FAILURE_BURST_THRESHOLD = 3
DUPLICATE_WINDOW = timedelta(hours=24)

_FAILED_STATUS_KEYS = frozenset({"failed", "needs_human", "error"})
_FAILED_STATUS_TEXTS = frozenset({"失败", "Failed", "需要人工处理", "Needs human"})
_HASH_CHUNK_BYTES = 1024 * 1024  # 1 MiB head + 1 MiB tail + size
_HASH_CACHE_MAX = 128
_HASH_CACHE_LOCK = threading.Lock()
_HASH_CACHE: OrderedDict[tuple, str] = OrderedDict()


def _parse_iso(raw) -> datetime | None:
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo is not None else raw.astimezone()
    s = str(raw).strip()
    if not s:
        return None
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    if "T" not in s and " " in s:
        s = s.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt


def _read_json_safe(path: Path, expected_type):
    if not path.is_file():
        return expected_type()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return expected_type()
    return data if isinstance(data, expected_type) else expected_type()


def default_history_path() -> Path:
    return app_home() / "history.json"


def default_cooldown_path() -> Path:
    return app_home() / "cooldowns.json"


def load_history_records(root: str | Path | None = None,
                         history_path: str | Path | None = None) -> list[dict]:
    """Load history records safely from ~/.multi-platform-publisher/history.json
    and (if provided) <root>/.multi-platform-publisher/history.json.
    """
    paths: list[Path] = []
    if history_path is not None:
        paths.append(Path(history_path))
    else:
        paths.append(default_history_path())
    if root is not None:
        ws_hist = Path(root) / ".multi-platform-publisher" / "history.json"
        if ws_hist not in paths:
            paths.append(ws_hist)

    records: list[dict] = []
    seen_run_ids: set[str] = set()
    for p in paths:
        for item in _read_json_safe(p, list):
            if not isinstance(item, dict):
                continue
            rid = item.get("run_id")
            if rid:
                key = str(rid)
                if key in seen_run_ids:
                    continue
                seen_run_ids.add(key)
            records.append(item)
    return records


def load_cooldowns(cooldown_path: str | Path | None = None) -> dict:
    """Load optional per-platform cooldown state safely."""
    p = Path(cooldown_path) if cooldown_path is not None else default_cooldown_path()
    return _read_json_safe(p, dict)


def record_cooldown(platform_id: str, cooldown_until, reason: str = "",
                    cooldown_path: str | Path | None = None) -> dict:
    """Persist a cooldown entry for platform_id into cooldowns.json."""
    p = Path(cooldown_path) if cooldown_path is not None else default_cooldown_path()
    dt = _parse_iso(cooldown_until)
    iso = dt.isoformat(timespec="seconds") if dt else str(cooldown_until or "")
    with _FILE_LOCK:
        data = load_cooldowns(p)
        data[platform_id] = {"cooldown_until": iso, "reason": str(reason or "")}
        write_json_atomic(p, data, trailing_newline=True)
        return data[platform_id]


def compute_media_hash(path) -> str | None:
    """Fast fingerprint of a video file (size + first/last 1 MiB SHA-256).

    Cached by ``(abspath, mtime_ns, size)`` so repeated preflight checks do
    not re-read 2 MiB from disk on every request.
    """
    if not path:
        return None
    p = Path(path)
    try:
        if not p.is_file():
            return None
        st = p.stat()
        size = st.st_size
        cache_key = (os.path.abspath(str(p)), st.st_mtime_ns, size)
    except OSError:
        return None
    with _HASH_CACHE_LOCK:
        cached = _HASH_CACHE.get(cache_key)
        if cached is not None:
            _HASH_CACHE.move_to_end(cache_key)
            return cached
    try:
        h = hashlib.sha256()
        h.update(str(size).encode("ascii"))
        with open(p, "rb") as f:
            head = f.read(_HASH_CHUNK_BYTES)
            h.update(head)
            if size > _HASH_CHUNK_BYTES:
                f.seek(max(0, size - _HASH_CHUNK_BYTES))
                h.update(f.read(_HASH_CHUNK_BYTES))
        digest = h.hexdigest()[:32]
    except OSError:
        return None
    with _HASH_CACHE_LOCK:
        _HASH_CACHE[cache_key] = digest
        _HASH_CACHE.move_to_end(cache_key)
        while len(_HASH_CACHE) > _HASH_CACHE_MAX:
            _HASH_CACHE.popitem(last=False)
    return digest


def _platform_name(platform_id: str, lang: str) -> str:
    p = PLATFORMS.get(platform_id)
    return p.localized_name(lang) if p else platform_id


def _iter_platform_entries(records: list[dict], platform_id: str):
    """Yield (record, platform_entry, timestamp) for each run touching platform_id."""
    for rec in records:
        if not isinstance(rec, dict):
            continue
        ts = (_parse_iso(rec.get("finished_at"))
              or _parse_iso(rec.get("started_at"))
              or _parse_iso(rec.get("timestamp")))
        plats = rec.get("platforms")
        if isinstance(plats, list):
            for entry in plats:
                if isinstance(entry, dict) and entry.get("id") == platform_id:
                    yield rec, entry, ts
        elif rec.get("platform") == platform_id or rec.get("platform_id") == platform_id:
            yield rec, rec, ts


def _is_failed_entry(entry: dict) -> bool:
    if entry.get("ok") is False:
        return True
    skey = str(entry.get("status_key") or "").strip().lower()
    if skey in _FAILED_STATUS_KEYS:
        return True
    stext = str(entry.get("status") or "").strip()
    if stext in _FAILED_STATUS_TEXTS:
        return True
    return False


def _extract_cooldown_dt(val) -> tuple[datetime | None, str]:
    if isinstance(val, dict):
        return _parse_iso(val.get("cooldown_until")), str(val.get("reason") or "")
    return _parse_iso(val), ""


def _bucket_platform_entries(records: list[dict],
                             platform_set: set[str]) -> dict[str, list[tuple]]:
    """Index history records by platform_id in a single O(H) pass."""
    buckets: dict[str, list[tuple]] = {pid: [] for pid in platform_set}
    for rec in records:
        if not isinstance(rec, dict):
            continue
        ts = (_parse_iso(rec.get("finished_at"))
              or _parse_iso(rec.get("started_at"))
              or _parse_iso(rec.get("timestamp")))
        plats = rec.get("platforms")
        if isinstance(plats, list):
            for entry in plats:
                if isinstance(entry, dict):
                    pid = entry.get("id")
                    if pid in buckets:
                        buckets[pid].append((rec, entry, ts))
        else:
            pid = rec.get("platform") or rec.get("platform_id")
            if pid in buckets:
                buckets[pid].append((rec, rec, ts))
    return buckets


def _check_quota_entries(
    platform_id: str,
    entries,
    cd_map: dict,
    *,
    episode_id: str | None = None,
    media_hash: str | None = None,
    now: datetime,
    lang: str = "zh",
) -> dict:
    pname = _platform_name(platform_id, lang)
    blockers: list[dict] = []
    warnings: list[dict] = []

    # 1. Active cooldown (cooldowns.json + history records)
    latest_cd: datetime | None = None
    latest_reason = ""
    if platform_id in cd_map:
        dt, reason = _extract_cooldown_dt(cd_map[platform_id])
        if dt and dt > now:
            latest_cd, latest_reason = dt, reason

    recent_failures = 0
    duplicate_ts: datetime | None = None
    burst_cutoff = now - FAILURE_BURST_WINDOW
    dup_cutoff = now - DUPLICATE_WINDOW

    for rec, entry, ts in entries:
        # Cooldown embedded in history record or challenge dict
        for raw_cd, raw_reason in (
            (entry.get("cooldown_until"), entry.get("cooldown_reason") or ""),
            ((entry.get("challenge") or {}).get("cooldown_until")
             if isinstance(entry.get("challenge"), dict) else None,
             (entry.get("challenge") or {}).get("kind")
             if isinstance(entry.get("challenge"), dict) else ""),
            (rec.get("cooldown_until") if rec is entry else None,
             rec.get("cooldown_reason") or ""),
        ):
            dt = _parse_iso(raw_cd)
            if dt and dt > now and (latest_cd is None or dt > latest_cd):
                latest_cd = dt
                latest_reason = str(raw_reason or "")

        if ts is None:
            continue

        # 2. High failure burst in last 30 minutes
        if burst_cutoff <= ts <= now and _is_failed_entry(entry):
            recent_failures += 1

        # 3. 24-hour duplicate upload warning
        kind = str(rec.get("kind") or "fill").lower()
        mode = str(rec.get("mode") or "fill").lower()
        if (kind == "fill" and mode != "dry"
                and dup_cutoff <= ts <= now
                and not _is_failed_entry(entry)):
            ep_match = bool(
                episode_id and episode_id in (rec.get("episode_id"), rec.get("episode_name"))
            )
            hash_match = bool(
                media_hash and media_hash in (rec.get("media_hash"), entry.get("media_hash"))
            )
            if ep_match or hash_match:
                if duplicate_ts is None or ts > duplicate_ts:
                    duplicate_ts = ts

    cooldown_iso = None
    if latest_cd is not None:
        cooldown_iso = latest_cd.isoformat(timespec="seconds")
        mins = max(1, int((latest_cd - now).total_seconds() // 60) + 1)
        reason_suffix = f" ({latest_reason})" if latest_reason else ""
        blockers.append({
            "code": "cooldown_active",
            "level": "error",
            "platform": platform_id,
            "label": pick(lang, f"{pname} · 冷却中", f"{pname} · Cooldown active"),
            "detail": pick(
                lang,
                f"{pname}处于风控冷却期，截至 {latest_cd:%Y-%m-%d %H:%M}（约剩 {mins} 分钟）{reason_suffix}，暂缓填写以避免封控",
                f"{pname} is in cooldown until {latest_cd:%Y-%m-%d %H:%M} (~{mins}m remaining){reason_suffix}; wait before filling again"),
        })

    if recent_failures >= FAILURE_BURST_THRESHOLD:
        warnings.append({
            "code": "failure_burst",
            "level": "warn",
            "platform": platform_id,
            "label": pick(lang, f"{pname} · 近期连续失败", f"{pname} · Recent failure burst"),
            "detail": pick(
                lang,
                f"{pname}近 30 分钟已失败 {recent_failures} 次，高频重试易触发验证码或风控，建议稍候再试",
                f"{pname} has {recent_failures} failures in the last 30 minutes; repeated retries can trigger verification or rate limits"),
        })

    if duplicate_ts is not None:
        warnings.append({
            "code": "recent_duplicate",
            "level": "warn",
            "platform": platform_id,
            "label": pick(lang, f"{pname} · 24h 重复填写提醒", f"{pname} · 24h duplicate fill"),
            "detail": pick(
                lang,
                f"该视频在过去 24 小时内（{duplicate_ts:%Y-%m-%d %H:%M}）已向{pname}填写过，请确认不要重复上传",
                f"This episode/file was already filled for {pname} within the last 24h ({duplicate_ts:%Y-%m-%d %H:%M}); confirm before re-uploading"),
        })

    return {
        "platform": platform_id,
        "allowed": not blockers,
        "blocked": bool(blockers),
        "cooldown_until": cooldown_iso,
        "recent_failures": recent_failures,
        "duplicate_recent": duplicate_ts is not None,
        "blockers": blockers,
        "warnings": warnings,
        "checks": blockers + warnings,
    }


def check_quota(
    platform_id: str,
    *,
    episode_id: str | None = None,
    media_hash: str | None = None,
    root: str | Path | None = None,
    history: list | None = None,
    cooldowns: dict | None = None,
    history_path: str | Path | None = None,
    cooldown_path: str | Path | None = None,
    now: datetime | None = None,
    lang: str = "zh",
) -> dict:
    """Run preflight quota & risk-control checks for one platform.

    Checks:
      1. Active cooldown (``cooldown_until`` not yet expired) -> blocker.
      2. Failure burst (>= 3 failures in last 30 minutes) -> warning.
      3. 24-hour duplicate upload (same episode_id or media_hash) -> warning.
    """
    now_dt = _parse_iso(now) if now is not None else datetime.now().astimezone()
    records = (list(history) if history is not None
               else load_history_records(root=root, history_path=history_path))
    cd_map = (dict(cooldowns) if cooldowns is not None
              else load_cooldowns(cooldown_path=cooldown_path))
    return _check_quota_entries(
        platform_id,
        _iter_platform_entries(records, platform_id),
        cd_map,
        episode_id=episode_id,
        media_hash=media_hash,
        now=now_dt,
        lang=lang,
    )


def check_quota_for_platforms(
    platform_ids,
    *,
    episode_id: str | None = None,
    media_hash: str | None = None,
    root: str | Path | None = None,
    history: list | None = None,
    cooldowns: dict | None = None,
    history_path: str | Path | None = None,
    cooldown_path: str | Path | None = None,
    now: datetime | None = None,
    lang: str = "zh",
) -> dict:
    """Run quota preflight checks across multiple platforms in a single O(H+P) pass."""
    now_dt = _parse_iso(now) if now is not None else datetime.now().astimezone()
    records = (list(history) if history is not None
               else load_history_records(root=root, history_path=history_path))
    cd_map = (dict(cooldowns) if cooldowns is not None
              else load_cooldowns(cooldown_path=cooldown_path))
    pid_list = list(platform_ids)
    buckets = _bucket_platform_entries(records, set(pid_list))
    by_platform = {}
    blockers = []
    warnings = []
    for pid in pid_list:
        res = _check_quota_entries(
            pid,
            buckets.get(pid, ()),
            cd_map,
            episode_id=episode_id,
            media_hash=media_hash,
            now=now_dt,
            lang=lang,
        )
        by_platform[pid] = res
        blockers.extend(res["blockers"])
        warnings.extend(res["warnings"])
    return {
        "allowed": not blockers,
        "blocked_platforms": [pid for pid, r in by_platform.items() if r["blocked"]],
        "by_platform": by_platform,
        "blockers": blockers,
        "warnings": warnings,
        "checks": blockers + warnings,
    }
