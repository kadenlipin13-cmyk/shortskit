"""AI Director: audition local suggestions and apply explicit, undoable edits."""

import json
from pathlib import Path

from PySide6.QtCore import QRectF, QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QTabBar,
    QWidget,
)

from shortskit.files import staged

from . import broll, editorial, sound, story, theme
from .app import combo, label, layout, panel, row, spin
from .model import require, timecode
from .widgets import Viewer

MODES = ("Highlights", "Clean up", "Cutaways", "Audio", "Chapters", "Checks")


class Suggestion(QStyledItemDelegate):
    def __init__(self, parent, colors):
        super().__init__(parent)
        self.colors = colors

    def sizeHint(self, option, index):
        return QSize(150, 68)

    def paint(self, p, option, index):
        data = index.data(Qt.UserRole)
        c = self.colors
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = option.rect.adjusted(1, 2, -2, -2)
        selected = bool(option.state & QStyle.State_Selected)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["active"] if selected else c["field"]))
        p.drawRoundedRect(r, 9, 9)
        mark = index.data(Qt.CheckStateRole)
        if mark is not None:
            square = r.adjusted(12, 22, 0, 0)
            square.setSize(QSize(18, 18))
            checked = mark == Qt.Checked.value
            p.setPen(QPen(QColor(c["accent_text"] if checked else c["muted"]), 1.4))
            p.setBrush(QColor(c["accent"]) if checked else Qt.NoBrush)
            p.drawRoundedRect(square, 5, 5)
            if checked:
                p.setPen(QPen(QColor("#172010"), 2))
                x, y = square.x(), square.y()
                p.drawLine(x + 4, y + 9, x + 8, y + 13)
                p.drawLine(x + 8, y + 13, x + 15, y + 5)
        r.adjust(43 if mark is not None else 14, 0, -12, 0)
        font = option.font

        def draw(rect, text, color, size, bold=False, align=Qt.AlignLeft):
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(QColor(c[color]))
            p.drawText(
                rect,
                align | Qt.AlignVCenter,
                p.fontMetrics().elidedText(text, Qt.ElideRight, rect.width()),
            )

        top = r.adjusted(0, 5, 0, -29)
        bottom = r.adjusted(0, 31, 0, -5)
        score = data.get("score")
        title = data["title"]
        if score is not None:
            boost = data["preference"]
            badge = str(score) + (f"  {boost:+}" if boost else "") + " pts"
        else:
            badge = data.get("kind", f"{(data['end'] - data['start']) / 1000:.2f}s")
        draw(top.adjusted(0, 0, -95, 0), title, "text", 15, True)
        draw(
            top.adjusted(top.width() - 94, 0, 0, 0),
            badge,
            "accent_text",
            13,
            True,
            Qt.AlignRight,
        )
        extra = data.get("reason", data.get("detail", ""))
        duration = (data["end"] - data["start"]) / 1000
        draw(
            bottom,
            f"{timecode(data['start'])}    /    {duration:.2f}s    ·    {extra}",
            "muted",
            12,
        )
        p.restore()


class Ranges(QWidget):
    """Show the proposed spans and the preview playhead on the source timeline."""

    def __init__(self, director):
        super().__init__()
        self.dialog = director
        self.setFixedHeight(34)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to select the closest suggestion")

    def paintEvent(self, event):
        d = self.dialog
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(d.win.colors["field"]))
        p.drawRoundedRect(0, 6, self.width(), 22, 6, 6)
        scale = self.width() / max(1, d.edit.duration)
        for i, item in enumerate(d.records):
            color = (
                d.win.colors["accent"]
                if i == d.list.currentRow()
                else ("#938AEC", "#55B6BA")[i % 2]
            )
            p.setBrush(QColor(color))
            p.drawRoundedRect(
                QRectF(
                    item["start"] * scale,
                    6,
                    max(1, (item["end"] - item["start"]) * scale - 2),
                    22,
                ),
                4,
                4,
            )
        p.setPen(QPen(QColor(d.win.colors["text"]), 2))
        x = round(d.win.position * scale)
        p.drawLine(x, 2, x, 32)
        p.end()

    def mousePressEvent(self, event):
        d = self.dialog
        if d.records:
            ms = event.position().x() * d.edit.duration / max(1, self.width())
            i = min(
                range(len(d.records)),
                key=lambda i: max(0, d.records[i]["start"] - ms, ms - d.records[i]["end"]),
            )
            d.list.setCurrentRow(i)
            d.focus(i)


