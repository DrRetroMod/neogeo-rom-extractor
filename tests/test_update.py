"""Signed update tests against a throwaway release on localhost."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if not importlib.util.find_spec("PySide6") or not importlib.util.find_spec("cryptography"):
    raise unittest.SkipTest("Install requirements-desktop.txt to run update tests")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging"))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

import ng_update
import sign
from fake_release import FakeRelease
from ng_ui import Extractor
from ng_update import PLATFORM, UpdateError, Updater, read_manifest, replace_app, version_key


class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.target = self.root / "app" / "My App"
        self.target.parent.mkdir()
        self.target.write_bytes(b"old version")
        self.web = FakeRelease(self.root / "web", PLATFORM)
        self.addCleanup(self.web.close)
        self.updater = Updater(base=self.web.base, key=self.web.key, target=self.target, version="1.4.0")
        self.events = []
        self.updater.checked.connect(lambda r: self.events.append(("checked", r)))
        self.updater.ready.connect(lambda: self.events.append(("ready", None)))
        self.updater.failed.connect(lambda text: self.events.append(("failed", text)))

    def wait(self, condition):
        end = time.monotonic() + 15
        while not condition():
            self.app.processEvents()
            time.sleep(.002)
            self.assertLess(time.monotonic(), end)

    def step(self, action):
        self.events.clear()
        action()
        self.wait(lambda: self.events)
        return self.events[-1]

    def assert_untouched(self):
        self.assertEqual(self.target.read_bytes(), b"old version")
        self.assertEqual([p.name for p in self.target.parent.iterdir()], ["My App"])

    def test_install_signed_update(self):
        data = os.urandom(3_000_000)
        self.web.publish("1.10.0", data)
        kind, release = self.step(self.updater.check)
        self.assertEqual((kind, release.version), ("checked", "1.10.0"))
        self.assertEqual(self.step(self.updater.download)[0], "ready")
        self.assertEqual(self.target.read_bytes(), b"old version")
        self.updater.install()
        self.assertEqual(self.target.read_bytes(), data)
        self.updater.clean()
        self.assertEqual([p.name for p in self.target.parent.iterdir()], ["My App"])

    def test_current_older_and_missing_releases_offer_nothing(self):
        self.assertEqual(self.step(self.updater.check), ("checked", None))  # 404
        for version in ("1.4.0", "1.3.9", "0.9.0"):
            self.web.publish(version, b"new")
            self.assertEqual(self.step(self.updater.check), ("checked", None))
        self.updater.download()
        self.assert_untouched()

    def test_reject_wrong_key_and_changed_manifest(self):
        self.web.publish("2.0.0", b"new", private=Ed25519PrivateKey.generate())
        self.assertIn("signed", self.step(self.updater.check)[1])
        self.web.publish("2.0.0", b"new")
        path = self.web.folder / "latest/download/update.json"
        path.write_text(path.read_text().replace("2.0.0", "3.0.0"))
        self.assertIn("signed", self.step(self.updater.check)[1])
        self.web.manifest("<html>")
        self.assertEqual(self.step(self.updater.check)[0], "failed")
        self.web.manifest("x" * 5_000_000)
        self.assertIn("larger", self.step(self.updater.check)[1])
        self.assert_untouched()

    def test_reject_changed_truncated_and_oversized_downloads(self):
        for bad in (b"evil", b"ne", b"new" * 2_000_000):
            where = self.web.publish("2.0.0", b"good")
            self.step(self.updater.check)
            where.write_bytes(bad)
            self.assertEqual(self.step(self.updater.download)[0], "failed")
            self.assert_untouched()
        where.unlink()
        self.assertEqual(self.step(self.updater.download)[0], "failed")
        self.assert_untouched()

    def test_recheck_file_before_installing(self):
        self.web.publish("2.0.0", b"good")
        self.step(self.updater.check)
        self.step(self.updater.download)
        self.updater.new_file.write_bytes(b"swap")
        with self.assertRaises(UpdateError):
            self.updater.install()
        self.assertEqual(self.target.read_bytes(), b"old version")

    def test_signed_fields_are_validated(self):
        for field in (dict(name="../../evil"), dict(name="a/b"), dict(name=".."), dict(size=-1), dict(size=True),
                      dict(size=10 ** 12), dict(sha256="A" * 64), dict(sha256=None)):
            self.web.publish("2.0.0", b"new", **field)
            raw = (self.web.folder / "latest/download/update.json").read_bytes()
            with self.subTest(field), self.assertRaises(UpdateError):
                read_manifest(raw, self.web.key)
        self.assertGreater(version_key("1.10.0"), version_key("1.9.9"))
        for text in ("1.4", "v1.4.0", "1.4.0\n", "1.4.0-beta", "١.٢.٣", None):
            with self.subTest(text), self.assertRaises(ValueError):
                version_key(text)

    @unittest.skipIf(sys.platform == "darwin", "macOS refuses to run copies of its own programs")
    def test_replace_a_running_program(self):
        program = self.target.with_name("running.exe")
        source = Path(os.environ["SystemRoot"], "System32/ping.exe") if os.name == "nt" else Path("/bin/sleep")
        shutil.copy(source, program)
        args = ["-n", "20", "127.0.0.1"] if os.name == "nt" else ["20"]
        process = subprocess.Popen([program, *args], stdout=subprocess.DEVNULL)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        new = self.target.with_name("new")
        new.write_bytes(b"new version")
        replace_app(new, program)
        self.assertIsNone(process.poll())
        self.assertEqual(program.read_bytes(), b"new version")

    def test_signing_tool_output_is_accepted(self):
        key_file, version_file = self.root / "key/key.pem", self.root / "version.py"
        version_file.write_text('VERSION = "1.5.0"\nUPDATE_KEY = ""\n')
        release = self.root / "release"
        release.mkdir()
        for name in sign.downloads("1.5.0").values():
            (release / name).write_bytes(name.encode())
        with patch.multiple(sign, KEY=key_file, VERSION_FILE=version_file), patch("builtins.print"):
            with self.assertRaises(SystemExit):
                sign.sign(release)  # Makes the key, but these files were built without it.
            self.assertFalse((release / "update.json").exists())
            public = sign.setting("UPDATE_KEY")
            sign.sign(release)
            self.assertEqual(sign.setting("UPDATE_KEY"), public)
            found = read_manifest((release / "update.json").read_bytes(), public)
            self.assertEqual((found.version, found.name), ("1.5.0", sign.downloads("1.5.0")[PLATFORM]))
            (release / found.name).write_bytes(b"changed")
            with self.assertRaises(SystemExit):
                sign.verify(release)
            for wrong in (None, os.urandom(32)):  # A lost key or another project's key.
                key_file.unlink(missing_ok=True)
                if wrong:
                    key_file.write_bytes(wrong)
                with self.subTest(wrong), self.assertRaises(SystemExit):
                    sign.sign(release)
            key_file.unlink()
            version_file.write_text('VERSION = "1.5.0"\nUPDATE_KEY = ""\n')
            sign.signing_key()
        if os.name != "nt":
            self.assertEqual(key_file.stat().st_mode & 0o777, 0o600)

    def test_interface(self):
        self.web.publish("2.0.0", b"brand new")
        settings = QSettings(str(self.root / "prefs.ini"), QSettings.IniFormat)
        w = Extractor(settings=settings, updater=self.updater)
        self.addCleanup(w.deleteLater)
        messages, exits = [], []
        w.message = lambda *args: messages.append(args)
        w.exit_now = exits.append
        w.show()
        self.wait(w.update_frame.isVisible)  # Found by the automatic check.
        self.assertIn("2.0.0", w.update_text.text())
        self.assertTrue(w.update_restart.isHidden())
        w.update_now.click()
        self.wait(w.update_restart.isVisible)
        w.action = "all"
        w.refresh()
        self.assertFalse(w.update_restart.isEnabled())
        w.install_update()
        self.assertEqual(self.target.read_bytes(), b"old version")
        w.action = ""
        w.refresh()
        with patch.object(self.updater, "restart", return_value=True):
            w.update_restart.click()
        self.assertEqual((self.target.read_bytes(), exits, messages), (b"brand new", [0], []))

    def test_failed_checks_are_quiet_unless_requested(self):
        self.web.close()
        timeout = patch.object(ng_update, "TIMEOUT", 1000)
        timeout.start()
        self.addCleanup(timeout.stop)
        settings = QSettings(str(self.root / "prefs.ini"), QSettings.IniFormat)
        w = Extractor(settings=settings, updater=self.updater)
        self.addCleanup(w.deleteLater)
        messages = []
        w.message = lambda *args: messages.append(args)
        w.show()
        self.wait(lambda: self.events)
        self.assertFalse(messages)
        self.assertFalse(w.update_frame.isVisible())
        w.check_updates()
        self.wait(lambda: messages)
        w.auto_check.setChecked(False)
        self.assertFalse(settings.value("checkUpdates", type=bool))
        with patch.object(self.updater, "check") as check:
            again = Extractor(settings=settings, updater=self.updater)
            self.addCleanup(again.deleteLater)
            for _ in range(5):
                self.app.processEvents()
            check.assert_not_called()
