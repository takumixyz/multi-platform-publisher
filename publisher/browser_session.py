"""Browser engine selection, launch configuration, and session lifecycle.

Supports four browser engines:
- ``camoucat`` (default): anti-fingerprint Firefox build via ``camoucat``
  (requires Python >= 3.11, package installed, and browser binary fetched).
  Automatically falls back to ``chrome`` -> ``chromium`` when unavailable.
- ``chrome``: system Google Chrome via Playwright ``channel="chrome"`` with
  automation banner stripped and real OS locale/timezone preserved.
- ``chromium``: Playwright-bundled Chromium with automation banner stripped.
- ``cdp``: attach to an existing user-launched Chromium browser over a
  loopback-only CDP URL; disconnecting never closes the user's context or tabs.

Hard invariants:
- Camoucat ``telemetry=False`` is ALWAYS enforced.
- Never sets Camoucat ``disable_coop``, ``proxy``, ``proxy_dns``, ``geoip``,
  or ``geoip_db``.
- Never launches or detects unsupported proprietary browsers.
- ``auto_resume`` (C8) defaults to False and run overrides may only turn it
  OFF, never ON.
"""
from __future__ import annotations

import errno
import importlib
import importlib.metadata
import ipaddress
import json
import os
import re
import shutil
import socket
import stat
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit

from . import engine as _engine

ENGINES = ("camoucat", "chrome", "chromium", "cdp")
IDENTITY_MODES = ("passthrough", "pinned", "rotate")
PACING_MODES = ("safe", "normal", "fast")

_ALLOWED_CDP_SCHEMES = frozenset({"http", "https", "ws", "wss"})
_FORBIDDEN_CAMOUCAT_KEYS = frozenset({
    "disable_coop",
    "proxy",
    "proxy_dns",
    "geoip",
    "geoip_db",
})
_CHROMIUM_LOCK_FILES = ("SingletonLock", "SingletonSocket", "SingletonCookie")


@dataclass
class BrowserSettings:
    engine: str = "camoucat"
    identity: str = "passthrough"
    pacing: str = "safe"
    cdp_url: str = ""
    humanize: bool = True
    auto_resume: bool = False


@dataclass
class LaunchedContext:
    context: Any
    engine: str
    info: dict
    close: Callable[[], Awaitable[None]]
    owns_context: bool


def is_loopback_cdp_url(url: str) -> bool:
    """Return True iff *url* is a valid HTTP(S)/WS(S) URL targeting loopback.

    Allows ``127.0.0.1`` (and 127.0.0.0/8), ``localhost``, and ``[::1]`` only.
    Rejects remote hosts, unspecified addresses (``0.0.0.0``, ``::``),
    embedded credentials, and non-HTTP/WS schemes.
    """
    if not isinstance(url, str):
        return False
    raw = url.strip()
    if not raw:
        return False
    try:
        parsed = urlsplit(raw)
        # Trigger port validation if a port is specified.
        _ = parsed.port
    except ValueError:
        return False
    if parsed.scheme.lower() not in _ALLOWED_CDP_SCHEMES:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _pick_override(overrides: dict | None, *keys: str) -> tuple[bool, Any]:
    if not isinstance(overrides, dict):
        return False, None
    for key in keys:
        if key in overrides and overrides[key] is not None:
            return True, overrides[key]
    return False, None


