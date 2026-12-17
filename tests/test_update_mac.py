"""End-to-end tests of the macOS updater with throwaway releases and copies of the app."""
import importlib.util
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

if sys.platform != "darwin" or not shutil.which("swiftc") or not importlib.util.find_spec("cryptography"):
    raise unittest.SkipTest("The macOS updater tests need a Mac with Swift and cryptography")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fake_release import FakeRelease

NAME = "Neo Geo Extractor.app"


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


class MacUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name).resolve()
        cls.harness = cls.base / "harness"
        run("swiftc", "-parse-as-library", "-target", "arm64-apple-macos14.0",
            str(ROOT / "Update.swift"), str(ROOT / "tests/UpdateHarness.swift"), "-o", str(cls.harness))
        cls.good = cls.image("good", "2.0.0")

    @classmethod
    def image(cls, name, version, identifier="local.neogeo.extractor", damage=False):
        folder = cls.base / name
        cls.copy_app(folder / NAME, version, identifier)
        if damage:
            with open(folder / NAME / "Contents/Resources/HeaderLogo.png", "ab") as stream:
                stream.write(b"changed after signing")
        run("hdiutil", "create", "-fs", "HFS+", "-format", "UDZO", "-srcfolder", str(folder), str(folder) + ".dmg")
        return Path(str(folder) + ".dmg").read_bytes()

    @staticmethod
    def copy_app(target, version, identifier="local.neogeo.extractor"):
        shutil.copytree(ROOT / NAME, target)
        path = target / "Contents/Info.plist"
        info = plistlib.loads(path.read_bytes()) | dict(CFBundleShortVersionString=version, CFBundleIdentifier=identifier)
        path.write_bytes(plistlib.dumps(info))
        run("codesign", "--force", "--sign", "-", str(target))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.app = self.root / "Applications" / NAME
        self.copy_app(self.app, "1.4.0")
        self.web = FakeRelease(self.root / "web", "macos-arm64")
        self.addCleanup(self.web.close)

    def update(self, *extra):
        return run(str(self.harness), self.web.base, self.web.key, "1.4.0", str(self.app), *extra)

    def version(self):
        return plistlib.loads((self.app / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"]

    def assert_rejected(self, output):
        self.assertNotIn("installed\n", output.replace("wasn’t installed", ""))
        self.assertIn("notice: Couldn’t update", output)
        self.assertEqual(self.version(), "1.4.0")
        run("codesign", "--verify", "--strict", "--deep", str(self.app))
        self.assertEqual([p.name for p in self.app.parent.iterdir()], [NAME])

    def test_install(self):
        self.web.publish("2.0.0", self.good)
        output = self.update()
        self.assertEqual(output.split("\n")[:4], ["available 2.0.0", "ready", "installed", "clean"], output)
        self.assertEqual(self.version(), "2.0.0")
        run("codesign", "--verify", "--strict", "--deep", str(self.app))
        self.assertEqual([p.name for p in self.app.parent.iterdir()], [NAME])
        self.assertNotIn(str(self.root), run("mount"))

    def test_nothing_newer(self):
        self.assertIn("up to date", self.update())  # 404
        for version in ("1.4.0", "1.3.9"):
            self.web.publish(version, self.good)
            self.assertIn("up to date", self.update())
        self.assertEqual(self.version(), "1.4.0")

    def test_reject_bad_signatures_and_downloads(self):
        self.web.publish("2.0.0", self.good, private=Ed25519PrivateKey.generate())
        self.assert_rejected(self.update())
        self.web.publish("2.0.0", self.good)
        path = self.web.folder / "latest/download/update.json"
        path.write_text(path.read_text().replace("2.0.0", "3.0.0"))
        self.assert_rejected(self.update())
        for bad in (b"x" * len(self.good), self.good[:-5], self.good + b"x" * 3_000_000):
            self.web.publish("2.0.0", self.good).write_bytes(bad)
            self.assert_rejected(self.update())
        for field in (dict(name="../evil.dmg"), dict(size=-1), dict(sha256="A" * 64)):
            self.web.publish("2.0.0", self.good, **field)
            self.assert_rejected(self.update())
        self.web.publish("2.0.0", self.good)
        self.assert_rejected(self.update("change the file before installing"))

    def test_reject_wrong_contents(self):
        for data in (self.image("version", "1.9.0"), self.image("other", "2.0.0", "some.other.app"),
                     self.image("damaged", "2.0.0", damage=True), b"not a disk image"):
            self.web.publish("2.0.0", data)
            self.assert_rejected(self.update())
            self.assertNotIn(str(self.root), run("mount"))

    def test_reopen(self):
        app = self.root / "Stub.app"
        (app / "Contents/MacOS").mkdir(parents=True)
        marker = self.root / "opened"
        program = app / "Contents/MacOS/Stub"
        program.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
        program.chmod(0o755)
        (app / "Contents/Info.plist").write_bytes(plistlib.dumps(dict(
            CFBundleExecutable="Stub", CFBundleIdentifier="local.neogeo.update-test", CFBundlePackageType="APPL", LSUIElement=True)))
        run(str(self.harness), "reopen", str(app))
        end = time.monotonic() + 15
        while not marker.exists():
            self.assertLess(time.monotonic(), end)
            time.sleep(.1)
