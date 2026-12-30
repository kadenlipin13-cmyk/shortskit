"""Bounded mono envelope analysis for offline Studio edits.

Levels are sample estimates on 16 kHz mono PCM before mastering. They do not
measure integrated LUFS, true peak, or the final stereo mix.
"""

import hashlib
import math
from dataclasses import replace
from itertools import combinations
from statistics import median

from shortskit.ai import _unpack_s16

from . import analysis
from .cuts import without
from .model import MAX, Edit, require

_RATE = 16000
_STEP = 20  # milliseconds
_FRAME = _RATE * _STEP // 1000


def _db(value):
    return round(max(-96.0, 20 * math.log10(max(value, 1e-6))), 1)


def _stamp(edit):
    # Reject analyses that describe an earlier revision of the timeline.
    state = (edit.voice, edit.fx, edit.words, edit.video, edit.settings.fps)
    return hashlib.sha256(repr(state).encode()).hexdigest()


def _frames(clip):
    samples = _unpack_s16(analysis.pcm(clip.path, _RATE, clip.offset, clip.length))
    require(
        samples and len(samples) * 1000 >= (clip.length - 20) * _RATE,
        "The audio ends before its timeline clip. Shorten the clip and scan again.",
    )
    rms, peaks = [], []
    for i in range(0, len(samples), _FRAME):
        frame = samples[i : i + _FRAME]
        rms.append(math.sqrt(sum(x * x for x in frame) / len(frame)) / 32768)
        peaks.append(max(max(frame), -min(frame)) / 32768)
    return rms, peaks


def _runs(mask):
    left = None
    for i, value in enumerate(mask):
        if value and left is None:
            left = i
        elif not value and left is not None:
            yield left, i
            left = None
    if left is not None:
        yield left, len(mask)


def _issue(start, end, title, detail):
    return {"start": start, "end": end, "title": title, "detail": detail}


