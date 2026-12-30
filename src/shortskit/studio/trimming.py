"""Selection-based timeline edits, in integer milliseconds, with no Qt dependency."""

from bisect import bisect_left
from dataclasses import replace
from pathlib import Path

from shortskit.media import AUDIO, MOVIE

from .model import MAX, VISUAL, Clip, Edit, require

SOUND = ("voice", "fx")
MEDIA = ("video", *SOUND)
ALL = (*MEDIA, "words")


def bounds(edit, selection):
    """Return the actual visible interval, including an extended last scene."""
    require(selection, "Select a clip on the timeline first.")
    lane, index = selection
    require(
        lane in ALL and 0 <= index < len(getattr(edit, lane)),
        "Select an existing timeline clip.",
    )
    if lane == "video":
        return list(edit.intervals(lane))[index]
    clip = getattr(edit, lane)[index]
    return clip.start, clip.end


def _offset(clip, advance):
    return clip.offset + advance if Path(clip.path).suffix.lower() in MOVIE else 0


def _split(clip, lane, a, b, at):
    if lane == "video":
        right = replace(clip, offset=_offset(clip, at - a))
    else:
        right = replace(clip, start=at, offset=clip.offset + at - a)
    return replace(clip, length=at - a), replace(right, length=b - at)


def _join(edit, lane, i):
    items = getattr(edit, lane)
    require(i + 1 < len(items), "Select the left half of a split first.")
    left, right = items[i : i + 2]
    a, b = bounds(edit, (lane, i))
    c, d = bounds(edit, (lane, i + 1))
    expected = _split(replace(left, length=d - a), lane, a, d, b)[1]
    require(
        b == c and replace(right, length=d - c) == expected,
        "Join needs matching adjacent clips with continuous source timing and settings.",
    )
    items[i : i + 2] = [replace(left, length=d - a)]


def _trim(edit, lane, index, clip, span, at, inside):
    a, b = span
    start, end = (at, b) if inside else (a, at)
    if lane == "words":
        return replace(clip, start=start, end=end)
    if lane in SOUND:
        return replace(clip, start=start, length=end - start, offset=clip.offset + start - a)
    # Scenes are gapless. Studio extends a final visual to cover the other tracks.
    # Don't pretend a trim succeeded when the last scene would just grow back.
    if index == len(edit.video) - 1:
        require(
            a + end - start >= replace(edit, video=[]).duration,
            "The last scene covers captions or audio. Shorten those tracks first.",
        )
    return replace(clip, length=end - start, offset=_offset(clip, start - a))


def _replacement(edit, clip, lane, path, available):
    require(path in edit.assets, "Choose a replacement in the Media panel.")
    ext = Path(path).suffix.lower()
    if lane == "video":
        require(ext in VISUAL, "Select an image or movie to replace a scene.")
    else:
        require(
            ext in AUDIO and available >= clip.length,
            "Pick analyzed audio at least as long as this clip.",
        )
    return replace(clip, path=path, offset=0)


def reorder(edit, index, dest):
    """Move a scene while preserving every visible duration, including the tail."""
    size = len(edit.video)
    require(0 <= index < size and 0 <= dest < size, "That scene is already at the edge.")
    if dest == index:
        return edit
    video = edit.video.copy()
    if size - 1 in (index, dest):
        left, end = bounds(edit, ("video", size - 1))
        video[-1] = replace(video[-1], length=end - left)
    video.insert(dest, video.pop(index))
    return replace(edit, video=video)


def _frame_shift(ms, direction, fps):
    # Preserve the subframe offset and avoid accumulating rounding drift.
    frame = round(ms * fps / 1000)
    return round((frame + direction) * 1000 / fps) - round(frame * 1000 / fps)


