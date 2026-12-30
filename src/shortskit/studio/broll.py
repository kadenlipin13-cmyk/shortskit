"""Suggest cutaways from local filenames without reading media or sending data."""

import math
import re
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

from .cuts import _visuals
from .model import VISUAL, Clip, Edit, require
from .story import _IGNORED, _boundaries, _terms


def _unused(edit):
    used = {c.path for c in edit.video}
    return [p for p in edit.assets if p not in used and Path(p).suffix.lower() in VISUAL]


def suggestions(edit: Edit) -> list[dict]:
    """Match phrase terms to unused filenames. Prefer distinctive and emphasized words."""
    edit.check()
    if not edit.video or not edit.words:
        return []
    assets = _unused(edit)
    index = defaultdict(list)
    for path in assets:
        stem = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", Path(path).stem)
        for term in sorted(set(_terms(stem)) - _IGNORED):
            if len(term) > 1 and not term.isnumeric():
                index[term].append(path)
    if not index:
        return []
    result = []
    counts = Counter()
    for i, j in pairwise(_boundaries(edit)):
        words = edit.words[i:j]
        weights = Counter()
        for word in words:
            for t in _terms(word.text):
                if t in index:
                    weights[t] = max(weights[t], 2 if word.emphasis else 1)
        scores = Counter()
        for term, weight in weights.items():
            matches = index[term]
            value = weight * (1 + math.log(len(assets) / len(matches)))
            for path in matches:
                scores[path] += value / (1 + 0.25 * counts[path])
        if not scores:
            continue
        path = max(scores, key=scores.get)
        counts[path] += 1
        labels = [t for t in weights if path in index[t]]
        result.append(
            {
                "start": words[0].start,
                "end": words[-1].end,
                "path": path,
                "title": Path(path).name,
                "detail": "Matched " + ", ".join(labels[:5]),
            }
        )
        if len(result) == 24:
            break
    return result


def apply(edit: Edit, items: list[dict]) -> Edit:
    """Replace visuals in the selected intervals, preserving original source time."""
    edit.check()
    require(edit.video, "Add a scene before placing cutaways.")
    require(1 <= len(items) <= 24, "Select 1 to 24 cutaways.")
    available = set(_unused(edit))
    frame = (999 + edit.settings.fps) // edit.settings.fps
    for item in items:
        require(
            isinstance(item, dict)
            and isinstance(item.get("path"), str)
            and item["path"] in available,
            "Select an unused visual from this project.",
        )
        a, b = item.get("start"), item.get("end")
        require(
            type(a) is int
            and type(b) is int
            and 0 <= a < b <= edit.duration
            and b - a >= frame,
            "Cutaways must contain at least one frame inside the project.",
        )
    scenes = list(zip(edit.intervals("video"), edit.video, strict=True))
    video = []
    cursor = 0
    for item in sorted(items, key=lambda x: x["start"]):
        start, end = item["start"], item["end"]
        require(start >= cursor, "Cutaways cannot overlap.")
        if start - cursor < frame:
            start = cursor
        else:
            video.extend(_visuals(scenes, cursor, start, frame))
        video.append(Clip(item["path"], end - start))
        cursor = end
    tail = edit.duration - cursor
    if tail < frame:
        video[-1] = replace(video[-1], length=video[-1].length + tail)
    else:
        video.extend(_visuals(scenes, cursor, edit.duration, frame))
    settings = edit.settings
    if settings.transition == "dip" and len(video) > 1:
        fade = min(settings.fade_ms, min(c.length for c in video) // 2)
        if fade < max(20, frame):
            settings = replace(settings, transition="cut")
        else:
            settings = replace(settings, fade_ms=fade)
    result = replace(
        edit,
        video=video,
        settings=settings,
        voice=edit.voice.copy(),
        fx=edit.fx.copy(),
        words=edit.words.copy(),
        assets=edit.assets.copy(),
    )
    result.check()
    return result
