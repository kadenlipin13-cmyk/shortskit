"""Review and save Coach suggestions without replacing the current edit."""

from pathlib import Path

from PySide6.QtCore import QRectF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QTabBar,
    QWidget,
)

from shortskit.files import staged

from . import coach, theme
from .app import label, layout, panel, row, spin
from .model import require, timecode

PAGES = ("Storyboard", "Openings", "Review")
HINTS = (
    "Check the lines to keep. The cut closes the gaps between them.",
    "Compare the first line with alternatives ranked for your topic.",
    "Select a note for the source line and any related passage.",
)


class Rhythm(QWidget):
    """A time-proportional map of caption rate, with click-to-inspect."""

    def __init__(self, dialog):
        super().__init__()
        self.editor = dialog
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(60)
        self.setAccessibleName("Caption pace by time")
        self.setToolTip(
            "Click a bar to locate a line on Storyboard. The dashed guide is the target pace."
        )

    def paintEvent(self, event):
        dialog = self.editor
        report = dialog.report
        colors = dialog.win.colors
        scale = self.width() / dialog.length
        painter = QPainter(self)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(colors["field"]))
        painter.drawRoundedRect(self.rect(), 6, 6)
        for i, line in enumerate(report.lines):
            height = min(52, max(2, line.wpm * 26 / report.wpm))
            color = "#9685E8" if line.wpm > 1.35 * report.wpm else "#46ADA9"
            if i == dialog.index:
                color = colors["accent_text"]
            painter.fillRect(
                QRectF(
                    line.start * scale, 56 - height, max(1, line.length * scale - 1), height
                ),
                QColor(color),
            )
        painter.setPen(QPen(QColor(colors["text"]), 1, Qt.DashLine))
        painter.drawLine(0, 30, self.width(), 30)
        painter.end()

    def mousePressEvent(self, event):
        dialog = self.editor
        ms = event.position().x() * dialog.length / max(1, self.width())
        target = min(
            enumerate(dialog.report.lines),
            key=lambda pair: max(pair[1].start - ms, ms - pair[1].end, 0),
        )[0]
        dialog.locate(target)


