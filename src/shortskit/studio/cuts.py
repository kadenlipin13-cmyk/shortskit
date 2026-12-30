"""Non-destructive, ripple-synced edits in integer milliseconds."""

from bisect import bisect_right
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from shortskit.media import MOVIE

from .model import MAX, Edit, require


def _ranges(edit, spans):
    edit.check()
    duration = edit.duration
    for span in spans:
        require(
            isinstance(span, (tuple, list)) and len(span) == 2,
            "Expected a pair of start and end times",
        )
        a, b = span
        require(
            type(a) is int and type(b) is int and 0 <= a < b <= duration,
            f"Choose an increasing time range within 0–{duration} ms",
        )
        yield a, b


def without(edit: Edit, spans: list[tuple[int, int]]) -> Edit:
    """Remove the union of the given ranges, irrespective of input order."""
    cursor = 0
    keep = []
    for a, b in sorted(_ranges(edit, spans)):
        if cursor < a:
            keep.append((cursor, a))
        cursor = max(cursor, b)
    if cursor < edit.duration:
        keep.append((cursor, edit.duration))
    return splice(edit, keep)


def _visuals(scenes, start, end, frame):
    # Absorb a sub-frame edge into its neighbor rather than leaving a gap
    # or handing FFmpeg a zero-frame scene. Inner clips have already passed check().
    parts = []
    for (a, b), clip in scenes:
        left, right = max(start, a), min(end, b)
        if left < right:
            parts.append((left, right, clip, left - a))
    if not parts:
        return []
    while len(parts) > 1 and parts[0][1] - start < frame:
        parts.pop(0)
    while len(parts) > 1 and end - parts[-1][0] < frame:
        parts.pop()
    result = []
    for i, (left, right, clip, shift) in enumerate(parts):
        length = (right if i < len(parts) - 1 else end) - (left if i else start)
        offset = clip.offset + shift if Path(clip.path).suffix.lower() in MOVIE else 0
        result.append(replace(clip, length=length, offset=offset))
    return result


def splice(edit: Edit, spans: list[tuple[int, int]]) -> Edit:
    """Assemble [start, end) ranges in order, including repeats, on every lane.

    Adjacent source ranges join without an extra transition. Captions shorter
    than one output frame disappear. Dips shrink to fit, falling back to a cut
    when even one frame of fade would be too long. Source files are untouched.
    """
    ranges = []
    for a, b in _ranges(edit, spans):
        if ranges and ranges[-1][1] == a:
            a = ranges.pop()[0]
        ranges.append((a, b))
    require(ranges, "Keep at least one range")
    if ranges == [(0, edit.duration)]:
        # Preserve draft script formatting and implicit final-shot extension.
        return deepcopy(edit)
    require(sum(b - a for a, b in ranges) <= MAX, "Keep at most ten minutes")

    result = replace(
        edit, assets=edit.assets.copy(), video=[], voice=[], fx=[], words=[], markers=[]
    )
    frame = (999 + edit.settings.fps) // edit.settings.fps
    scenes = list(zip(edit.intervals("video"), edit.video, strict=True))
    ends = [word.end for word in edit.words]
    cursor = 0
    for a, b in ranges:
        require(b - a >= frame, f"Keep at least one frame ({frame} ms) per range")
        result.video.extend(_visuals(scenes, a, b, frame))
        for lane in ("voice", "fx"):
            for clip in getattr(edit, lane):
                left, right = max(a, clip.start), min(b, clip.end)
                if left < right:
                    getattr(result, lane).append(
                        replace(
                            clip,
                            start=cursor + left - a,
                            length=right - left,
                            offset=clip.offset + left - clip.start,
                        )
                    )
        require(
            len(result.video) <= 100 and len(result.voice) + len(result.fx) <= 64,
            "This edit would exceed 100 scenes or 64 audio clips",
        )
        for i in range(bisect_right(ends, a), len(edit.words)):
            word = edit.words[i]
            if word.start >= b:
                break
            left, right = max(a, word.start), min(b, word.end)
            if right - left >= frame:
                result.words.append(
                    replace(word, start=cursor + left - a, end=cursor + right - a)
                )
        result.markers.extend(
            replace(m, ms=cursor + m.ms - a) for m in edit.markers if a <= m.ms < b
        )
        require(len(result.markers) <= 500, "Keep at most 500 markers after cutting")
        cursor += b - a

    if edit.words:
        result.script = " ".join(word.text for word in result.words)
    if len(result.video) > 1 and edit.settings.transition == "dip":
        fade = min(edit.settings.fade_ms, min(c.length for c in result.video) // 2)
        if fade < max(20, frame):
            result.settings = replace(edit.settings, transition="cut")
        else:
            result.settings = replace(edit.settings, fade_ms=fade)
    require(result.duration == cursor, "Add a visual to cover the trailing blank range")
    result.check()
    return result
