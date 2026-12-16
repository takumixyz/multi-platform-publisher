"""One-click installer for the optional Camoucat browser engine.

Steps:
1. Verify target Python is >= 3.11 (Camoucat requires Python 3.11+).
2. Run ``<python> -m pip install -U camoucat`` (without the ``geoip`` extra).
3. Run ``<python> -m camoucat fetch`` to download the pinned browser binary
   and fpgen model.

Log lines from subprocesses are streamed to ``on_progress(msg)`` when supplied.
``CAMOUCAT_TELEMETRY=0`` is always set in child environments.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path
from typing import Any, Callable

MIN_PYTHON = (3, 11)
DEFAULT_STEP_TIMEOUT_S = 600.0
_MAX_OUTPUT_LINES = 2000
_INSTALL_LOCK = threading.Lock()


def _win_no_window_kwargs() -> dict[str, Any]:
    if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def _terminate_proc(proc: Any) -> None:
    poll = getattr(proc, "poll", None)
    if callable(poll):
        try:
            if poll() is not None:
                return
        except Exception:
            pass
    terminate = getattr(proc, "terminate", None)
    if callable(terminate):
        try:
            terminate()
        except Exception:
            pass
    wait = getattr(proc, "wait", None)
    if callable(wait):
        try:
            wait(timeout=5)
            return
        except TypeError:
            try:
                wait()
                return
            except Exception:
                pass
        except Exception:
            pass
    kill = getattr(proc, "kill", None)
    if callable(kill):
        try:
            kill()
        except Exception:
            pass
    if callable(wait):
        try:
            wait(timeout=5)
        except Exception:
            pass


def _emit(on_progress: Callable[[str], Any] | None, msg: str) -> None:
    if on_progress is None:
        return
    try:
        on_progress(msg)
    except Exception:
        pass


def _same_executable(exe: str) -> bool:
    try:
        return os.path.abspath(exe) == os.path.abspath(sys.executable)
    except OSError:
        return exe == sys.executable


def _probe_python_version(python_exe: str) -> tuple[tuple[int, int, int] | None, str]:
    """Return ``((major, minor, micro), error_msg)`` for *python_exe*."""
    if _same_executable(python_exe):
        v = sys.version_info
        return (int(v[0]), int(v[1]), int(v[2])), ""
    try:
        proc = subprocess.run(
            [
                python_exe,
                "-c",
                "import sys; print('%d.%d.%d' % sys.version_info[:3])",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            stdin=subprocess.DEVNULL,
            **_win_no_window_kwargs(),
        )
    except OSError as exc:
        return None, f"Failed to run Python executable {python_exe}: {exc}"
    except subprocess.TimeoutExpired:
        return None, f"Timed out checking Python version for {python_exe}"

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        return None, f"Python version check failed (exit {proc.returncode}): {detail}"
    raw = (proc.stdout or "").strip().splitlines()
    if not raw:
        return None, "Python version check returned empty output"
    parts = raw[-1].strip().split(".")
    try:
        return (int(parts[0]), int(parts[1]), int(parts[2])), ""
    except (ValueError, IndexError):
        return None, f"Unparseable Python version: {raw[-1]!r}"


def _run_streaming(
    cmd: list[str],
    step_name: str,
    on_progress: Callable[[str], Any] | None,
    *,
    timeout: float = DEFAULT_STEP_TIMEOUT_S,
) -> dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["CAMOUCAT_TELEMETRY"] = "0"
    env["DO_NOT_TRACK"] = "1"
    env["NO_COLOR"] = "1"

    _emit(on_progress, f"$ {' '.join(cmd)}")
    lines: deque[str] = deque(maxlen=_MAX_OUTPUT_LINES)
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            **_win_no_window_kwargs(),
        )
    except OSError as exc:
        msg = f"Failed to start {step_name}: {exc}"
        _emit(on_progress, msg)
        return {
            "step": step_name,
            "cmd": cmd,
            "ok": False,
            "returncode": None,
            "message": msg,
            "lines": list(lines),
        }

    timed_out = [False]
    stdout_close_lock = threading.Lock()
    stdout_closed = [False]

    def _close_stdout_safely() -> None:
        with stdout_close_lock:
            if stdout_closed[0] or proc.stdout is None:
                return
            stdout_closed[0] = True
            close_fn = getattr(proc.stdout, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except (OSError, ValueError, RuntimeError):
                    pass

    def _on_timeout() -> None:
        timed_out[0] = True
        _terminate_proc(proc)
        _close_stdout_safely()

    timer = None
    if timeout and timeout > 0:
        timer = threading.Timer(timeout, _on_timeout)
        timer.daemon = True
        timer.start()

    rc = None
    try:
        if proc.stdout is not None:
            try:
                for raw_line in proc.stdout:
                    line = raw_line.rstrip("\r\n")
                    if line:
                        lines.append(line)
                        _emit(on_progress, line)
            except (OSError, ValueError):
                # Stream closed by timeout watchdog
                if not timed_out[0]:
                    raise
        try:
            rc = proc.wait(timeout=10)
        except TypeError:
            rc = proc.wait()
        except subprocess.TimeoutExpired:
            timed_out[0] = True
            _terminate_proc(proc)
            rc = getattr(proc, "returncode", None)
    finally:
        if timer is not None:
            timer.cancel()
        _close_stdout_safely()
        _terminate_proc(proc)

    if timed_out[0]:
        msg = f"{step_name} timed out after {int(timeout)}s"
        _emit(on_progress, msg)
        return {
            "step": step_name,
            "cmd": cmd,
            "ok": False,
            "returncode": rc,
            "message": msg,
            "lines": list(lines),
        }

    ok = rc == 0
    msg = (
        f"{step_name} succeeded"
        if ok
        else f"{step_name} failed with exit code {rc}"
    )
    if not ok:
        _emit(on_progress, msg)
    return {
        "step": step_name,
        "cmd": cmd,
        "ok": ok,
        "returncode": rc,
        "message": msg,
        "lines": list(lines),
    }


def install_camoucat(
    python_exe: str | Path | None = None,
    on_progress: Callable[[str], Any] | None = None,
    *,
    timeout: float = DEFAULT_STEP_TIMEOUT_S,
) -> dict[str, Any]:
    """Install the ``camoucat`` package and fetch its pinned browser binary.

    Returns ``{"ok": bool, "steps": [...], "error": str}``.
    Rejects Python < 3.11 with ``error="python_too_old"``.
    Single-flight guarded so concurrent callers do not corrupt site-packages.
    """
    if not _INSTALL_LOCK.acquire(blocking=False):
        msg = "A Camoucat installation is already in progress."
        _emit(on_progress, msg)
        return {"ok": False, "steps": [], "error": "install_in_progress"}

    try:
        exe = str(python_exe) if python_exe else sys.executable
        steps: list[dict[str, Any]] = []

        ver, probe_err = _probe_python_version(exe)
        if ver is None:
            _emit(on_progress, probe_err)
            steps.append({
                "step": "check_python",
                "ok": False,
                "returncode": None,
                "message": probe_err,
                "lines": [],
            })
            return {"ok": False, "steps": steps, "error": "python_check_failed"}

        ver_str = f"{ver[0]}.{ver[1]}.{ver[2]}"
        if (ver[0], ver[1]) < MIN_PYTHON:
            reason = (
                f"Camoucat requires Python >= {MIN_PYTHON[0]}.{MIN_PYTHON[1]} "
                f"(found Python {ver_str} at {exe}). "
                "Please install or switch to Python 3.11+ and retry."
            )
            _emit(on_progress, reason)
            steps.append({
                "step": "check_python",
                "ok": False,
                "returncode": None,
                "message": reason,
                "lines": [],
            })
            return {"ok": False, "steps": steps, "error": "python_too_old"}

        ok_py_msg = f"Python {ver_str} meets requirement (>= 3.11)."
        _emit(on_progress, ok_py_msg)
        steps.append({
            "step": "check_python",
            "ok": True,
            "returncode": 0,
            "message": ok_py_msg,
            "lines": [],
        })

        pip_step = _run_streaming(
            [exe, "-m", "pip", "install", "-U", "camoucat"],
            "pip_install",
            on_progress,
            timeout=timeout,
        )
        steps.append(pip_step)
        if not pip_step["ok"]:
            return {
                "ok": False,
                "steps": steps,
                "error": pip_step["message"] or "pip_install_failed",
            }

        fetch_step = _run_streaming(
            [exe, "-m", "camoucat", "fetch"],
            "camoucat_fetch",
            on_progress,
            timeout=timeout,
        )
        steps.append(fetch_step)
        if not fetch_step["ok"]:
            return {
                "ok": False,
                "steps": steps,
                "error": fetch_step["message"] or "camoucat_fetch_failed",
            }

        _emit(on_progress, "Camoucat installation complete.")
        return {"ok": True, "steps": steps, "error": ""}
    finally:
        _INSTALL_LOCK.release()
