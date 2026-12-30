"""A searchable, keyboard-friendly transcript editor for ShortsKit Studio."""

from html import escape

from PySide6.QtCore import QAbstractTableModel, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTabBar,
    QTableView,
)

from shortskit import ShortsError

from . import theme, transcript
from .app import combo, label, layout, panel, row, spin
from .model import MAX, require

HINTS = {
    "Replace matches": "Use the search above. Spaces in the replacement split the original word into equal intervals.",
    "Rewrite span": "Select consecutive words. Type one word to join them, or a new phrase to redistribute their time.",
    "Uppercase": "Capitalize all letters in the selected words.",
    "Lowercase": "Convert every letter in the selection to lowercase, including proper names.",
    "Trim punctuation": "Remove trailing periods, commas, ellipses, colons, semicolons and question or exclamation marks.",
    "Add emphasis": "Mark selected words for the caption accent color.",
    "Clear emphasis": "Remove emphasis from selected words.",
    "Shift by": "Move captions together. Use a negative value to move earlier. Other tracks stay put.",
    "Fit span to": "Set total duration from the first start, scaling the selected words and their gaps together.",
    "Even spacing": "Space consecutive captions equally between the first start and the last end. This fills pauses.",
    "Bridge gaps up to": "Extend each selected word to the next word if the gap is within your limit.",
    "Extend toward": "Give short words more time without running over the next word or project end.",
    "Cap holds at": "Shorten long holds to this duration. Following words stay in place.",
    transcript.GLOSSARY: "Paste one word = correction per line. Matches ignore case and keep surrounding punctuation.",
}


def timestamp(ms):
    return f"{ms // 60000:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def describe(cue):
    return f"{timestamp(cue.start)} – {timestamp(cue.end)}   {'★ ' if cue.emphasis else ''}{cue.text}"


class Rows(QAbstractTableModel):
    """Keep sorting fixed to the timeline and fetch only the cells Qt needs."""

    headers = ("#", "Start", "Hold", "Word", "Hints", "After preview")

    def __init__(self, edit, colors):
        super().__init__()
        self.words = edit.words
        self.labels = [transcript.flags(self.words, i) for i in range(len(self.words))]
        self.indexes = []
        self.revision = None
        self.accent = QColor(colors["accent_text"])
        self.secondary = QColor(colors["muted"])

    def rowCount(self, parent=None):
        return 0 if parent and parent.isValid() else len(self.indexes)

    def columnCount(self, parent=None):
        return 0 if parent and parent.isValid() else len(self.headers)

    def headerData(self, column, orientation, role):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.headers[column]
        return None

    def data(self, index, role):
        if not index.isValid():
            return None
        col = index.column()
        i = self.indexes[index.row()]
        w = self.words[i]
        if role == Qt.ForegroundRole:
            if col == 5 or (col == 3 and w.emphasis):
                return self.accent
            return None if col == 3 else self.secondary
        if role not in (Qt.DisplayRole, Qt.ToolTipRole):
            return None
        change = self.revision.changes.get(i) if self.revision else None
        if role == Qt.ToolTipRole:
            detail = describe(w)
            if change is not None:
                detail += "   →   " + ("   /   ".join(map(describe, change)) or "Joined")
            return "<p>" + escape(detail[:1200]) + "</p>"
        if col < 5:
            return (
                str(i + 1),
                timestamp(w.start),
                f"{w.end - w.start} ms",
                w.text,
                " · ".join(self.labels[i]),
            )[col]
        if change is None:
            return ""
        if not change:
            return "Joined to first row"
        if (
            len(change) == 1
            and w.text == change[0].text
            and (w.start, w.end) != (change[0].start, change[0].end)
        ):
            return f"{timestamp(change[0].start)}   {change[0].end - change[0].start} ms"
        return " ".join(("★ " if c.emphasis else "") + c.text for c in change)

    def set_preview(self, revision):
        self.revision = revision
        if self.indexes:
            self.dataChanged.emit(self.index(0, 5), self.index(len(self.indexes) - 1, 5))