def apply(
    edit: Edit,
    selection,
    action: str,
    *,
    at: int = 0,
    available: int = 0,
    asset: str | None = None,
):
    """Return a checked edit and its new selection without changing the original.

    Supply audio duration for 'slip', 'extract' and sound replacements. For a
    replacement it describes the new asset. Video source in-points may loop.
    """
    a, b = bounds(edit, selection)
    lane, i = selection
    candidate = replace(edit, **{key: list(getattr(edit, key)) for key in ALL})
    items = getattr(candidate, lane)
    clip = items[i]
    if action in ("trim_in", "trim_out", "split"):
        require(type(at) is int and a < at < b, "Place the playhead inside the selected clip.")
    if action in ("earlier", "later"):
        direction = 1 if action == "later" else -1
        if lane == "video":
            dest = i + direction
            candidate = reorder(candidate, i, dest)
            selection = (lane, dest)
        else:
            shift = _frame_shift(a, direction, edit.settings.fps)
            require(0 <= a + shift < b + shift <= MAX, "No space to nudge in that direction.")
            if lane == "words":
                items[i] = replace(clip, start=a + shift, end=b + shift)
            else:
                items[i] = replace(clip, start=a + shift)
    elif action in ("trim_in", "trim_out"):
        items[i] = _trim(edit, lane, i, clip, (a, b), at, action == "trim_in")
    elif action == "pin":
        require(lane != "video", "Only sound and captions have independent start positions.")
        require(
            type(at) is int and 0 <= at <= MAX - (b - a), "Not enough room at the playhead."
        )
        items[i] = (
            replace(clip, start=at, end=at + b - a)
            if lane == "words"
            else replace(clip, start=at)
        )
    elif action in ("mute", "unity", "transfer"):
        require(lane in SOUND, "Select a voice or effects clip.")
        if action == "transfer":
            other = "fx" if lane == "voice" else "voice"
            selection = (other, len(getattr(candidate, other)))
            getattr(candidate, other).append(items.pop(i))
        else:
            items[i] = replace(clip, gain=0.0 if action == "mute" else 1.0)
    else:
        require(lane in MEDIA, "Select a scene, voice or effects clip.")
        if action == "split":
            items[i : i + 1] = _split(clip, lane, a, b, at)
            selection = (lane, i + 1)
        elif action == "join":
            _join(candidate, lane, i)
        elif action == "duplicate":
            if lane == "video":
                items[i] = duplicate = replace(clip, length=b - a)
            else:
                duplicate = replace(clip, start=b)
            items.insert(i + 1, duplicate)
            selection = (lane, i + 1)
        elif action == "replace":
            items[i] = _replacement(edit, clip, lane, asset, available)
        elif action == "extract":
            require(
                lane == "video" and Path(clip.path).suffix.lower() in MOVIE,
                "Select a movie with audio.",
            )
            require(
                available > clip.offset,
                "No audio at the scene’s source in-point. Check the waveform or source time.",
            )
            selection = ("voice", len(candidate.voice))
            candidate.voice.append(
                Clip(clip.path, min(available - clip.offset, b - a), a, offset=clip.offset)
            )
        elif action in ("slip_back", "slip_forward"):
            require(
                lane in SOUND or Path(clip.path).suffix.lower() in MOVIE,
                "Select sound or a movie.",
            )
            offset = clip.offset + _frame_shift(
                clip.offset, 1 if action == "slip_forward" else -1, edit.settings.fps
            )
            require(offset >= 0, "Source in-point cannot precede the start of the file.")
            if lane in SOUND:
                require(available > 0, "Wait for the waveform before slipping audio.")
                require(
                    offset + clip.length <= available,
                    "Slip would pass the end of the recording.",
                )
            items[i] = replace(clip, offset=offset)
        else:
            raise ValueError(f"Unknown timeline edit {action!r}")
    candidate.check()
    if lane == "video" and len(candidate.video) > 1 and edit.settings.transition == "dip":
        require(
            all(y - x >= edit.settings.fade_ms * 2 for x, y in candidate.intervals("video")),
            "The dip needs longer scenes. Shorten its fade or use Cut.",
        )
    return candidate, selection


def targets(edit, selection, beats=()):
    """Sorted drag magnets. Calculate only once per drag, never per frame."""
    points = {0, *beats}
    duration = edit.duration
    points.update(marker.ms for marker in edit.markers if marker.ms <= duration)
    for lane in ALL:
        for i, (a, b) in enumerate(edit.intervals(lane)):
            if (lane, i) != selection:
                points.update((a, b))
    return sorted(points)


def snap(points, start, length, tolerance):
    """Move the nearer edge to a magnet. Return (start, visible guide or None)."""
    best = (start, None)
    for delta in (0, length) if length else (0,):
        edge = start + delta
        i = bisect_left(points, edge)
        for point in points[max(0, i - 1) : i + 1]:
            distance = abs(point - edge)
            if (
                distance <= tolerance
                and point >= delta
                and (best[1] is None or distance < tolerance)
            ):
                best = point - delta, point
                tolerance = distance
    return best
