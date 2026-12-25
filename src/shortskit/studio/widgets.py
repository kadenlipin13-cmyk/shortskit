"""Small native controls and worker bridge."""

import os
import sys
from pathlib import Path

from PySide6.QtCore import QMimeData, QObject, QRect, QRunnable, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPixmap
from PySide6.QtWidgets import QListWidget, QWidget

from shortskit import media


class Events(QObject):
    finished = Signal(object, object)


class Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.events = Events()
        self.fn = fn

    def run(self):
        try:
            result = self.fn()
        except Exception as error:
            self.events.finished.emit(None, str(error) or type(error).__name__)
        else:
            self.events.finished.emit(result, None)


class Library(QListWidget):
    def startDrag(self, actions):
        item = self.currentItem()
        if not item:
            return
        drag = QDrag(self)
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(item.data(Qt.UserRole))])
        drag.setMimeData(data)
        drag.setPixmap(item.icon().pixmap(54, 54))
        drag.exec(Qt.CopyAction)


class Viewer(QWidget):
    def __init__(self):
        super().__init__()
        self.frame = QPixmap()
        self.setMinimumSize(180, 190)
        self.setStyleSheet("background:transparent")

    def display(self, frame):
        if frame.isValid():
            image = frame.toImage()
            if not image.isNull():
                self.frame = QPixmap.fromImage(image)
                self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#101116"))
        p.setPen(QColor("#292B32"))
        for x in range(8, self.width(), 19):
            for y in range(8, self.height(), 19):
                p.drawPoint(x, y)
        w = min(self.width() - 16, round((self.height() - 8) * 9 / 16))
        h = round(w * 16 / 9)
        box = QRect((self.width() - w) // 2, (self.height() - h) // 2, w, h)
        p.fillRect(box, QColor("#20222A"))
        if self.frame.isNull():
            p.setPen(QColor("#BEC0CD"))
            p.drawText(box, Qt.AlignCenter, "9:16")
        else:
            p.drawPixmap(box, self.frame)
        p.end()


def choose_engine(folder=""):
    """Pin both tools to a verified folder, including for Finder launches."""
    previous = media.tool_directory
    old = os.environ.get("PATH", "")
    folders = [folder] if folder else old.split(os.pathsep)
    if not folder and sys.platform == "darwin":
        folders.extend(
            [
                "/opt/homebrew/opt/ffmpeg-full/bin",
                "/usr/local/opt/ffmpeg-full/bin",
                "/opt/homebrew/bin",
                "/usr/local/bin",
                "/Applications/Stremio.app/Contents/MacOS",
            ]
        )
    suffix = ".exe" if os.name == "nt" else ""
    for entry in dict.fromkeys(folders):
        if not entry or os.pathsep in entry or not Path(entry).is_absolute():
            continue
        if all((Path(entry) / (name + suffix)).is_file() for name in ("ffmpeg", "ffprobe")):
            media.tool_directory = Path(entry)
            try:
                media.doctor()
                return entry
            except (ValueError, OSError):
                media.tool_directory = previous
    return choose_engine() if folder else ""
