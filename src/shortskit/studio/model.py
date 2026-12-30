"""Editable timeline, JSON interchange, and adapter for ShortsKit's renderer."""

import json
import math
import os
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from shortskit import ShortsError, captions
from shortskit.captions import Cue
from shortskit.files import read, staged
from shortskit.media import AUDIO, IMAGE, MOVIE
from shortskit.project import MOTIONS, Project, Style, Track, Video, _gain, _integer, _settings

MAX = 600_000
MIN = 100
VISUAL = {**IMAGE, **MOVIE}
PRESETS = {
    "Lumen": (
        Style(size=146, color="#E1FF75", outline=4),
        Video(transition="dip", fade_ms=100),
    ),
    "Paper": (
        Style(font="Georgia", size=124, position="center", animation="fade", outline=2),
        Video(),
    ),
    "Signal": (
        Style(size=162, color="#FFBE66", position="upper", animation="rise", outline=8),
        Video(),
    ),
    "Pulse": (
        Style(
            size=142,
            color="#FFFFFF",
            accent_color="#FF5E5B",
            outline=5,
            position="center",
            animation="bounce",
            caption_mode="highlight",
        ),
        Video(transition="cut", motion="punch"),
    ),
    "Ember": (
        Style(size=112, accent_color="#FFBA6B", animation="blur", caption_mode="phrase"),
        Video(look="amber", progress=True),
    ),
    "Frost": (
        Style(size=122, accent_color="#83EEFA", animation="flip", caption_mode="highlight"),
        Video(look="glacier", progress=True),
    ),
    "Ink": (
        Style(
            size=114,
            font="Georgia",
            color="#FAF7E9",
            accent_color="#FAEE83",
            caption_mode="phrase",
            animation="fade",
        ),
        Video(look="noir"),
    ),
    "Cinema": (
        Style(
            font="Georgia",
            size=128,
            color="#F4F1DE",
            accent_color="#E9C46A",
            outline=3,
            position="lower",
            animation="karaoke",
            caption_mode="single",
        ),
        Video(transition="dip", fade_ms=120, motion="zoom_in", ducking=True, voice_polish=True),
    ),
}


@dataclass(frozen=True)
class Clip:
    path: str
    length: int
    start: int = 0
    gain: float = 1.0
    motion: str = "none"
    focus: float = 0.5
    offset: int = 0  # Source in-point in milliseconds, independent of timeline start.

    @property
    def end(self):
        return self.start + self.length


def timecode(ms):
    return f"{ms // 60000:02}:{ms // 1000 % 60:02}.{ms % 1000 // 10:02}"


def require(condition, message):
    if not condition:
        raise ShortsError(message)


@dataclass(frozen=True, order=True)
class Marker:
    ms: int
    label: str


