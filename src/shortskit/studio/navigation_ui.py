"""Searchable keyboard controls, timeline markers and range editing."""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QPlainTextEdit,
    QTextEdit,
    QVBoxLayout,
)

from . import navigation as nav
from . import remix, trim_ui
from .model import require, timecode


def native(keys):
    return QKeySequence(keys).toString(QKeySequence.NativeText)


class Palette(QDialog):
    def __init__(self, window, commands):
        super().__init__(window)
        self.setWindowTitle("Find a command")
        self.resize(530, 450)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        title = QLabel("COMMANDS    /    SHORTCUTS")
        title.setObjectName("section")
        box.addWidget(title)
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText("Search actions or keyboard shortcuts…")
        box.addWidget(self.query)
        self.list = QListWidget()
        box.addWidget(self.list)
        self.hint = QLabel()
        self.hint.setObjectName("sub")
        box.addWidget(self.hint)
        self.commands = commands
        self.query.textChanged.connect(self.search)
        self.query.installEventFilter(self)
        self.query.returnPressed.connect(self.run)
        self.list.itemActivated.connect(self.run)
        self.search("")
        self.query.setFocus()

    def search(self, query):
        self.list.clear()
        self.matches = nav.match_commands(self.commands, query)
        for name, key, _ in self.matches:
            self.list.addItem(name + ("     " + native(key) if key else ""))
        self.list.setCurrentRow(0)
        self.hint.setText(
            f"{len(self.matches)} actions    ·    ↑ ↓  choose    ·    Return  run    ·    Esc  close"
            if self.matches
            else "No results. Try “clip”, “word” or “range”."
        )

    def run(self):
        if self.list.currentRow() >= 0:
            self.accept()

    def eventFilter(self, obj, event):
        if (
            event.type() == QEvent.KeyPress
            and event.key() in (Qt.Key_Up, Qt.Key_Down)
            and self.matches
        ):
            delta = 1 if event.key() == Qt.Key_Down else -1
            self.list.setCurrentRow((self.list.currentRow() + delta) % len(self.matches))
            return True
        return super().eventFilter(obj, event)


