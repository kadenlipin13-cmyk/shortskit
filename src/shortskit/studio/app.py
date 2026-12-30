"""ShortsKit Studio desktop application."""

import contextlib
import json
import sys
import tempfile
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from threading import Event

try:
    from PySide6.QtCore import QSettings, QSize, QStandardPaths, Qt, QThreadPool, QTimer, QUrl
    from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPixmap
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
    from PySide6.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QColorDialog,
        QComboBox,
        QDoubleSpinBox,
        QFileDialog,
        QFontComboBox,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QListWidgetItem,
        QMainWindow,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QScrollArea,
        QSpinBox,
        QTabWidget,
        QVBoxLayout,
        QWidget,
    )
except ImportError as exc:
    raise SystemExit(
        'Install desktop dependencies with python -m pip install ".[studio]"'
    ) from exc

from shortskit import ai, captions
from shortskit.captions import Cue
from shortskit.files import read, staged
from shortskit.media import MOVIE
from shortskit.project import ANIMATIONS, CAPTION_MODES, LOOKS, MOTIONS, project
from shortskit.render import render

from . import analysis, remix, theme, trim_ui
from .model import MAX, PRESETS, Clip, Edit, move, require, save_json, timecode, trim_audio
from .navigation import filter_assets, used_assets
from .navigation_ui import Navigation, native
from .session_ui import Session
from .timeline import Timeline
from .widgets import Job, Library, Viewer, choose_engine

APP = "ShortsKit Studio"
FILTER = "Studio project (*.shortskit)"
MEDIA = "Media (*.png *.jpg *.jpeg *.webp *.mp4 *.mov *.m4v *.mkv *.webm *.wav *.mp3 *.aac *.m4a *.flac *.ogg)"
TEMPLATE = "Studio template (*.skstyle)"
CAPTIONS = "Captions (*.json *.srt *.vtt)"


def layout(vertical=False, pad=0, gap=6):
    box = QVBoxLayout() if vertical else QHBoxLayout()
    box.setContentsMargins(pad, pad, pad, pad)
    box.setSpacing(gap)
    return box


def panel(box, name="panel"):
    w = QWidget()
    w.setObjectName(name)
    w.setLayout(box)
    return w


def label(text, name="sub"):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(name)
    return w


def row(box, *widgets):
    h = layout()
    for w in widgets:
        if w is None:
            h.addStretch()
        else:
            h.addWidget(w)
    box.addLayout(h)
    return h


def combo(values):
    widget = QComboBox()
    widget.addItems(values)
    return widget


def spin(minimum, maximum, suffix="", decimal=False):
    w = QDoubleSpinBox() if decimal else QSpinBox()
    if decimal:
        w.setDecimals(3)
        w.setSingleStep(0.1)
    w.setRange(minimum, maximum)
    w.setSuffix(suffix)
    return w


def examples():
    if getattr(sys, "frozen", False):
        return (Path(sys._MEIPASS) / "examples").resolve()
    here = Path(__file__).resolve()
    if here.parents[2].name == "src":
        return here.parents[3] / "examples"
    return here.parent / "examples"


def example():
    p = project(examples() / "studio/project.toml")
    edit = Edit(
        assets=list(map(str, p.backgrounds)),
        words=p.tokens,
        settings=p.video,
        script=" ".join(c.text for c in p.tokens),
    )
    cuts = p.cuts()
    edit.video = [
        Clip(str(path), round((cuts[i + 1] - cuts[i]) * 1000 / p.video.fps))
        for i, path in enumerate(p.backgrounds)
    ]
    return edit


