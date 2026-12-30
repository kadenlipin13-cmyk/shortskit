"""Strict TOML loader and shared timeline for video and audio."""

import math
import re
import tomllib
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from . import ShortsError
from .captions import Cue, load, scenes, seconds, words
from .files import read

ANIMATIONS = ("pop", "rise", "fade", "bounce", "karaoke", "blur", "flip", "none")
CAPTION_MODES = ("single", "highlight", "phrase")
LOOKS = ("none", "amber", "glacier", "noir", "matte", "vivid")
MOTIONS = (
    "none",
    "zoom_in",
    "zoom_out",
    "pan_left",
    "pan_right",
    "punch",
    "breathe",
    "tilt_up",
    "tilt_down",
)


@dataclass(frozen=True)
class Style:
    font: str = "Arial"
    size: int = 112
    color: str = "#FFFFFF"
    outline_color: str = "#101322"
    accent_color: str = "#FFE780"
    outline: int = 5
    position: str = "lower"
    animation: str = "pop"
    caption_mode: str = "single"


@dataclass(frozen=True)
class Video:
    fps: int = 30
    crf: int = 18
    transition: str = "cut"
    fade_ms: int = 120
    motion: str = "none"
    ducking: bool = False
    voice_polish: bool = False
    look: str = "none"
    progress: bool = False


@dataclass(frozen=True)
class Track:
    path: Path
    at: int
    gain: float
    role: str = "effect"
    offset: int = 0
    length: int | None = None


@dataclass(frozen=True)
class Project:
    sources: tuple[Path, ...]
    style: Style
    video: Video
    tokens: list[Cue]
    shots: list[Cue]
    backgrounds: list[Path]
    narration: Track | None
    effects: list[Track]
    duration: int
    scene_motion: tuple[str, ...] = ()
    scene_focus: tuple[float, ...] = ()
    scene_offsets: tuple[int, ...] = ()

    @property
    def tracks(self) -> list[Track]:
        return ([self.narration] if self.narration else []) + self.effects

    def frame(self, ms: int) -> int:
        # Round absolute boundaries, never sum rounded scene lengths.
        return (ms * self.video.fps + 500) // 1000

    def cuts(self) -> list[int]:
        return [0, *[self.frame(s.start) for s in self.shots[1:]], self.frame(self.duration)]


def _table(data: object, allowed: set[str], name: str) -> dict:
    if not isinstance(data, dict):
        raise ShortsError(f"{name} must be a TOML table")
    unknown = set(data) - allowed
    if unknown:
        raise ShortsError(f"Unknown {name} setting: {sorted(unknown)[0]}")
    return data


def _integer(n: object, name: str, low: int, high: int) -> int:
    if type(n) is not int or not low <= n <= high:
        raise ShortsError(f"{name} must be an integer from {low} to {high}")
    return n


def _gain(n: object) -> float:
    if type(n) not in (int, float) or not 0 <= n <= 4:
        raise ShortsError("Audio gain must be a number from 0 to 4")
    return float(n)


def _settings(template: dict, config: dict) -> tuple[Style, Video]:
    def merged(key, model):
        allowed = set(model.__dataclass_fields__)
        return model(
            **(
                _table(template.get(key, {}), allowed, key)
                | _table(config.get(key, {}), allowed, key)
            )
        )

    style = merged("style", Style)
    video = merged("video", Video)
    if (
        not isinstance(style.font, str)
        or not re.fullmatch(r"[\w .-]{1,80}", style.font)
        or not style.font.strip()
    ):
        raise ShortsError(
            "font must be a family name using letters, numbers, spaces, dots, underscores or hyphens"
        )
    for color in (style.color, style.outline_color, style.accent_color):
        if not isinstance(color, str) or not re.fullmatch("#[0-9a-fA-F]{6}", color):
            raise ShortsError("Use #RRGGBB caption, outline and accent colors")
    _integer(style.size, "size", 20, 240)
    _integer(style.outline, "outline", 0, 16)
    _integer(video.fps, "fps", 12, 60)
    _integer(video.crf, "crf", 0, 35)
    _integer(video.fade_ms, "fade_ms", 20, 1000)
    if style.animation not in ANIMATIONS:
        raise ShortsError("animation must be " + ", ".join(ANIMATIONS[:-1]) + " or none")
    if style.caption_mode not in CAPTION_MODES:
        raise ShortsError("caption_mode must be single, highlight or phrase")
    if style.position not in ("upper", "center", "lower"):
        raise ShortsError("position must be upper, center or lower")
    if video.transition not in ("cut", "dip"):
        raise ShortsError("transition must be cut or dip")
    if video.motion not in MOTIONS:
        raise ShortsError("motion must be " + ", ".join(MOTIONS[:-1]) + " or " + MOTIONS[-1])
    if type(video.ducking) is not bool:
        raise ShortsError("ducking must be true or false")
    if type(video.voice_polish) is not bool:
        raise ShortsError("voice_polish must be true or false")
    if video.look not in LOOKS:
        raise ShortsError("look must be one of " + ", ".join(LOOKS))
    if type(video.progress) is not bool:
        raise ShortsError("progress must be true or false")
    return style, video


