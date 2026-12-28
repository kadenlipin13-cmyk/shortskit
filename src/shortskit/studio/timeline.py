"""A ruler and four synchronized tracks, with a single millisecond time base."""

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygon
from PySide6.QtWidgets import QWidget

from shortskit.studio.model import timecode
from shortskit.studio.theme import icon

LANES = ("video", "words", "voice", "fx")
LABELS = ("Scenes", "Captions", "Voice", "Effects")
TONES = ("#A4B4FF", "#CC95FF", "#53DCBF", "#FFAC6B")
HEIGHTS = (52, 34, 40, 34)
GUTTER = 112
TOP = 30


class Timeline(QWidget):
    def __init__(self, window):
        super().__init__()
        self.win = window
        self.zoom = 1
        self.gesture = None
        self.boxes = []
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumHeight(TOP + sum(HEIGHTS) + 8)
        self.setToolTip(
            "Click the ruler to seek. Drag clips to move. Drag the right edge of a scene or word to resize."
        )

    def scale(self, delta=0):
        self.zoom = max(1, min(64, self.zoom * 1.5**delta))
        viewport = self.win.scroll.viewport().width()
        space = max(300, viewport - GUTTER - 18)
        self.span = max(1000, self.win.edit.duration or 5000)
        self.factor = space * self.zoom / self.span
        self.setFixedWidth(round(GUTTER + space * self.zoom + 14))
        self.update()

    def x(self, ms):
        return GUTTER + round(ms * self.factor)

    def ms(self, x):
        return max(0, round((x - GUTTER) / self.factor))

    def lane(self, y):
        top = TOP
        for name, h in zip(LANES, HEIGHTS, strict=True):
            if top <= y < top + h:
                return name
            top += h
        return None

    def paintEvent(self, event):
        if not hasattr(self, "factor"):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = self.win.colors
        edit = self.win.edit
        p.fillRect(self.rect(), QColor(c["panel"]))
        p.setFont(QFont(self.font().family(), 10))
        left = event.rect().left()
        right = event.rect().right()
        tick = next(
            (
                n
                for n in [
                    50,
                    100,
                    200,
                    500,
                    1000,
                    2000,
                    5000,
                    10000,
                    15000,
                    30000,
                    60000,
                    120000,
                    300000,
                ]
                if n * self.factor >= 74
            ),
            300000,
        )
        start = self.ms(left) // tick * tick
        for t in range(start, self.ms(right) + tick, tick):
            x = self.x(t)
            p.setPen(QColor(c["muted"]))
            stamp = timecode(t)[:5] if tick >= 1000 else timecode(t)
            if x + 4 + p.fontMetrics().horizontalAdvance(stamp) < self.width():
                p.drawText(x + 3, 15, stamp)
            for i in range(5):
                a = self.x(t + i * tick / 5)
                p.drawLine(a, 18 if not i else 23, a, 26)
        self.boxes = []
        top = TOP
        for lane, label, tone, h in zip(LANES, LABELS, TONES, HEIGHTS, strict=True):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["bg"]))
            p.drawRoundedRect(QRect(GUTTER, top, self.width() - GUTTER - 9, h - 4), 5, 5)
            intervals = list(edit.intervals(lane))
            items = getattr(edit, lane)
            if not items:
                p.setPen(QColor(c["muted"]))
                p.drawText(
                    GUTTER + 12,
                    top + h // 2 + 2,
                    {
                        "video": "Drop images or video here",
                        "words": "Apply a script or transcribe a voice clip",
                        "voice": "Drop narration or a video with audio",
                        "fx": "Drop sound effects",
                    }[lane],
                )
            for i, ((a, b), clip) in enumerate(zip(intervals, items, strict=True)):
                rect = QRect(self.x(a), top, max(2, self.x(b) - self.x(a) - 2), h - 4)
                self.boxes.append((rect, lane, i))
                if not rect.intersects(event.rect()):
                    continue
                selected = self.win.selection == (lane, i)
                p.save()
                p.setClipRect(rect)
                p.setPen(Qt.NoPen)
                shade = QColor(tone).darker(290)
                p.setBrush(shade)
                p.drawRoundedRect(rect, 5, 5)
                if lane == "video":
                    thumb = self.win.thumbs.get(clip.path)
                    if thumb:
                        for x in range(
                            max(rect.x(), rect.x() + ((left - rect.x()) // 48) * 48),
                            min(rect.right() + 1, right + 48),
                            48,
                        ):
                            p.drawPixmap(QRect(x, top, 48, h - 4), thumb, thumb.rect())
                        p.fillRect(rect, QColor(0, 0, 0, 50))
                    p.setPen(Qt.white)
                    p.drawText(
                        rect.adjusted(9, 4, -4, 0),
                        Qt.AlignVCenter,
                        f"{i + 1:02}  {self.win.filename(clip.path)}",
                    )
                    report = getattr(self.win, "ai_report", None)
                    if report and i < len(report.scene_scores):
                        score = report.scene_scores[i]
                        heat = (
                            "#53DCBF"
                            if score >= 80
                            else "#FFD166"
                            if score >= 60
                            else "#FF5E5B"
                        )
                        p.fillRect(QRect(rect.x(), top, rect.width(), 4), QColor(heat))
                elif lane == "words":
                    if clip.emphasis:
                        p.fillRect(rect, QColor("#5C4813"))
                    p.setPen(QColor("#FFE780" if clip.emphasis else "#F5E8FF"))
                    p.drawText(rect.adjusted(5, 0, -3, 0), Qt.AlignVCenter, clip.text)
                else:
                    data = self.win.info.get(clip.path)
                    if data and data.peaks:
                        values = data.peaks
                        p.setPen(QPen(QColor(tone), 1.6))
                        for x in range(max(rect.x() + 2, left), min(rect.right(), right), 3):
                            f = clip.length / (25 * rect.width())
                            origin = clip.offset / 25
                            k = int(origin + (x - rect.x()) * f)
                            level = max(
                                values[k : max(k + 1, int(origin + (x + 3 - rect.x()) * f))],
                                default=0,
                            )
                            amp = min((h - 6) // 2, round(level * clip.gain * (h - 6) / 2))
                            p.drawLine(x, rect.center().y() - amp, x, rect.center().y() + amp)
                    if data and data.beats:
                        p.setPen(QPen(QColor("#FFE780"), 1, Qt.DashLine))
                        for beat_ms in data.beats:
                            if beat_ms < clip.offset:
                                continue
                            if beat_ms >= clip.offset + clip.length:
                                break
                            bx = self.x(a + beat_ms - clip.offset)
                            if rect.left() <= bx <= rect.right():
                                p.drawLine(bx, rect.top() + 2, bx, rect.bottom() - 2)
                p.setBrush(Qt.NoBrush)
                border = (
                    c["accent"]
                    if selected
                    else ("#FFE780" if lane == "words" and clip.emphasis else tone)
                )
                p.setPen(QPen(QColor(border), 2 if selected else 1))
                p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 4, 4)
                if selected and lane in ("words", "video"):
                    p.drawLine(rect.right() - 5, top + 9, rect.right() - 5, rect.bottom() - 9)
                p.restore()
            p.fillRect(0, top, GUTTER, h, QColor(c["panel"]))
            icon(lane, tone if self.win.dark else QColor(tone).darker(175).name()).paint(
                p, QRect(11, top + h // 2 - 10, 16, 16)
            )
            p.setPen(QColor(c["text"]))
            p.drawText(35, top + h // 2 + 2, label)
            top += h
        x = self.x(self.win.position)
        p.setPen(QPen(QColor(c["accent_text"]), 2))
        p.drawLine(x, 16, x, top - 2)
        p.setBrush(QColor(c["accent_text"]))
        p.drawPolygon(
            QPolygon(
                [
                    QPoint(x - 5, 4),
                    QPoint(x + 5, 4),
                    QPoint(x + 5, 11),
                    QPoint(x, 17),
                    QPoint(x - 5, 11),
                ]
            )
        )
        if self.gesture and self.gesture[4] is not None:
            pos = self.gesture[4]
            p.setPen(QPen(QColor(c["text"]), 2, Qt.DashLine))
            p.drawLine(self.x(pos), 20, self.x(pos), top)
        p.end()

    def hit(self, point):
        return next((b for b in reversed(self.boxes) if b[0].contains(point)), None)

    def mousePressEvent(self, e):
        self.win.pause()
        point = e.position().toPoint()
        hit = self.hit(point)
        if hit:
            rect, lane, i = hit
            edge = rect.right() - point.x() <= 7
            self.gesture = [lane, i, point.x(), edge, None]
            self.win.select(lane, i)
        else:
            self.gesture = None
        if point.x() >= GUTTER:
            self.win.seek(self.ms(point.x()))

    def mouseMoveEvent(self, e):
        point = e.position().toPoint()
        if e.buttons() & Qt.LeftButton:
            if self.gesture:
                lane, index, origin, edge, _ = self.gesture
                if abs(origin - point.x()) > 3:
                    a, b = list(self.win.edit.intervals(lane))[index]
                    self.gesture[4] = (
                        self.ms(point.x())
                        if edge or lane == "video"
                        else max(0, a + round((point.x() - origin) / self.factor))
                    )
                    self.update()
            else:
                self.win.seek(self.ms(point.x()))
        else:
            hit = self.hit(point)
            self.setCursor(
                Qt.SizeHorCursor
                if hit and hit[0].right() - point.x() <= 7
                else Qt.OpenHandCursor
                if hit
                else Qt.ArrowCursor
            )

    def mouseReleaseEvent(self, e):
        if self.gesture:
            lane, i, _, edge, pos = self.gesture
            self.gesture = None
            if pos is not None:
                if lane == "video" and not edge:
                    pos = sum(start <= pos for start, _ in self.win.edit.intervals(lane)) - 1
                self.win.shift(lane, i, pos, edge)
        self.update()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if self.lane(e.position().y()) in ("video", "voice", "fx"):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e):
        lane = self.lane(e.position().y())
        if lane in ("video", "voice", "fx"):
            self.win.guard(
                lambda: self.win.import_urls(
                    e.mimeData().urls(), lane, self.ms(e.position().x())
                )
            )
            e.setDropAction(Qt.CopyAction)
            e.accept()