class Coach(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.edit = win.edit
        self.length = self.edit.duration
        self.index = None
        self.picks = set()
        self.setWindowTitle("Story coach  ·  ShortsKit Studio")
        self.setObjectName("workspace")
        self.setStyleSheet(theme.sheet(win.colors))
        self.resize(980, 630)
        root = layout(True, 14, 11)
        self.setLayout(root)
        logo = label("")
        logo.setPixmap(theme.mark(32))
        self.count = label("", "readout")
        row(
            root,
            logo,
            label("Story coach", "brand"),
            label("   /   ON DEVICE", "section"),
            None,
            self.count,
            self.button("Done", self.accept, "ghost"),
        )

        setup = layout(True, 12)
        root.addWidget(panel(setup))
        self.topic = QLineEdit()
        self.topic.setPlaceholderText("Optional topic, e.g. sunrise")
        self.topic.setMaxLength(100)
        self.topic.setAccessibleName("Focus words")
        self.topic.returnPressed.connect(lambda: self.run(self.build))
        self.target = spin(1, 600, " s")
        self.target.setMinimumWidth(85)
        self.target.setValue(15)
        self.target.setAccessibleName("Storyboard duration")
        self.speed = spin(30, 400, " WPM")
        self.speed.setMinimumWidth(106)
        self.speed.setValue(self.edit.wpm)
        self.speed.setAccessibleName("Target narration pace")
        self.rebuild = self.button("Rebuild board", self.build, "director")
        self.rebuild.setToolTip("Rerank the timed words and reset the checked lines.")
        row(
            setup,
            label("FOCUS", "section"),
            self.topic,
            label("LENGTH", "section"),
            self.target,
            label("PACE", "section"),
            self.speed,
            self.rebuild,
        )

        cols = layout(False, 0, 12)
        root.addLayout(cols, 1)
        source = layout(True, 14, 8)
        cols.addWidget(panel(source), 1)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        for page in PAGES:
            self.tabs.addTab(page)
        source.addWidget(self.tabs)
        self.hint = label("")
        self.hint.setWordWrap(True)
        source.addWidget(self.hint)
        self.items = QListWidget()
        self.items.setUniformItemSizes(True)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items.setTextElideMode(Qt.ElideRight)
        source.addWidget(self.items, 1)
        self.rate = label("")
        row(source, label("CAPTION PACE", "section"), None, self.rate)
        self.chart = Rhythm(self)
        source.addWidget(self.chart)
        self.current = label("", "title")
        self.current.setWordWrap(True)
        self.information = QPlainTextEdit()
        self.information.setReadOnly(True)
        self.information.setAccessibleName("Source and editorial guidance")
        detail = layout(True, 14, 9)
        card = panel(detail)
        card.setFixedWidth(324)
        cols.addWidget(card)
        detail.addWidget(self.current)
        detail.addWidget(self.information, 1)
        self.jump = self.button("Go to word", self.go)
        self.neighbor = self.button("Related line", self.related)
        self.as_hook = self.button("Save opening", lambda: self.save(True), "director")
        row(detail, self.jump, self.neighbor, self.as_hook)
        line = panel(layout(), "rule")
        line.setFixedHeight(1)
        detail.addWidget(line)
        self.duration = label("", "readout")
        self.budget = label("")
        self.budget.setWordWrap(True)
        self.thin = self.button("Clear picks", self.clear)
        row(detail, label("STORYBOARD", "section"), None, self.thin)
        detail.addWidget(self.duration)
        detail.addWidget(self.budget)
        self.copy = self.button("Copy post", self.copy_post)
        self.export = self.button("Save notes", self.save_notes)
        self.export.setToolTip(
            "Save the selected text, suggested hashtags and timecoded source list to a text file."
        )
        row(detail, self.copy, self.export)
        self.commit = self.button("Save board as version", lambda: self.save(False), "primary")
        detail.addWidget(self.commit)
        self.status = label("", "sub")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        root.addWidget(self.status)
        self.tabs.currentChanged.connect(self.populate)
        self.items.currentRowChanged.connect(self.show_line)
        self.items.itemChanged.connect(self.toggle)
        self.items.itemDoubleClicked.connect(lambda _: self.run(self.go))
        for signal in (
            self.speed.valueChanged,
            self.target.valueChanged,
            self.topic.textChanged,
        ):
            signal.connect(
                lambda _: self.say(
                    "Rebuild to apply these settings and replace the board selection."
                )
            )
        self.build()

    def button(self, title, fn, style=""):
        button = QPushButton(title)
        button.setObjectName(style)
        button.setAutoDefault(False)
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(lambda _: self.run(fn))
        return button

    def run(self, fn):
        try:
            self.say("")
            fn()
        except Exception as exc:
            self.say(str(exc))

    def say(self, text):
        self.status.setToolTip(text)
        self.status.setText(
            self.status.fontMetrics().elidedText(
                text, Qt.ElideRight, max(480, self.width() - 40)
            )
        )

    def build(self):
        self.report = coach.analyze(
            self.edit,
            topic=self.topic.text(),
            seconds=self.target.value(),
            wpm=self.speed.value(),
        )
        self.picks = set(self.report.selections)
        hits = sum(bool(line.hits) for line in self.report.lines)
        self.rate.setText(f"Target {self.report.wpm} WPM    ·    Purple above +35%")
        count = [f"Lines   {len(self.report.lines)}", f"Notes   {len(self.report.notes)}"]
        if self.report.topic:
            count.append(f"Matches   {hits}")
        self.count.setText("    /    ".join(count))
        with QSignalBlocker(self.tabs):
            self.tabs.setCurrentIndex(0)
        self.populate()
        if not self.picks:
            self.say("No whole line fits. Increase the target or choose lines manually.")
        elif self.report.topic and not hits:
            self.say("No words matched that focus. Ranked by the full transcript instead.")
        else:
            self.say(
                "Uses timed captions. Review the cut before sharing. Save your project to keep new versions."
            )

    def populate(self):
        page = self.tabs.currentIndex()
        report = self.report
        self.hint.setText(HINTS[page])
        with QSignalBlocker(self.items):
            self.items.clear()
            if page == 0:
                rows = ((i, "") for i in range(len(report.lines)))
            elif page == 1:
                rows = (
                    (i, "Current" if not rank else f"Option {rank}")
                    for rank, i in enumerate(report.hooks)
                )
            else:
                rows = ((note.line, note.label) for note in report.notes)
            for i, prefix in rows:
                line = report.lines[i]
                title = timecode(line.start)
                if prefix:
                    title += "    " + prefix
                if line.hits:
                    title += "    • Focus"
                item = QListWidgetItem(f"{title}    /    {line.text[:250]}")
                item.setData(Qt.UserRole, i)
                if page == 0:
                    item.setCheckState(Qt.Checked if i in self.picks else Qt.Unchecked)
                self.items.addItem(item)
            self.items.setCurrentRow(0 if self.items.count() else -1)
        self.show_line(self.items.currentRow())
        self.recount()

    def show_line(self, row):
        page = self.tabs.currentIndex()
        self.index = self.items.item(row).data(Qt.UserRole) if row >= 0 else None
        self.chart.update()
        self.jump.setEnabled(self.index is not None)
        self.as_hook.setVisible(page == 1)
        self.as_hook.setEnabled(bool(self.index))
        self.neighbor.hide()
        if self.index is None:
            self.current.setText("No notes for these lines")
            self.information.setPlainText("Try a different pace or check the other tabs.")
            return
        line = self.report.lines[self.index]
        self.current.setText(
            f"{timecode(line.start)}    /    {line.length / 1000:.2f}s    /    {line.wpm} WPM"
        )
        details = [line.text]
        if page == 2:
            note = self.report.notes[row]
            details.append(note.message)
            if note.related is not None:
                other = self.report.lines[note.related]
                details.append(f"{timecode(other.start)}   {other.text}")
                self.neighbor.show()
        else:
            if line.hits:
                details.append("Focus words  ·  " + ", ".join(line.hits))
            if line.reasons:
                details.append("Signals  ·  " + ", ".join(line.reasons))
            if page == 1 and self.index:
                first = self.report.lines[0]
                details.append(f"Current  ·  {first.length / 1000:.2f}s\n{first.text}")
            if line.needs_context:
                details.append("Check whether the line makes sense without the previous words.")
            details.append(f"Target reading time  ·  {line.count * 60 / self.report.wpm:.1f}s")
        self.information.setPlainText("\n\n".join(details))

    def toggle(self, item):
        index = item.data(Qt.UserRole)
        if item.checkState() == Qt.Checked:
            self.picks.add(index)
        else:
            self.picks.discard(index)
        self.recount()

    def clear(self):
        self.picks.clear()
        self.populate()

    def chosen(self):
        return [self.report.lines[i] for i in sorted(self.picks)]

    def recount(self):
        lines = self.chosen()
        seconds = sum(line.length for line in lines) / 1000
        words = sum(line.count for line in lines)
        self.duration.setText(f"{seconds:.2f} / {self.report.seconds}s    ·    {words} words")
        delta = seconds - self.report.seconds
        room = f"{abs(delta):.2f}s " + ("over target" if delta > 0 else "left")
        self.budget.setText(
            f"{room}. Allow about {self.report.word_budget} words at {self.report.wpm} WPM."
        )
        for button in (self.commit, self.copy, self.export, self.thin):
            button.setEnabled(bool(lines))

    def locate(self, i):
        self.tabs.setCurrentIndex(0)
        self.items.setCurrentRow(i)
        self.items.scrollToItem(self.items.item(i))

    def related(self):
        self.locate(self.report.notes[self.items.currentRow()].related)

    def go(self):
        require(self.win.edit is self.edit, "The edit has changed. Reopen Coach.")
        line = self.report.lines[self.index]
        self.win.seek(line.start)
        self.win.select("words", line.first)
        self.win.scroll.ensureVisible(self.win.timeline.x(line.start), 0, 30, 0)
        self.accept()

    def save(self, opening):
        require(self.win.edit is self.edit, "The edit has changed. Reopen Coach.")
        versions = coach.save_version(
            self.edit,
            self.win.versions,
            self.report,
            [self.index] if opening else self.picks,
            opening=opening,
        )
        self.win.set_versions(versions)
        self.say(f"{next(reversed(versions))} added to Remix Lab. Save the project to keep it.")

    def copy_post(self):
        text, tags, _ = coach.package(self.chosen())
        QApplication.clipboard().setText((text + "\n\n" + tags).strip())
        self.say("Copied the selected text and suggested hashtags.")

    def save_notes(self):
        target = self.win.choose_output(
            "Save storyboard", "Storyboard.txt", "Text (*.txt)", ".txt"
        )
        if target:
            text, tags, source = coach.package(self.chosen())
            with staged(target, True, tuple(Path(p) for p in self.edit.assets)) as temp:
                temp.write_text(
                    f"{text}\n\n{tags}\n\nSOURCE LINES\n{source}\n", encoding="utf8"
                )
            self.say("Saved the storyboard text and source times.")


def open_coach(window):
    require(not window.locked, "Wait for the current task to finish.")
    require(
        window.edit.words, "Build scenes, import captions or transcribe before opening Coach."
    )
    window.pause()
    dialog = Coach(window)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