def load_settings(overrides: dict | None = None) -> BrowserSettings:
    """Load BrowserSettings from persisted config merged with *overrides*.

    Invalid values fall back to safe defaults.
    Per C8, ``auto_resume`` defaults to False, is enabled ONLY via persisted
    config (``auto_resume_after_verify``), and run overrides may only turn it
    OFF, never ON.
    """
    cfg = _engine.load_config()
    if not isinstance(cfg, dict):
        cfg = {}

    has_eng, ov_eng = _pick_override(overrides, "engine", "browser_engine")
    raw_engine = ov_eng if has_eng else cfg.get("browser_engine", "camoucat")
    eng = str(raw_engine).strip().lower() if isinstance(raw_engine, str) else ""
    if eng not in ENGINES:
        eng = "camoucat"

    has_id, ov_id = _pick_override(overrides, "identity", "camoucat_identity")
    raw_identity = ov_id if has_id else cfg.get("camoucat_identity", "passthrough")
    ident = str(raw_identity).strip().lower() if isinstance(raw_identity, str) else ""
    if ident not in IDENTITY_MODES:
        ident = "passthrough"

    has_pac, ov_pac = _pick_override(overrides, "pacing")
    raw_pacing = ov_pac if has_pac else cfg.get("pacing", "safe")
    pac = str(raw_pacing).strip().lower() if isinstance(raw_pacing, str) else ""
    if pac not in PACING_MODES:
        pac = "safe"

    has_cdp, ov_cdp = _pick_override(overrides, "cdp_url")
    raw_cdp = ov_cdp if has_cdp else cfg.get("cdp_url", "")
    cdp = raw_cdp.strip() if isinstance(raw_cdp, str) else ""
    if cdp and not is_loopback_cdp_url(cdp):
        cdp = ""

    has_hum, ov_hum = _pick_override(overrides, "humanize")
    raw_humanize = ov_hum if has_hum else cfg.get("humanize", True)
    humanize = raw_humanize if isinstance(raw_humanize, bool) else True

    persisted_auto_resume = cfg.get("auto_resume_after_verify") is True
    auto_resume = persisted_auto_resume
    has_ar, ov_ar = _pick_override(
        overrides, "auto_resume", "auto_resume_after_verify"
    )
    if has_ar and ov_ar is False:
        auto_resume = False

    return BrowserSettings(
        engine=eng,
        identity=ident,
        pacing=pac,
        cdp_url=cdp,
        humanize=humanize,
        auto_resume=auto_resume,
    )


def _host_camoucat_os(platform_name: str | None = None) -> str:
    plat = platform_name if platform_name is not None else sys.platform
    if plat.startswith("win"):
        return "windows"
    if plat == "darwin":
        return "macos"
    return "linux"


def _camoucat_version(mod: Any) -> str:
    try:
        return importlib.metadata.version("camoucat")
    except Exception:
        ver = getattr(mod, "__version__", "")
        return str(ver) if ver else ""


def _camoucat_browser_fetched(camoucat_mod: Any) -> bool:
    env_exe = (
        os.environ.get("CAMOUCAT_EXECUTABLE_PATH")
        or os.environ.get("CAMOUFOX_EXECUTABLE_PATH")
        or ""
    ).strip()
    if env_exe and Path(env_exe).is_file():
        return True

    pkgman = None
    try:
        pkgman = importlib.import_module("camoucat.pkgman")
    except Exception:
        pkgman = getattr(camoucat_mod, "pkgman", None)
    if pkgman is None:
        return False

    path_fn = getattr(pkgman, "camoucat_path", None)
    if not callable(path_fn):
        return False
    try:
        try:
            root = path_fn(download_if_missing=False)
        except TypeError:
            root = path_fn()
        if not root:
            return False
        launch_fn = getattr(pkgman, "launch_path", None)
        if callable(launch_fn):
            exe = launch_fn(root)
            return bool(exe)
        return Path(root).exists()
    except Exception:
        return False


def camoucat_status() -> dict:
    """Inspect Camoucat availability without triggering downloads.

    Returns ``{"installed", "browser_fetched", "version", "python_ok", "reason"}``.
    """
    python_ok = sys.version_info >= (3, 11)
    if not python_ok:
        return {
            "installed": False,
            "browser_fetched": False,
            "version": "",
            "python_ok": False,
            "reason": "python_too_old",
        }
    try:
        mod = importlib.import_module("camoucat")
    except Exception:
        return {
            "installed": False,
            "browser_fetched": False,
            "version": "",
            "python_ok": True,
            "reason": "not_installed",
        }

    version = _camoucat_version(mod)
    fetched = _camoucat_browser_fetched(mod)
    if not fetched:
        return {
            "installed": True,
            "browser_fetched": False,
            "version": version,
            "python_ok": True,
            "reason": "browser_not_fetched",
        }
    return {
        "installed": True,
        "browser_fetched": True,
        "version": version,
        "python_ok": True,
        "reason": "",
    }