class Transcript(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.edit = window.edit
        self.setWindowTitle("Transcript  ·  ShortsKit Studio")
        self.setObjectName("workspace")
        self.resize(1000, 680)
        c = window.colors
        self.setStyleSheet(
            theme.sheet(c)
            + """
            QHeaderView::section {{background:{field}; color:{muted}; font-weight:bold;
              font-size:12px; padding:7px; border:0;}}
            QTableView::item {{padding:0 6px; border-bottom:1px solid {line};}}
            QTableView::item:hover {{background:{field};}}
        """.format(**c)
        )
        root = layout(True, 14, 12)
        self.setLayout(root)
        logo = label("")
        logo.setPixmap(theme.mark(32))
        self.count = label("", "readout")
        row(
            root,
            logo,
            label("Transcript", "brand"),
            label("   /   WORDS & TIMING", "section"),
            None,
            self.count,
            self.button("Close", self.reject, "ghost"),
        )
        browser = layout(True, 12, 8)
        root.addWidget(panel(browser), 1)
        self.find = QLineEdit()
        self.find.setClearButtonEnabled(True)
        self.find.setMaxLength(200)
        self.find.setPlaceholderText("Find a word or fragment")
        self.case = QCheckBox("Match case")
        self.whole = QCheckBox("Whole word")
        self.filter = combo(["All words", *transcript.FLAGS])
        self.filter.setToolTip(
            "Flash under 120 ms · Dense over 25 letters/s (4+ letters) · Long hold over 1.5 s · After pause of 650 ms or more"
        )
        self.all_button = self.button("Select all shown", self.select_all, "director")
        row(browser, self.find, self.case, self.whole, self.filter, self.all_button)
        self.model = Rows(self.edit, c)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAccessibleName("Timed words and proposed changes")
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setHighlightSections(False)
        for col, width in enumerate([58, 104, 98, 170, 180]):
            header.resizeSection(col, width)
        header.setStretchLastSection(True)
        header.resizeSection(5, 142)
        self.table.setMinimumHeight(120)
        browser.addWidget(self.table, 1)
        self.detail = label("")
        self.detail.setWordWrap(False)
        self.detail.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.jump_button = self.button("Go to word", self.jump)
        self.copy_button = self.button("Copy text", self.copy)
        row(browser, self.detail, self.copy_button, self.jump_button).setStretch(0, 1)
        edit_box = layout(True, 12, 7)
        root.addWidget(panel(edit_box))
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        for name in ("Text", "Timing", "Glossary"):
            self.tabs.addTab(name)
        self.sync = QCheckBox("Update script with caption text")
        self.sync.setChecked(
            not self.edit.script
            or self.edit.script == " ".join(w.text for w in self.edit.words)
        )
        self.sync.setToolTip(
            "With text edits, replace the entire script with space-separated caption text. Clear to protect a separate draft."
        )
        row(edit_box, self.tabs, None, self.sync)
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        edit_box.addWidget(self.stack)
        self.mode = combo(list(transcript.TEXT))
        self.value = QLineEdit()
        self.value.setMaxLength(20000)
        self.time_mode = combo(list(transcript.TIMING))
        self.ms = spin(-MAX, MAX, " ms")
        self.ms.setValue(100)
        self.ms.setSingleStep(10)
        self.rules = QPlainTextEdit()
        self.rules.setFixedHeight(64)
        self.rules.setPlaceholderText("shortskit = ShortsKit\nnyc = New York City")
        for action, field in [
            (self.mode, self.value),
            (self.time_mode, self.ms),
            (None, self.rules),
        ]:
            page = layout()
            if action:
                page.addWidget(action)
            page.addWidget(field, 1)
            self.stack.addWidget(panel(page))
        self.hint = label("")
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(32)
        edit_box.addWidget(self.hint)
        self.status = label("", "readout")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(36)
        self.preview_button = self.button("Preview edits", self.preview, "director")
        self.apply_button = self.button("Apply", self.apply, "primary")
        row(root, self.status, self.preview_button, self.apply_button).setStretch(0, 1)
        self.table.selectionModel().selectionChanged.connect(self.invalidate)
        self.table.selectionModel().currentChanged.connect(self.details)
        self.table.doubleClicked.connect(self.jump)
        self.find.textChanged.connect(self.search)
        self.find.returnPressed.connect(self.focus_result)
        self.filter.currentIndexChanged.connect(self.search)
        for box in (self.whole, self.case):
            box.toggled.connect(self.search)
        for widget in (self.value, self.rules):
            widget.textChanged.connect(self.invalidate)
        self.ms.valueChanged.connect(self.invalidate)
        self.sync.toggled.connect(self.invalidate)
        for control in (self.mode, self.time_mode):
            control.currentIndexChanged.connect(self.options)
        self.tabs.currentChanged.connect(self.options)
        self.shortcut = QShortcut(QKeySequence.Find, self)
        self.shortcut.activated.connect(self.focus_find)
        self.options()
        self.search()
        self.focus_find()

    def button(self, text, action, kind=""):
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.setCursor(Qt.PointingHandCursor)
        button.setObjectName(kind)
        button.clicked.connect(lambda: action())
        return button

    def focus_find(self):
        self.find.setFocus()
        self.find.selectAll()

    def focus_result(self):
        if self.model.indexes:
            self.table.setFocus()

    def select_all(self):
        self.table.selectAll()
        self.table.setFocus()

    def action(self):
        return (self.mode.currentText(), self.time_mode.currentText(), transcript.GLOSSARY)[
            self.tabs.currentIndex()
        ]

    def options(self):
        action = self.action()
        self.hint.setText(HINTS[action])
        self.stack.setCurrentIndex(self.tabs.currentIndex())
        self.value.setVisible(action in transcript.TEXT[:2])
        self.value.setPlaceholderText(
            "New word or phrase" if action == "Rewrite span" else "Replace with"
        )
        self.ms.setVisible(action != "Even spacing")
        self.ms.setMinimum(-MAX if action == "Shift by" else 1)
        self.sync.setVisible(action in (*transcript.TEXT[:5], transcript.GLOSSARY))
        self.invalidate()

    def criteria(self):
        return {
            "term": self.find.text(),
            "case": self.case.isChecked(),
            "whole": self.whole.isChecked(),
        }

    def search(self):
        error = ""
        try:
            self.visible_rows = transcript.matches(
                self.edit.words,
                self.model.labels,
                **self.criteria(),
                flag=self.filter.currentText() if self.filter.currentIndex() else "",
            )
        except ShortsError as exc:
            self.visible_rows = []
            error = str(exc)
        self.model.beginResetModel()
        self.model.indexes = self.visible_rows
        self.model.endResetModel()
        if self.visible_rows:
            anchor = (
                self.win.selection[1]
                if self.win.selection and self.win.selection[0] == "words"
                else None
            )
            target = next((j for j, i in enumerate(self.visible_rows) if i == anchor), None)
            if target is None:
                target = next(
                    (
                        j
                        for j, i in enumerate(self.visible_rows)
                        if self.edit.words[i].end > self.win.position
                    ),
                    0,
                )
            self.table.selectRow(target)
        self.all_button.setEnabled(bool(self.visible_rows))
        self.invalidate()
        if not self.visible_rows:
            self.status.setText(error or "No matching captions. Try another search or filter.")

    def selected(self):
        return sorted(
            self.model.indexes[idx.row()] for idx in self.table.selectionModel().selectedRows()
        )

    def current(self):
        idx = self.table.currentIndex()
        if idx.isValid() and idx.row() < len(self.model.indexes):
            return self.model.indexes[idx.row()]
        return None

    def details(self):
        i = self.current()
        self.jump_button.setEnabled(i is not None)
        if i is None:
            self.detail.clear()
            return
        text = describe(self.edit.words[i])
        rev = self.model.revision
        if rev and i in rev.changes:
            text += "   →   " + ("   /   ".join(map(describe, rev.changes[i])) or "Joined")
        self.detail.setText(text)
        self.detail.setToolTip("<p>" + escape(text[:1200]) + "</p>")

    def invalidate(self):
        if self.model.revision:
            self.model.set_preview(None)
        n = len(self.selected())
        self.count.setText(f"{len(self.model.indexes)} shown   /   {n} selected")
        self.copy_button.setEnabled(bool(n))
        self.preview_button.setEnabled(bool(n))
        self.apply_button.setEnabled(False)
        self.status.setText(
            "Shift-click for a range. Double-click a row to return to the timeline."
        )
        self.details()

    def copy(self):
        QApplication.clipboard().setText(
            " ".join(self.edit.words[i].text for i in self.selected())
        )
        self.status.setText("Copied the selected caption text.")

    def preview(self):
        try:
            candidate = transcript.preview(
                self.edit,
                self.selected(),
                self.action(),
                **self.criteria(),
                value=self.rules.toPlainText()
                if self.action() == transcript.GLOSSARY
                else self.value.text(),
                ms=self.ms.value(),
                sync=self.sync.isChecked(),
            )
        except ShortsError as exc:
            self.status.setText(str(exc))
            return
        self.model.set_preview(candidate)
        self.details()
        summary = f"Rows changed  {len(candidate.changes)}   ·   Words after  {len(candidate.edit.words)}"
        if candidate.edit.script != self.edit.script:
            summary += "   ·   Replaces script"
        self.status.setText(summary)
        self.apply_button.setEnabled(True)

    def go(self, i):
        self.win.select("words", i)
        self.win.seek(self.win.edit.words[i].start)
        self.win.scroll.ensureVisible(self.win.timeline.x(self.win.position), 0, 40, 0)
        self.accept()

    def jump(self):
        if self.current() is not None:
            self.go(self.current())

    def apply(self):
        candidate = self.model.revision
        if not candidate:
            return
        if self.win.edit is not self.edit:
            self.status.setText("The project changed. Reopen Transcript to start again.")
            return
        i = min(candidate.changes)
        self.win.commit(candidate.edit, ("words", i))
        if self.win.edit is candidate.edit:
            self.go(i)


def open_transcript(window):
    require(not window.locked, "Wait for the current task to finish.")
    require(
        window.edit.words, "Add timed captions from the Script tab or import captions first."
    )
    window.pause()
    dialog = Transcript(window)
    dialog.exec()
    dialog.deleteLater()