class Window(QMainWindow):
    def __init__(self, *, demo=True, interactive=True):
        super().__init__()
        self.interactive = interactive
        self.prefs = QSettings("ShortsKit", "Studio")
        self.dark = not interactive or self.prefs.value("theme", "dark") == "dark"
        self.engine = choose_engine(self.prefs.value("engine", "") if interactive else "")
        self.temp = tempfile.TemporaryDirectory(prefix="shortskit-")
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.jobs = set()
        self.icons = []
        self.edit = Edit()
        self.undo_stack = []
        self.redo_stack = []
        self.selection = None
        self.path = None
        self.saved = Edit()
        self.versions = self.saved_versions = {}
        self.info = {}
        self.thumbs = {}
        self.position = 0
        self.seq = 0
        self.cancel_preview = Event()
        self.active = False
        self.preview_ready = False
        self.pending = False
        self.locked = False
        self.loading = True
        self.ai_report = None
        self.loop_seam = False
        self.safe_zone_mode = "off"
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.sink = QVideoSink(self)
        self.player.setVideoSink(self.sink)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.preview)
        self.setAcceptDrops(True)
        self.resize(1340, 880)
        self.setMinimumSize(1024, 690)
        self.setWindowIcon(QIcon(theme.mark()))
        self.navigation = Navigation(self)
        self.session = Session(self)
        self.build()
        self.navigation.install()
        self.apply_theme()
        self.player.playbackStateChanged.connect(self.play_icon)
        self.player.positionChanged.connect(self.sync_position)
        self.player.mediaStatusChanged.connect(self.loaded)
        self.player.errorOccurred.connect(self.player_error)
        self.sink.videoFrameChanged.connect(self.viewer.display)
        self.loading = False
        self.reset(
            example() if demo and (examples() / "studio/project.toml").exists() else Edit()
        )
        if not self.engine and interactive:
            QTimer.singleShot(200, lambda: self.guard(self.setup))

    def button(self, text, fn, symbol=None, tip="", name=""):
        w = QPushButton(text)
        w.setObjectName(name)
        if tip:
            w.setToolTip(tip)
            w.setAccessibleName(tip)
        if fn:
            w.clicked.connect(lambda _=False: self.guard(fn))
        if symbol:
            self.icons.append((w, symbol))
        w.setCursor(Qt.PointingHandCursor)
        return w

    def build(self):
        root = layout(True, 10, 8)
        self.setCentralWidget(panel(root, "workspace"))
        bar = layout(False, 4, 8)
        logo = label("")
        logo.setPixmap(theme.mark(32))
        bar.addWidget(logo)
        bar.addWidget(label("ShortsKit Studio", "brand"))
        file = self.button("File", None, "file", name="ghost")
        menu = QMenu(file)
        self.file_commands = []
        for title, fn, shortcut in [
            ("New project", self.new, "Ctrl+N"),
            ("Open project…", self.open, "Ctrl+O"),
            ("Open example", self.demo, ""),
            ("Open Director example", self.director_demo, ""),
            ("Save", self.save, "Ctrl+S"),
            ("Save as…", lambda: self.save(True), "Ctrl+Shift+S"),
            ("Import captions…", self.import_captions, ""),
            ("Export captions…", self.export_captions, ""),
            ("Transcript…", self.transcript, "Ctrl+Shift+T"),
            ("Story coach…", self.coach, "Ctrl+Shift+A"),
            ("AI Director…", self.director, "Ctrl+Shift+D"),
            ("Remix Lab…", self.remix_lab, "Ctrl+Shift+R"),
            ("Media setup…", self.setup, ""),
            ("About Studio", self.about, ""),
        ]:
            if (
                fn in (self.demo, self.director_demo)
                and not (examples() / "studio/project.toml").exists()
            ):
                continue
            self.file_commands.append((title, shortcut, fn))
            action = menu.addAction(title)
            if fn == self.open:
                self.session.install(menu)
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))
                self.centralWidget().addAction(action)
            action.triggered.connect(lambda checked=False, f=fn: self.guard(f))
        file.setMenu(menu)
        bar.addWidget(file)
        bar.addWidget(
            self.button(
                "Find   " + native("Ctrl+K"),
                self.navigation.palette,
                "search",
                "Find commands and shortcuts",
            )
        )
        self.back = self.button("", lambda: self.history(False), "undo", "Undo", "ghost")
        self.forward = self.button("", lambda: self.history(True), "redo", "Redo", "ghost")
        bar.addWidget(self.back)
        bar.addWidget(self.forward)
        bar.addWidget(
            self.button(
                " Director",
                self.director,
                "sparkles",
                "Find highlights, edit takes, and analyze your mix",
                "director",
            )
        )
        bar.addWidget(
            self.button(
                "Remix Lab",
                self.remix_lab,
                tip="Edit the transcript, save versions and build a review folder",
            )
        )
        bar.addStretch()
        self.title = label("Untitled", "title")
        self.title.setMaximumWidth(170)
        self.title.setMinimumWidth(0)
        self.title.setSizePolicy(
            self.title.sizePolicy().Policy.Ignored, self.title.sizePolicy().Policy.Preferred
        )
        bar.addWidget(self.title, 2)
        bar.addStretch()
        self.light = self.button("", self.toggle, "sun", "Switch theme", "ghost")
        bar.addWidget(self.light)
        bar.addWidget(self.button("", self.save, "save", "Save project", "ghost"))
        self.resolution = combo(["1080p", "4K"])
        self.resolution.setToolTip("Portrait resolution  ·  1080 × 1920 or 2160 × 3840")
        bar.addWidget(self.resolution)
        self.export_btn = self.button(" Export MP4", self.export, "export", name="primary")
        bar.addWidget(self.export_btn)
        root.addLayout(bar)
        main = layout(False, 0, 8)
        root.addLayout(main, 1)
        left = layout(True, 12, 9)
        self.left = QTabWidget()
        left.addWidget(self.left)
        library = layout(True, 0, 9)
        library.addSpacing(6)
        self.left.addTab(panel(library), "Media")
        library.addWidget(
            self.button(
                "  Import media",
                self.import_media,
                "import",
                "Drop files anywhere or browse",
                "drop",
            )
        )
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search media   " + native("Ctrl+F"))
        library.addWidget(self.search)
        self.kind = combo(["All", "Image", "Video", "Audio", "Used", "Unused"])
        self.kind.setToolTip("Filter by media type or timeline use")
        self.order = combo(["Added", "Name", "Longest"])
        self.order.setToolTip("Sort the media bin")
        row(
            library,
            self.kind,
            self.order,
            self.button(
                "",
                self.prune_assets,
                "trash",
                "Remove unused items from this bin only",
                "ghost",
            ),
        )
        self.library = Library()
        self.library.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.search.textChanged.connect(self.refresh_library)
        self.kind.currentIndexChanged.connect(self.refresh_library)
        self.order.currentIndexChanged.connect(self.refresh_library)
        self.library.setDragEnabled(True)
        self.library.setIconSize(QSize(62, 55))
        self.library.setSpacing(2)
        self.library.itemDoubleClicked.connect(lambda item: self.guard(self.append_asset))
        self.library.setToolTip("Drag to a track, or double-click to append")
        library.addWidget(self.library, 1)
        library.addWidget(label("Drag to a track or double-click to add"))
        row(
            library,
            self.button("Scene", lambda: self.append_asset("video"), "video"),
            self.button("Voice", lambda: self.append_asset("voice"), "voice"),
            self.button("FX", lambda: self.append_asset("fx"), "fx"),
        )
        script = layout(True, 0, 8)
        self.left.addTab(panel(script), "Script")
        script.addSpacing(4)
        self.script = QPlainTextEdit()
        self.script.setPlaceholderText("Write or paste your script…")
        self.script.textChanged.connect(self.draft)
        script.addWidget(self.script, 1)
        self.wpm = spin(30, 400)
        self.limit = spin(1, 200)
        self.wpm.editingFinished.connect(self.draft)
        self.limit.editingFinished.connect(self.draft)
        row(script, label("Words / min"), None, self.wpm)
        row(script, label("Words / scene"), None, self.limit)
        script.addWidget(self.button("Build scenes", self.breakdown, "script", name="primary"))
        script.addWidget(self.button("Transcribe voice", self.transcribe, "voice"))
        self.sync_script_btn = self.button(
            "Sync written script",
            self.sync_script,
            "script",
            "Time your draft against narration, or existing captions when Voice is empty",
        )
        script.addWidget(self.sync_script_btn)
        script.addWidget(
            self.button(
                "Transcript…", self.transcript, "words", "Search words and edit caption timing"
            )
        )
        ai_box = layout(True, 0, 7)
        ai_scroll = QScrollArea()
        ai_scroll.setWidgetResizable(True)
        ai_scroll.setWidget(panel(ai_box))
        self.left.addTab(ai_scroll, "AI")
        ai_box.addSpacing(4)
        self.ai_score = label("Edit score  —", "title")
        ai_box.addWidget(self.ai_score)
        self.ai_stats = label("Add a script or media", "sub")
        ai_box.addWidget(self.ai_stats)
        self.ai_notes = QPlainTextEdit()
        self.ai_notes.setReadOnly(True)
        self.ai_notes.setMinimumHeight(112)
        ai_box.addWidget(self.ai_notes, 1)
        ai_box.addWidget(
            self.button(" Open Director", self.director, "sparkles", name="director")
        )
        ai_box.addWidget(
            self.button(
                " Story coach",
                self.coach,
                "script",
                "Compare openings and diagnose script pacing",
            )
        )
        self.direction_mode = combo([v.title() for v in ai.DIRECTION_MODES])
        row(ai_box, label("Direction"), None, self.direction_mode)
        ai_box.addWidget(
            self.button(
                " Auto-Direct",
                self.auto_direct,
                "sparkles",
                "Apply local AI power words, camera motion, focus and audio polish",
                "primary",
            )
        )
        row(
            ai_box,
            self.button(
                "Power words", self.mark_power_words, "bolt", "Highlight high-impact words"
            ),
            self.button(
                "Tighten",
                self.tighten_gaps,
                "script",
                "Cut internal caption gaps to 220 ms on every track, including uncaptioned audio",
            ),
        )
        row(
            ai_box,
            self.button(
                "Beat snap", self.snap_to_beats, "fx", "Snap scene cuts to audio beats"
            ),
            self.button(
                "Local LLM",
                self.ask_local_llm,
                "sparkles",
                "Ask local Ollama server (127.0.0.1 only)",
            ),
        )
        side = panel(left)
        side.setFixedWidth(285)
        self.side = side
        main.addWidget(side)
        middle = layout(True, 6, 3)
        self.status = label("")
        self.status.setMinimumWidth(60)
        self.status.setMaximumWidth(265)
        self.rate = combo(["0.5×", "0.75×", "1×", "1.25×", "1.5×", "2×"])
        self.rate.setCurrentIndex(2)
        self.rate.setToolTip("Playback speed · does not affect export")
        self.rate.currentIndexChanged.connect(self.update_rate)
        row(
            middle,
            label("  PREVIEW", "section"),
            None,
            self.status,
            None,
            self.rate,
            self.button(
                "",
                self.navigation.focus,
                "expand",
                "Focus preview / restore panels (F)",
                "ghost",
            ),
        )
        self.viewer = Viewer()
        middle.addWidget(self.viewer, 1)
        self.clock = label("00:00.00", "readout")
        self.total = label("/ 00:00.00")
        self.play = self.button("", self.toggle_play, "play", "Play or pause", "ghost")
        self.speaker = self.button("", self.mute, "sound", "Mute preview", "ghost")
        self.safe_btn = self.button(
            "",
            self.cycle_safe_zone,
            "safezone",
            "Toggle Shorts/TikTok/Reels safe zone",
            "ghost",
        )
        self.loop_btn = self.button(
            "",
            self.toggle_loop_seam,
            "loop",
            "Preview seamless loop (last 1.5s -> start)",
            "ghost",
        )
        self.loop_btn.setCheckable(True)
        row(
            middle,
            self.clock,
            self.total,
            None,
            self.button("", lambda: self.skip(-1), "back", "Previous cut", "ghost"),
            self.play,
            self.button("", lambda: self.skip(1), "next", "Next cut", "ghost"),
            None,
            self.loop_btn,
            self.safe_btn,
            self.speaker,
        )
        main.addWidget(panel(middle, "workspace"), 1)
        self.controls = QTabWidget()
        right = layout(True, 12, 6)
        right.addWidget(self.controls)
        self.design()
        self.properties()
        finish = layout(True, 8, 10)
        self.controls.addTab(panel(finish), "Finish")
        finish.addWidget(label("COLOR GRADE", "section"))
        self.look = combo([v.title() for v in LOOKS])
        self.look.activated.connect(self.update_style)
        finish.addWidget(self.look)
        self.progress = QCheckBox("Show progress bar")
        self.progress.toggled.connect(self.update_style)
        finish.addWidget(self.progress)
        note = label(
            "The bar uses the caption accent color. Clean masters keep the color grade and omit the bar."
        )
        note.setWordWrap(True)
        finish.addWidget(note)
        finish.addStretch()
        sidebar = panel(right)
        sidebar.setFixedWidth(286)
        self.inspector = sidebar
        main.addWidget(sidebar)
        bottom = layout(True, 7, 1)
        self.track_text = label("")
        self.remove_btn = self.button("", self.remove, "trash", "Delete selected clip", "ghost")
        self.navigation.menus = {
            name: self.button(name, None, name="ghost") for name in ("Move", "Markers", "Range")
        }
        row(
            bottom,
            label("  Timeline", "title"),
            self.track_text,
            None,
            self.navigation.range_label,
            *self.navigation.menus.values(),
            trim_ui.menu_button(self),
            self.remove_btn,
            self.button("", lambda: self.timeline.scale(-1), "minus", "Zoom out", "ghost"),
            self.button("Fit", lambda: self.fit(), name="ghost"),
            self.button("", lambda: self.timeline.scale(1), "plus", "Zoom in", "ghost"),
        )
        self.scroll = QScrollArea()
        self.timeline = Timeline(self)
        self.scroll.setWidget(self.timeline)
        self.scroll.setFixedHeight(210)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        bottom.addWidget(self.scroll)
        self.bottom = panel(bottom)
        root.addWidget(self.bottom)

    def update_rate(self):
        self.player.setPlaybackRate(float(self.rate.currentText()[:-1]))

    def coach(self):
        from .coach_ui import open_coach

        self.pause()
        open_coach(self)

    def transcript(self):
        from .transcript_ui import open_transcript

        self.pause()
        open_transcript(self)

    def design(self):
        box = layout(True, 2, 7)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel(box))
        self.controls.addTab(scroll, "Captions")
        self.preset = combo(["Custom", *PRESETS])
        self.preset.model().item(0).setEnabled(False)
        self.preset.activated.connect(self.use_preset)
        row(box, label("TEMPLATE", "section"), None, self.preset)
        row(
            box,
            self.button("Load style", self.load_style, "file"),
            self.button("Save style", self.save_style, "save"),
        )
        box.addSpacing(5)
        box.addWidget(label("TYPEFACE", "section"))
        self.fonts = QFontComboBox()
        self.fonts.setMinimumWidth(120)
        self.fonts.currentFontChanged.connect(self.update_style)
        box.addWidget(self.fonts)
        self.size_ctl = spin(20, 240, " px")
        self.outline = spin(0, 16, " px")
        row(box, label("Size"), self.size_ctl, None, label("Edge"), self.outline)
        self.size_ctl.editingFinished.connect(self.update_style)
        self.outline.editingFinished.connect(self.update_style)
        self.color = self.button("", lambda: self.pick("color"))
        self.border = self.button("", lambda: self.pick("outline_color"))
        self.accent_btn = self.button("", lambda: self.pick("accent_color"))
        row(box, label("Text"), self.color, None, label("Edge"), self.border)
        row(box, label("Accent"), self.accent_btn, None)
        box.addSpacing(6)
        box.addWidget(label("PLACEMENT", "section"))
        self.place = []
        h = layout()
        for value in ["upper", "center", "lower"]:
            w = self.button(value.title(), lambda v=value: self.set_style(position=v))
            w.setCheckable(True)
            h.addWidget(w)
            self.place.append(w)
        box.addLayout(h)
        self.mode_ctl = combo([mode.title() for mode in CAPTION_MODES])
        self.mode_ctl.activated.connect(self.update_style)
        row(box, label("Mode"), None, self.mode_ctl)
        self.anim = combo([mode.title() for mode in ANIMATIONS])
        self.anim.activated.connect(self.update_style)
        row(box, label("Animation"), None, self.anim)
        self.word = QLineEdit()
        self.word.setPlaceholderText("Select a word on the timeline")
        self.word.editingFinished.connect(self.rename_word)
        box.addWidget(self.word)
        self.emphasis_btn = self.button(
            "Power word emphasis", self.toggle_emphasis, "bolt", "Highlight selected word"
        )
        self.emphasis_btn.setCheckable(True)
        box.addWidget(self.emphasis_btn)
        box.addStretch()

    def properties(self):
        box = layout(True, 2, 10)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel(box))
        self.controls.addTab(scroll, "Clip")
        self.audio_select = combo([])
        self.audio_select.setMinimumWidth(100)
        self.audio_select.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.audio_select.activated.connect(
            lambda i: self.select(*self.audio_select.itemData(i))
        )
        box.addWidget(self.audio_select)
        self.clip_title = label("Select a clip", "title")
        self.clip_title.setWordWrap(True)
        box.addSpacing(5)
        box.addWidget(self.clip_title)
        self.when = spin(0, 600, " s", True)
        self.length = spin(0.001, 600, " s", True)
        self.source_in = spin(0, 600, " s", True)
        self.source_in.setToolTip("Where to begin in the original video or recording")
        self.gain = spin(0, 400, " %")
        for title, ctl in [
            ("Start", self.when),
            ("Duration", self.length),
            ("Source in", self.source_in),
            ("Gain", self.gain),
        ]:
            row(box, label(title), None, ctl)
            ctl.editingFinished.connect(self.change_clip)
        box.addWidget(label("SCENE TRANSITIONS", "section"))
        self.transition = combo(["Cut", "Dip"])
        self.transition.activated.connect(self.update_style)
        self.fade = spin(20, 1000, " ms")
        self.fade.editingFinished.connect(self.update_style)
        row(box, self.transition, None, label("Fade"), self.fade)
        box.addWidget(label("CAMERA MOTION & FOCUS", "section"))
        self.motion_ctl = combo([m.replace("_", " ").title() for m in MOTIONS])
        self.motion_ctl.activated.connect(self.change_clip)
        self.focus_ctl = spin(0, 100, " %")
        self.focus_ctl.editingFinished.connect(self.change_clip)
        row(box, self.motion_ctl, None, label("Focus"), self.focus_ctl)
        box.addWidget(label("AUDIO AI", "section"))
        self.ducking_chk = QCheckBox("Auto-duck FX under voice")
        self.ducking_chk.toggled.connect(self.update_style)
        self.polish_chk = QCheckBox("Voice clarity polish")
        self.polish_chk.toggled.connect(self.update_style)
        box.addWidget(self.ducking_chk)
        box.addWidget(self.polish_chk)
        self.synchronize = self.button("Align to current scene", self.align)
        box.addWidget(self.synchronize)
        box.addStretch()

    def apply_theme(self):
        self.colors = theme.DARK if self.dark else theme.LIGHT
        self.setStyleSheet(theme.sheet(self.colors))
        for w, name in self.icons:
            tint = "#131709" if w.objectName() == "primary" else self.colors["text"]
            w.setIcon(theme.icon(name, tint))
        self.light.setIcon(theme.icon("sun" if self.dark else "moon", self.colors["text"]))
        self.play_icon()
        self.update()

    def toggle(self):
        self.dark = not self.dark
        if self.interactive:
            self.prefs.setValue("theme", "dark" if self.dark else "light")
        self.apply_theme()

    def about(self):
        QMessageBox.information(
            self,
            APP,
            "ShortsKit Studio 0.6.0\nMIT · Local video editor with built-in offline AI\n\nUses Qt for Python (LGPLv3) and PocketSphinx (BSD). See the bundled notices for licenses. FFmpeg is provided separately.\n\nSpace plays, Delete removes a clip. Drag the right edge to resize a word or scene. Double-click media to append.",
        )

    def setup(self):
        answer = QMessageBox.question(
            self,
            "Media setup",
            (
                "Current folder\n" + self.engine
                if self.engine
                else "FFmpeg and ffprobe are needed for importing, preview and export."
            )
            + "\n\nInstall a full FFmpeg build with libass, libx264 and AAC. Choose the folder that contains both executables. Only use a trusted installation.\n\nChoose a folder now?",
        )
        if answer != QMessageBox.Yes:
            return
        folder = QFileDialog.getExistingDirectory(self, "Locate FFmpeg and ffprobe")
        if folder:
            resolved = choose_engine(folder)
            require(
                resolved and Path(resolved) == Path(folder),
                "That folder needs both FFmpeg and ffprobe with full codec support.",
            )
            self.prefs.setValue("engine", folder)
            self.engine = resolved
            self.analyze(self.edit.assets)
            self.refresh()

    def guard(self, fn):
        if self.loading:
            return
        try:
            return fn()
        except Exception as exc:
            self.error(str(exc))
            return False

    def message(self, text):
        self.status.setText(self.status.fontMetrics().elidedText(text, Qt.ElideRight, 200))
        self.status.setToolTip(text)

    def error(self, text):
        self.message(text)
        if self.interactive:
            QMessageBox.warning(self, APP, text)
        else:
            self.last_error = text

    def run_job(self, fn, callback):
        job = Job(fn)
        self.jobs.add(job)

        def done(value, error):
            self.jobs.discard(job)
            self.guard(lambda: callback(value, error))

        job.events.finished.connect(done, Qt.QueuedConnection)
        self.pool.start(job)

    def analyze(self, paths, callback=None):
        missing = [p for p in dict.fromkeys(paths) if p not in self.info]
        if not missing:
            if callback:
                callback()
            return
        self.message("Reading media…")

        def complete(data, error):
            if error:
                self.error(error)
                return
            for p, m in data.items():
                self.info[p] = m
                if m.thumbnail:
                    pix = QPixmap()
                    pix.loadFromData(m.thumbnail)
                    self.thumbs[p] = pix.scaled(
                        64, 64, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
                    )
                    thumb = self.thumbs[p]
                    self.thumbs[p] = thumb.copy(
                        (thumb.width() - 64) // 2, (thumb.height() - 64) // 2, 64, 64
                    )
            if callback:
                callback()
            self.refresh_library()
            self.timeline.update()
            if not self.active and not self.locked:
                self.message("Media ready")

        self.run_job(lambda: {p: analysis.inspect(p) for p in missing}, complete)

    def filename(self, path):
        return Path(path).name

    def refresh_library(self):
        current = self.library.currentItem()
        focus = current.data(Qt.UserRole) if current else None
        selected = {item.data(Qt.UserRole) for item in self.library.selectedItems()}
        self.library.clear()
        paths = filter_assets(
            self.edit,
            self.search.text(),
            self.kind.currentText(),
            self.order.currentText(),
            self.info,
        )
        for path in paths:
            m = self.info.get(path)
            ico = (
                QIcon(self.thumbs[path])
                if path in self.thumbs
                else theme.icon("fx", self.colors["muted"])
            )
            title = self.library.fontMetrics().elidedText(Path(path).name, Qt.ElideMiddle, 144)
            if m:
                title += (
                    "\n"
                    + m.kind
                    + ("   ·   " + timecode(m.length) if m.kind != "Image" else "")
                )
            item = QListWidgetItem(ico, title)
            item.setData(Qt.UserRole, path)
            item.setToolTip(path)
            self.library.addItem(item)
        if paths:
            self.library.setCurrentRow(paths.index(focus) if focus in paths else 0)
            if selected.intersection(paths):
                for i, path in enumerate(paths):
                    self.library.item(i).setSelected(path in selected)

    def prune_assets(self):
        used = used_assets(self.edit)
        keep = [path for path in self.edit.assets if path in used]
        removed = len(self.edit.assets) - len(keep)
        if removed:
            self.commit(lambda e: setattr(e, "assets", keep), metadata=True)
        self.message(f"Removed {removed} unused items · files unchanged")

    def director(self):
        from .director import Director

        require(not self.locked, "Wait for the current task to finish.")
        self.pause()
        dialog = Director(self)
        dialog.exec()
        dialog.deleteLater()

    def remix_lab(self):
        from .lab import RemixLab

        self.pause()
        dialog = RemixLab(self)
        dialog.exec()
        dialog.deleteLater()

    def set_versions(self, versions):
        if versions == self.versions:
            return
        self.undo_stack.append((self.edit, self.versions))
        self.undo_stack = self.undo_stack[-80:]
        self.redo_stack.clear()
        self.writing = False
        self.versions = versions
        self.header()

    def use_cut(self, edit):
        edit.check()
        self.position = 0
        self.commit(edit, False)
        if self.engine:
            self.analyze(self.edit.assets)
        self.seek(0)

    def reset(self, edit, path=None, versions=None, *, demo_title="Horizon"):
        self.navigation.reset()
        self.session.remember(path)
        self.demo_title = demo_title
        self.versions = self.saved_versions = versions or {}
        self.pause()
        self.edit = edit
        self.path = path
        self.selection = None
        self.position = 0
        self.writing = False
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.saved = deepcopy(edit)
        self.search.clear()
        self.kind.setCurrentIndex(0)
        self.library.clear()
        self.timeline.zoom = 1
        self.refresh()
        if self.engine:
            self.analyze(edit.assets)
        self.refresh_library()

    def commit(self, fn, selection=None, *, draft=False, metadata=False):
        original = self.edit
        try:
            if isinstance(fn, Edit):
                candidate = fn
            else:
                candidate = replace(original) if draft else deepcopy(original)
                fn(candidate)
            if draft:
                require(len(candidate.script) <= 100000, "Script limit is 100,000 characters")
            else:
                candidate.check()
        except Exception as exc:
            self.refresh_controls()
            self.error(str(exc))
            return
        if candidate == original:
            if not draft:
                self.refresh_controls()
            return
        if not draft or not getattr(self, "writing", False):
            self.undo_stack.append((original, self.versions))
            self.undo_stack = self.undo_stack[-80:]
        self.writing = draft
        self.redo_stack.clear()
        self.edit = candidate
        if original.assets != candidate.assets or (
            not draft and self.kind.currentText() in ("Used", "Unused")
        ):
            self.refresh_library()
        if selection is not None:
            self.selection = selection or None
        if draft or metadata:
            self.timeline.update()
            self.header()
        else:
            self.refresh()

    def draft(self):
        if self.loading:
            return

        def update(edit):
            edit.script = self.script.toPlainText()
            edit.wpm = self.wpm.value()
            edit.limit = self.limit.value()

        self.commit(update, draft=True)

    def history(self, redo):
        src, dest = (
            (self.redo_stack, self.undo_stack) if redo else (self.undo_stack, self.redo_stack)
        )
        if not src:
            return
        dest.append((self.edit, self.versions))
        old = self.edit
        self.edit, self.versions = src.pop()
        if old is self.edit:
            self.header()
            self.message(f"{len(self.versions)} saved versions")
            return
        self.writing = False
        self.selection = None
        self.refresh_library()
        self.refresh()

    def header(self):
        title = (
            self.path.stem
            if self.path
            else (
                self.demo_title
                if self.edit.assets
                and self.edit.assets[0] == str(examples() / "quickstart/midnight.png")
                else "Untitled"
            )
        )
        title += (
            "  •" if self.saved != self.edit or self.saved_versions != self.versions else ""
        )
        self.session.schedule(self.saved != self.edit or self.saved_versions != self.versions)
        self.title.setToolTip(title)
        self.title.setText(title)
        self.setWindowTitle(title + "  —  " + APP)
        self.back.setEnabled(bool(self.undo_stack))
        self.forward.setEnabled(bool(self.redo_stack))

    def refresh_controls(self):
        self.loading = True
        try:
            s = self.edit.style
            if self.script.toPlainText() != self.edit.script:
                self.script.setPlainText(self.edit.script)
            self.wpm.setValue(self.edit.wpm)
            self.limit.setValue(self.edit.limit)
            self.fonts.setCurrentFont(QFont(s.font))
            self.size_ctl.setValue(s.size)
            self.outline.setValue(s.outline)
            self.anim.setCurrentText(s.animation.title())
            self.mode_ctl.setCurrentText(s.caption_mode.title())
            for w in self.place:
                w.setChecked(w.text().lower() == s.position)
            self.transition.setCurrentText(self.edit.settings.transition.title())
            self.fade.setValue(self.edit.settings.fade_ms)
            self.look.setCurrentText(self.edit.settings.look.title())
            self.progress.setChecked(self.edit.settings.progress)
            self.fade.setEnabled(self.edit.settings.transition == "dip")
            self.ducking_chk.setChecked(self.edit.settings.ducking)
            self.polish_chk.setChecked(self.edit.settings.voice_polish)
            for w, value in [
                (self.color, s.color),
                (self.border, s.outline_color),
                (self.accent_btn, s.accent_color),
            ]:
                w.setText(value.upper())
                w.setStyleSheet(
                    "background:"
                    + value
                    + "; font-size:11px; padding:4px 6px; border:1px solid #71747d;color:"
                    + ("#161721" if QColor(value).lightness() > 132 else "white")
                )
            self.preset.setCurrentText(
                next((k for k, v in PRESETS.items() if v == (s, self.edit.settings)), "Custom")
            )
            self.select_fields()
        finally:
            self.loading = False

    def select_fields(self):
        lane, i = self.selection or ("", 0)
        self.audio_select.clear()
        self.audio_select.setPlaceholderText("Select audio clip")
        for track in ("voice", "fx"):
            for n, item in enumerate(getattr(self.edit, track)):
                title = f"{track.title()} {n + 1}   {timecode(item.start)}   {self.filename(item.path)}"
                self.audio_select.addItem(title, (track, n))
        self.audio_select.setVisible(self.audio_select.count() > 0)
        self.audio_select.setCurrentIndex(
            next(
                (
                    n
                    for n in range(self.audio_select.count())
                    if self.audio_select.itemData(n) == self.selection
                ),
                -1,
            )
        )
        self.remove_btn.setEnabled(bool(lane))
        self.word.setEnabled(lane == "words")
        self.emphasis_btn.setEnabled(lane == "words")
        self.emphasis_btn.setChecked(False)
        audio = lane in ("voice", "fx")
        video = lane == "video"
        self.when.setEnabled(audio or lane == "words")
        self.length.setEnabled(bool(lane))
        self.source_in.setEnabled(
            audio or (video and Path(self.edit.video[i].path).suffix.lower() in MOVIE)
        )
        self.source_in.setValue(
            getattr(getattr(self.edit, lane)[i], "offset", 0) / 1000 if lane else 0
        )
        self.gain.setEnabled(audio)
        self.motion_ctl.setEnabled(video)
        self.focus_ctl.setEnabled(video)
        self.synchronize.setEnabled(audio and bool(self.edit.video))
        self.word.clear()
        self.clip_title.setText("Select a timeline clip")
        if lane:
            clip = getattr(self.edit, lane)[i]
            a, b = list(self.edit.intervals(lane))[i]
            self.clip_title.setText(clip.text if lane == "words" else self.filename(clip.path))
            self.when.setValue(a / 1000)
            self.length.setValue((b - a) / 1000)
            self.gain.setValue(round(clip.gain * 100) if audio else 100)
            if video:
                self.motion_ctl.setCurrentText(clip.motion.replace("_", " ").title())
                self.focus_ctl.setValue(round(clip.focus * 100))
            if lane == "words":
                self.word.setText(clip.text)
                self.emphasis_btn.setChecked(clip.emphasis)

    def select(self, lane, i):
        self.selection = (lane, i)
        self.refresh_controls()
        self.controls.setCurrentIndex(0 if lane == "words" else 1)
        self.timeline.update()

    def refresh_ai(self):
        shots = [Cue(a, b, "") for a, b in self.edit.intervals("video")]
        report = ai.analyze_retention(
            self.edit.words,
            shots,
            self.edit.duration,
            self.edit.style,
            self.edit.settings,
            scene_motion=tuple(c.motion for c in self.edit.video),
        )
        self.ai_report = report
        self.ai_score.setText(f"Edit score  {report.score} / 100  ({report.grade})")
        self.ai_stats.setText(
            f"{report.wpm} WPM  ·  avg {report.avg_cut_ms / 1000:.1f}s  ·  loop {report.loop_score}"
        )
        lines = []
        if report.titles:
            lines.append("Title ideas:\n  • " + "\n  • ".join(report.titles))
        if report.power_words:
            lines.append("Power words: " + ", ".join(report.power_words))
        if report.hook_tips:
            lines.append("Hook tips:\n  • " + "\n  • ".join(report.hook_tips))
        if report.findings:
            lines.append(
                "Checks:\n"
                + "\n".join(f"  [{f.severity.upper()}] {f.message}" for f in report.findings)
            )
        self.ai_notes.setPlainText("\n\n".join(lines))

    def refresh(self):
        self.pause()
        self.header()
        self.refresh_controls()
        self.refresh_ai()
        self.total.setText("/ " + timecode(self.edit.duration))
        self.track_text.setText(
            f"  {len(self.edit.video)} scenes   ·   {len(self.edit.words)} words"
        )
        self.timeline.scale()
        if max(self.navigation.start or 0, self.navigation.end or 0) > self.edit.duration:
            self.navigation.clear()
        self.position = min(self.position, self.edit.duration)
        self.clock.setText(timecode(self.position))
        self.seq += 1
        self.cancel_preview.set()
        self.preview_ready = False
        self.pending = False
        self.player.setSource(QUrl())
        self.play.setEnabled(False)
        self.export_btn.setEnabled(bool(self.edit.video and self.engine) and not self.locked)
        self.timer.stop()
        if not self.engine:
            self.message("File › Media setup")
        elif self.edit.video:
            self.message("Updating preview…")
            self.timer.start(220)
        else:
            self.message("Add a scene")
            self.viewer.frame = QPixmap()
            self.viewer.update()

    def preview(self):
        if self.active:
            self.pending = True
            return
        if not self.edit.video:
            return
        seq = self.seq
        self.cancel_preview = cancel = Event()
        dest = Path(self.temp.name) / f"preview-{seq}.mp4"
        edit = self.edit
        self.active = True
        self.pending = False

        def done(_, error):
            self.active = False
            if seq != self.seq:
                dest.unlink(missing_ok=True)
                if self.pending:
                    self.preview()
                return
            if error:
                self.message("Preview error · " + error)
                return
            for old in dest.parent.glob("preview-*.mp4"):
                if old != dest:
                    with contextlib.suppress(OSError):
                        old.unlink()
            self.player.setSource(QUrl.fromLocalFile(str(dest)))

        self.run_job(lambda: render(edit.compile(), dest, width=360, cancel=cancel), done)

    def loaded(self, status):
        if (
            status == QMediaPlayer.LoadedMedia
            and not self.preview_ready
            and not self.player.source().isEmpty()
        ):
            self.preview_ready = True
            self.update_rate()
            self.player.pause()
            self.play.setEnabled(True)
            if not self.locked:
                self.message("Ready")
            self.player.setPosition(self.position)
            if self.position == 0:
                self.player.setPosition(1)
        if status == QMediaPlayer.EndOfMedia:
            if self.navigation.reached_end(self.edit.duration):
                return
            if self.loop_seam and self.preview_ready and self.edit.duration > 0:
                self.player.setPosition(0)
                self.player.play()
            else:
                self.position = self.edit.duration
                self.sync_position(self.position)

    def player_error(self, *_):
        if not self.player.source().isEmpty():
            self.message("Playback error · " + self.player.errorString())

    def play_icon(self, *_):
        self.play.setIcon(
            theme.icon("pause" if self.player.isPlaying() else "play", self.colors["text"])
        )
        self.speaker.setIcon(
            theme.icon("mute" if self.audio.isMuted() else "sound", self.colors["text"])
        )

    def mute(self):
        self.audio.setMuted(not self.audio.isMuted())
        self.play_icon()

    def pause(self):
        self.navigation.audition = False
        if self.player.isPlaying():
            self.player.pause()

    def toggle_play(self):
        if self.preview_ready:
            if self.player.isPlaying():
                self.pause()
            else:
                if self.position >= self.edit.duration - 10:
                    self.seek(0)
                self.player.play()

    def sync_position(self, ms):
        if self.preview_ready:
            if self.navigation.reached_end(ms):
                return
            self.position = min(ms, self.edit.duration)
            self.clock.setText(timecode(self.position))
            self.timeline.update()
            if self.player.isPlaying():
                self.scroll.ensureVisible(self.timeline.x(self.position), 0, 30, 0)

    def seek(self, ms):
        self.position = min(max(0, ms), self.edit.duration)
        if self.preview_ready:
            self.player.setPosition(self.position)
        self.clock.setText(timecode(self.position))
        self.timeline.update()

    def skip(self, direction):
        cuts = [a for a, b in self.edit.intervals("video")] + [self.edit.duration]
        self.navigation.jump(
            next(
                (
                    x
                    for x in (cuts if direction > 0 else reversed(cuts))
                    if (x - self.position) * direction > 30
                ),
                self.edit.duration if direction > 0 else 0,
            )
        )

    def fit(self):
        self.timeline.zoom = 1
        self.timeline.scale()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "timeline"):
            QTimer.singleShot(0, self.timeline.scale)

    def set_style(self, **kwargs):
        self.commit(lambda e: setattr(e, "style", replace(e.style, **kwargs)))

    def update_style(self, *_):
        if self.loading:
            return

        def change(edit):
            edit.style = replace(
                edit.style,
                font=self.fonts.currentFont().family()
                if self.sender() == self.fonts
                else edit.style.font,
                size=self.size_ctl.value(),
                outline=self.outline.value(),
                animation=self.anim.currentText().lower(),
                caption_mode=self.mode_ctl.currentText().lower(),
            )
            edit.settings = replace(
                edit.settings,
                transition=self.transition.currentText().lower(),
                fade_ms=self.fade.value(),
                ducking=self.ducking_chk.isChecked(),
                voice_polish=self.polish_chk.isChecked(),
                look=self.look.currentText().lower(),
                progress=self.progress.isChecked(),
            )

        self.commit(change)

    def pick(self, key):
        color = QColorDialog.getColor(QColor(getattr(self.edit.style, key)), self)
        if color.isValid():
            self.set_style(**{key: color.name().upper()})

    def use_preset(self, *_):
        name = self.preset.currentText()
        if name in PRESETS:

            def apply(edit):
                edit.style, edit.settings = PRESETS[name]

            self.commit(apply)

    def load_style(self):
        path = QFileDialog.getOpenFileName(self, "Load template", "", TEMPLATE)[0]
        if path:
            self.commit(lambda e: e.apply_template(json.loads(read(Path(path)))))

    def save_style(self):
        path = self.choose_output("Save template", "Design.skstyle", TEMPLATE, ".skstyle")
        if path:
            save_json(path, self.edit.template(), self.edit.assets)

    def change_clip(self):
        if self.loading or not self.selection:
            return
        lane, i = self.selection
        field = self.sender()

        def change(edit):
            items = getattr(edit, lane)
            start = round(self.when.value() * 1000)
            length = round(self.length.value() * 1000)
            if (
                field == self.length
                and lane == "video"
                and list(edit.intervals(lane))[i][1] == start + length
            ):
                return
            if field == self.source_in:
                offset = round(self.source_in.value() * 1000)
                if lane == "video":
                    items[i] = replace(items[i], offset=offset)
                elif lane in ("voice", "fx"):
                    items[i] = trim_audio(
                        items[i], self.audio_duration(items[i]), offset=offset
                    )
            elif field == self.gain:
                items[i] = replace(items[i], gain=self.gain.value() / 100)
            elif field == self.motion_ctl and lane == "video":
                items[i] = replace(
                    items[i], motion=self.motion_ctl.currentText().lower().replace(" ", "_")
                )
            elif field == self.focus_ctl and lane == "video":
                items[i] = replace(items[i], focus=self.focus_ctl.value() / 100)
            elif field == self.length:
                move(
                    edit,
                    lane,
                    i,
                    start + length,
                    edge=True,
                    available=self.audio_duration(items[i]),
                )
            else:
                move(edit, lane, i, start)

        self.commit(change, self.selection)

    def align(self):
        lane, i = self.selection
        self.shift(
            lane,
            i,
            max(a for a, b in self.edit.intervals("video") if a <= self.position),
            False,
        )

    def toggle_emphasis(self):
        if self.loading or not self.selection or self.selection[0] != "words":
            return
        i = self.selection[1]

        def change(e):
            w = e.words[i]
            e.words[i] = replace(w, emphasis=not w.emphasis)

        self.commit(change, self.selection)

    def cycle_safe_zone(self):
        modes = ("off", "shorts", "tiktok", "reels")
        idx = (modes.index(self.safe_zone_mode) + 1) % len(modes)
        self.safe_zone_mode = modes[idx]
        self.viewer.safe_zone = self.safe_zone_mode
        self.viewer.update()
        self.message(
            "Safe zone off"
            if self.safe_zone_mode == "off"
            else f"{self.safe_zone_mode.title()} safe zone"
        )

    def toggle_loop_seam(self):
        self.navigation.audition = False
        self.loop_seam = self.loop_btn.isChecked()
        if self.loop_seam and self.preview_ready and self.edit.duration > 1500:
            self.seek(self.edit.duration - 1500)
            self.player.play()
        self.message("Loop seam preview on" if self.loop_seam else "Loop seam preview off")

    def _focus_map(self):
        return {p: m.focus_x for p, m in self.info.items()}

    def _all_beats(self):
        beats = []
        for clip in self.edit.voice + self.edit.fx:
            data = self.info.get(clip.path)
            if data and data.beats:
                beats.extend(
                    clip.start + b - clip.offset
                    for b in data.beats
                    if clip.offset <= b < clip.offset + clip.length
                )
        return sorted(set(beats))

    def auto_direct(self):
        beats = self._all_beats()
        focus_map = self._focus_map()
        summary_holder = []

        def apply(e):
            summary_holder.append(
                ai.auto_direct_edit(
                    e,
                    focus_map=focus_map,
                    beats_ms=beats or None,
                    mode=self.direction_mode.currentText().lower(),
                )
            )

        self.commit(apply, False)
        if summary_holder:
            s = summary_holder[0]
            self.message(
                f"AI directed · {s.power_words_marked} power words, {s.motions_assigned} motions"
            )

    def mark_power_words(self):
        require(self.edit.words, "Add a script or captions first.")
        self.commit(lambda e: setattr(e, "words", ai.mark_power_words(e.words)), False)
        self.message(f"Highlighted {sum(w.emphasis for w in self.edit.words)} power words")

    def tighten_gaps(self):
        require(self.edit.words, "Add a script or captions first.")
        self.use_cut(remix.tighten(self.edit, 220))
        self.message("Cut long caption gaps across all tracks")

    def snap_to_beats(self):
        beats = self._all_beats()
        require(beats, "Add audio to Voice or Effects so beats can be detected.")
        self.commit(
            lambda e: setattr(e, "video", ai.snap_scenes_to_beats(e.video, beats)), False
        )
        self.message("Snapped scene cuts to nearby audio beats")

    def ask_local_llm(self):
        require(self.edit.script.strip(), "Write a script first.")

        def show(result):
            lines = []
            if result.get("titles"):
                lines.append("Local LLM Titles:\n  • " + "\n  • ".join(result["titles"]))
            if result.get("hooks"):
                lines.append("Local LLM Hooks:\n  • " + "\n  • ".join(result["hooks"]))
            existing = self.ai_notes.toPlainText()
            self.ai_notes.setPlainText("\n\n".join(lines + ([existing] if existing else [])))
            self.message("Local Ollama suggestions ready")

        self.busy(
            "Asking local Ollama…",
            lambda: ai.local_llm_suggest(self.edit.script),
            show,
        )

    def rename_word(self):
        if self.loading or not self.selection or self.selection[0] != "words":
            return
        i = self.selection[1]
        if self.word.text() == self.edit.words[i].text:
            return

        def change(e):
            e.words[i] = replace(e.words[i], text=self.word.text().strip())
            e.script = " ".join(w.text for w in e.words)

        self.commit(change)

    def audio_duration(self, clip):
        info = self.info.get(getattr(clip, "path", None))
        return info.sound_ms if info else 0

    def shift(self, lane, i, dest, edge):
        self.commit(
            lambda e: move(
                e, lane, i, dest, edge=edge, available=self.audio_duration(getattr(e, lane)[i])
            ),
            (lane, dest if lane == "video" and not edge else i),
        )

    def remove(self):
        if self.selection:
            lane, i = self.selection

            def change(e):
                getattr(e, lane).pop(i)
                if lane == "words":
                    e.script = " ".join(w.text for w in e.words)

            self.commit(change, False)

    def breakdown(self):
        self.draft()
        self.commit(lambda e: e.breakdown(), False)

    def replace_words(self, words, arrange=False):
        def change(e):
            e.words = captions.words(words, limit=10000)
            e.script = " ".join(w.text for w in e.words)
            if arrange or not e.video:
                e.arrange(e.words)

        self.commit(change, False)
        self.left.setCurrentIndex(1)

    def voices(self):
        require(self.edit.voice, "Add narration to the Voice track first.")
        voices = sorted(self.edit.voice, key=lambda c: c.start)
        require(
            all(a.end <= b.start for a, b in zip(voices, voices[1:], strict=False)),
            "Separate overlapping voice clips before transcription.",
        )
        return voices

    def sync_script(self):
        from .editorial import align_script

        edit = self.edit
        require(edit.script.strip(), "Enter your finished script first.")
        voices = self.voices() if edit.voice else []

        def sync():
            words = (
                [w for clip in voices for w in analysis.transcribe(clip)]
                if voices
                else edit.words
            )
            return align_script(edit.script, words, edit.settings.fps)

        def apply(result):
            words, count = result
            self.commit(lambda e: setattr(e, "words", words), False)
            if self.edit.words == words:
                self.message(
                    f"Matched {count}/{len(words)} script words · check estimated gaps"
                )

        self.busy("Matching written script…", sync, apply)

    def transcribe(self):
        voices = self.voices()
        self.busy(
            "Transcribing English locally…",
            lambda: [word for clip in voices for word in analysis.transcribe(clip)],
            self.replace_words,
        )

    def import_captions(self):
        path = QFileDialog.getOpenFileName(self, "Import captions", "", CAPTIONS)[0]
        if path:
            self.replace_words(captions.load(Path(path)))

    def export_captions(self):
        require(self.edit.words, "Create or import captions first.")
        path = self.choose_output("Save captions", "Words.srt", CAPTIONS, ".srt")
        if path:
            with staged(path, True, tuple(map(Path, self.edit.assets))) as temp:
                temp.write_text(captions.dump(self.edit.words, path.suffix), encoding="utf8")

    def dragEnterEvent(self, event):
        if not self.locked and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.guard(lambda: self.import_urls(event.mimeData().urls()))
        event.acceptProposedAction()

    def import_urls(self, urls, lane=None, at=None):
        self.import_paths(
            [str(Path(u.toLocalFile()).resolve()) for u in urls if u.isLocalFile()], lane, at
        )

    def import_media(self):
        self.import_paths(QFileDialog.getOpenFileNames(self, "Add media", "", MEDIA)[0])

    def import_paths(self, paths, lane=None, at=None):
        if not paths:
            return
        require(self.engine, "Select FFmpeg in File › Media setup before importing.")
        require(len(paths) <= 250, "Import at most 250 files.")
        current = self.edit

        def add():
            if current is not self.edit or self.locked:
                self.message("Timeline changed. Repeat the drop.")
                return

            def apply(e):
                for path in paths:
                    if path not in e.assets:
                        e.assets.append(path)
                cursor = at
                index = None
                if lane == "video" and at is not None:
                    index = sum((a + b) // 2 <= at for a, b in e.intervals("video"))
                for path in paths:
                    data = self.info[path]
                    if lane == "video":
                        require(
                            data.kind != "Audio", "Drop sound on the Voice or Effects track."
                        )
                        e.add(lane, Clip(path, max(100, min(MAX, data.length))), index)
                        if index is not None:
                            index += 1
                    elif lane:
                        require(data.sound_ms, "This file has no audio stream.")
                        e.add(lane, Clip(path, data.sound_ms, cursor))
                        cursor += data.sound_ms

            self.commit(apply, False if lane else None, metadata=lane is None)
            if not lane:
                self.kind.setCurrentIndex(0)
                self.search.clear()
            for i in range(self.library.count()):
                if self.library.item(i).data(Qt.UserRole) == paths[-1]:
                    self.library.clearSelection()
                    self.library.setCurrentRow(i)
                    self.library.item(i).setSelected(True)
                    break

        self.analyze(paths, add)

    def append_asset(self, lane=None):
        paths = self.library.selected_paths()
        require(paths, "Select imported files first.")
        require(all(path in self.info for path in paths), "Media is still loading.")
        path = paths[0]
        if not lane:
            lane = "voice" if self.info[path].kind == "Audio" else "video"
        at = (
            max((c.end for c in self.edit.voice), default=0)
            if lane == "voice"
            else self.position
            if lane == "fx"
            else None
        )
        self.import_paths(paths, lane, at)

    def confirm(self):
        if (
            self.saved == self.edit and self.saved_versions == self.versions
        ) or not self.interactive:
            return True
        result = QMessageBox.question(
            self,
            APP,
            "Save changes before continuing?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        return result == QMessageBox.Discard or (result == QMessageBox.Save and self.save())

    def new(self):
        if self.confirm():
            self.reset(Edit())

    def demo(self):
        if self.confirm():
            self.reset(example())

    def director_demo(self):
        if self.confirm():
            self.reset(
                Edit.load(examples() / "studio/director.shortskit"), demo_title="Blue hour"
            )

    def open(self):
        path = QFileDialog.getOpenFileName(self, "Open project", "", FILTER)[0]
        if path:
            self.open_path(Path(path))

    def open_path(self, path, *, recover=False):
        if self.confirm():
            edit, versions = remix.load_project(path)
            self.reset(edit, None if recover else path, versions)
            if recover:
                self.saved = None
                self.header()
                self.message("Recovered · Save as a new project")

    def choose_output(self, title, default, filters, suffix):
        name = QFileDialog.getSaveFileName(self, title, default, filters)[0]
        if not name:
            return None
        target = Path(name)
        if not target.suffix:
            target = target.with_suffix(suffix)
            require(
                not target.exists(),
                f"{target} already exists. Select the full filename to replace it.",
            )
        allowed = captions.FORMATS if filters == CAPTIONS else {suffix}
        require(
            target.suffix.lower() in allowed,
            f"Choose a filename ending in {' or '.join(sorted(allowed))}",
        )
        return target

    def save(self, another=False):
        path = (
            self.path
            if self.path and not another
            else self.choose_output("Save project", "Project.shortskit", FILTER, ".shortskit")
        )
        if not path:
            return False
        remix.save_project(self.edit, self.versions, path)
        self.session.remember(path)
        self.saved_versions = self.versions
        self.path = path
        self.saved = deepcopy(self.edit)
        self.writing = False
        self.header()
        self.message("Project saved")
        return True

    def busy(self, title, fn, success, *, cleanup=None):
        require(not self.locked, "A task is already running.")
        self.locked = True
        self.pause()
        self.centralWidget().setEnabled(False)
        self.message(title)
        self.setWindowTitle(title)

        def done(result, error):
            self.locked = False
            if cleanup:
                cleanup()
            self.centralWidget().setEnabled(True)
            self.header()
            self.export_btn.setEnabled(bool(self.edit.video and self.engine))
            if error:
                self.error(error)
            else:
                success(result)

        self.run_job(fn, done)

    def export(self):
        require(self.engine, "Open File › Media setup to select FFmpeg.")
        folder = QStandardPaths.writableLocation(QStandardPaths.MoviesLocation) or str(
            Path.home()
        )
        target = self.choose_output(
            "Export vertical video",
            str(Path(folder) / "ShortsKit.mp4"),
            "MP4 video (*.mp4)",
            ".mp4",
        )
        if target:
            self.export_to(target)

    def export_to(self, target):
        require(
            not target.exists()
            or not any(
                target.samefile(path)
                for version in self.versions.values()
                for path in version.assets
            ),
            "Choose another file. A saved version uses this source.",
        )
        p = self.edit.compile()
        width = 2160 if self.resolution.currentIndex() else 1080
        overwrite = target.exists()

        def finish(_):
            self.message("Exported " + target.name)
            if self.interactive:
                QMessageBox.information(self, APP, f"Export complete\n{target}")

        self.busy(
            "Exporting " + self.resolution.currentText() + "…",
            lambda: render(p, target, overwrite, width=width),
            finish,
        )

    def closeEvent(self, event):
        if self.locked or not self.guard(self.confirm):
            event.ignore()
            return
        self.timer.stop()
        self.cancel_preview.set()
        self.seq += 1
        self.pending = False
        self.player.stop()
        self.player.setSource(QUrl())
        self.pool.waitForDone()
        self.session.clear()
        self.temp.cleanup()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    app.setStyle("Fusion")
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        from .smoke import verify

        return verify(app, Path(sys.argv[2]))
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
