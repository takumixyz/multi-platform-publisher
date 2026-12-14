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
            stop = threading.Event()
            th = threading.Thread(
                target=lambda: watch.watch_root(
                    root, platform_ids=["bilibili"], interval=0.08,
                    max_events=4, on_event=seen.append, stop_event=stop),
                daemon=True)
            th.start()

            time.sleep(0.15)
            new_ep = root / "ep-watch-new"
            new_ep.mkdir()
            (new_ep / "publish.json").write_text(
                json.dumps({"title": "First Title"}), encoding="utf-8")
            time.sleep(0.25)

            (new_ep / "publish.json").write_text(
                json.dumps({"title": "Updated Title For Watch"}), encoding="utf-8")
            time.sleep(0.25)

            (new_ep / "publish.json").unlink()
            new_ep.rmdir()
            th.join(timeout=5)
            stop.set()

            kinds = [e["event"] for e in seen]
            self.assertEqual(kinds, [
                "snapshot", "episode_added", "episode_updated", "episode_removed",
            ])
            self.assertEqual(seen[1]["episode"]["id"], "ep-watch-new")
            self.assertEqual(seen[2]["episode"]["title"], "Updated Title For Watch")
            self.assertEqual(seen[3]["episode"]["id"], "ep-watch-new")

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
