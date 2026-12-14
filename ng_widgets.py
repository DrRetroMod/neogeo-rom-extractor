"""Shared Qt presentation and confirmation panels for the desktop extractor."""
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QRect
from PySide6.QtGui import QPainter, QColor, QFont, QFontMetrics, QPalette, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog,
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
    QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout,
)

ROOT = Path(__file__).resolve().parent
ORANGE = "#ff912f"
MUTED = "#abb0bb"
GREEN = "#55d68c"
RED = "#ff7268"
CSS = """
QWidget {color:#f0f1f4; font-size:13px}
QMainWindow, QDialog, QWidget#page, QWidget#body {background:#11141c}
QFrame#sidebar {background:#1a1e28; border-right:1px solid #272b35}
QFrame#activity {background:#0c0f16; border-top:1px solid #242833}
QFrame#summary {background:#30231e}
QFrame#card {background:#1d212b; border:1px solid #2d323f; border-radius:14px}
QFrame#batch {background:#21252e; border-radius:10px}
QLabel {background:transparent}
QLabel#muted {color:#acb1bb}
QLabel#orange {color:#ff963e; font-weight:600}
QLabel#heading {font-size:21px; font-weight:700}
QLabel#brand {font-size:19px; font-weight:900; letter-spacing:2px}
QLabel#big {font-size:28px; font-weight:700}
QLabel#strong {font-weight:600}
QPushButton, QComboBox, QLineEdit {background:#282c36; border:1px solid #313642;
    padding:6px 11px; border-radius:8px; color:#ff993e; font-weight:500}
QPushButton:hover,QComboBox:hover {background:#353945; border-color:#494c54}
QPushButton:pressed {background:#3d424c}
QPushButton#primary {background:#ff902e; color:#11141c; font-weight:700; border:none;
    border-radius:16px; padding:9px 15px}
QPushButton#primary:hover {background:#ffa550}
QPushButton#cancel {color:#ff948b; background:#382126}
QPushButton#copy {font-size:12px; padding:3px 11px}
QPushButton:disabled,QPushButton#primary:disabled,QCheckBox:disabled,QComboBox:disabled {
    background:#20232c; color:#777e8a; border-color:#272b34}
QLineEdit {background:#12151c; color:#eeeeef; font-weight:400; selection-background-color:#784328}
QLineEdit:focus, QPushButton:focus, QComboBox:focus {border-color:#ff9434}
QPushButton::menu-indicator {width:0}
QComboBox {padding-right:18px}
QMenu, QComboBox QAbstractItemView {background:#242932; color:#eee; border:1px solid #424958;
    padding:5px; border-radius:6px; selection-background-color:#4a3b33}
QMenu::item {padding:6px 16px}
QMenu::item:selected {background:#59402d; border-radius:4px}
QMenu::separator {height:1px; background:#414650; margin:4px}
QListWidget, QTextBrowser, QPlainTextEdit {background:transparent; border:0; selection-background-color:#563e2c}
QListWidget#archives {background:#191d26; border-radius:8px}
QListWidget#archives::item {padding:8px; border-bottom:1px solid #303440}
QScrollBar:vertical {background:transparent; width:8px}
QScrollBar::handle:vertical {background:#414651; min-height:28px; border-radius:4px}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {background:transparent}
QProgressBar {background:#4a3a31; border:none; border-radius:4px; max-height:8px}
QProgressBar::chunk {background:#ff912f; border-radius:4px}
QCheckBox {spacing:6px}
QToolTip {color:#f9fafb; background:#252a33; padding:5px; border:1px solid #4a505e}
"""


def theme(app):
    app.setStyle("Fusion")
    palette = QPalette()
    for key, value in dict(Window="#11141c", WindowText="#eeeeef", Button="#2b2f38",
                           ButtonText="#efeff2", Text="#eeeeef", Base="#161922",
                           PlaceholderText="#969ca9", Highlight=ORANGE,
                           HighlightedText="#11141c", Link=ORANGE).items():
        palette.setColor(getattr(QPalette.ColorRole, key), QColor(value))
    app.setPalette(palette)
    app.setStyleSheet(CSS)


def box(name="", horizontal=False, margin=0, gap=10):
    frame = QFrame()
    frame.setObjectName(name)
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(frame)
    layout.setContentsMargins(*((margin,) * 4 if isinstance(margin, int) else margin))
    layout.setSpacing(gap)
    return frame, layout