def _chrome_candidate_paths(platform_name: str | None = None) -> list[Path]:
    """Standard Google Chrome binary paths per OS."""
    plat = platform_name if platform_name is not None else sys.platform
    candidates: list[Path] = []
    if plat.startswith("win"):
        bases = [
            os.environ.get("PROGRAMFILES", ""),
            os.environ.get("PROGRAMFILES(X86)", ""),
            os.environ.get("LOCALAPPDATA", ""),
            r"C:\Program Files",
            r"C:\Program Files (x86)",
        ]
        seen: set[str] = set()
        for base in bases:
            if not base:
                continue
            p = Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"
            key = str(p).lower()
            if key not in seen:
                seen.add(key)
                candidates.append(p)
    elif plat == "darwin":
        candidates.extend([
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path.home() / "Applications" / "Google Chrome.app" / "Contents" / "MacOS" / "Google Chrome",
        ])
    else:
        candidates.extend([
            Path("/usr/bin/google-chrome"),
            Path("/usr/bin/google-chrome-stable"),
            Path("/opt/google/chrome/google-chrome"),
        ])
    return candidates


def chrome_available() -> bool:
    """Return True if a standard Google Chrome installation is present."""
    for path in _chrome_candidate_paths():
        try:
            if path.is_file():
                return True
        except OSError:
            continue
    which_names = (
        ("chrome",)
        if sys.platform.startswith("win")
        else ("google-chrome", "google-chrome-stable")
    )
    for name in which_names:
        found = shutil.which(name)
        if found and Path(found).is_file():
            return True
    return False


def resolve_engine(
    s: BrowserSettings | None = None,
    *,
    cam_status: dict | None = None,
    chrome_ok: bool | None = None,
) -> tuple[str, str]:
    """Resolve effective browser engine and fallback reason (empty if none).

    Fallback chain for ``camoucat``: ``camoucat`` -> ``chrome`` -> ``chromium``.
    Fallback chain for ``chrome``: ``chrome`` -> ``chromium``.
    """
    settings = s if s is not None else load_settings()
    requested = settings.engine if settings.engine in ENGINES else "camoucat"

    if requested == "cdp":
        return "cdp", ""
    if requested == "chromium":
        return "chromium", ""
    if requested == "chrome":
        has_chrome = chrome_available() if chrome_ok is None else bool(chrome_ok)
        if has_chrome:
            return "chrome", ""
        return "chromium", "chrome_not_found"

    # requested == "camoucat"
    status = cam_status if cam_status is not None else camoucat_status()
    if status["python_ok"] and status["installed"] and status["browser_fetched"]:
        return "camoucat", ""
    reason = status.get("reason") or "not_installed"
    has_chrome = chrome_available() if chrome_ok is None else bool(chrome_ok)
    if has_chrome:
        return "chrome", reason
    return "chromium", reason


def chromium_launch_kwargs(s: BrowserSettings, engine: str) -> dict:
    """Pure Playwright ``launch_persistent_context`` kwargs for chrome/chromium.

    Intentionally omits ``locale`` and ``timezone_id`` so the browser inherits
    the real OS values, and omits fixed ``viewport`` in favour of
    ``no_viewport=True``.
    """
    kwargs: dict[str, Any] = {
        "headless": False,
        "no_viewport": True,
        "ignore_default_args": ["--enable-automation"],
    }
    if engine == "chrome":
        kwargs["channel"] = "chrome"
    return kwargs