class Navigation(QObject):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.range_label = QLabel()
        self.range_label.setObjectName("readout")
        self.reset()
        self.groups = {}
        self.keys = {}
        self.commands = []
        self.loop = False

    def reset(self):
        self.start = self.end = None
        self.audition = False
        self.loop = False
        self.range_label.clear()
        self.range_label.setToolTip("")

    def install(self):
        w = self.w
        trim_ui.install(w)
        self.groups = {
            "Move": [
                ("Go to time or jump by seconds…", "Ctrl+G", self.go),
                ("Timeline start", "Home", lambda: self.jump(0)),
                ("Timeline end", "End", lambda: self.jump(w.edit.duration)),
                ("Previous frame", "Left", lambda: self.frame(-1)),
                ("Next frame", "Right", lambda: self.frame(1)),
                ("Back one second", "Shift+Left", lambda: self.jump(w.position - 1000)),
                ("Forward one second", "Shift+Right", lambda: self.jump(w.position + 1000)),
                ("Previous scene", "Up", lambda: w.skip(-1)),
                ("Next scene", "Down", lambda: w.skip(1)),
                ("Previous word", ",", lambda: self.next_point("word", -1)),
                ("Next word", ".", lambda: self.next_point("word", 1)),
                ("Previous beat", "", lambda: self.next_point("beat", -1)),
                ("Next beat", "B", lambda: self.next_point("beat", 1)),
                ("Next caption gap ≥ 0.5 s", "G", lambda: self.next_point("gap", 1)),
                ("Center timeline on playhead", "C", self.center),
            ],
            "Markers": [
                ("Drop marker", "M", self.mark),
                ("Add or rename marker…", "Shift+M", lambda: self.mark(True)),
                ("Previous marker", "[", lambda: self.next_point("marker", -1)),
                ("Next marker", "]", lambda: self.next_point("marker", 1)),
                ("Remove marker at playhead", "Alt+M", self.remove_marker),
                ("Copy marker timestamps", "", self.copy_markers),
            ],
            "Range": [
                ("Set range In", "I", lambda: self.set_bound(True)),
                ("Set range Out", "O", lambda: self.set_bound(False)),
                ("Set range to selected clip", "X", self.from_clip),
                ("Play range", "Shift+Space", self.play_range),
                ("Loop range", "Shift+L", lambda: self.play_range(True)),
                ("Save range as version…", "", self.save_range),
                ("Keep only range", "", lambda: self.apply("keep")),
                ("Ripple delete range", "", lambda: self.apply("remove")),
                ("Repeat range", "", lambda: self.apply("repeat")),
                ("Clear range", "Alt+X", self.clear),
            ],
        }
        for name, button in self.menus.items():
            menu = QMenu(button)
            menu.aboutToShow.connect(lambda m=menu, n=name: self.fill(m, n))
            button.setMenu(menu)
        self.commands = list(w.file_commands)
        extras = [
            ("Find a command…", "Ctrl+K", self.palette),
            ("Play or pause", "Space", w.toggle_play),
            ("Undo", "Ctrl+Z", lambda: w.history(False)),
            ("Redo", "Ctrl+Shift+Z", lambda: w.history(True)),
            ("Export MP4", "Ctrl+E", w.export),
            ("Delete clip", "Delete", w.remove),
            ("Delete selected clip", "Backspace", w.remove),
            ("Import media", "Ctrl+I", w.import_media),
            ("Search media", "Ctrl+F", self.find_media),
            ("Remove unused media from bin", "", w.prune_assets),
            ("Select all visible media", "", w.library.selectAll),
            ("Focus preview / restore panels", "F", self.focus),
            ("Show or hide timeline", "Shift+T", self.toggle_timeline),
            (
                "Show or hide inspector",
                "Shift+H",
                lambda: w.inspector.setVisible(w.inspector.isHidden()),
            ),
            ("Switch light or dark theme", "", w.toggle),
            ("Zoom in", "=", lambda: w.timeline.scale(1)),
            ("Zoom out", "-", lambda: w.timeline.scale(-1)),
            ("Fit timeline", "0", w.fit),
            ("Mute preview", "V", w.mute),
            ("Cycle platform safe zones", "", w.cycle_safe_zone),
            ("Toggle loop seam", "", w.loop_btn.click),
            ("Auto-direct scenes", "", w.auto_direct),
            ("Highlight power words", "", w.mark_power_words),
            ("Sync written script", "", w.sync_script),
            ("Transcribe voice", "", w.transcribe),
            ("Build scenes from script", "", w.breakdown),
            ("Snap scenes to beats", "", w.snap_to_beats),
        ]
        for index, title in enumerate(["Media", "Script", "AI", "Captions", "Clip", "Finish"]):
            extras.append(
                ("Show " + title + " panel", str(index + 1), lambda i=index: self.panel(i))
            )
        for group in self.groups.values():
            extras.extend(group)
        extras.extend(trim_ui.commands(w))
        self.commands.extend(extras)
        for _name, keys, fn in extras:
            if not keys:
                continue
            sequence = QKeySequence(keys)
            if keys.startswith("Ctrl+") and keys not in {"Ctrl+B", "Ctrl+D", "Ctrl+Shift+M"}:
                action = QShortcut(sequence, w.centralWidget())
                action.activated.connect(lambda f=fn: w.guard(f))
            else:
                self.keys[sequence[0].toCombined()] = fn
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() != QEvent.KeyPress or self.w.locked:
            return False
        focus = QApplication.focusWidget()
        if (
            QApplication.activeWindow() != self.w
            or QApplication.activePopupWidget()
            or isinstance(
                focus, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox)
            )
        ):
            return False
        if focus == self.w.library and event.key() != Qt.Key_Space:
            return False
        if isinstance(focus, QAbstractButton) and event.key() == Qt.Key_Space:
            return False
        fn = self.keys.get(event.keyCombination().toCombined())
        if not fn:
            return False
        if not event.isAutoRepeat() or event.key() in (
            Qt.Key_Left,
            Qt.Key_Right,
            Qt.Key_Up,
            Qt.Key_Down,
            Qt.Key_Comma,
            Qt.Key_Period,
        ):
            self.w.guard(fn)
        event.accept()
        return True

    def palette(self):
        box = Palette(self.w, [cmd for cmd in self.commands if cmd[1] != "Ctrl+K"])
        accepted = box.exec()
        choice = box.matches[box.list.currentRow()][2] if accepted else None
        box.deleteLater()
        if choice:
            choice()

    def fill(self, menu, name):
        menu.clear()
        for label, key, fn in self.groups[name]:
            action = menu.addAction(label + ("\t" + native(key) if key else ""))
            action.triggered.connect(lambda checked=False, f=fn: self.w.guard(f))
        if name == "Markers" and self.w.edit.markers:
            menu.addSeparator()
            for marker in self.w.edit.markers:
                item = menu.addAction(
                    nav.position_label(marker.ms) + "   " + marker.label.replace("&", "&&")
                )
                item.triggered.connect(lambda checked=False, t=marker.ms: self.jump(t))
                item.setEnabled(marker.ms <= self.w.edit.duration)

    def find_media(self):
        self.panel(0)
        self.w.search.setFocus()
        self.w.search.selectAll()

    def focus(self):
        w = self.w
        restore = w.side.isHidden() and w.inspector.isHidden()
        w.side.setVisible(restore)
        w.inspector.setVisible(restore)

    def toggle_timeline(self):
        self.w.bottom.setVisible(self.w.bottom.isHidden())

    def panel(self, index):
        if index < 3:
            self.w.side.show()
            self.w.left.setCurrentIndex(index)
        else:
            self.w.inspector.show()
            self.w.controls.setCurrentIndex(index - 3)

    def jump(self, ms):
        self.w.pause()
        self.w.seek(ms)
        self.w.scroll.ensureVisible(self.w.timeline.x(self.w.position), 0, 60, 0)

    def go(self):
        w = self.w
        value, ok = QInputDialog.getText(
            w,
            "Go to time",
            "Seconds, MM:SS.mmm or a relative jump such as +1.5",
            text=nav.position_label(w.position),
        )
        if ok:
            self.jump(nav.parse_time(value, w.position, w.edit.duration))

    def frame(self, direction):
        self.jump(nav.step_frame(self.w.position, direction, self.w.edit.settings.fps))

    def next_point(self, kind, direction):
        w = self.w
        if kind == "word":
            points = [c.start for c in w.edit.words]
        elif kind == "marker":
            points = [m.ms for m in w.edit.markers if m.ms <= w.edit.duration]
        elif kind == "beat":
            points = w._all_beats()
        else:
            points = nav.gap_points(w.edit)
        try:
            ms = nav.adjacent(points, w.position, direction)
        except ValueError:
            w.message(f"No further {kind} in this direction")
            return
        self.jump(ms)
        if kind == "word":
            w.select("words", points.index(ms))

    def center(self):
        w = self.w
        w.bottom.show()
        w.scroll.horizontalScrollBar().setValue(
            w.timeline.x(w.position) - w.scroll.viewport().width() // 2
        )

    def clip(self):
        w = self.w
        require(w.selection, "Select a clip on the timeline first.")
        lane, i = w.selection
        return list(w.edit.intervals(lane))[i]

    def mark(self, rename=False):
        w = self.w
        if rename:
            w.pause()
        ms = w.position
        existing = next((m for m in w.edit.markers if abs(m.ms - ms) <= 1), None)
        if existing:
            ms = existing.ms
        label = existing.label if existing else f"Marker {len(w.edit.markers) + 1}"
        if rename:
            label, ok = QInputDialog.getText(
                w, "Timeline marker", nav.position_label(ms) + "   ·   Label", text=label
            )
            if not ok:
                return
        elif existing:
            w.message(existing.label)
            return
        w.commit(lambda e: nav.put_marker(e, ms, label), metadata=True)
        if any(m.ms == ms and m.label == label.strip() for m in w.edit.markers):
            w.message(f"{timecode(ms)}   {label.strip()}")

    def remove_marker(self):
        w = self.w
        marker = next((m for m in w.edit.markers if abs(m.ms - w.position) <= 1), None)
        require(marker, "Jump to a marker first.")
        w.commit(lambda e: e.markers.remove(marker), metadata=True)

    def copy_markers(self):
        require(self.w.edit.markers, "Add markers before copying.")
        QApplication.clipboard().setText(nav.chapter_text(self.w.edit.markers))
        self.w.message("Marker list copied")

    def draw(self, p, timeline, left, right):
        p.save()
        p.setPen(Qt.NoPen)
        low, high = self.start, self.end
        if low is not None and high is not None:
            p.fillRect(
                timeline.x(low),
                24,
                max(1, timeline.x(high) - timeline.x(low)),
                5,
                QColor(self.w.colors["accent_text"]),
            )
        for ms in (low, high):
            if ms is not None:
                p.fillRect(timeline.x(ms) - 2, 17, 4, 13, QColor(self.w.colors["accent_text"]))
        for marker in self.w.edit.markers:
            x = timeline.x(marker.ms)
            if left - 6 <= x <= right + 6 and marker.ms <= self.w.edit.duration:
                p.fillRect(x - 1, 17, 2, 13, QColor("#EE8153"))
                p.fillRect(x, 17, 7, 6, QColor("#EE8153"))
        p.restore()

    def clear(self):
        if self.audition:
            self.w.pause()
        self.reset()
        self.w.timeline.update()

    def update_range(self):
        self.audition = False
        self.loop = False
        a, b = self.start, self.end
        if a is None and b is None:
            self.range_label.clear()
        elif a is not None and b is not None:
            self.range_label.setText(timecode(b - a))
        else:
            self.range_label.setText(
                "In " + timecode(a) if a is not None else "Out " + timecode(b)
            )
        self.range_label.setToolTip(
            "  →  ".join(nav.position_label(x) if x is not None else "…" for x in [a, b])
        )
        self.w.timeline.update()

    def set_bound(self, start):
        if start:
            self.start = self.w.position
            if self.end is not None and self.end <= self.start:
                self.end = None
        else:
            self.end = self.w.position
            if self.start is not None and self.start >= self.end:
                self.start = None
        self.update_range()

    def from_clip(self):
        self.start, self.end = self.clip()
        self.update_range()

    def play_range(self, loop=False):
        w = self.w
        require(w.preview_ready, "Wait for the preview to finish.")
        require(
            self.start is not None and self.end is not None and self.end <= w.edit.duration,
            "Set In and Out first.",
        )
        w.loop_btn.setChecked(False)
        w.loop_seam = False
        self.jump(self.start)
        self.audition = True
        self.loop = loop
        w.player.play()

    def reached_end(self, ms):
        if not self.audition or ms < self.end:
            return False
        if self.loop:
            self.w.player.setPosition(self.start)
            self.w.player.play()
        else:
            self.w.pause()
            self.w.seek(self.end)
        return True

    def save_range(self):
        w = self.w
        result = nav.range_edit(w.edit, self.start, self.end, "keep")
        name, ok = QInputDialog.getText(
            w, "Save range as version", "Version name", text="Range " + timecode(self.start)
        )
        if ok:
            w.set_versions(remix.remember(w.versions, name, result))
            w.message("Saved to Remix Lab")

    def apply(self, mode):
        w = self.w
        result = nav.range_edit(w.edit, self.start, self.end, mode)
        target = 0 if mode == "keep" else self.start if mode == "remove" else self.end
        self.clear()
        w.commit(result, False)
        self.jump(target)