class Director(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.edit = win.edit
        self.finished.connect(self.cleanup)
        self.was_looping = win.loop_seam
        win.loop_seam = False
        self.alive = True
        self.audio = None
        self.records = []
        self.report = {}
        self.stop_at = None
        self.profile = (
            editorial.read_profile(win.prefs.value("director/ratings", "[]"))
            if win.interactive
            else []
        )
        self.setObjectName("workspace")
        self.setWindowTitle("Director  ·  ShortsKit Studio")
        self.resize(1030, 664)
        self.setStyleSheet(theme.sheet(win.colors))
        root = layout(True, 14, 12)
        self.setLayout(root)
        logo = label("")
        logo.setPixmap(theme.mark(32))
        self.count = label("", "readout")
        row(
            root,
            logo,
            label("Director", "brand"),
            label("   /   ON DEVICE", "section"),
            None,
            self.count,
            self.btn("Done", self.accept, "ghost"),
        )
        columns = layout(False, 0, 12)
        root.addLayout(columns, 1)
        left = layout(True, 12, 9)
        preview = panel(left)
        preview.setFixedWidth(272)
        columns.addWidget(preview)
        self.clock = label("", "readout")
        row(left, label("PREVIEW", "section"), None, self.clock)
        self.viewer = Viewer()
        self.viewer.frame = win.viewer.frame
        win.sink.videoFrameChanged.connect(self.viewer.display)
        left.addWidget(self.viewer, 1)
        self.play = self.btn("Play range", self.audition, "director")
        self.go = self.btn("Go to edit", self.jump)
        row(left, self.play, self.go)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setFixedHeight(102)
        left.addWidget(self.details)
        right = layout(True, 14, 10)
        columns.addWidget(panel(right), 1)
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        for mode in MODES:
            self.tabs.addTab(mode)
        right.addWidget(self.tabs)
        self.top = QStackedWidget()
        self.bottom = QStackedWidget()
        for stack in (self.top, self.bottom):
            stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        right.addWidget(self.top)
        self.ranges = Ranges(self)
        right.addWidget(self.ranges)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setUniformItemSizes(True)
        self.list.setItemDelegate(Suggestion(self.list, win.colors))
        self.list.currentRowChanged.connect(self.focus)
        self.list.itemChanged.connect(self.count_picks)
        self.list.itemDoubleClicked.connect(lambda _: self.run(self.audition))
        right.addWidget(self.list, 1)
        self.hint = label("")
        self.hint.setWordWrap(True)
        self.hint.setFixedHeight(35)
        right.addWidget(self.hint)
        right.addWidget(self.bottom)
        self.status = label("", "readout")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        root.addWidget(self.status)
        self.build_pages()
        self.tabs.currentChanged.connect(lambda _: self.run(self.populate))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)
        self.run(self.populate)
        self.tick()

    def btn(self, text, fn, style=""):
        b = QPushButton(text)
        b.setObjectName(style)
        b.setAutoDefault(False)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False: self.run(fn))
        return b

    def run(self, fn):
        try:
            self.say("")
            fn()
        except Exception as exc:
            self.say(str(exc))

    def say(self, message):
        self.status.setText(
            self.status.fontMetrics().elidedText(
                message, Qt.ElideRight, max(420, self.width() - 42)
            )
        )
        self.status.setToolTip(message)

    def page(self, top, bottom):
        for stack, widgets in [(self.top, top), (self.bottom, bottom)]:
            box = layout()
            for w in widgets:
                if w is None:
                    box.addStretch()
                else:
                    box.addWidget(w)
            stack.addWidget(panel(box))

    def build_pages(self):
        self.query = QLineEdit()
        self.query.setPlaceholderText("Find a topic or leave blank")
        self.query.setMaxLength(200)
        self.query.returnPressed.connect(lambda: self.run(self.populate))
        self.target = spin(1, 600, " s")
        self.target.setValue(min(30, max(3, round(self.edit.duration / 2000))))
        self.order = combo(["Timeline order", "Rank order"])
        self.save = self.btn("Save picks", self.save_picks)
        self.make = self.btn("Assemble", self.assemble, "primary")
        self.up = self.btn("More like this", lambda: self.rate(True))
        self.down = self.btn("Less", lambda: self.rate(False))
        self.reset = self.btn("Reset", self.clear_profile, "ghost")
        self.page(
            [
                self.query,
                label("Max clip"),
                self.target,
                self.btn("Find highlights", self.populate, "director"),
            ],
            [self.up, self.down, self.reset, None, self.order, self.save, self.make],
        )
        self.filter = combo(["All suggestions", *editorial.CATEGORIES])
        self.filter.activated.connect(lambda _: self.run(self.populate))
        self.custom = QLineEdit()
        self.custom.setPlaceholderText("Extra words or phrases, comma-separated")
        self.custom.setMaxLength(1000)
        self.custom.returnPressed.connect(lambda: self.run(self.populate))
        self.original = QLineEdit()
        self.original.setPlaceholderText("Find word")
        self.replacement = QLineEdit()
        self.replacement.setPlaceholderText("Correction")
        self.cut = self.btn("Cut selected", self.cut_checked, "primary")
        self.page(
            [self.filter, self.custom, self.btn("Scan", self.populate)],
            [
                self.original,
                self.replacement,
                self.btn("Replace all", self.correct),
                self.btn("Punctuate", lambda: self.apply(editorial.punctuate(self.edit))),
                self.cut,
            ],
        )
        self.page(
            [
                label("MATCH UNUSED VISUALS TO WORDS", "section"),
                None,
                self.btn("Select all", self.all),
            ],
            [
                label("Preview shows the current edit."),
                None,
                self.btn("Place cutaways", self.place, "primary"),
            ],
        )
        self.scan = self.btn("Scan recording", self.scan_audio, "director")
        self.audio_filter = combo(["Warnings", "Levels", "Pauses", "Accents"])
        self.audio_filter.activated.connect(lambda _: self.run(self.populate))
        self.audio_actions = [
            self.btn(name, lambda a=action: self.audio_edit(a))
            for name, action in [
                ("Match levels", "level"),
                ("Mark stressed words", "emphasis"),
                ("Trim safe gaps", "pauses"),
            ]
        ]
        self.page(
            [self.scan, self.audio_filter, None, label("MONO ESTIMATE", "section")],
            [*self.audio_actions],
        )
        self.keywords = label("")
        self.keywords.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.page(
            [self.keywords, self.btn("Copy keywords", self.copy_keywords)],
            [
                self.btn("Copy chapters", self.copy_chapters),
                self.btn("Save brief", self.export_brief),
                None,
                self.btn("Save as cuts", self.save_picks, "primary"),
            ],
        )
        self.page(
            [
                label("PACING & READABILITY", "section"),
                None,
                self.btn("Copy checks", self.copy_checks),
            ],
            [
                self.btn("Use phrase captions", self.phrase),
                None,
                self.btn("Open in timeline", self.jump, "primary"),
            ],
        )

    def populate(self, requested=None):
        self.win.pause()
        self.stop_at = None
        index = self.tabs.currentIndex()
        self.top.setCurrentIndex(index)
        self.bottom.setCurrentIndex(index)
        kind = MODES[index]
        self.kind = kind
        # Qt can select an adjacent row while removing the old current item.
        with QSignalBlocker(self.list):
            self.list.clear()
            self.records = []
        self.ranges.update()
        self.details.clear()
        self.count_picks()
        self.hint.setText("")
        self.say("")
        if kind == "Highlights":
            self.report = story.analyze(
                self.edit,
                target_ms=self.target.value() * 1000,
                query=self.query.text(),
                limit=12,
            )
            self.last_query = self.query.text()
            self.last_target = self.target.value()
            items = editorial.rank(self.report["moments"], self.profile)
            rating = "rating" if len(self.profile) == 1 else "ratings"
            hint = f"Check clips to save individually or assemble one cut. Scores reflect transcript cues. {len(self.profile)} local {rating}."
            empty = (
                "No matching clip. Try a longer limit or fewer keywords."
                if self.edit.words
                else "Add timed words via Script, Transcribe voice or Import captions."
            )
            for btn in (self.up, self.down, self.save, self.make):
                btn.setEnabled(bool(items))
            self.reset.setEnabled(bool(self.profile))
        elif kind == "Clean up":
            items = editorial.review(self.edit, self.custom.text())
            if self.filter.currentIndex():
                items = [i for i in items if i["kind"] == self.filter.currentText()]
            hint = "Check only unwanted takes. Cutting removes those ranges from every track. Word fixes change captions and script only."
            empty = (
                "No matching suggestions. Add terms above or correct a recurring word below."
            )
        elif kind == "Cutaways":
            items = broll.suggestions(self.edit)
            hint = "Matches use words in filenames. Cutaways replace the picture only, then resume your original scene."
            empty = "Add a scene, timed captions and unused media with descriptive names, like ocean-waves.mp4 for “ocean waves”."
        elif kind == "Audio":
            items = self.audio_items()
            hint = "Levels estimate active mono RMS before mastering. Pause cuts protect caption and effects intervals. Listen back after applying."
            empty = (
                "No results in this view."
                if self.audio
                else "Scan a Voice or FX recording to measure levels, speech gaps and stressed words."
            )
            for btn in self.audio_actions:
                btn.setEnabled(bool(self.audio))
        elif kind == "Chapters":
            if not self.report:
                self.report = story.analyze(self.edit, target_ms=self.target.value() * 1000)
            items = self.report["chapters"]
            self.keywords.setText("  ·  ".join(self.report["keywords"]))
            self.keywords.setToolTip(self.keywords.text())
            hint = "Topic boundaries come from changes in vocabulary and pauses. Save selected chapters as independent versions."
            empty = "Add a timed transcript to generate a chapter outline."
        else:
            items = editorial.critique(self.edit)
            hint = "Select a check to see where it occurs. Scores are editing heuristics and do not predict audience behavior."
            empty = "No pacing or caption warnings detected."
        self.hint.setText(hint if items else empty)
        self.list.blockSignals(True)
        self.records = items
        for item in items:
            node = QListWidgetItem()
            node.setData(Qt.UserRole, item)
            node.setData(Qt.AccessibleTextRole, item["title"])
            node.setToolTip(item.get("detail", item.get("reason", "")))
            if index in (0, 1, 2, 4):
                node.setFlags(node.flags() | Qt.ItemIsUserCheckable)
                node.setCheckState(
                    Qt.Checked if item["start"] in (requested or []) else Qt.Unchecked
                )
            self.list.addItem(node)
        self.list.blockSignals(False)
        self.list.setCurrentRow(0 if items else -1)
        if not items:
            self.details.setPlainText(empty)
        self.count_picks()
        self.ranges.update()

    def current(self):
        i = self.list.currentRow()
        require(0 <= i < len(self.records), "Select a result first.")
        return self.records[i]

    def checked(self):
        return [
            r
            for i, r in enumerate(self.records)
            if self.list.item(i).checkState() == Qt.Checked
        ]

    def count_picks(self, *_):
        selected = self.checked()
        self.count.setText(
            f"{len(self.records)} results    /    {len(selected)} checked    /    {len(self.win.versions)} saved"
        )

    def all(self):
        checked = not self.checked()
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.Checked if checked else Qt.Unchecked)

    def focus(self, i):
        if not 0 <= i < len(self.records):
            return
        item = self.records[i]
        self.win.pause()
        self.stop_at = None
        self.win.seek(item["start"] + min(370, (item["end"] - item["start"]) // 2))
        self.details.setPlainText(
            item.get("text", item["title"]) + "\n" + item.get("detail", item.get("reason", ""))
        )
        self.ranges.update()

    def tick(self):
        w = self.win
        self.clock.setText(timecode(w.position))
        if self.stop_at is not None and w.position >= self.stop_at:
            w.pause()
            self.stop_at = None
        self.play.setText("Pause" if w.player.isPlaying() else "Play range")
        self.play.setEnabled(w.preview_ready and bool(self.records))
        self.go.setEnabled(bool(self.records))
        if w.player.isPlaying():
            self.ranges.update()

    def audition(self):
        require(self.win.preview_ready, "Wait for the playback preview.")
        if self.win.player.isPlaying():
            self.win.pause()
            return
        item = self.current()
        margin = 300 if self.kind in ("Audio", "Clean up", "Checks") else 0
        self.win.seek(max(0, item["start"] - margin))
        self.stop_at = min(self.edit.duration, item["end"] + margin)
        self.win.player.play()

    def jump(self):
        self.win.pause()
        self.win.seek(self.current()["start"])
        self.accept()

    def cleanup(self, *_):
        self.alive = False
        self.timer.stop()
        self.win.pause()
        self.win.loop_seam = self.was_looping
        self.win.sink.videoFrameChanged.disconnect(self.viewer.display)

    def apply(self, edit):
        require(edit != self.edit, "No changes needed.")
        self.win.use_cut(edit)
        self.accept()

    def rate(self, like):
        item = self.current()
        self.profile = editorial.rate(self.profile, item, like)
        self.store()
        self.list.setCurrentRow(
            next(i for i, m in enumerate(self.records) if m["start"] == item["start"])
        )
        self.say("Local ranking updated. Only structural features are saved, never the words.")

    def clear_profile(self):
        self.profile = []
        self.store()
        self.say("Local rating history cleared.")

    def store(self):
        if self.win.interactive:
            self.win.prefs.setValue("director/ratings", json.dumps(self.profile))
        # Re-score the current results, even if a search field has pending edits.
        requested = [r["start"] for r in self.checked()]
        self.query.setText(self.last_query)
        self.target.setValue(self.last_target)
        self.populate(requested)

    def save_picks(self):
        self.win.set_versions(
            editorial.save_picks(
                self.edit,
                self.win.versions,
                self.checked() or [self.current()],
                "Chapter" if self.kind == "Chapters" else "Pick",
            )
        )
        self.count_picks()
        self.say("Added to Remix Lab. Save the project to keep your versions.")

    def assemble(self):
        self.apply(
            editorial.assemble(
                self.edit,
                self.checked() or [self.current()],
                chronological=self.order.currentIndex() == 0,
            )
        )

    def cut_checked(self):
        self.apply(editorial.remove_suggestions(self.edit, self.checked()))

    def correct(self):
        self.apply(editorial.fix_term(self.edit, self.original.text(), self.replacement.text()))

    def place(self):
        self.apply(broll.apply(self.edit, self.checked()))

    def scan_audio(self):
        require(self.win.engine, "Select FFmpeg in File › Media setup.")
        require(self.edit.voice or self.edit.fx, "Add voice or FX first.")
        self.scan.setEnabled(False)
        self.scan.setText("Scanning…")

        def finish(result, error):
            if not self.alive:
                return
            self.scan.setEnabled(True)
            self.scan.setText("Scan recording")
            if error:
                self.say(error)
                return
            self.audio = result
            self.audio_filter.setCurrentIndex(0 if result["issues"] else 1)
            if self.kind == "Audio":
                self.populate()
            self.say(
                f"{result['issue_count']} warnings   ·   {len(result['pauses'])} removable pauses   ·   {len(result['emphasis'])} stressed words"
            )

        self.win.run_job(lambda: sound.analyze(self.edit), finish)

    def audio_items(self):
        if self.audio is None:
            return []
        a = self.audio
        if self.audio_filter.currentIndex() == 0:
            return a["issues"]
        if self.audio_filter.currentIndex() == 1:
            return [
                {
                    **v,
                    "title": f"{v['lane'].title()} {v['index'] + 1}    ·    {v['rms_db']} dBFS RMS    /    {v['peak_db']} dBFS peak",
                    "detail": f"Gain {v['gain']:.0%} → {v['suggested_gain']:.0%}",
                }
                for v in a["levels"]
            ]
        if self.audio_filter.currentIndex() == 2:
            return [
                {
                    "start": a,
                    "end": b,
                    "title": "Quiet interval",
                    "detail": "Removed by Trim safe gaps.",
                }
                for a, b in self.audio["pauses"]
            ]
        return [
            {
                "start": w.start,
                "end": w.end,
                "title": w.text,
                "detail": f"{a['strength'][i]} dBFS · candidate for emphasis",
            }
            for i in a["emphasis"]
            for w in [self.edit.words[i]]
        ]

    def audio_edit(self, action):
        self.apply(sound.apply(self.edit, self.audio, action))

    def copy(self, text):
        require(text, "Nothing to copy yet.")
        QApplication.clipboard().setText(text)
        self.say("Copied to the clipboard.")

    def copy_keywords(self):
        self.copy(", ".join(self.report["keywords"]))

    def copy_chapters(self):
        self.copy(editorial.chapter_text(self.report["chapters"]))

    def copy_checks(self):
        self.copy(
            "\n".join(
                f"{timecode(r['start'])}  {r['title']}  {r['detail']}" for r in self.records
            )
        )

    def phrase(self):
        self.win.set_style(caption_mode="phrase")
        self.accept()

    def export_brief(self):
        require(self.edit.words, "Add timed captions before writing a brief.")
        path = QFileDialog.getSaveFileName(
            self, "Save outline and highlights", "Brief.txt", "Text (*.txt)"
        )[0]
        if path:
            target = Path(path)
            require(target.suffix.lower() == ".txt", "Use a .txt filename.")
            with staged(target, True, tuple(map(Path, self.edit.assets))) as out:
                out.write_text(editorial.brief(self.edit, self.report), encoding="utf8")
            self.say("Saved " + target.name)