def _read_pinned_identity(path: Path, host_os: str) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("version") != 1:
        return None
    if data.get("os") != host_os:
        return None
    fp = data.get("fingerprint")
    if not isinstance(fp, dict) or not fp:
        return None
    return dict(fp)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=path.name + ".", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_or_create_pinned_fingerprint(host_os: str | None = None) -> dict[str, Any]:
    """Load the persisted Camoucat pinned fingerprint or draw & save one once.

    Persists to ``engine.camoucat_identity_file()`` using the official
    ``camoucat.fingerprints.generate_fingerprint(os=host_os)`` draw.
    """
    target_os = host_os or _host_camoucat_os()
    path = _engine.camoucat_identity_file()
    existing = _read_pinned_identity(path, target_os)
    if existing is not None:
        return existing

    try:
        fp_mod = importlib.import_module("camoucat.fingerprints")
    except Exception:
        camoucat_mod = importlib.import_module("camoucat")
        fp_mod = getattr(camoucat_mod, "fingerprints", None)
    gen_fn = getattr(fp_mod, "generate_fingerprint", None) if fp_mod is not None else None
    if not callable(gen_fn):
        raise RuntimeError(
            "camoucat.fingerprints.generate_fingerprint is not available"
        )

    fp = gen_fn(os=target_os)
    if not isinstance(fp, dict) or not fp:
        raise RuntimeError(
            "camoucat.fingerprints.generate_fingerprint returned an invalid fingerprint"
        )
    record = {
        "version": 1,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "os": target_os,
        "fingerprint": fp,
    }
    _write_json_atomic(path, record)
    return dict(fp)


def camoucat_launch_kwargs(s: BrowserSettings) -> dict:
    """Build ``camoucat.async_api.AsyncNewBrowser`` keyword arguments.

    Always enforces ``telemetry=False`` and never sets ``disable_coop``,
    ``proxy``, ``proxy_dns``, ``geoip``, or ``geoip_db``.
    """
    identity = s.identity if s.identity in IDENTITY_MODES else "passthrough"
    host_os = _host_camoucat_os()
    kwargs: dict[str, Any] = {
        "telemetry": False,
        "persistent_context": True,
        "user_data_dir": str(_engine.profile_dir("camoucat")),
        "headless": False,
        "humanize": bool(s.humanize),
    }

    if identity == "passthrough":
        kwargs["passthrough"] = True
    elif identity == "pinned":
        kwargs["os"] = host_os
        kwargs["fingerprint"] = load_or_create_pinned_fingerprint(host_os)
        kwargs["i_know_what_im_doing"] = True
    else:  # "rotate"
        kwargs["os"] = host_os

    for forbidden in _FORBIDDEN_CAMOUCAT_KEYS:
        kwargs.pop(forbidden, None)
    kwargs["telemetry"] = False
    return kwargs


def _is_windows_file_locked(path: Path) -> bool:
    """Return True if an existing file is exclusively locked by another process."""
    if not sys.platform.startswith("win") or not path.is_file():
        return False
    try:
        fd = os.open(str(path), os.O_RDWR)
    except OSError:
        return True
    try:
        import msvcrt
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            return False
        except OSError:
            return True
    except ImportError:
        return False
    finally:
        os.close(fd)


def _is_posix_file_locked(path: Path) -> bool:
    """Return True if *path* is currently held by another process via flock/fcntl."""
    if sys.platform.startswith("win"):
        return False
    try:
        import fcntl
    except ImportError:
        return False
    writable = True
    try:
        fd = os.open(str(path), os.O_RDWR)
    except OSError as exc:
        if exc.errno == errno.ENOENT:
            return False
        writable = False
        try:
            fd = os.open(str(path), os.O_RDONLY)
        except OSError as ro_exc:
            if ro_exc.errno == errno.ENOENT:
                return False
            return True
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
        except BlockingIOError:
            return True
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK):
                return True
            return False
        lockf_op = fcntl.LOCK_EX if writable else fcntl.LOCK_SH
        try:
            fcntl.lockf(fd, lockf_op | fcntl.LOCK_NB)
            fcntl.lockf(fd, fcntl.LOCK_UN)
        except BlockingIOError:
            return True
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK):
                return True
            return False
        return False
    finally:
        os.close(fd)