def _measure(lane, index, clip, voice, fx, protected, issues):
    rms, peaks = _frames(clip)
    peak = max(peaks)
    # Estimate the active part independently of silence at either end.
    strong = sorted(rms)[int(0.9 * len(rms))]
    gate = max(0.0003, min(0.003, strong * 0.025))
    active = [value for value in rms if value > max(gate, strong * 0.10)]
    level = math.sqrt(sum(x * x for x in active) / max(1, len(active)))
    target = 10 ** ((-18 if lane == "voice" else -26) / 20)
    gain = clip.gain
    if clip.gain and level:
        # A little peak headroom, and never amplify a near-silent track unboundedly.
        gain = round(min(4.0, target / level, 0.85 / peak), 3)
    label = f"{lane.upper()} {index + 1}"
    if clip.gain and _db(level * clip.gain) < (-32 if lane == "voice" else -42):
        issues.append(
            _issue(
                clip.start,
                clip.end,
                "Quiet clip",
                f"{label} measures {_db(level * clip.gain)} dBFS active RMS. Check the recording and gain.",
            )
        )
    # Merge contiguous hot frames rather than reporting each clipped sample.
    hot = [bool(clip.gain and (p >= 0.999 or p * clip.gain >= 1)) for p in peaks]
    for i, j in _runs(hot):
        start = clip.start + i * _STEP
        if start >= clip.end:
            break
        issues.append(
            _issue(
                start,
                min(clip.end, clip.start + j * _STEP),
                "Clipping risk",
                f"{label} reaches full scale in the recording or after gain. Check the source and reduce gain.",
            )
        )
    for i, value in enumerate(rms):
        start = clip.start + i * _STEP
        end = min(clip.end, start + _STEP)
        if start >= end:
            break
        for k in range(start // _STEP, (end - 1) // _STEP + 1):
            if lane == "fx" or not clip.gain or value > gate:
                protected[k] = True
            if lane == "voice" and value > gate:
                voice[k] = max(voice[k], value * clip.gain)
            elif lane == "fx":
                fx[k] = max(fx[k], value * clip.gain)
    return {
        "lane": lane,
        "index": index,
        "start": clip.start,
        "end": clip.end,
        "peak_db": _db(peak * clip.gain),
        "rms_db": _db(level * clip.gain),
        "gain": clip.gain,
        "suggested_gain": gain,
    }


def _words(edit, voice, protected, issues):
    strength = []
    for word in edit.words:
        i, j = word.start // _STEP, (word.end - 1) // _STEP + 1
        protected[i:j] = [True] * (j - i)
        power = sum(value * value for value in voice[i:j]) / (j - i)
        strength.append(_db(math.sqrt(power)))
        if edit.voice and not any(voice[max(i - 6, 0) : j + 6]):
            issues.append(
                _issue(
                    word.start,
                    word.end,
                    "Check caption timing",
                    f"“{word.text[:70]}” has no nearby voice activity. Review timing or muted audio.",
                )
            )
    # Compare each word to the surrounding delivery, rather than highlighting
    # every word from the loudest speaker in a multi-take edit.
    accents = []
    for i, value in enumerate(strength):
        neighbors = [v for v in strength[max(0, i - 4) : i + 5] if v > -60]
        if len(neighbors) >= 3 and value >= median(neighbors) + 3:
            accents.append((value - median(neighbors), i))
    chosen = set()
    for _, i in sorted(accents, key=lambda x: -x[0]):
        if i - 1 not in chosen and i + 1 not in chosen:
            chosen.add(i)
        if len(chosen) >= max(1, len(strength) // 5):
            break
    return strength, sorted(chosen)


def _pauses(edit, voice, protected):
    bounds = [i for i, value in enumerate(voice) if value]
    if not bounds:
        return []
    gaps = []
    for a, b in _runs([not v for v in protected]):
        if a <= bounds[0] or b > bounds[-1] or (b - a) * _STEP < 700:
            continue
        # Keep 180 ms on each side to avoid taking consonants and breath tails.
        gaps.append((a * _STEP + 180, b * _STEP - 180))
    # At most one extra video scene per cut. Count every split recording.
    keep = []
    audio_room = 64 - len(edit.voice) - len(edit.fx)
    for a, b in sorted(gaps, key=lambda pair: pair[0] - pair[1]):
        splits = sum(c.start < a and c.end > b for c in edit.voice)
        if splits <= audio_room and len(edit.video) + len(keep) < 100:
            keep.append((a, b))
            audio_room -= splits
    return sorted(keep)


def analyze(edit: Edit) -> dict:
    """Return JSON-safe timeline findings, suggested gains and removable gaps."""
    edit.check()
    clips = [
        (lane, i, c) for lane in ("voice", "fx") for i, c in enumerate(getattr(edit, lane))
    ]
    require(clips, "Add a voice recording or effects before scanning audio.")
    require(
        sum(clip.length for _, _, clip in clips) <= MAX * 4,
        "Scan at most 40 minutes of combined audio at once. Try a shorter excerpt.",
    )
    n = (edit.duration + _STEP - 1) // _STEP
    voice, fx = [0.0] * n, [0.0] * n
    # Only shorten the interior of a recording. A gap between two takes can
    # be intentional room for a title card or a reaction shot.
    recorded = [False] * n
    for clip in edit.voice:
        for i in range((clip.start + _STEP - 1) // _STEP, clip.end // _STEP):
            recorded[i] = True
    protected = [not value for value in recorded]
    issues = []
    levels = [_measure(lane, i, clip, voice, fx, protected, issues) for lane, i, clip in clips]
    for (i, left), (j, right) in combinations(enumerate(edit.voice), 2):
        start, end = max(left.start, right.start), min(left.end, right.end)
        if left.gain and right.gain and start < end:
            issues.append(
                _issue(
                    start,
                    end,
                    "Voice overlap",
                    f"Voice clips {i + 1} and {j + 1} overlap. Check for competing speech.",
                )
            )
    for a, b in _runs([v > 0 and f >= v for v, f in zip(voice, fx, strict=True)]):
        if b - a >= 10:
            issues.append(
                _issue(
                    a * _STEP,
                    min(edit.duration, b * _STEP),
                    "Effects may mask speech",
                    "Effects meet or exceed the voice level before ducking. Listen and adjust the mix.",
                )
            )
    strength, emphasis = _words(edit, voice, protected, issues)
    issues.sort(key=lambda issue: issue["start"])
    return {
        "levels": levels,
        "strength": strength,
        "emphasis": emphasis,
        "issues": issues[:200],
        "issue_count": len(issues),
        "pauses": _pauses(edit, voice, protected),
        "revision": _stamp(edit),
    }


def apply(edit: Edit, report: dict, action: str) -> Edit:
    """Apply one suggestion from analyze() to a new edit without modifying its input."""
    require(report.get("revision") == _stamp(edit), "The timeline changed. Scan audio again.")
    if action == "pauses":
        require(report["pauses"], "No long internal pauses clear of captions and effects.")
        result = without(edit, report["pauses"])
        # A time-only adjustment should preserve draft script formatting.
        result.script = edit.script
    elif action == "emphasis":
        chosen = set(report["emphasis"])
        result = replace(
            edit,
            words=[
                replace(w, emphasis=True) if i in chosen else w
                for i, w in enumerate(edit.words)
            ],
        )
        require(
            result != edit,
            "No new accents found. Use timed words and a dynamic voice recording.",
        )
    else:
        require(action == "level", "Choose level, emphasis or pauses.")
        result = replace(edit, voice=list(edit.voice), fx=list(edit.fx))
        for level in report["levels"]:
            lane = getattr(result, level["lane"])
            idx = level["index"]
            lane[idx] = replace(lane[idx], gain=level["suggested_gain"])
        require(
            result != edit, "No level changes needed. Silent or muted clips are left alone."
        )
    result.check()
    return result