@dataclass
class Edit:
    assets: list[str] = field(default_factory=list)
    video: list[Clip] = field(default_factory=list)
    words: list[Cue] = field(default_factory=list)
    voice: list[Clip] = field(default_factory=list)
    fx: list[Clip] = field(default_factory=list)
    style: Style = PRESETS["Lumen"][0]
    settings: Video = PRESETS["Lumen"][1]
    script: str = ""
    wpm: int = 150
    limit: int = 8
    markers: list[Marker] = field(default_factory=list)

    @property
    def duration(self):
        return max(
            sum(c.length for c in self.video),
            self.words[-1].end if self.words else 0,
            max((c.end for c in self.voice + self.fx), default=0),
        )

    def intervals(self, lane):
        if lane == "video":
            t = 0
            for i, c in enumerate(self.video):
                end = t + c.length if i < len(self.video) - 1 else self.duration
                yield t, end
                t += c.length
        else:
            for c in getattr(self, lane):
                yield c.start, c.end

    def arrange(self, tokens):
        """Rebuild scene boundaries and reuse the existing visual sequence."""
        self.words = captions.words(tokens, limit=10000)
        shots = captions.scenes(self.words, self.limit)
        require(
            len(shots) <= 100,
            "More than 100 scenes. Raise the word limit or shorten the script.",
        )
        paths = [c.path for c in self.video] or [
            p for p in self.assets if Path(p).suffix.lower() in VISUAL
        ]
        if paths:
            starts = [0, *[c.start for c in shots[1:]], self.words[-1].end]
            self.video = [
                replace(self.video[i % len(self.video)], length=starts[i + 1] - a)
                if self.video
                else Clip(paths[i % len(paths)], starts[i + 1] - a)
                for i, a in enumerate(starts[:-1])
            ]

    def breakdown(self):
        self.arrange(captions.split_script(self.script, self.wpm, self.limit))

    def add(self, lane, clip, index=None):
        if clip.path not in self.assets:
            self.assets.append(clip.path)
        items = getattr(self, lane)
        items.insert(len(items) if index is None else index, clip)

    def check(self):
        require(
            isinstance(self.script, str) and len(self.script) <= 100000,
            "Invalid or excessively long script",
        )
        require(
            len(self.assets) <= 250
            and len(self.video) <= 100
            and len(self.voice) + len(self.fx) <= 64,
            "Limit per project is 250 assets, 100 scenes and 64 audio clips",
        )
        require(
            isinstance(self.markers, list) and len(self.markers) <= 500,
            "Up to 500 markers per cut",
        )
        for marker in self.markers:
            _integer(marker.ms, "Marker position", 0, MAX)
            require(
                isinstance(marker.label, str)
                and 1 <= len(marker.label) <= 80
                and marker.label.strip()
                and marker.label.isprintable(),
                "Use a marker label of 1–80 printable characters",
            )
        require(
            [m.ms for m in self.markers] == sorted({m.ms for m in self.markers}),
            "Markers must have distinct, increasing times",
        )
        _integer(self.wpm, "Words/min", 30, 400)
        _integer(self.limit, "Words/scene", 1, 200)
        _settings({}, self.template())
        require(len(self.words) <= 10000, "Up to 10,000 words per project")
        if self.words:
            for c in self.words:
                _integer(c.start, "Caption position", 0, MAX)
                _integer(c.end, "Caption end", 1, MAX)
                require(
                    isinstance(c.text, str)
                    and c.text == c.text.strip()
                    and len(c.text.split()) == 1,
                    "Each caption must be one word",
                )
                require(
                    (c.end - c.start) * self.settings.fps >= 1000,
                    "Each word needs at least one frame",
                )
            captions.checked(self.words)
        for lane in ("video", "voice", "fx"):
            for clip in getattr(self, lane):
                require(clip.path in self.assets, "Timeline references an unknown asset")
                require(
                    Path(clip.path).suffix.lower() in (VISUAL if lane == "video" else AUDIO),
                    "Wrong type of media for this track",
                )
                _integer(
                    clip.length,
                    "Clip length",
                    (999 + self.settings.fps) // self.settings.fps if lane == "video" else 1,
                    MAX,
                )
                _integer(clip.start, "Clip position", 0, MAX)
                _integer(clip.offset, "Source offset", 0, MAX)
                if lane == "video" and Path(clip.path).suffix.lower() in IMAGE:
                    require(clip.offset == 0, "Still images must have zero source offset")
                _gain(clip.gain)
                require(clip.motion in MOTIONS, f"Unknown clip motion: {clip.motion}")
                require(
                    type(clip.focus) in (int, float)
                    and math.isfinite(clip.focus)
                    and 0.0 <= clip.focus <= 1.0,
                    "Clip focus must be between 0 and 1",
                )
        require(self.duration <= MAX, "Studio supports up to ten minutes per project")

    def compile(self):
        self.check()
        require(self.video, "Add an image or video to the Scene track first.")
        shots = [Cue(a, b, "") for a, b in self.intervals("video")]
        settings = self.settings
        if settings.transition == "dip" and len(shots) > 1:
            shortest = min(c.end - c.start for c in shots)
            require(
                shortest >= 2 * settings.fade_ms,
                "A scene is too short for the dip. Shorten the fade or use Cut.",
            )
        return Project(
            tuple(Path(p) for p in self.assets),
            self.style,
            settings,
            self.words,
            shots,
            [Path(c.path) for c in self.video],
            None,
            [
                Track(Path(c.path), c.start, c.gain, "voice", c.offset, c.length)
                for c in self.voice
            ]
            + [
                Track(Path(c.path), c.start, c.gain, "effect", c.offset, c.length)
                for c in self.fx
            ],
            self.duration,
            tuple(c.motion for c in self.video),
            tuple(float(c.focus) for c in self.video),
            tuple(c.offset for c in self.video),
        )

    def template(self):
        return {"style": asdict(self.style), "video": asdict(self.settings)}

    def apply_template(self, data):
        require(
            isinstance(data, dict) and set(data) == {"style", "video"},
            "Expected a Studio style and video template",
        )
        self.style, self.settings = _settings({}, data)

    def to_data(self, path):
        """Serialize relative to the project file, without writing to disk."""
        self.check()
        data = asdict(self)
        if not self.markers:
            del data["markers"]
        for key in ("video", "voice", "fx"):
            for c in data[key]:
                c["path"] = self.assets.index(c["path"])
                if not c["offset"]:
                    c.pop("offset")
                if c["motion"] == "none":
                    c.pop("motion")
                if abs(c["focus"] - 0.5) < 1e-4:
                    c.pop("focus")
        for w in data["words"]:
            if not w["emphasis"]:
                w.pop("emphasis")

        base = path.parent.resolve()

        def relative(p):
            try:
                return Path(os.path.relpath(Path(p).resolve(), base)).as_posix()
            except ValueError:
                return p

        data["assets"] = [relative(p) for p in self.assets]
        data["format"] = "shortskit/1"
        return data

    def save(self, path):
        save_json(path, self.to_data(path), self.assets)

    @classmethod
    def load(cls, path):
        return cls.from_data(json.loads(read(path)), path)

    @classmethod
    def from_data(cls, data, path):
        """Load a serialized edit relative to its containing project file."""
        d = data
        require(
            isinstance(d, dict) and d.get("format") == "shortskit/1",
            "Unrecognized Studio project",
        )
        try:
            edit = cls(script=d["script"], limit=d["limit"], wpm=d["wpm"])
            marks = d.get("markers", [])
            require(isinstance(marks, list) and len(marks) <= 500, "Invalid marker list")
            edit.markers = [Marker(**m) for m in marks]
            edit.apply_template({"style": d["style"], "video": d["settings"]})
            require(
                isinstance(d["assets"], list) and len(d["assets"]) <= 250, "Invalid media list"
            )
            for item in d["assets"]:
                require(
                    isinstance(item, str)
                    and not item.startswith(("//", "\\\\"))
                    and Path(item).suffix.lower() in (VISUAL | AUDIO),
                    "Invalid local asset",
                )
                source = (path.parent.resolve() / item).resolve()
                require(source.is_file(), f"Missing media. Restore the file at {source}")
                edit.assets.append(str(source))
            for lane in ("video", "voice", "fx"):
                for c in d[lane]:
                    idx = _integer(c["path"], "Asset index", 0, len(edit.assets) - 1)
                    getattr(edit, lane).append(Clip(**{**c, "path": edit.assets[idx]}))
            edit.words = [Cue(**c) for c in d["words"]]
            edit.check()
            return edit
        except (TypeError, KeyError, IndexError, AttributeError) as exc:
            raise ShortsError(f"Invalid Studio project data ({exc})") from exc