_FIREFOX_LOCK_TARGET_RE = re.compile(r"^([^:]+):\+(\d+)$")


def _pid_is_alive(pid: int) -> bool:
    """Return True if *pid* refers to a live local process."""
    if pid <= 0:
        return False
    if sys.platform.startswith("win"):
        try:
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            ERROR_ACCESS_DENIED = 5
            STILL_ACTIVE = 259
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            is_real_dll = isinstance(kernel32, ctypes.CDLL)
            if is_real_dll:
                kernel32.OpenProcess.argtypes = [
                    ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32,
                ]
                kernel32.OpenProcess.restype = ctypes.c_void_p
                kernel32.GetExitCodeProcess.argtypes = [
                    ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32),
                ]
                kernel32.GetExitCodeProcess.restype = ctypes.c_int
                kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
                kernel32.CloseHandle.restype = ctypes.c_int
            handle = kernel32.OpenProcess(
                PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid)
            )
            if not handle:
                return ctypes.get_last_error() == ERROR_ACCESS_DENIED
            try:
                if is_real_dll:
                    exit_code = ctypes.c_uint32(0)
                    if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                        return int(exit_code.value) == STILL_ACTIVE
                return True
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _is_local_host(host: str) -> bool:
    h = (host or "").strip().lower()
    if not h:
        return False
    if h in ("localhost", "127.0.0.1", "127.0.1.1", "::1"):
        return True
    local_names = set()
    try:
        hn = socket.gethostname().strip().lower()
        if hn:
            local_names.add(hn)
            local_names.add(hn.split(".")[0])
    except OSError:
        pass
    try:
        fq = socket.getfqdn().strip().lower()
        if fq:
            local_names.add(fq)
            local_names.add(fq.split(".")[0])
    except OSError:
        pass
    if h in local_names or h.split(".")[0] in local_names:
        return True
    # Firefox POSIX lock symlinks often encode a local IPv4 address.
    try:
        ip = ipaddress.ip_address(h)
        if ip.is_loopback:
            return True
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None):
                if info[4][0] == str(ip):
                    return True
        except OSError:
            pass
    except ValueError:
        pass
    return False


def _is_stale_firefox_lock(lock_path: Path) -> bool:
    """Return True iff *lock_path* is a Firefox symlink pointing to a dead local PID."""
    if not os.path.islink(str(lock_path)):
        return False
    try:
        target = os.readlink(str(lock_path))
    except OSError:
        return False
    m = _FIREFOX_LOCK_TARGET_RE.match(target.strip())
    if not m:
        return False
    host, pid_str = m.group(1), m.group(2)
    if not _is_local_host(host):
        return False
    return not _pid_is_alive(int(pid_str))


def _is_stale_chromium_singleton_lock(lock_path: Path) -> bool:
    """Return True iff *lock_path* is a Chromium SingletonLock symlink for a dead local PID."""
    if not os.path.islink(str(lock_path)):
        return False
    try:
        target = os.readlink(str(lock_path))
    except OSError:
        return False
    host, sep, pid_str = target.strip().rpartition("-")
    if not sep or not pid_str.isdigit():
        return False
    if not _is_local_host(host):
        return False
    return not _pid_is_alive(int(pid_str))


def _is_live_unix_socket(path: Path) -> bool:
    if sys.platform.startswith("win") or not hasattr(socket, "AF_UNIX"):
        return True
    try:
        st = os.stat(str(path))
    except OSError:
        return False
    if not stat.S_ISSOCK(st.st_mode):
        return True
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(0.2)
        sock.connect(str(path))
        return True
    except (ConnectionRefusedError, FileNotFoundError):
        return False
    except OSError:
        return True
    finally:
        try:
            sock.close()
        except OSError:
            pass


