"""Transport math and project navigation without player or Qt dependencies."""

import re
from pathlib import Path

from shortskit.media import IMAGE, MOVIE

from . import cuts
from .model import Marker, require


def parse_time(value, position, duration):
    match = re.fullmatch(r"([+-]?)(?:(\d{1,2}):)?(\d{1,3})(?:[.,](\d{1,3}))?", value.strip())
    require(match, "Enter seconds or MM:SS.mmm. Use + or - for a relative jump.")
    sign, minute, second, fraction = match.groups()
    require(minute is None or int(second) < 60, "Seconds after a colon must be under 60.")
    ms = (int(minute or 0) * 60 + int(second)) * 1000 + int((fraction or "").ljust(3, "0"))
    if sign:
        ms = position + (ms if sign == "+" else -ms)
    require(0 <= ms <= duration, "That jump falls outside this timeline.")
    return ms


def step_frame(ms, direction, fps):
    return max(0, round((round(ms * fps / 1000) + direction) * 1000 / fps))


def adjacent(points, position, direction):
    # Ignore a 1 ms discrepancy introduced by the Qt startup frame.
    choices = [t for t in points if (t - position) * direction > 1]
    require(choices, "No further match in this direction.")
    return min(choices) if direction > 0 else max(choices)


def put_marker(edit, ms, label):
    require(0 <= ms <= edit.duration, "Choose a time within the current edit.")
    edit.markers = sorted([m for m in edit.markers if m.ms != ms] + [Marker(ms, label.strip())])


def range_edit(edit, start, end, mode):
    require(
        type(start) is int and type(end) is int and 0 <= start < end <= edit.duration,
        "Set In and Out on the timeline first.",
    )
    if mode == "remove":
        return cuts.without(edit, [(start, end)])
    if mode == "repeat":
        spans = [(0, end), (start, edit.duration)]
    else:
        require(mode == "keep", "Choose keep, remove or repeat.")
        spans = [(start, end)]
    return cuts.splice(edit, spans)


def used_assets(edit):
    return {clip.path for clip in edit.video + edit.voice + edit.fx}


def filter_assets(edit, query, kind, order, info):
    used = used_assets(edit)
    results = []
    terms = query.casefold().split()
    for path in edit.assets:
        p = Path(path)
        if not all(t in p.name.casefold() for t in terms):
            continue
        ext = p.suffix.lower()
        category = "Image" if ext in IMAGE else "Video" if ext in MOVIE else "Audio"
        if (
            kind in ("All", category)
            or (kind == "Unused" and path not in used)
            or (kind == "Used" and path in used)
        ):
            results.append(path)
    if order == "Name":
        results.sort(key=lambda p: Path(p).name.casefold())
    if order == "Longest":
        results.sort(key=lambda p: info[p].length if p in info else 0, reverse=True)
    return results


def gap_points(edit, minimum=500):
    cursor = 0
    for word in edit.words:
        if word.start - cursor >= minimum:
            yield cursor
        cursor = word.end
    if edit.words and edit.duration - cursor >= minimum:
        yield cursor


def position_label(ms):
    return f"{ms // 60000:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def chapter_text(markers):
    return "\n".join(f"{position_label(m.ms)}  {m.label}" for m in markers)


def match_commands(commands, query):
    tokens = query.casefold().split()
    return [c for c in commands if all(t in (c[0] + " " + c[1]).casefold() for t in tokens)]
