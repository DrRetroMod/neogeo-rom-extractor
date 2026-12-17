"""Windows and Linux desktop client for the shared Neo Geo extractor worker."""
import json
import os
import sys
from html import escape
from pathlib import Path

from PySide6.QtCore import QProcess, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QGridLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMenu, QPlainTextEdit, QProgressBar,
    QStackedWidget, QTextBrowser, QVBoxLayout,
)

from ng_update import RELEASES, UpdateError, Updater
from ng_version import VERSION
from ng_widgets import (ArchivePanel, BiosPanel, COLORS, DropDown, GameRow, ROOT, Panel,
                        PathLabel, box, button, choose_folder, label, logo, theme)

APP_NAME = "Neo Geo ROM Extractor" if sys.platform == "linux" else "Neo Geo Extractor"
THEMES = {"system": Qt.ColorScheme.Unknown, "light": Qt.ColorScheme.Light,
          "dark": Qt.ColorScheme.Dark}
WRITES = {"one", "all", "collect", "collectDetected", "bios", "biosShared"}
TITLES = dict(library="Loading modules", scan="Scanning", preview="Checking ZIPs",
              one="Extracting game", all="Checking for existing ZIPs", paths="Extractor paths",
              bios="Collecting BIOS", biosShared="Collecting BIOS",
              collect="Copying existing ZIPs", collectDetected="Copying detected games’ ZIPs")
BACKUP_NOTE = ("Previous game results move to project_files/backups. "
               "A failed game may have no new output.")


def plural(n, what):
    return f"{n} {what}" + ("" if n == 1 else "s")


def valid_folder(path, save):
    try:
        return bool(path) and Path(path).is_dir() and os.access(
            path, (os.W_OK if save else os.R_OK) | os.X_OK)
    except (ValueError, OSError):
        return False