def project(path: Path) -> Project:
    path = path.resolve(strict=True)
    sources = [path]

    def asset(name: object, field: str) -> Path:
        if not isinstance(name, str) or not name.strip() or "\0" in name:
            raise ShortsError(f"{field} requires a local file path")
        target = (path.parent / name).resolve()
        if not target.is_file():
            raise ShortsError(f"Missing {field} asset: {target}")
        sources.append(target)
        return target

    config = _table(
        tomllib.loads(read(path)),
        {
            "captions",
            "backgrounds",
            "narration",
            "narration_gain",
            "template",
            "style",
            "video",
            "effects",
            "duration",
            "max_words",
            "scene_motion",
            "scene_focus",
        },
        "project",
    )
    template = {}
    if "template" in config:
        template = _table(
            tomllib.loads(read(asset(config["template"], "template"))),
            {"style", "video"},
            "template",
        )
    style, video = _settings(template, config)
    tokens = words(load(asset(config.get("captions"), "captions")), limit=10_000)
    shots = scenes(tokens, _integer(config.get("max_words", 8), "max_words", 1, 200))
    if len(shots) > 100:
        raise ShortsError("More than 100 scenes. Increase max_words or split the project")
    duration = (
        seconds(config["duration"], "duration") if "duration" in config else tokens[-1].end
    )
    if duration < tokens[-1].end:
        raise ShortsError("Captions run past the project duration")
    names = config.get("backgrounds")
    if not isinstance(names, list) or not names or len(names) > len(shots):
        raise ShortsError(
            f"Provide between 1 and {len(shots)} backgrounds for {len(shots)} scenes"
        )
    backgrounds = [asset(name, "background") for name in names]
    narration = None
    if "narration" in config:
        narration = Track(
            asset(config["narration"], "narration"),
            0,
            _gain(config.get("narration_gain", 1)),
            "voice",
        )
    elif "narration_gain" in config:
        raise ShortsError("narration_gain requires narration")
    raw_motions = config.get("scene_motion", [])
    if not isinstance(raw_motions, list) or len(raw_motions) > len(shots):
        raise ShortsError(f"scene_motion accepts up to {len(shots)} entries")
    for m in raw_motions:
        if m not in MOTIONS:
            raise ShortsError(f"Unknown scene_motion value: {m!r}")
    scene_motion = tuple(raw_motions)
    raw_focus = config.get("scene_focus", [])
    if not isinstance(raw_focus, list) or len(raw_focus) > len(shots):
        raise ShortsError(f"scene_focus accepts up to {len(shots)} entries")
    scene_focus_list = []
    for f in raw_focus:
        if type(f) not in (int, float) or not math.isfinite(f) or not 0 <= f <= 1:
            raise ShortsError("scene_focus values must be numbers from 0 to 1")
        scene_focus_list.append(float(f))
    scene_focus = tuple(scene_focus_list)
    effects = []
    items = config.get("effects", [])
    if not isinstance(items, list) or len(items) > 64:
        raise ShortsError("Use up to 64 [[effects]] entries")
    for raw in items:
        item = _table(raw, {"path", "at", "scene", "gain"}, "effect")
        if ("scene" in item) == ("at" in item):
            raise ShortsError("Each effect needs exactly one of scene or at")
        if "scene" in item:
            i = _integer(item["scene"], "effect scene", 1, len(shots)) - 1
            boundary = (shots[i].start * video.fps + 500) // 1000 if i else 0
            at = round(boundary * 1000 / video.fps)
        else:
            at = seconds(item["at"], "effect at")
        if at >= duration:
            raise ShortsError(f"Effect at {at} ms starts outside the project")
        effects.append(Track(asset(item.get("path"), "effect"), at, _gain(item.get("gain", 1))))
    result = Project(
        tuple(sources),
        style,
        video,
        tokens,
        shots,
        backgrounds,
        narration,
        effects,
        duration,
        scene_motion,
        scene_focus,
    )
    for token in tokens:
        if (token.end - token.start) * video.fps < 1000:
            raise ShortsError(
                f"Word at {token.start} ms is shorter than a frame. Adjust timestamps or fps"
            )
    cuts = result.cuts()
    if (
        video.transition == "dip"
        and len(shots) > 1
        and (
            video.fade_ms * video.fps < 1000
            or any((b - a) * 1000 < 2 * video.fade_ms * video.fps for a, b in pairwise(cuts))
        )
    ):
        raise ShortsError("dip needs at least one frame per fade and two fades per scene")
    return result