def check_profile_lock(profile_path: Path, engine: str) -> None:
    """Raise ``RuntimeError('profile_locked: ...')`` if profile is in use.

    On Windows, Firefox/Camoucat leaves an empty 0-byte ``parent.lock`` file
    on disk after a clean exit while holding an exclusive OS file lock only
    while running. On POSIX (macOS/Linux), Firefox ``lock`` and Chromium
    ``SingletonLock`` symlinks carry the owning host and PID; when the owning
    local PID is confirmed dead, stale lock symlinks are cleaned up so a
    previous crash does not permanently lock the profile.
    """
    if not profile_path.is_dir():
        return
    eng = str(engine or "chromium").strip().lower()
    if eng == "camoucat":
        posix_lock = profile_path / "lock"
        if os.path.lexists(str(posix_lock)):
            if _is_stale_firefox_lock(posix_lock):
                try:
                    posix_lock.unlink()
                except OSError:
                    pass
            else:
                raise RuntimeError(
                    f"profile_locked: {eng} profile appears to be in use "
                    f"({posix_lock}). Close the other browser window and retry."
                )
        parent_lock = profile_path / "parent.lock"
        if os.path.lexists(str(parent_lock)):
            try:
                non_empty = parent_lock.is_file() and parent_lock.stat().st_size > 0
            except OSError:
                non_empty = True
            locked = (
                _is_windows_file_locked(parent_lock)
                if sys.platform.startswith("win")
                else _is_posix_file_locked(parent_lock)
            )
            if non_empty or locked:
                raise RuntimeError(
                    f"profile_locked: {eng} profile appears to be in use "
                    f"({parent_lock}). Close the other browser window and retry."
                )
        return

    singleton_lock = profile_path / "SingletonLock"
    if os.path.lexists(str(singleton_lock)):
        if _is_stale_chromium_singleton_lock(singleton_lock):
            # Owning Chromium PID is confirmed dead: clean up stale lock artifacts.
            for name in _CHROMIUM_LOCK_FILES:
                p = profile_path / name
                if os.path.lexists(str(p)):
                    try:
                        p.unlink()
                    except OSError:
                        pass
        else:
            raise RuntimeError(
                f"profile_locked: {eng} profile appears to be in use "
                f"({singleton_lock}). Close the other browser window and retry."
            )

    singleton_socket = profile_path / "SingletonSocket"
    if os.path.lexists(str(singleton_socket)):
        # No live SingletonLock present: if socket is dangling or refused, clean up.
        if (os.path.islink(str(singleton_socket)) and not os.path.exists(str(singleton_socket))) or (
            not _is_live_unix_socket(singleton_socket)
        ):
            try:
                singleton_socket.unlink()
            except OSError:
                pass
        else:
            raise RuntimeError(
                f"profile_locked: {eng} profile appears to be in use "
                f"({singleton_socket}). Close the other browser window and retry."
            )

    singleton_cookie = profile_path / "SingletonCookie"
    if os.path.lexists(str(singleton_cookie)):
        if (
            not os.path.lexists(str(singleton_lock))
            and not os.path.lexists(str(singleton_socket))
            and os.path.islink(str(singleton_cookie))
        ):
            try:
                singleton_cookie.unlink()
            except OSError:
                pass
        else:
            raise RuntimeError(
                f"profile_locked: {eng} profile appears to be in use "
                f"({singleton_cookie}). Close the other browser window and retry."
            )

    win_lock = profile_path / "lockfile"
    if os.path.lexists(str(win_lock)) and _is_windows_file_locked(win_lock):
        raise RuntimeError(
            f"profile_locked: {eng} profile appears to be in use "
            f"({win_lock}). Close the other browser window and retry."
        )


