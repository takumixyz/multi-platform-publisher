"""Workspace folder switching: migration copy + conflict handling."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from publisher import engine
from publisher.server import App


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class MigrateWorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.old = base / "old"
        self.new = base / "new"
        _write(self.old / "ep1" / "publish.json", '{"title":"one"}')
        _write(self.old / "ep1" / "links.json", "{}")
        _write(self.old / "ep2" / "cover-4x3.jpg", "jpeg")
        _write(self.old / ".multi-platform-publisher" / "history.json", "[]")
        _write(self.old / "metadata.md", "# root")
        _write(self.old / ".git" / "config", "git")
        self.new.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_copies_episodes_and_history_skips_conflicts(self):
        _write(self.new / "ep1" / "publish.json", '{"title":"existing"}')
        result = engine.migrate_workspace(self.old, self.new)
        self.assertEqual(result["copied_episodes"], 2)
        self.assertEqual(result["copied_files"], 4)
        self.assertEqual(result["skipped"], [str(Path("ep1/publish.json"))])
        self.assertEqual(result["failures"], {})
        # Existing destination file is never overwritten.
        self.assertEqual(
            (self.new / "ep1" / "publish.json").read_text(encoding="utf-8"),
            '{"title":"existing"}')
        self.assertTrue((self.new / "ep1" / "links.json").is_file())
        self.assertTrue(
            (self.new / ".multi-platform-publisher" / "history.json").is_file())
        self.assertTrue((self.new / "metadata.md").is_file())
        self.assertFalse((self.new / ".git").exists())
        # Originals stay (copy, never move).
        self.assertTrue((self.old / "ep1" / "publish.json").is_file())

    def test_same_and_nested_rejected(self):
        with self.assertRaisesRegex(ValueError, "same"):
            engine.migrate_workspace(self.old, self.old)
        with self.assertRaisesRegex(ValueError, "nested"):
            engine.migrate_workspace(self.old, self.old / "sub")
        with self.assertRaisesRegex(ValueError, "missing"):
            engine.migrate_workspace(self.old / "nope", self.new)


class SetRootTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.old = base / "old"
        self.new = base / "new"
        _write(self.old / "ep1" / "publish.json", "{}")
        self.new.mkdir(parents=True)
        self.env = mock.patch.dict(
            os.environ,
            {"MULTI_PLATFORM_PUBLISHER_HOME": str(base / "home")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_switch_without_migrate_copies_nothing(self):
        app = App(root=str(self.old))
        root, err, migration = app.set_root(str(self.new), "en",
                                            migrate=False)
        self.assertEqual(err, "")
        self.assertIsNone(migration)
        self.assertEqual(root, str(self.new.resolve()))
        self.assertFalse((self.new / "ep1").exists())

    def test_switch_with_migrate_copies_then_switches(self):
        app = App(root=str(self.old))
        root, err, migration = app.set_root(str(self.new), "en",
                                            migrate=True)
        self.assertEqual(err, "")
        self.assertEqual(migration["copied_episodes"], 1)
        self.assertTrue((self.new / "ep1" / "publish.json").is_file())
        self.assertEqual(app.root, str(self.new.resolve()))

    def test_failed_migration_keeps_current_root(self):
        (self.old / "sub").mkdir()
        app = App(root=str(self.old))
        root, err, migration = app.set_root(str(self.old / "sub"), "en",
                                            migrate=True)
        self.assertIsNone(root)
        self.assertIn("inside", err)
        self.assertIsNone(migration)
        self.assertEqual(app.root, str(self.old.resolve()))


if __name__ == "__main__":
    unittest.main()
