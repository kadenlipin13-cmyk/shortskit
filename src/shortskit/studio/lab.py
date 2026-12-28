"""Remix Lab — select words, try openings, and export a set of cuts."""

from pathlib import Path
from threading import Event

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QWidget,
)

from . import remix, theme
from .app import label, layout, panel, row, spin
from .cuts import splice, without
from .delivery import deliver
from .model import require, timecode


class Strip(QWidget):
    """The colored phrase ranges double as hit targets for selecting whole phrases."""

    def __init__(self, lab):
        super().__init__()
        self.lab = lab
        self.setFixedHeight(42)
        self.setToolTip("Click a block to select the entire phrase")
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        lab = self.lab
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        scale = self.width() / max(lab.edit.duration, 1)
        for i, (a, b) in enumerate(lab.spans):
            selected = lab.span and a < lab.span[1] and b > lab.span[0]
            color = lab.win.colors["accent"] if selected else ("#9D93F9", "#73CECA")[i % 2]
            p.setBrush(QColor(color))
            rect = QRectF(a * scale, 0, max(1, (b - a) * scale - 2), 40)
            p.drawRoundedRect(rect, 5, 5)
            if rect.width() > 44:
                p.setPen(QColor("#171824"))
                p.drawText(
                    rect,
                    Qt.AlignCenter,
                    f"{i + 1:02}   ·   {(b - a) / 1000:.2f}s"
                    if rect.width() >= 105
                    else str(i + 1),
                )
                p.setPen(Qt.NoPen)
        p.end()

    def mousePressEvent(self, event):
        t = event.position().x() * self.lab.edit.duration / max(1, self.width())
        for a, b in self.lab.spans:
            if a <= t < b:
                self.lab.select_range(a, b)
                return