async def launch_context(pw: Any, s: BrowserSettings | None = None) -> LaunchedContext:
    """Resolve engine, verify profile lock / CDP loopback, and launch context."""
    settings = s if s is not None else load_settings()
    effective, fallback_reason = resolve_engine(settings)

    if effective == "cdp":
        if not is_loopback_cdp_url(settings.cdp_url):
            raise ValueError(
                "Invalid CDP URL: only loopback addresses "
                "(127.0.0.1, localhost, [::1]) are permitted."
            )
        browser = await pw.chromium.connect_over_cdp(settings.cdp_url)
        contexts = list(getattr(browser, "contexts", None) or [])
        if contexts:
            context = contexts[0]
        else:
            context = await browser.new_context()

        closed = False

        async def _disconnect_cdp() -> None:
            nonlocal closed
            if closed:
                return
            closed = True
            # Disconnect CDP client only; NEVER close user's context or tabs.
            close_fn = getattr(browser, "close", None)
            if callable(close_fn):
                await close_fn()

        return LaunchedContext(
            context=context,
            engine="cdp",
            info={
                "requested_engine": settings.engine,
                "effective_engine": "cdp",
                "fallback_reason": "",
                "cdp_url": settings.cdp_url,
                "owns_context": False,
            },
            close=_disconnect_cdp,
            owns_context=False,
        )

    if effective == "camoucat":
        profile = _engine.profile_dir("camoucat")
        check_profile_lock(profile, "camoucat")
        kwargs = camoucat_launch_kwargs(settings)
        # Belt-and-suspenders enforcement of hard invariants.
        for forbidden in _FORBIDDEN_CAMOUCAT_KEYS:
            kwargs.pop(forbidden, None)
        kwargs["telemetry"] = False

        try:
            async_api = importlib.import_module("camoucat.async_api")
            async_new_browser = getattr(async_api, "AsyncNewBrowser")
        except Exception:
            camoucat_mod = importlib.import_module("camoucat")
            async_new_browser = getattr(camoucat_mod, "AsyncNewBrowser")

        context = await async_new_browser(pw, **kwargs)
        closed = False

        async def _close_camoucat() -> None:
            nonlocal closed
            if closed:
                return
            closed = True
            close_fn = getattr(context, "close", None)
            if callable(close_fn):
                await close_fn()

        return LaunchedContext(
            context=context,
            engine="camoucat",
            info={
                "requested_engine": settings.engine,
                "effective_engine": "camoucat",
                "fallback_reason": fallback_reason,
                "identity": settings.identity,
                "humanize": bool(settings.humanize),
                "telemetry": False,
                "profile_dir": str(profile),
                "owns_context": True,
            },
            close=_close_camoucat,
            owns_context=True,
        )

    # chrome / chromium
    profile = _engine.profile_dir(effective)
    check_profile_lock(profile, effective)
    kwargs = chromium_launch_kwargs(settings, effective)
    try:
        context = await pw.chromium.launch_persistent_context(str(profile), **kwargs)
    except Exception:
        if effective != "chrome":
            raise
        # Non-standard Chrome install paths found on PATH/LOCALAPPDATA may not
        # match Playwright's fixed channel="chrome" locations; fall back to
        # bundled Chromium cleanly.
        effective = "chromium"
        fallback_reason = fallback_reason or "chrome_launch_failed"
        kwargs = chromium_launch_kwargs(settings, "chromium")
        context = await pw.chromium.launch_persistent_context(str(profile), **kwargs)
    closed = False

    async def _close_chromium() -> None:
        nonlocal closed
        if closed:
            return
        closed = True
        close_fn = getattr(context, "close", None)
        if callable(close_fn):
            await close_fn()

    return LaunchedContext(
        context=context,
        engine=effective,
        info={
            "requested_engine": settings.engine,
            "effective_engine": effective,
            "fallback_reason": fallback_reason,
            "profile_dir": str(profile),
            "owns_context": True,
        },
        close=_close_chromium,
        owns_context=True,
    )