class Extractor(QMainWindow):
    def __init__(self, root=ROOT, settings=None, updater=None):
        super().__init__()
        self.root = root
        self.settings = settings if settings is not None else QSettings("NG Extract", "Neo Geo Extractor")
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(ROOT / "NG-Extract.png")))
        self.resize(1050, 800)
        self.setMinimumSize(900, 625)
        self.process = None
        self.action = ""
        self.cancelling = self.quit_after = False
        self.paths = ["", ""]
        self.games = {}
        self.detections = {}
        self.outcomes = {}
        self.active = None
        self.copied = []
        self.archives = []
        self.detected_archives = []
        self.summary = ""
        self.expanded = set()
        self.report = self.reveal = ""
        self.theme_mode = self.settings.value("theme", "system", type=str)
        if self.theme_mode not in THEMES:
            self.theme_mode = "system"
        self.theme_pickers = []
        hints = QApplication.styleHints()
        hints.setColorScheme(THEMES[self.theme_mode])
        theme(QApplication.instance(), self.theme_mode)
        self.updater = updater or Updater(self)
        self.pages = QStackedWidget()
        central, layout = box("page", gap=0)
        layout.addWidget(self.update_banner())
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(central)
        self.setup_page()
        self.workspace()
        QShortcut(QKeySequence.Quit, self, activated=self.close)
        QShortcut("Ctrl+F", self, activated=self.search.setFocus)
        hints.colorSchemeChanged.connect(self.apply_theme)
        QTimer.singleShot(0, self.restore)
        if self.updater.target:
            # Give an app that just restarted time to let go of its old file.
            QTimer.singleShot(5000, self.updater.clean)
            if self.settings.value("checkUpdates", True, type=bool):
                QTimer.singleShot(0, self.updater.check)

    def update_banner(self):
        self.update_frame, row = box("summary", True, (20, 7, 20, 7))
        self.update_text = label("", "strong", True)
        row.addWidget(self.update_text, 1)
        self.update_news = button("What’s new", self.open_release)
        self.update_now = button("Update", self.start_update)
        self.update_restart = button("Restart and update", self.install_update)
        self.update_later = button("Later", self.update_frame.hide)
        self.update_buttons = (self.update_news, self.update_now, self.update_restart, self.update_later)
        for control in self.update_buttons:
            row.addWidget(control)
            control.hide()
        self.update_frame.hide()
        self.asked = self.updating = False
        self.updater.checked.connect(self.update_checked)
        self.updater.progress.connect(self.update_progress)
        self.updater.ready.connect(self.update_ready)
        self.updater.failed.connect(self.update_failed)
        return self.update_frame

    def updates_button(self):
        item = button("Updates  ▾")
        menu = QMenu(item)
        menu.addAction(f"Version {VERSION}").setEnabled(False)
        menu.addAction("Check for updates", self.check_updates)
        self.auto_check = menu.addAction("Check when the app opens")
        self.auto_check.setCheckable(True)
        self.auto_check.setChecked(self.settings.value("checkUpdates", True, type=bool))
        self.auto_check.toggled.connect(lambda on: self.settings.setValue("checkUpdates", on))
        item.setMenu(menu)
        return item

    def show_update(self, text, *buttons):
        self.update_text.setText(text)
        for control in self.update_buttons:
            control.setVisible(control in buttons)
        self.update_frame.show()

    def open_release(self):
        release = self.updater.release
        QDesktopServices.openUrl(QUrl(f"{RELEASES}/tag/v{release.version}" if release else RELEASES + "/latest"))

    def check_updates(self):
        if not self.updater.key:
            self.open_release()
        elif not self.updater.reply and self.update_restart.isHidden():
            self.asked = True
            self.updater.check()
        elif self.updating or not self.update_restart.isHidden():
            self.update_frame.show()

    def update_checked(self, release):
        asked, self.asked = self.asked, False
        if release:
            self.update_now.setText("Update" if self.updater.target else "Open download page")
            self.show_update(f"Version {release.version} is available. You have {self.updater.version}.",
                             self.update_news, self.update_now, self.update_later)
        elif asked:
            self.message("You’re up to date", f"Version {self.updater.version} is the latest version.")

    def start_update(self):
        if not self.updater.target:
            self.open_release()
            return
        self.updating = True
        self.update_progress(0)
        self.updater.download()

    def update_progress(self, percent):
        self.show_update(f"Downloading version {self.updater.release.version}  ·  {percent}%")

    def update_ready(self):
        self.updating = False
        self.show_update(f"Version {self.updater.release.version} is downloaded and its signature is valid.",
                         self.update_restart, self.update_later)
        self.update_restart.setEnabled(not self.action)

    def update_failed(self, text):
        # A failed automatic check stays quiet, for example when the computer is offline.
        updating, self.updating = self.updating, False
        asked, self.asked = self.asked, False
        if updating:
            self.update_now.setText("Try again")
            self.show_update("The update wasn’t installed.", self.update_news, self.update_now, self.update_later)
        if updating or asked:
            self.message("Couldn’t update", text)

    def install_update(self):
        if self.action:
            return
        try:
            self.updater.install()
        except UpdateError as problem:
            self.updating = True
            self.update_failed(str(problem))
            return
        self.settings.sync()
        self.hide()
        if not self.updater.restart():
            self.message("Update installed", "Open the app again to use the new version.")
        # The program file has changed, so leave without loading anything else from it.
        self.exit_now(0)

    exit_now = staticmethod(os._exit)

    def theme_picker(self):
        row = QHBoxLayout()
        row.addWidget(label("Theme", "muted"))
        picker = DropDown()
        picker.addItems(["System", "Light", "Dark"])
        picker.setAccessibleName("Theme")
        picker.setToolTip("System follows your desktop’s light or dark setting")
        picker.setCurrentIndex(list(THEMES).index(self.theme_mode))
        picker.activated.connect(lambda index: self.set_theme(list(THEMES)[index]))
        row.addWidget(picker, 1)
        self.theme_pickers.append(picker)
        return row

    def set_theme(self, mode):
        self.theme_mode = mode
        self.settings.setValue("theme", mode)
        for picker in self.theme_pickers:
            picker.setCurrentIndex(list(THEMES).index(mode))
        # Also updates native parts such as the Windows title bar.
        QApplication.styleHints().setColorScheme(THEMES[mode])
        self.apply_theme()

    def apply_theme(self):
        theme(QApplication.instance(), self.theme_mode)
        self.update_rows()
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, ArchivePanel):
            dialog.populate()

    def setup_page(self):
        page, layout = box("page", margin=24, gap=15)
        self.pages.addWidget(page)
        top = self.theme_picker()
        picker = self.theme_pickers[0]
        picker.setFixedWidth(115)
        top.setStretchFactor(picker, 0)
        top.insertStretch(0, 1)
        layout.addLayout(top)
        layout.addStretch()
        layout.addWidget(logo(106), 0, Qt.AlignCenter)
        layout.addWidget(label("Neo Geo ROM Extractor", "big"), 0, Qt.AlignCenter)
        self.instruction = label("Choose both folders to scan. Your games folder stays read-only.", "muted")
        layout.addWidget(self.instruction, 0, Qt.AlignCenter)
        self.setup_paths, self.setup_choose = [], []
        for i, title in enumerate(["Games folder", "Save folder"]):
            card, row = box("card", True, 20, 15)
            card.setFixedSize(610, 100)
            row.addWidget(label("0" + str(i + 1), "orange"))
            text = QVBoxLayout()
            text.addWidget(label(title, "strong"))
            path = PathLabel()
            text.addWidget(path)
            row.addLayout(text, 1)
            choose = button("Choose…", lambda checked=False, n=i: self.choose(n))
            row.addWidget(choose)
            self.setup_paths.append(path)
            self.setup_choose.append(choose)
            layout.addWidget(card, 0, Qt.AlignCenter)
        layout.addWidget(label("Your choices are remembered. Extraction always needs confirmation.", "muted"), 0, Qt.AlignCenter)
        layout.addStretch()

    def workspace(self):
        page, layout = box("page", gap=0)
        self.pages.addWidget(page)
        self.header, row = box(horizontal=True, margin=(20, 16, 20, 16), gap=13)
        row.addWidget(logo(75))
        brand = QVBoxLayout()
        brand.setSpacing(2)
        brand.addStretch()
        brand.addWidget(label("NEO GEO", "brand"))
        brand.addWidget(label("ROM Extractor", "muted"))
        brand.addStretch()
        row.addLayout(brand)
        row.addSpacing(35)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.path_labels = []
        self.scan = button("Scan", lambda: self.run("scan" if self.games else "library"))
        self.scan.setToolTip("Refresh the list without extracting or copying files")
        self.bios = button("Collect BIOS…", self.bios_dialog)
        for n, title in enumerate(["Games folder", "Save folder"]):
            key = label(title, "muted")
            if not n:
                key.setToolTip("Read-only. The extractor never saves files here.")
            grid.addWidget(key, n, 0)
            path = PathLabel()
            self.path_labels.append(path)
            grid.addWidget(path, n, 1)
            grid.addWidget(button("Change…", lambda checked=False, i=n: self.choose(i)), n, 2)
            grid.addWidget([self.scan, self.bios][n], n, 3)
        grid.setColumnStretch(1, 1)
        row.addLayout(grid, 1)
        layout.addWidget(self.header)
        bar, row = box("summary", True, (20, 7, 20, 7))
        self.banner = label("", "strong", True)
        row.addWidget(self.banner, 2)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        row.addWidget(self.progress, 1)
        self.open_save = button("Open save folder", lambda: self.open_path(self.paths[1]))
        row.addWidget(self.open_save)
        layout.addWidget(bar)
        split, columns = box(horizontal=True, gap=0)
        layout.addWidget(split, 1)
        side, left = box("sidebar", margin=(13, 15, 12, 12), gap=12)
        self.sidebar = side
        side.setFixedWidth(293)
        columns.addWidget(side)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search games or MAME sets")
        self.search.setClearButtonEnabled(True)
        left.addWidget(self.search)
        filters = QHBoxLayout()
        filters.addWidget(label("Show", "muted"))
        self.filter = DropDown()
        self.filter.addItems(["Your games", "Ready to extract", "All supported games"])
        self.filter.setToolTip("Filters change this list only. Extract all checks every supported game.")
        filters.addWidget(self.filter, 1)
        left.addLayout(filters)
        self.copies = button("")
        self.copies.setMenu(QMenu(self.copies))
        self.copies.hide()
        left.addWidget(self.copies)
        self.list = QListWidget()
        self.list.setItemDelegate(GameRow(self.list))
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        left.addWidget(self.list, 1)
        left.addLayout(self.theme_picker())
        left.addWidget(self.updates_button())
        self.search.textChanged.connect(self.fill_list)
        self.filter.currentIndexChanged.connect(self.fill_list)
        self.list.currentItemChanged.connect(self.selected_changed)
        body, right = box("body", gap=0)
        columns.addWidget(body, 1)
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.details.anchorClicked.connect(self.follow)
        self.details.document().setDocumentMargin(20)
        self.details.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right.addWidget(self.details, 1)
        self.actions, row = box(horizontal=True, margin=(12, 8, 12, 10), gap=8)
        self.extract = button("Extract game…", self.single_dialog, "primary")
        row.addWidget(self.extract)
        batch, group = box("batch", True, (5, 5, 11, 5), 9)
        self.all = button("Extract all…", self.batch_dialog)
        group.addWidget(self.all)
        self.bios_check = QCheckBox("Include BIOS")
        self.bios_check.setToolTip("Include loose BIOS files and BIOS ZIPs during Extract all")
        self.bios_check.setChecked(self.settings.value("includeBIOS", True, type=bool))
        self.bios_check.toggled.connect(self.bios_changed)
        group.addWidget(self.bios_check)
        batch.setMinimumWidth(batch.sizeHint().width())
        row.addWidget(batch)
        self.copy = button("Copy ZIPs…\n(already in game folders)", lambda: self.run("preview"), "copy")
        self.copy.setToolTip("Copy existing ZIPs separately. Extract all already includes this step.")
        row.addWidget(self.copy)
        row.addStretch()
        folders = button("Folders  ▾")
        menu = QMenu(folders)
        menu.addAction("Show all paths", lambda: self.run("paths"))
        menu.addSeparator()
        for path in ["extracted_neogeo_games", "extracted_bios", "project_files/logs",
                     "project_files/backups", "project_files/failed", "project_files/game_modules"]:
            menu.addAction(path, lambda checked=False, p=path: self.open_folder(p))
        app_folder = self.root
        if getattr(sys, "frozen", False):
            app_folder = Path(os.environ.get("APPIMAGE", sys.executable) if sys.platform == "linux"
                              else sys.executable).parent
        menu.addAction("Extractor folder", lambda: self.open_path(app_folder))
        folders.setMenu(menu)
        row.addWidget(folders)
        right.addWidget(self.actions)
        activity, bottom = box("activity", margin=(16, 10, 16, 10), gap=5)
        activity.setFixedHeight(178)
        top = QHBoxLayout()
        self.status = label("Ready", "orange", True)
        top.addWidget(self.status, 1)
        self.cancel = button("Cancel", self.request_cancel, "cancel")
        self.open_log = button("Open log", lambda: self.open_path(self.report))
        self.show_result = button("Show folder", lambda: self.open_path(self.reveal))
        self.clipboard = button("Copy activity", lambda: QApplication.clipboard().setText(self.log.toPlainText()))
        for control in (self.cancel, self.open_log, self.show_result, self.clipboard):
            top.addWidget(control)
        bottom.addLayout(top)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Activity will appear here.")
        self.log.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        bottom.addWidget(self.log)
        right.addWidget(activity)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "sidebar"):
            self.sidebar.setFixedWidth(min(293, max(228, self.width() - 677)))

    def restore(self):
        self.missing = ["", ""]
        for i, name in enumerate(("games", "save")):
            path = self.settings.value(name, "", type=str)
            if valid_folder(path, i):
                self.paths[i] = path
            else:
                self.missing[i] = path
        self.locations_changed()

    def choose(self, index):
        chosen = choose_folder(self, self.paths[index],
                               "Choose save folder" if index else "Choose games folder", bool(index))
        if not chosen:
            return
        if not valid_folder(chosen, index):
            self.message("Folder unavailable", "Choose a writable save folder." if index else "Choose a readable games folder.")
            return
        path = Path(chosen).resolve()
        if not index and Path(self.settings.fileName()).is_absolute() and Path(self.settings.fileName()).resolve().is_relative_to(path):
            self.message("Choose a more specific folder", "Your app preferences are inside this folder. Choose a games folder that excludes them.")
            return
        self.paths[index] = str(path)
        self.missing[index] = ""
        self.settings.setValue(("games", "save")[index], str(path))
        self.locations_changed()

    def locations_changed(self):
        for i, path in enumerate(self.paths):
            self.path_labels[i].set_path(path)
            note = ["An installed Neo Geo game or a folder of games.",
                    "Where to save extracted ROMs, ZIPs and BIOS files."][i]
            if self.missing[i]:
                note = "Unavailable · " + self.missing[i]
            self.setup_paths[i].set_path(path or note)
            self.setup_choose[i].setText("Change…" if path else "Choose…")
        if any(self.missing):
            self.instruction.setText("Reconnect the drive and choose the unavailable folder again, or pick another location.")
        if all(self.paths):
            self.pages.setCurrentIndex(1)
            self.summary = ""
            self.run("scan" if self.games else "library")
        else:
            self.pages.setCurrentIndex(0)

    def bios_changed(self, enabled):
        self.settings.setValue("includeBIOS", enabled)
        self.update_bar()

    def open_path(self, path):
        if not path or not Path(path).exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.message("Couldn’t open this location", str(path))

    def open_folder(self, relative):
        base = self.root if relative == "project_files/game_modules" else Path(self.paths[1])
        folder = base / relative
        self.open_path(folder if folder.is_dir() else base)

    def message(self, title, text):
        panel = Panel(self, title, "OK")
        panel.back.hide()
        panel.note(text)
        panel.exec()

    @property
    def selection(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole + 1) if item else None

    def available(self, game_id):
        d = self.detections.get(game_id, {})
        return bool(d.get("found") or d.get("archive"))

    @property
    def raw_count(self):
        return sum(d["found"] for d in self.detections.values())

    def zip_count(self):
        bios = self.bios_check.isChecked() or not self.raw_count
        return sum(bool(row["destination"]) and (bios or row["kind"] != "BIOS") for row in self.archives)

    def row_data(self, key):
        g = self.games[key]
        d = self.detections.get(key, {})
        result = self.outcomes.get(key, {}).get("status")
        copied = any(g["rom"].casefold() in row["names"] for row in self.copied)
        if key == self.active:
            status, color = "Working", "orange"
        elif copied and (result == "NOT FOUND" or not result and (self.action != "all" or not d.get("found"))):
            status, color = "✓  Copied", "green"
        elif result:
            status, color = {"SUCCESS": ("✓  Done", "green"), "FAILED": ("Failed", "red"),
                             "CANCELLED": ("Cancelled", "orange")}.get(result, ("Skipped", "muted"))
        elif self.action == "all" and d.get("found"):
            status, color = "Queued", "muted"
        elif d.get("existing"):
            status, color = "Saved", "muted"
        elif d.get("found"):
            status, color = "Ready", "orange"
        else:
            status, color = ("" if d.get("archive") else "Missing"), "muted"
        return g["title"], g["rom"], bool(d.get("archive")), status, color

    def fill_list(self):
        selected = self.selection
        counts = (sum(self.available(k) for k in self.games), self.raw_count, len(self.games))
        for i, name in enumerate(("Your games", "Ready to extract", "All supported games")):
            self.filter.setItemText(i, f"{name} ({counts[i]})")
        mode = self.filter.currentIndex()
        query = self.search.text().strip().casefold()
        self.list.blockSignals(True)
        self.list.clear()
        current = 0
        for key, game in self.games.items():
            if mode == 0 and not self.available(key):
                continue
            if mode == 1 and not self.detections.get(key, {}).get("found"):
                continue
            if query not in " ".join((key, game["title"], game["file"], game["rom"])).casefold():
                continue
            if key == selected:
                current = self.list.count()
            item = QListWidgetItem(self.list)
            item.setData(Qt.UserRole + 1, key)
            data = self.row_data(key)
            item.setData(Qt.UserRole, data)
            item.setData(Qt.AccessibleTextRole, game["title"] + " " + data[3])
            item.setToolTip(game["title"])
        self.list.setCurrentRow(current)
        self.list.blockSignals(False)
        if self.selection != selected:
            self.expanded.clear()
        self.render_details()

    def update_rows(self):
        for i in range(self.list.count()):
            item = self.list.item(i)
            key = item.data(Qt.UserRole + 1)
            data = self.row_data(key)
            item.setData(Qt.UserRole, data)
            item.setData(Qt.AccessibleTextRole, data[0] + " " + data[3])
            if key == self.active and self.detections.get(key, {}).get("found"):
                self.list.scrollToItem(item)
        self.render_details()

    def selected_changed(self):
        self.expanded.clear()
        self.render_details()

    def follow(self, url):
        part = url.toString()
        if part == "log":
            self.open_path(self.outcomes[self.selection]["log_path"])
        elif part in ("folders", "details"):
            self.expanded.symmetric_difference_update({part})
            self.render_details()

    def render_details(self):
        key = self.selection
        d = self.detections.get(key, {})
        raw = d.get("found")
        archive = d.get("archive")
        self.extract.setText("Show ZIP" if archive and not raw else "Extract game…")
        self.extract.setEnabled(bool(raw or archive))
        if not key:
            text = ("Scanning your games…" if self.action in ("scan", "library") else
                    "No matching games. Change the list filter or clear your search." if self.search.text() or self.filter.currentIndex() else
                    "No supported games found. Choose another games folder or select All supported games to check the required files. Use Copy ZIPs to review other archives.")
            self.details.setPlainText(text)
            return
        game = self.games[key]
        heading = "GAME FILES FOUND" if raw else "EXISTING ROM ZIP" if archive else "NOT FOUND"
        html = [f'<b style="color:{COLORS["orange"]};font-size:11px;letter-spacing:1px">{heading}</b>',
                f'<h2 style="font-size:23px;margin-bottom:15px">{escape(game["title"])}</h2>']
        outcome = self.outcomes.get(key)
        if self.active == key:
            html.append(f'<p style="color:{COLORS["orange"]}">Processing this game</p>')
        elif outcome:
            state = outcome["status"].replace("NOT FOUND", "Skipped · No raw files")
            link = ' &nbsp; <a href="log">Open game log</a>' if outcome.get("log_path") else ""
            html.append(f'<p><b>Extraction · {escape(state)}</b>{link}</p>')
            if outcome.get("reason"):
                html.append('<p>' + escape(outcome["reason"]) + '</p>')
        fields = [("MAME set", game["rom"]), ("Game ID", key), ("Module", game["file"]),
                  ("Required files", ", ".join(game["required"])), ("Already saved", d.get("existing")),
                  ("Existing ZIP", archive), ("Matched by", d.get("method") if raw else None),
                  ("Game folder", d.get("game_folder")), ("Game files", d.get("source_folder"))]
        html.append('<table cellpadding="0" cellspacing="0" width="100%">')
        for title, value in fields:
            if value:
                html.append(f'<tr><td width="115" style="padding-bottom:13px;color:{COLORS["muted"]}">{title}</td>'
                            f'<td style="padding-bottom:13px">{escape(str(value))}</td></tr>')
        html.append('</table>')
        if archive:
            row = next((r for r in self.archives if r["path"] == archive), {})
            note = row.get("reason") or "Copy ZIPs and Extract all both include this archive."
            if any(game["rom"].casefold() in r["names"] for r in self.copied):
                note = "A matching ZIP was copied. The original stays in place."
            html.append(f'<p style="color:{COLORS["muted"]}">{escape(note)} Matched by filename only. Contents haven’t been verified.</p>')
        if not raw:
            html.append("<p>" + ("This ZIP already exists and needs no extraction." if archive else
                                 "Check the folder names and required files, then scan again.") + "</p>")
        for part, title in [("folders", "Recognised folder names"), ("details", "Extraction details")]:
            arrow = "▾" if part in self.expanded else "▸"
            html.append(f'<p><a style="color:{COLORS["text"]};text-decoration:none" href="{part}">{arrow} &nbsp;{title}</a></p>')
            if part in self.expanded:
                if part == "folders":
                    text = "  •  ".join(game["folders"])
                else:
                    places = ", ".join("game folder" if f == "." else f for f in game["subfolders"])
                    text = "Look in  " + places + "\nCreates  " + ", ".join(game["outputs"]) + "\n\n" + game["notes"]
                html.append(f'<p style="color:{COLORS["soft"]}">' + escape(text).replace("\n", "<br>") + "</p>")
        self.details.setHtml("".join(html))

    def single_dialog(self):
        key = self.selection
        d = self.detections.get(key, {})
        if not d.get("found"):
            if d.get("archive"):
                self.open_path(Path(d["archive"]).parent)
            return
        game = self.games[key]
        panel = Panel(self, "Extract this game?", "Extract game")
        panel.note(game["title"], "strong")
        panel.path("Save under", Path(self.paths[1]) / "extracted_neogeo_games")
        panel.note("Create " + ", ".join(game["outputs"]) + ". BIOS files are collected automatically.")
        panel.note(BACKUP_NOTE, "muted")
        if panel.exec():
            self.run("one", key)

    def batch_dialog(self):
        panel = Panel(self, "Extract all games?", "Extract all")
        count = self.zip_count()
        panel.note(f"{plural(self.raw_count, 'game')} to extract  ·  {count} existing ZIP{'s' if count != 1 else ''} to copy", "strong")
        panel.path("Save folder", self.paths[1])
        if self.bios_check.isChecked():
            panel.note("BIOS included", "orange")
            panel.note("Collect loose BIOS files and bundled BIOS ZIPs. Update the shared collection in extracted_bios.")
        else:
            panel.note("BIOS excluded", "orange")
            panel.note("Skip loose BIOS files and BIOS ZIPs. Game ZIPs will still be copied and built.")
        panel.note("The app copies ZIPs first from every top-level folder containing neogeo.zip. This can include unrelated ZIPs. List filters don’t apply.")
        panel.note(BACKUP_NOTE, "muted")
        if panel.exec():
            self.run("all")

    def bios_dialog(self):
        options = BiosPanel(self, *self.paths)
        if not options.exec():
            return
        if options.custom.isChecked():
            source, game, master = options.paths
            if not options.master.isChecked():
                master = ""
            confirm = Panel(self, "Rebuild the game BIOS collection?", "Collect BIOS")
            confirm.path("Scan folder", source)
            confirm.path("Game BIOS", game)
            if master:
                confirm.path("Master BIOS", master)
            confirm.note("Existing game BIOS files may be replaced and ZIPs may be removed even if no files match. Back up anything you need first.")
            if confirm.exec():
                self.run("bios", source=source, target=game, master=master)
        else:
            confirm = Panel(self, "Update the shared BIOS collection?", "Collect BIOS")
            confirm.path("Scan folder", self.paths[0])
            confirm.path("Add files to", Path(self.paths[1]) / "extracted_bios")
            confirm.note("Shared ZIPs will be rebuilt when new files are added.")
            if confirm.exec():
                self.run("biosShared")

    def update_bar(self):
        batch = self.action == "all"
        self.progress.setVisible(batch)
        self.open_save.setVisible(not batch)
        if batch:
            counts = [x["status"] for x in self.outcomes.values()]
            self.banner.setText(f"{len(counts)} of {len(self.games)} checked  ·  {counts.count('SUCCESS')} done  ·  "
                                f"{counts.count('FAILED')} failed  ·  {counts.count('NOT FOUND')} without raw files")
            self.progress.setRange(0, len(self.games))
            self.progress.setValue(len(counts))
        else:
            total = self.zip_count()
            extra = "  ·  " + plural(total, "ZIP") + " to copy" if total and self.summary else ""
            self.banner.setText((self.summary or "Checking folders…") + extra)

    def refresh(self):
        ready = not self.action and bool(self.summary)
        self.header.setEnabled(not self.action)
        self.actions.setEnabled(ready)
        self.bios.setEnabled(ready)
        self.all.setEnabled(bool(self.raw_count))
        self.cancel.setVisible(self.action in WRITES)
        self.cancel.setEnabled(not self.cancelling)
        self.open_log.setVisible(bool(self.report))
        self.show_result.setVisible(bool(self.reveal))
        self.update_restart.setEnabled(not self.action)
        self.update_bar()
        self.fill_list()

    def run(self, action, game="", source=None, target=None, master=""):
        if self.action or not all(self.paths) or (not self.summary and action not in ("library", "scan")):
            return
        if action == "one" and not self.detections.get(game, {}).get("found"):
            return
        if action == "all" and not self.raw_count:
            return
        if action == "bios" and (not source or not target):
            return
        self.action = action
        self.update_restart.setEnabled(False)
        self.running_game = game
        self.cancelled = self.cancelling = False
        self.active = None
        self.report = self.reveal = self.completed = ""
        self.pending = b""
        self.log.clear()
        self.status.setText(TITLES[action])
        if action == "library":
            self.games.clear()
        if action in ("scan", "library"):
            self.summary = ""
            self.detections.clear()
            self.archives = []
            self.search.clear()
            self.filter.setCurrentIndex(0)
        if action in ("scan", "library", "collect", "collectDetected", "all"):
            self.outcomes.clear()
            self.copied.clear()
            self.copies.hide()
            self.copies.menu().clear()
        if action == "one":
            self.outcomes.pop(game, None)
        self.refresh()
        args = (["--worker"] if getattr(sys, "frozen", False) else
                ["-E", "-s", "-B", "-u", "-X", "utf8", str(self.root / "desktop.py")])
        args.extend([action, source or self.paths[0], game, target or self.paths[1], master, self.paths[0]])
        if action in WRITES:
            args.extend(["--cancellable", "--cancel-pipe"])
        if action == "all" and not self.bios_check.isChecked():
            args.append("--no-bios")
        process = self.process = QProcess(self)
        process.setWorkingDirectory(str(self.root))
        process.setProcessChannelMode(QProcess.MergedChannels)
        process.readyReadStandardOutput.connect(self.read_worker)
        process.finished.connect(self.finished)
        process.errorOccurred.connect(self.process_error)
        exe = Path(sys.executable)
        if exe.name.casefold() == "pythonw.exe":
            exe = exe.with_name("python.exe")
        process.start(str(exe), args)

    def process_error(self, error):
        if error == QProcess.FailedToStart:
            self.log.appendPlainText(self.process.errorString())
            self.finished(1)

    def read_worker(self, flush=False):
        data = self.pending + bytes(self.process.readAllStandardOutput())
        lines = data.split(b"\n")
        self.pending = b"" if flush else lines.pop()
        text = []
        for raw in lines:
            line = raw.decode("utf-8", "replace").rstrip("\r")
            if line.startswith("@desktop "):
                try:
                    data = json.loads(line[9:])
                except json.JSONDecodeError:
                    text.append(line)
                else:
                    self.event_data(data)
            elif line:
                text.append(line)
        if text:
            self.log.appendPlainText("\n".join(text))

    def event_data(self, data):
        if "game" in data:
            self.games[data["game"]["id"]] = data["game"]
        if "detection" in data:
            d = data["detection"]
            self.detections[d["game_id"]] = d
        if "inventory" in data:
            self.archives = data["inventory"]
        if "detectedInventory" in data:
            self.detected_archives = data["detectedInventory"]
        if "summary" in data:
            self.summary = data["summary"]
        if "copied" in data:
            row = data["copied"]
            self.copied.append(row)
            total = sum(r["count"] for r in self.copied)
            self.copies.menu().addAction(f"{row['title']} ({row['count']})",
                                         lambda: self.open_path(row["folder"]))
            self.copies.setText("✓  " + plural(total, "ZIP") + " copied  ▾")
            self.copies.show()
            self.status.setText("Copied " + row["title"])
        if "started" in data:
            self.active = data["started"]
            self.status.setText("Processing " + self.games.get(self.active, {}).get("title", self.active))
        if "outcome" in data:
            result = data["outcome"]
            self.outcomes[result["game_id"]] = result
            self.active = None
            self.status.setText("Checking next game" if self.action == "all" else "Refreshing library")
        if "completed" in data:
            self.completed = data["completed"]
            self.report = data.get("report")
            self.reveal = data.get("reveal")
            self.status.setText("Refreshing library")
        if data.get("cancelled"):
            self.cancelled = True
        if data.get("cancellable") is False:
            self.cancel.hide()
        if self.cancelling:
            self.status.setText("Cancelling safely…")
        if data.keys() & {"started", "outcome", "copied"}:
            self.update_rows()
            self.update_bar()

    def finished(self, code, reason=QProcess.NormalExit):
        self.read_worker(True)
        self.process.deleteLater()
        self.process = None
        action, self.action = self.action, ""
        if self.active:
            self.outcomes[self.active] = dict(status="CANCELLED" if self.cancelled else "FAILED",
                                              reason="Stopped before saving this game." if self.cancelled else "Check Activity for details.")
            self.active = None
        self.cancelling = False
        if self.quit_after:
            self.close()
            return
        log = self.log.toPlainText()
        warning = None
        preview = False
        if code or reason != QProcess.NormalExit:
            self.status.setText("Couldn’t finish")
            if action != "bios":
                self.summary = ""
            warning = ("Couldn’t finish", (log.splitlines() or ["The worker stopped unexpectedly."])[-1][:500] +
                       ("\n\nCheck your folders and scan again." if not self.summary else ""))
        elif self.cancelled:
            self.status.setText("Cancelled · Completed files kept")
            if action != "bios":
                self.summary = "Scan again to refresh the list of saved ZIPs."
        elif action == "library":
            if self.games:
                self.run("scan")
                return
            warning = ("No game modules found", "Reinstall the app to restore the bundled game modules.")
            self.status.setText(warning[0])
        elif action == "preview":
            preview = True
            self.status.setText("ZIP review complete")
        elif action == "scan":
            self.status.setText("Scan complete")
        else:
            self.status.setText(self.completed or ("Extractor paths" if action == "paths" else
                                                   (log.splitlines() or ["Done"])[-1]))
            if action in ("one", "all"):
                failures = [o for o in self.outcomes.values() if o["status"] == "FAILED"]
                if action == "one" and self.outcomes.get(self.running_game, {}).get("status") != "SUCCESS":
                    warning = ("Couldn’t extract this game", "Check Activity and the game log. Scan again if your files moved.")
                elif action == "all" and failures:
                    warning = ("Extraction failed for " + plural(len(failures), "game"),
                               (failures[0].get("reason") or "") + "\n\nCheck the logs and project_files/backups for earlier results.")
            if not warning and any(t in log for t in ("Warning:", "BIOS collection failed:", "BIOS collection: skipped")):
                warning = ("Check the BIOS results", "Review Activity for BIOS warnings.")
        self.refresh()
        if warning:
            self.message(*warning)
        if preview:
            dialog = ArchivePanel(self, self.paths[0], self.archives, self.detected_archives)
            if dialog.exec():
                self.run("collectDetected" if dialog.scope.currentIndex() else "collect")

    def request_cancel(self):
        if self.action not in WRITES or self.cancelling:
            return
        self.cancelling = True
        self.cancel.setEnabled(False)
        self.status.setText("Cancelling safely…")
        self.process.write(b"C")

    def closeEvent(self, event):
        if not self.action:
            event.accept()
            return
        event.ignore()
        if self.action in WRITES:
            dialog = Panel(self, "Files are still being processed",
                           "Quit when finished" if self.cancelling or self.cancel.isHidden() else "Cancel and Quit")
            dialog.back.setText("Stay open" if self.cancelling else "Keep running")
            dialog.note("Any save in progress will finish before quitting. Completed games and copied ZIPs will stay in the save folder.")
            if not dialog.exec():
                return
        if not self.action:
            event.accept()
            return
        self.quit_after = True
        if self.action in WRITES:
            self.request_cancel()
        else:
            # These actions only inspect files. They never start a write.
            self.process.kill()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    window = Extractor()
    screen = app.primaryScreen().availableGeometry()
    window.resize(min(1050, screen.width() - 24), min(800, screen.height() - 48))
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
