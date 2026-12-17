"""Shared Qt presentation and confirmation panels for the desktop extractor."""
from pathlib import Path
from string import Template

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QPainter, QColor, QFont, QFontMetrics, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog,
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
    QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout,
)

ROOT = Path(__file__).resolve().parent
DARK = dict(
    orange="#ff912f", muted="#abb0bb", green="#55d68c", red="#ff7268",
    text="#f0f1f4", soft="#c3c7ce", window="#11141c", sidebar="#1a1e28", line="#272b35",
    activity="#0c0f16", summary="#30231e", card="#1d212b", card_line="#2d323f", batch="#21252e",
    control="#282c36", control_line="#313642", hover="#353945", hover_line="#494c54",
    pressed="#3d424c", cancel="#ff948b", cancel_bg="#382126", off="#20232c", off_text="#777e8a",
    field="#12151c", menu="#242932", menu_line="#424958", selected="#59402d", archives="#191d26",
    archive_line="#303440", scroll="#414651", track="#4a3a31", row="#41444c", row_hover="#262a35",
    placeholder="#969ca9")
LIGHT = dict(
    orange="#a84600", muted="#596170", green="#14703d", red="#b3261e",
    text="#1b1f29", soft="#3f4654", window="#f7f8fa", sidebar="#eceef2", line="#d5d9e0",
    activity="#eff1f4", summary="#ffecdb", card="#ffffff", card_line="#d5d9e0", batch="#e6e9ee",
    control="#ffffff", control_line="#c3c8d2", hover="#f0f1f4", hover_line="#9aa1ae",
    pressed="#e0e3e9", cancel="#b3261e", cancel_bg="#fde8e6", off="#e9ebef", off_text="#7c8390",
    field="#ffffff", menu="#ffffff", menu_line="#c3c8d2", selected="#ffdcbd", archives="#ffffff",
    archive_line="#e2e5ea", scroll="#b4bac5", track="#f0d3bb", row="#dde1e9", row_hover="#e4e7ed",
    placeholder="#697180")
# The colours in use. theme() updates this so painting code always reads the current set.
COLORS = dict(DARK)
CSS = Template("""
QWidget {color:$text; font-size:13px}
QMainWindow, QDialog, QWidget#page, QWidget#body {background:$window}
QFrame#sidebar {background:$sidebar; border-right:1px solid $line}
QFrame#activity {background:$activity; border-top:1px solid $line}
QFrame#summary {background:$summary}
QFrame#card {background:$card; border:1px solid $card_line; border-radius:14px}
QFrame#batch {background:$batch; border-radius:10px}
QLabel {background:transparent}
QLabel#muted {color:$muted}
QLabel#orange {color:$orange; font-weight:600}
QLabel#heading {font-size:21px; font-weight:700}
QLabel#brand {font-size:19px; font-weight:900; letter-spacing:2px}
QLabel#big {font-size:28px; font-weight:700}
QLabel#strong {font-weight:600}
QPushButton, QComboBox, QLineEdit {background:$control; border:1px solid $control_line;
    padding:6px 11px; border-radius:8px; color:$orange; font-weight:500}
QPushButton:hover,QComboBox:hover {background:$hover; border-color:$hover_line}
QPushButton:pressed {background:$pressed}
QPushButton#primary {background:#ff902e; color:#11141c; font-weight:700; border:none;
    border-radius:16px; padding:9px 15px}
QPushButton#primary:hover {background:#ffa550}
QPushButton#cancel {color:$cancel; background:$cancel_bg}
QPushButton#copy {font-size:12px; padding:3px 11px}
QPushButton:disabled,QPushButton#primary:disabled,QCheckBox:disabled,QComboBox:disabled {
    background:$off; color:$off_text; border-color:$line}
QLineEdit {background:$field; color:$text; font-weight:400; selection-background-color:$selected;
    selection-color:$text}
QLineEdit:focus, QPushButton:focus, QComboBox:focus {border-color:$orange}
QPushButton::menu-indicator {width:0}
QComboBox {padding-right:18px}
QComboBox::drop-down {border:0; width:20px}
QMenu, QComboBox QAbstractItemView {background:$menu; color:$text; border:1px solid $menu_line;
    padding:5px; border-radius:6px; selection-background-color:$selected; selection-color:$text}
QMenu::item {padding:6px 16px}
QMenu::item:selected {background:$selected; border-radius:4px}
QMenu::separator {height:1px; background:$menu_line; margin:4px}
QListWidget, QTextBrowser, QPlainTextEdit {background:transparent; border:0;
    selection-background-color:$selected; selection-color:$text}
QListWidget#archives {background:$archives; border-radius:8px}
QListWidget#archives::item {padding:8px; border-bottom:1px solid $archive_line}
QScrollBar:vertical {background:transparent; width:8px}
QScrollBar::handle:vertical {background:$scroll; min-height:28px; border-radius:4px}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {background:transparent}
QProgressBar {background:$track; border:none; border-radius:4px; max-height:8px}
QProgressBar::chunk {background:#ff912f; border-radius:4px}
QCheckBox {spacing:6px}
QToolTip {color:$text; background:$menu; padding:5px; border:1px solid $menu_line}
""")


def theme(app, mode="system"):
    """Apply "light", "dark" or "system". Light is used when the desktop states no preference."""
    dark = mode == "dark" or (mode == "system" and
                              app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    COLORS.update(DARK if dark else LIGHT)
    app.setStyle("Fusion")
    palette = QPalette()
    for key, value in dict(Window="window", WindowText="text", Button="control",
                           ButtonText="text", Text="text", Base="field",
                           PlaceholderText="placeholder", Highlight="selected",
                           HighlightedText="text", Link="orange").items():
        palette.setColor(getattr(QPalette.ColorRole, key), QColor(COLORS[value]))
    app.setPalette(palette)
    app.setStyleSheet(CSS.substitute(COLORS))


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


class DropDown(QComboBox):
    """Draw the arrow here because styling the drop-down button removes Qt's own."""
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(COLORS["orange" if self.isEnabled() else "off_text"]), 1.6)
        painter.setPen(pen)
        x, y = self.width() - 14, self.height() // 2
        painter.drawPolyline([QPoint(x - 4, y - 2), QPoint(x, y + 2), QPoint(x + 4, y - 2)])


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
            color = COLORS["row" if option.state & QStyle.State_Selected else "row_hover"]
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(rect, 7, 7)
        title, rom, archive, state, color = index.data(Qt.UserRole)
        area = rect.adjusted(9, 4, -9, -4)
        font = QFont(option.font)
        font.setPixelSize(13)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(COLORS["text"]))
        text = QFontMetrics(font).elidedText(title, Qt.ElideRight, area.width())
        painter.drawText(area, Qt.AlignLeft | Qt.AlignTop, text)
        font.setPixelSize(11)
        painter.setFont(font)
        row = QRect(area.x(), area.bottom() - 21, area.width(), 20)
        painter.setPen(QColor(COLORS[color]))
        painter.drawText(row, Qt.AlignRight | Qt.AlignVCenter, state)
        row.setRight(row.right() - QFontMetrics(font).horizontalAdvance(state) - 4)
        painter.setPen(QColor(COLORS["muted"]))
        painter.drawText(row, Qt.AlignLeft | Qt.AlignVCenter, rom)
        if archive:
            row.setLeft(row.left() + QFontMetrics(font).horizontalAdvance(rom) + 9)
            painter.setPen(QColor(COLORS["orange"]))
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
        self.scope = DropDown()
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
            item.setForeground(QColor(COLORS["orange" if dest else "muted"]))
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