def save_json(path, data, assets, *, force=True):
    with staged(path, force, tuple(map(Path, assets))) as temp:
        encoded = json.dumps(data, ensure_ascii=False, indent=2).encode("utf8")
        require(len(encoded) <= 4_000_000, "Project exceeds the 4 MB file limit")
        temp.write_bytes(encoded)


def trim_audio(clip: Clip, available: int, *, offset=None, length=None):
    """Trim against actual media bounds, preserving the start on the timeline."""
    start = clip.offset if offset is None else offset
    require(available > 0, "Wait for the audio waveform before trimming.")
    require(0 <= start < available, "Choose a source in-point before the end of the recording.")
    limit = min(available - start, MAX - clip.start)
    return replace(
        clip, offset=start, length=max(1, min(limit, clip.length if length is None else length))
    )


def move(edit, lane, index, destination, *, edge=False, available=0):
    items = getattr(edit, lane)
    clip = items[index]
    if lane == "video":
        if edge:
            a, _ = list(edit.intervals(lane))[index]
            items[index] = replace(clip, length=max(MIN, destination - a))
        else:
            items.insert(destination, items.pop(index))
    elif lane == "words":
        low = items[index - 1].end if index else 0
        high = items[index + 1].start if index + 1 < len(items) else MAX
        length = clip.end - clip.start
        if edge:
            items[index] = replace(
                clip,
                end=min(
                    high,
                    max(
                        clip.start + (999 + edit.settings.fps) // edit.settings.fps, destination
                    ),
                ),
            )
        else:
            start = min(high - length, max(low, destination))
            items[index] = replace(clip, start=start, end=start + length)
    elif edge:
        items[index] = trim_audio(clip, available, length=destination - clip.start)
    else:
        items[index] = replace(clip, start=max(0, min(MAX - clip.length, destination)))
