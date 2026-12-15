"""Unit tests for publisher.browser_install (Camoucat one-click installer)."""
from __future__ import annotations

import io
import subprocess
import sys
import unittest
from unittest import mock

from publisher import browser_install as bi


class _FakePopen:
    def __init__(self, lines: list[str], returncode: int = 0):
        self.stdout = io.StringIO("\n".join(lines) + ("\n" if lines else ""))
        self._rc = returncode

    def wait(self):
        return self._rc


class BrowserInstallTest(unittest.TestCase):
    def test_rejects_python_below_3_11_current_interpreter(self):
        logs: list[str] = []
        with mock.patch.object(bi.sys, "version_info", (3, 10, 14, "final", 0)), \
             mock.patch.object(bi.subprocess, "Popen") as popen_mock:
            res = bi.install_camoucat(on_progress=logs.append)

        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "python_too_old")
        self.assertEqual(len(res["steps"]), 1)
        self.assertEqual(res["steps"][0]["step"], "check_python")
        self.assertFalse(res["steps"][0]["ok"])
        self.assertTrue(any("3.11" in line for line in logs))
        popen_mock.assert_not_called()

    def test_rejects_explicit_older_python_executable(self):
        logs: list[str] = []
        fake_run = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="3.10.9\n", stderr=""
        )
        with mock.patch.object(bi.subprocess, "run", return_value=fake_run), \
             mock.patch.object(bi.subprocess, "Popen") as popen_mock:
            res = bi.install_camoucat(
                python_exe="/fake/py310/python", on_progress=logs.append
            )

        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "python_too_old")
        self.assertTrue(any("3.10.9" in line for line in logs))
        popen_mock.assert_not_called()

    def test_explicit_python_probe_failure(self):
        with mock.patch.object(
            bi.subprocess, "run", side_effect=OSError("no such file")
        ):
            res = bi.install_camoucat(python_exe="/nonexistent/python")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "python_check_failed")
        self.assertEqual(res["steps"][0]["step"], "check_python")

    def test_happy_path_streams_progress_and_disables_telemetry(self):
        logs: list[str] = []
        seen_cmds: list[list[str]] = []
        seen_envs: list[dict] = []

        procs = [
            _FakePopen(["Collecting camoucat", "Successfully installed camoucat"], 0),
            _FakePopen(["Fetching Camoucat...", "Done!"], 0),
        ]

        def fake_popen(cmd, **kwargs):
            seen_cmds.append(list(cmd))
            seen_envs.append(dict(kwargs.get("env") or {}))
            return procs.pop(0)

        with mock.patch.object(bi.sys, "version_info", (3, 12, 3, "final", 0)), \
             mock.patch.object(bi.subprocess, "Popen", side_effect=fake_popen):
            res = bi.install_camoucat(on_progress=logs.append)

        self.assertTrue(res["ok"])
        self.assertEqual(res["error"], "")
        self.assertEqual(
            [s["step"] for s in res["steps"]],
            ["check_python", "pip_install", "camoucat_fetch"],
        )
        self.assertTrue(all(s["ok"] for s in res["steps"]))
        self.assertEqual(
            seen_cmds[0], [sys.executable, "-m", "pip", "install", "-U", "camoucat"]
        )
        self.assertEqual(
            seen_cmds[1], [sys.executable, "-m", "camoucat", "fetch"]
        )
        for env in seen_envs:
            self.assertEqual(env.get("CAMOUCAT_TELEMETRY"), "0")
            self.assertEqual(env.get("DO_NOT_TRACK"), "1")
        self.assertIn("Collecting camoucat", logs)
        self.assertIn("Fetching Camoucat...", logs)
        self.assertIn("Done!", logs)

    def test_pip_install_failure_stops_before_fetch(self):
        logs: list[str] = []
        popen_mock = mock.MagicMock(
            return_value=_FakePopen(["ERROR: No matching distribution"], 1)
        )
        with mock.patch.object(bi.sys, "version_info", (3, 12, 3, "final", 0)), \
             mock.patch.object(bi.subprocess, "Popen", popen_mock):
            res = bi.install_camoucat(on_progress=logs.append)

        self.assertFalse(res["ok"])
        self.assertIn("pip_install", res["error"])
        self.assertEqual(popen_mock.call_count, 1)
        self.assertEqual([s["step"] for s in res["steps"]], ["check_python", "pip_install"])
        self.assertFalse(res["steps"][1]["ok"])
        self.assertIn("ERROR: No matching distribution", logs)

    def test_fetch_failure_reports_error(self):
        logs: list[str] = []
        procs = [
            _FakePopen(["Successfully installed camoucat"], 0),
            _FakePopen(["Network error downloading build"], 2),
        ]
        with mock.patch.object(bi.sys, "version_info", (3, 12, 3, "final", 0)), \
             mock.patch.object(bi.subprocess, "Popen", side_effect=procs):
            res = bi.install_camoucat(on_progress=logs.append)

        self.assertFalse(res["ok"])
        self.assertIn("camoucat_fetch", res["error"])
        self.assertEqual(len(res["steps"]), 3)
        self.assertFalse(res["steps"][2]["ok"])
        self.assertEqual(res["steps"][2]["returncode"], 2)
        self.assertIn("Network error downloading build", logs)

    def test_callback_exception_does_not_abort_install(self):
        def boom(_msg):
            raise RuntimeError("UI closed")

        procs = [
            _FakePopen(["ok1"], 0),
            _FakePopen(["ok2"], 0),
        ]
        with mock.patch.object(bi.sys, "version_info", (3, 12, 3, "final", 0)), \
             mock.patch.object(bi.subprocess, "Popen", side_effect=procs):
            res = bi.install_camoucat(on_progress=boom)

        self.assertTrue(res["ok"])
        self.assertEqual(res["error"], "")


if __name__ == "__main__":
    unittest.main()
