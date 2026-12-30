"""Local project history and one isolated, debounced recovery file per window."""

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtWidgets import QMenu

from . import remix


class Session:
    def __init__(self, window, root=None):
        self.w = window
        self.enabled = window.interactive or root is not None
        self.timer = QTimer(window)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.snapshot)
        self.root = (
            Path(root)
            if root is not None
            else Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
            / "Recovery"
        )
        self.path = self.root / f"draft-{uuid4().hex}.shortskit"

    def recent(self):
        if not self.enabled:
            return []
        values = self.w.prefs.value("recentProjects", [])
        if not isinstance(values, list):
            return []
        return [
            v
            for v in values
            if isinstance(v, str) and Path(v).is_absolute() and v.lower().endswith(".shortskit")
        ][:10]

    def remember(self, path):
        if self.enabled and path:
            name = str(path.absolute())
            self.w.prefs.setValue(
                "recentProjects", [name] + [v for v in self.recent() if v != name][:9]
            )

    def install(self, menu):
        self.history = QMenu("Open recent", menu)
        self.recovery = QMenu("Recover unsaved cut", menu)
        menu.addMenu(self.history)
        menu.addMenu(self.recovery)
        self.history.aboutToShow.connect(self.fill_history)
        self.recovery.aboutToShow.connect(self.fill_drafts)

    def fill_history(self):
        menu = self.history
        menu.clear()
        for name in self.recent():
            path = Path(name)
            action = menu.addAction(
                (path.name + "    ·    " + str(path.parent)).replace("&", "&&")
            )
            action.triggered.connect(
                lambda checked=False, p=path: self.w.guard(lambda: self.w.open_path(p))
            )
        if menu.isEmpty():
            menu.addAction("No recent projects").setEnabled(False)
        else:
            menu.addSeparator()
            menu.addAction("Clear history").triggered.connect(
                lambda: self.w.prefs.remove("recentProjects")
            )

    def drafts(self):
        if not self.enabled or not self.root.is_dir():
            return []
        return sorted(
            (
                (p.stat().st_mtime, p)
                for p in self.root.glob("draft-*.shortskit")
                if p != self.path and not p.is_symlink() and p.is_file()
            ),
            reverse=True,
        )

    def fill_drafts(self):
        menu = self.recovery
        menu.clear()
        try:
            drafts = self.drafts()
        except OSError:
            menu.addAction("Recovery folder unavailable").setEnabled(False)
            return
        for stamp, path in drafts:
            title = datetime.fromtimestamp(stamp).strftime("%Y-%m-%d   %H:%M:%S")
            menu.addAction(title + "   ·   " + path.stem[-6:]).triggered.connect(
                lambda checked=False, p=path: self.w.guard(
                    lambda: self.w.open_path(p, recover=True)
                )
            )
        if not drafts:
            menu.addAction("No interrupted sessions").setEnabled(False)

    def schedule(self, dirty):
        if self.enabled:
            if dirty:
                self.timer.start(2500)
            else:
                self.clear()

    def snapshot(self):
        if not self.enabled:
            return
        try:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            remix.save_project(self.w.edit, self.w.versions, self.path)
        except (OSError, ValueError) as exc:
            self.w.message("Recovery unavailable · " + str(exc))

    def clear(self):
        self.timer.stop()
        if self.enabled:
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                self.w.message("Could not clear recovery file")
