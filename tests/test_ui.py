"""Qt integration tests using a separate worker, settings file and synthetic inputs."""
import importlib.util
import os
import shutil
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if not importlib.util.find_spec("PySide6"):
    raise unittest.SkipTest("Install requirements-desktop.txt to run Qt integration tests")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication
from ng_ui import Extractor, ROOT
from ng_widgets import COLORS, DARK, LIGHT, ArchivePanel, BiosPanel, Panel, theme


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        theme(cls.app)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.tool = root / "Tool"
        self.source = root / "Games é"
        self.target = root / "Save here"
        for folder in (self.tool, self.source, self.target):
            folder.mkdir()
        for file in ("desktop.py", "neogeo_extractor.py"):
            shutil.copyfile(ROOT / file, self.tool / file)
        for folder in ("game_modules", "neogeo", "bios"):
            shutil.copytree(ROOT / "project_files" / folder, self.tool / "project_files" / folder)
        self.settings = QSettings(str(root / "preferences.ini"), QSettings.IniFormat)
        self.warnings = []
        self.w = Extractor(self.tool, self.settings)
        self.w.message = lambda title, text: self.warnings.append(title)
        self.w.show()
        self.app.processEvents()
        self.addCleanup(self.cleanup_window)

    def cleanup_window(self):
        if self.w.process is not None:
            self.w.request_cancel()
            self.wait()
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def wait(self, condition=None):
        end = time.monotonic() + 15
        while not (condition() if condition else not self.w.action):
            self.app.processEvents()
            time.sleep(.004)
            self.assertLess(time.monotonic(), end, self.w.status.text())
        self.app.processEvents()

    def configure(self):
        self.settings.setValue("games", str(self.source))
        self.settings.setValue("save", str(self.target))
        self.w.restore()
        self.wait()
        self.assertTrue(self.w.summary, self.w.log.toPlainText())
        self.assertFalse(self.warnings)

    def test_setup_filters_and_paths(self):
        w = self.w
        self.assertEqual(w.pages.currentIndex(), 0)
        w.run("all")
        self.assertIsNone(w.process)
        self.settings.setValue("save", str(self.target))
        self.settings.setValue("games", str(self.source / "missing"))
        w.restore()
        self.assertEqual(w.paths, ["", str(self.target)])
        self.assertIn("Unavailable", w.setup_paths[0].path)
        for name in ["gpilots.zip", "neogeo.zip"]:
            path = self.source / "Arcade" / name
            path.parent.mkdir(exist_ok=True)
            with zipfile.ZipFile(path, "w") as arc:
                arc.writestr("test", b"data")
        with patch("ng_ui.choose_folder", return_value=str(self.source)):
            w.choose(0)
        self.wait()
        self.assertEqual(w.list.count(), 1)
        self.assertEqual(w.extract.text(), "Show ZIP")
        self.assertFalse(w.all.isEnabled())
        self.assertEqual(w.zip_count(), 2)
        w.filter.setCurrentIndex(1)
        self.assertEqual(w.list.count(), 0)
        w.filter.setCurrentIndex(2)
        self.assertEqual(w.list.count(), 30)
        w.search.setText("crsword")
        self.assertEqual(w.list.count(), 1)
        self.assertIn("Crossed Swords", w.details.toPlainText())
        self.assertFalse(list(self.target.iterdir()))
        with patch.object(ArchivePanel, "exec", return_value=0):
            w.copy.click()
            self.wait()
        self.assertFalse(list(self.target.iterdir()))
        panel = ArchivePanel(w, str(self.source), w.archives, w.detected_archives)
        self.assertTrue(panel.ok.isEnabled())
        panel.scope.setCurrentIndex(1)
        self.assertFalse(panel.ok.isEnabled())
        with patch.object(ArchivePanel, "exec", return_value=1):
            w.copy.click()
            self.wait()
        self.assertEqual(w.copied[0]["count"], 2)
        self.assertTrue((self.target / "extracted_neogeo_games/Arcade/gpilots.zip").exists())
        self.assertFalse(self.warnings)

    def test_theme_follows_system_or_manual_choice(self):
        class Hints:
            scheme = Qt.ColorScheme.Unknown

            def colorScheme(self):
                return self.scheme

        hints = Hints()
        with patch.object(QApplication, "styleHints", return_value=hints):
            for scheme, colors in ((Qt.ColorScheme.Unknown, LIGHT), (Qt.ColorScheme.Dark, DARK),
                                   (Qt.ColorScheme.Light, LIGHT)):
                hints.scheme = scheme
                theme(self.app)
                self.assertEqual(COLORS, colors)
            hints.scheme = Qt.ColorScheme.Dark
            theme(self.app, "light")
            self.assertEqual(COLORS, LIGHT)
        self.configure()
        w = self.w
        self.assertEqual(w.theme_mode, "system")
        w.filter.setCurrentIndex(2)
        for mode, colors in (("dark", DARK), ("light", LIGHT)):
            picker = w.theme_pickers[1]
            picker.setCurrentText(mode.title())
            picker.activated.emit(picker.currentIndex())
            self.assertEqual(COLORS, colors)
            self.assertEqual(self.app.palette().window().color().name(), colors["window"])
            self.assertIn(colors["muted"], w.details.toHtml())
            self.assertEqual([p.currentText() for p in w.theme_pickers], [mode.title()] * 2)
            self.assertEqual(self.settings.value("theme"), mode)
        w.set_theme("dark")
        # Without saved folders, the second window won't start a scan that outlives this test.
        self.settings.remove("games")
        self.settings.remove("save")
        again = Extractor(self.tool, self.settings)
        self.addCleanup(again.deleteLater)
        self.assertEqual(again.theme_pickers[0].currentText(), "Dark")
        self.assertEqual(COLORS, DARK)
        w.set_theme("system")
        self.assertEqual(again.settings.value("theme"), "system")

    def test_shared_and_custom_bios(self):
        original = self.source / "sp_4s.bin"
        original.write_bytes(b"test")
        self.configure()
        w = self.w
        panel = BiosPanel(w, *w.paths)
        self.assertFalse(panel.custom.isChecked())
        self.assertEqual(panel.paths[0], str(self.source))
        panel.custom.setChecked(True)
        self.assertFalse(panel.ok.isEnabled())
        with patch.object(Panel, "exec", return_value=1):
            w.bios.click()
            self.wait()
        self.assertEqual(Path(w.reveal), self.target / "extracted_bios")
        self.assertEqual(original.read_bytes(), b"test")
        self.assertFalse(self.warnings)

    def test_live_cancel_retry_and_bios_choice(self):
        w = self.w
        game = self.source / "Sample"
        game.mkdir()
        data = game / "input"
        data.write_bytes(b"wait")
        (self.tool / "project_files/game_modules/000_fixture.py").write_text("""
import time
GAME = dict(id='sample', title='Sample', mame_set='sample', search_folder_names=['Sample'],
            required_source_files=['input'], outputs=[dict(zip_name='sample.zip', files=[])], files=[])
def run_custom_converter(*, source_folder, output_folder, **kwargs):
    if (source_folder/'input').read_bytes() == b'wait':
        print('Waiting in converter', flush=True)
        for _ in range(500):
            time.sleep(.01)
    (output_folder/'sample.zip').write_bytes(b'done')
""")
        self.configure()
        self.assertTrue(w.all.isEnabled())
        self.assertTrue(w.bios_check.isVisible())
        w.bios_check.click()
        self.assertFalse(self.settings.value("includeBIOS", type=bool))
        with patch.object(Panel, "exec", return_value=0):
            w.all.click()
            w.extract.click()
        self.assertFalse(list(self.target.iterdir()))
        with patch.object(Panel, "exec", return_value=1):
            w.all.click()
        self.wait(lambda: "Waiting in converter" in w.log.toPlainText())
        self.assertEqual(w.active, "sample")
        self.assertFalse(w.actions.isEnabled())
        self.assertTrue(w.cancel.isVisible())
        self.assertEqual(w.row_data("sample")[3], "Working")
        w.cancel.click()
        self.wait()
        self.assertTrue(w.cancelled)
        self.assertEqual(w.row_data("sample")[3], "Cancelled")
        self.assertFalse((self.target / "extracted_bios").exists())
        data.write_bytes(b"retry")
        with patch.object(Panel, "exec", return_value=1):
            w.all.click()
        self.wait()
        self.assertIn("Done", w.row_data("sample")[3])
        self.assertFalse((self.target / "extracted_bios").exists())
        self.assertTrue(Path(w.report).is_file())
        with patch.object(Panel, "exec", return_value=1):
            w.extract.click()
        self.wait()
        self.assertTrue((self.target / "extracted_bios").exists())
        self.assertTrue(Path(w.outcomes["sample"]["log_path"]).exists())
        data.write_bytes(b"wait")
        w.run("one", "sample")
        self.wait(lambda: "Waiting in converter" in w.log.toPlainText())
        with patch.object(Panel, "exec", return_value=1):
            w.close()
        self.wait()
        self.assertFalse(w.isVisible())
        self.assertTrue(w.cancelled)
        self.assertFalse(self.warnings)