def label(text="", name="", wrap=False):
    item = QLabel()
    item.setTextFormat(Qt.PlainText)
    item.setText(text)
    item.setObjectName(name)
    item.setWordWrap(wrap)
    return item


def button(text, slot=None, name=""):
    item = QPushButton(text)
    item.setObjectName(name)
    item.setCursor(Qt.PointingHandCursor)
    item.setAutoDefault(False)
    if slot:
        item.clicked.connect(slot)
    return item


def logo(size):
    item = label()
    item.setFixedSize(size, size)
    image = QPixmap(str(ROOT / "NG-Extract.png"))
    item.setPixmap(image.scaled(size * 2, size * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    item.setScaledContents(True)
    return item


class PathLabel(QLabel):
    """Keep both ends of long file paths visible without stretching the window."""
    def __init__(self, path=""):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(65)
        self.set_path(path)

    def set_path(self, path):
        self.path = str(path)
        self.setToolTip(self.path)
        self.setText(self.fontMetrics().elidedText(self.path, Qt.ElideMiddle, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.set_path(self.path)


def choose_folder(parent, current, title, save=False):
    options = QFileDialog.ShowDirsOnly
    if not save:
        options |= QFileDialog.ReadOnly
    return QFileDialog.getExistingDirectory(parent, title, current, options)


class GameRow(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(180, 58)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect.adjusted(0, 1, -2, -1)
        if option.state & (QStyle.State_Selected | QStyle.State_MouseOver):
            color = "#41444c" if option.state & QStyle.State_Selected else "#262a35"
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(rect, 7, 7)
        title, rom, archive, state, color = index.data(Qt.UserRole)
        area = rect.adjusted(9, 4, -9, -4)
        font = QFont(option.font)
        font.setPixelSize(13)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#eef0f5"))
        text = QFontMetrics(font).elidedText(title, Qt.ElideRight, area.width())
        painter.drawText(area, Qt.AlignLeft | Qt.AlignTop, text)
        font.setPixelSize(11)
        painter.setFont(font)
        row = QRect(area.x(), area.bottom() - 21, area.width(), 20)
        painter.setPen(QColor(color))
        painter.drawText(row, Qt.AlignRight | Qt.AlignVCenter, state)
        row.setRight(row.right() - QFontMetrics(font).horizontalAdvance(state) - 4)
        painter.setPen(QColor(MUTED))
        painter.drawText(row, Qt.AlignLeft | Qt.AlignVCenter, rom)
        if archive:
            row.setLeft(row.left() + QFontMetrics(font).horizontalAdvance(rom) + 9)
            painter.setPen(QColor(ORANGE))
            painter.drawText(row, Qt.AlignLeft | Qt.AlignVCenter, "Existing ZIP")
        painter.restore()


class Panel(QDialog):
    def __init__(self, parent, title, accept_text, width=520):
        super().__init__(parent)
        self.setWindowTitle("Neo Geo Extractor")
        self.setFixedWidth(width)
        self.main = QVBoxLayout(self)
        self.main.setContentsMargins(24, 22, 24, 22)
        self.main.setSpacing(15)
        self.main.addWidget(label(title, "heading"))
        self.content = QVBoxLayout()
        self.content.setSpacing(12)
        self.main.addLayout(self.content)
        actions = QHBoxLayout()
        self.footer = label("", "muted")
        actions.addWidget(self.footer, 1)
        self.back = button("Cancel", self.reject)
        self.ok = button(accept_text, self.accept, "primary")
        actions.addWidget(self.back)
        actions.addWidget(self.ok)
        self.main.addLayout(actions)
        self.back.setDefault(True)
        self.back.setFocus()

    def note(self, text, name=""):
        self.content.addWidget(label(text, name, True))

    def path(self, title, path):
        row = QHBoxLayout()
        key = label(title, "muted")
        key.setMinimumWidth(105)
        row.addWidget(key)
        row.addWidget(PathLabel(path), 1)
        self.content.addLayout(row)


class ArchivePanel(Panel):
    def __init__(self, parent, source, inventory, detected):
        super().__init__(parent, "Copy existing ZIPs", "Copy all eligible ZIPs", 665)
        self.rows = [inventory, detected]
        self.note("Copy ZIPs that came with your games without rebuilding ROMs. Extract all already copies ZIPs from top-level folders.")
        self.scope = QComboBox()
        self.scope.addItems(["Top-level folders", "Detected games only"])
        self.content.addWidget(self.scope)
        self.explain = label("", "", True)
        self.content.addWidget(self.explain)
        self.note("The originals stay in place. Matching output folders are backed up. BIOS files are processed and game ZIPs are copied without verifying their contents.", "muted")
        self.path("Games folder", source)
        self.list = QListWidget()
        self.list.setObjectName("archives")
        self.list.setMinimumHeight(190)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setSelectionMode(QAbstractItemView.NoSelection)
        self.content.addWidget(self.list, 1)
        self.scope.currentIndexChanged.connect(self.populate)
        self.populate()

    def populate(self):
        mode = self.scope.currentIndex()
        self.explain.setText(("Check each folder directly inside your games folder." if not mode else
                              "Check detected game folders, including nested ones.") +
                             " Every ZIP in a folder containing neogeo.zip will be copied, including unrelated files. Search filters don’t apply.")
        rows = self.rows[mode]
        self.list.clear()
        count = 0
        for row in rows:
            dest = row["destination"]
            count += bool(dest)
            title = ("Copy" if dest else "Skipped") + "  ·  " + row["kind"]
            text = title + "\n" + row["path"] + "\n" + ("→ " + dest if dest else row["reason"])
            item = QListWidgetItem(text, self.list)
            item.setForeground(QColor(ORANGE if dest else MUTED))
            item.setToolTip(text)
        if not rows:
            self.list.addItem("No eligible folders or recognised ROM ZIPs found.")
        self.ok.setEnabled(bool(count))
        self.footer.setText(f"{count} to copy  ·  {len(rows) - count} skipped")


class BiosPanel(Panel):
    def __init__(self, parent, source, output):
        super().__init__(parent, "Collect loose BIOS files", "Collect BIOS…", 590)
        self.note("Find loose BIOS files in your games and their subfolders. Use Copy ZIPs for a bundled neogeo.zip.")
        self.defaults, layout = box()
        self.content.addWidget(self.defaults)
        self.paths = [source, "", str(Path(output) / "extracted_bios")]
        for title, path in [("Games folder", source), ("Save folder", output)]:
            row = QHBoxLayout()
            key = label(title, "muted")
            key.setMinimumWidth(105)
            row.addWidget(key)
            row.addWidget(PathLabel(path), 1)
            layout.addLayout(row)
        layout.addWidget(label("New files go into extracted_bios in your save folder. Existing files with conflicting names are kept.", "muted", True))
        self.custom = QCheckBox("Use custom folders for this collection")
        self.content.addWidget(self.custom)
        self.extra, layout = box()
        self.content.addWidget(self.extra)
        self.master = QCheckBox("Also update the master BIOS collection")
        self.rows = []
        for n, title in enumerate(["Scan folder", "Game BIOS", "Master BIOS"]):
            if n == 2:
                layout.addWidget(self.master)
            frame, row = box(horizontal=True)
            key = label(title, "muted")
            key.setMinimumWidth(100)
            row.addWidget(key)
            path = PathLabel(self.paths[n] or "Choose a folder")
            row.addWidget(path, 1)
            row.addWidget(button("Choose…", lambda checked=False, i=n: self.browse(i)))
            layout.addWidget(frame)
            self.rows.append((frame, path))
        layout.addWidget(label("Choose a dedicated game BIOS folder. Existing BIOS ZIPs there may be replaced or removed.", "muted", True))
        self.master.toggled.connect(self.refresh)
        self.custom.toggled.connect(self.refresh)
        self.refresh()

    def browse(self, index):
        path = choose_folder(self, self.paths[index] or str(Path(self.paths[2]).parent),
                             "Choose BIOS folder", index != 0)
        if path:
            self.paths[index] = path
            self.rows[index][1].set_path(path)
            self.refresh()

    def refresh(self):
        custom = self.custom.isChecked()
        self.defaults.setVisible(not custom)
        self.extra.setVisible(custom)
        self.rows[2][0].setVisible(self.master.isChecked())
        self.ok.setEnabled(not custom or bool(self.paths[1]))
        self.adjustSize()
