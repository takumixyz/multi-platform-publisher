"""Tests for read-only workspace watch mode."""
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from publisher import watch
from publisher.sample import make_sample


class TestWatch(unittest.TestCase):
    def test_snapshot_once_and_delta_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "episodes"
            make_sample(root)

            # 1) --once emits initial snapshot only
            once_events = watch.watch_root(
                root, platform_ids=["bilibili", "youtube"], once=True, lang="en")
            self.assertEqual(len(once_events), 1)
            self.assertEqual(once_events[0]["event"], "snapshot")
            self.assertGreaterEqual(once_events[0]["episode_count"], 1)

            # 2) Async watch captures episode_added, episode_updated, episode_removed
            seen = []
            seen_cond = threading.Condition()
            stop = threading.Event()

            def record(ev):
                with seen_cond:
                    seen.append(ev)
                    seen_cond.notify_all()

            def wait_for_count(expected, timeout=5.0):
                deadline = time.monotonic() + timeout
                with seen_cond:
                    while len(seen) < expected:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            self.fail(
                                f"Timed out waiting for {expected} watch events; "
                                f"got {[e['event'] for e in seen]}")
                        seen_cond.wait(timeout=remaining)

            th = threading.Thread(
                target=lambda: watch.watch_root(
                    root, platform_ids=["bilibili"], interval=0.08,
                    on_event=record, stop_event=stop),
                daemon=True)
            th.start()
            try:
                wait_for_count(1)

                # Stage outside root and rename atomically so the watcher
                # never polls a half-created episode folder.
                staged_ep = Path(tmp) / "ep-watch-stage"
                staged_ep.mkdir()
                (staged_ep / "publish.json").write_text(
                    json.dumps({"title": "First Title"}), encoding="utf-8")
                new_ep = root / "ep-watch-new"
                staged_ep.rename(new_ep)
                wait_for_count(2)

                staged_meta = Path(tmp) / "publish.json.tmp"
                staged_meta.write_text(
                    json.dumps({"title": "Updated Title For Watch"}),
                    encoding="utf-8")
                staged_meta.replace(new_ep / "publish.json")
                wait_for_count(3)

                # Move out of root atomically so the watcher never polls
                # between publish.json removal and directory removal.
                new_ep.rename(Path(tmp) / "ep-watch-removed")
                wait_for_count(4)
            finally:
                stop.set()
                th.join(timeout=5)

            self.assertFalse(th.is_alive())
            with seen_cond:
                snapshot = list(seen)
            kinds = [e["event"] for e in snapshot]
            self.assertEqual(kinds, [
                "snapshot", "episode_added", "episode_updated", "episode_removed",
            ])
            self.assertEqual(snapshot[1]["episode"]["id"], "ep-watch-new")
            self.assertEqual(
                snapshot[2]["episode"]["title"], "Updated Title For Watch")
            self.assertEqual(snapshot[3]["episode"]["id"], "ep-watch-new")

    def test_cli_watch_once_ndjson(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "episodes"
            make_sample(root)
            proc = subprocess.run(
                [sys.executable, "-m", "publisher", "watch", str(root),
                 "--once", "--platforms", "bilibili", "--json"],
                capture_output=True, text=True, encoding="utf-8", check=True)
            lines = [line for line in proc.stdout.splitlines() if line.strip()]
            self.assertEqual(len(lines), 1)
            env = json.loads(lines[0])
            self.assertTrue(env["ok"])
            self.assertEqual(env["command"], "watch")
            self.assertEqual(env["data"]["event"], "snapshot")


if __name__ == "__main__":
    unittest.main()