class RemixLab(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.edit = win.edit
        self.spans = list(remix.phrases(self.edit))
        self.span = None
        self.setWindowTitle("Remix Lab  ·  ShortsKit Studio")
        self.setObjectName("workspace")
        self.resize(922, 575)
        self.setStyleSheet(theme.sheet(win.colors))
        root = layout(True, 16, 12)
        self.setLayout(root)
        button = win.button
        logo = label("")
        logo.setPixmap(theme.mark(32))
        row(
            root,
            logo,
            label("Remix Lab", "brand"),
            None,
            label(
                f"{len(self.edit.words)} words    /    {len(self.spans)} phrases    /    {timecode(self.edit.duration)}",
                "readout",
            ),
            button("Done", self.accept, name="ghost"),
        )
        columns = layout(False, 0, 12)
        root.addLayout(columns, 1)
        left = layout(True, 16, 10)
        right = layout(True, 16, 10)
        columns.addWidget(panel(left), 3)
        columns.addWidget(panel(right), 2)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a word")
        self.search.returnPressed.connect(self.find)
        self.search.setMaximumWidth(180)
        row(left, label("TRANSCRIPT", "section"), None, self.search, button("Next", self.find))
        self.strip = Strip(self)
        left.addWidget(self.strip)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setPlaceholderText(
            "Add captions in Studio with Script, Transcribe or File › Import captions."
        )
        self.text.setStyleSheet("QPlainTextEdit {font-size:18px; padding:12px;}")
        self.text.setMinimumHeight(92)
        self.indices = []
        starts = {a for a, _ in self.spans}
        cursor = self.text.textCursor()
        boundary = iter(sorted(starts))
        next_start = next(boundary, None)
        cursor.beginEditBlock()
        for i, word in enumerate(self.edit.words):
            new_line = next_start is not None and word.start >= next_start
            if new_line:
                next_start = next(boundary, None)
            if i:
                cursor.insertText("\n" if new_line else " ")
            start = cursor.position()
            cursor.insertText(word.text)
            self.indices.append((start, cursor.position()))
        cursor.endEditBlock()
        self.text.moveCursor(QTextCursor.Start)
        self.text.selectionChanged.connect(self.selected)
        left.addWidget(self.text, 1)
        self.readout = label("", "readout")
        left.addWidget(self.readout)
        self.actions = [
            button(
                "Extract",
                lambda: self.apply(splice(self.edit, [self.span])),
                tip="Keep only the selected excerpt",
            ),
            button(
                "Remove",
                lambda: self.apply(without(self.edit, [self.span])),
                tip="Close the gap on every track",
            ),
            button(
                "Lead with",
                lambda: self.apply(remix.lead(self.edit, self.span)),
                tip="Move to the beginning",
            ),
            button(
                "Teaser",
                lambda: self.apply(remix.lead(self.edit, self.span, repeat=True)),
                tip="Copy to the beginning, keeping the original",
            ),
            button("Seek", self.jump, tip="Go to the first selected word in Studio"),
        ]
        row(left, *self.actions)
        left.addSpacing(3)
        left.addWidget(label("TIME BUDGET    /    Selected phrases stay in the cut", "section"))
        self.target = spin(0.05, 600, " s", True)
        self.target.setValue(min(30, max(0.1, self.edit.duration / 1500)))
        self.fit_button = button(
            "Fit phrases",
            lambda: self.apply(
                remix.fit(self.edit, round(1000 * self.target.value()), self.span)
            ),
        )
        row(left, label("Target length"), None, self.target, self.fit_button)
        self.gap = spin(0, 10000, " ms")
        self.gap.setValue(250)
        row(
            left,
            label("Max caption gap"),
            None,
            self.gap,
            button(
                "Cut gaps",
                lambda: self.apply(remix.tighten(self.edit, self.gap.value())),
                tip="Ripple all tracks. Uncaptioned audio will also be cut.",
            ),
        )
        self.count = label("", "section")
        right.addWidget(self.count)
        self.name = QLineEdit()
        self.name.setMaxLength(50)
        self.name.setPlaceholderText("Name this cut")
        self.name.returnPressed.connect(lambda: win.guard(self.capture))
        self.save_btn = button("Keep cut", self.capture)
        row(right, self.name, self.save_btn)
        self.generate = button(
            "Generate alternate openings",
            self.generate_hooks,
            tip="Rank phrases by emphasis, vocabulary and questions. Save up to three new cuts.",
        )
        right.addWidget(self.generate)
        self.versions = QComboBox()
        self.versions.setMinimumContentsLength(12)
        self.versions.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.versions.currentIndexChanged.connect(self.describe)
        right.addWidget(self.versions)
        self.stats = label("", "readout")
        self.sample = label("")
        self.sample.setWordWrap(True)
        self.sample.setFixedHeight(42)
        right.addWidget(self.stats)
        right.addWidget(self.sample)
        self.open_btn = button("Edit copy", self.restore)
        self.delete_btn = button("Forget", self.forget)
        row(right, self.open_btn, self.delete_btn)
        right.addStretch()
        right.addWidget(label("OFFLINE REVIEW", "section"))
        self.clean = QCheckBox("Include caption-free masters")
        right.addWidget(self.clean)
        self.export_btn = button("", self.export, name="primary")
        right.addWidget(self.export_btn)
        root.addWidget(
            label(
                "Edits ripple across all tracks. Use Undo to go back. Save the project to keep your versions."
            )
        )
        self.selected()
        self.update_versions()
        for b in self.findChildren(type(self.save_btn)):
            b.setAutoDefault(False)

    def select_range(self, a, b):
        positions = [
            idx
            for idx, w in zip(self.indices, self.edit.words, strict=True)
            if a < w.end and w.start < b
        ]
        if positions:
            cursor = self.text.textCursor()
            cursor.setPosition(positions[0][0])
            cursor.setPosition(positions[-1][1], QTextCursor.KeepAnchor)
            self.text.setTextCursor(cursor)

    def selected(self):
        cursor = self.text.textCursor()
        a, b = cursor.selectionStart(), cursor.selectionEnd()
        words = (
            [
                w
                for (x, y), w in zip(self.indices, self.edit.words, strict=True)
                if x < b and a < y
            ]
            if a < b
            else []
        )
        self.span = (words[0].start, words[-1].end) if words else None
        for btn in self.actions:
            btn.setEnabled(bool(words))
        self.readout.setText(
            f"{timecode(self.span[0])}   →   {timecode(self.span[1])}     /     {(self.span[1] - self.span[0]) / 1000:.3f} s"
            if words
            else "Highlight words or click a phrase above"
        )
        self.strip.update()

    def find(self):
        query = self.search.text().strip()
        if query and not self.text.find(query):
            self.text.moveCursor(QTextCursor.Start)
            if not self.text.find(query):
                self.readout.setText("No matching words")

    def jump(self):
        self.win.seek(self.span[0])
        self.accept()

    def apply(self, edit):
        self.win.use_cut(edit)
        self.accept()

    def update_versions(self):
        versions = self.win.versions
        self.versions.clear()
        self.versions.addItems(list(versions))
        self.versions.setCurrentIndex(len(versions) - 1)
        for button in (self.open_btn, self.delete_btn, self.versions):
            button.setEnabled(bool(versions))
        self.count.setText(f"SAVED VERSIONS    /    {len(versions)} OF {remix.LIMIT}")
        self.generate.setEnabled(len(self.spans) > 1 and len(versions) < remix.LIMIT)
        self.export_btn.setText(
            f"Export all  ·  {len(versions) + 1} × {self.win.resolution.currentText()}"
        )
        self.describe()

    def describe(self):
        edit = self.win.versions.get(self.versions.currentText())
        if edit:
            self.stats.setText(
                f"{timecode(edit.duration)}    /    {len(edit.words)} words    /    {(edit.duration - self.edit.duration) / 1000:+.2f} s"
            )
            self.sample.setText(" ".join(w.text for w in edit.words[:14])[:78] or "No captions")
        else:
            self.stats.setText("No saved versions yet")
            self.sample.setText("Keep this timeline before experimenting with the next cut.")

    def capture(self):
        self.win.set_versions(remix.remember(self.win.versions, self.name.text(), self.edit))
        self.name.clear()
        self.update_versions()

    def generate_hooks(self):
        versions = remix.hooks(self.edit, self.win.versions)
        require(versions != self.win.versions, "These openings are already saved.")
        self.win.set_versions(versions)
        self.update_versions()

    def restore(self):
        self.apply(self.win.versions[self.versions.currentText()])

    def forget(self):
        versions = self.win.versions.copy()
        del versions[self.versions.currentText()]
        self.win.set_versions(versions)
        self.update_versions()

    def export(self):
        require(self.win.engine, "Select FFmpeg in File › Media setup.")
        parent = QFileDialog.getExistingDirectory(
            self, "Choose a location for a new review folder"
        )
        if parent:
            target = Path(parent) / "ShortsKit review"
            n = 1
            while target.exists():
                n += 1
                target = Path(parent) / f"ShortsKit review {n}"
            start_delivery(self.win, target, self.clean.isChecked())
            self.accept()


class Progress(QProgressDialog):
    update_text = Signal(str)


def start_delivery(win, target, clean):
    cuts = [(remix.CURRENT, win.edit), *win.versions.items()]
    width = 2160 if win.resolution.currentIndex() else 1080
    cancel = Event()
    progress = Progress("Preparing review…", "Cancel", 0, 0, win)
    progress.setWindowTitle("ShortsKit Studio")
    progress.setMinimumWidth(390)
    for text in progress.findChildren(QLabel):
        text.setTextFormat(Qt.PlainText)
    progress.canceled.connect(cancel.set)
    progress.update_text.connect(progress.setLabelText, Qt.QueuedConnection)

    def cleanup():
        progress.reset()
        progress.deleteLater()

    def done(path):
        win.message("Review exported")
        if win.interactive:
            QMessageBox.information(
                win,
                "Review exported",
                f"Open {path / 'index.html'} in your browser. Share the entire folder.",
            )

    progress.show()
    win.busy(
        "Rendering review…",
        lambda: deliver(
            cuts,
            target,
            width=width,
            clean=clean,
            progress=progress.update_text.emit,
            cancel=cancel,
        ),
        done,
        cleanup=cleanup,
    )
