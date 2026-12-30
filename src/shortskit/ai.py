"""Built-in local AI engine for pacing, NLP emphasis, audio beats/VAD, and visual focus.

Everything here runs 100% locally with the Python standard library — no cloud API,
no API key, and no extra dependencies. An optional Ollama bridge only connects to
loopback addresses (127.0.0.1, localhost, ::1).
"""

import json
import math
import re
import sys
import urllib.error
import urllib.request
from array import array
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from typing import Any
from urllib.parse import urlparse

from . import ShortsError
from .captions import Cue
from .project import Style, Video

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "by",
        "for",
        "from",
        "had",
        "has",
        "have",
        "he",
        "her",
        "him",
        "his",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "out",
        "she",
        "so",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "they",
        "this",
        "to",
        "up",
        "us",
        "was",
        "we",
        "were",
        "what",
        "when",
        "who",
        "will",
        "with",
        "you",
        "your",
    }
)

_IMPACT_WORDS = frozenset(
    {
        "alone",
        "always",
        "banned",
        "billion",
        "break",
        "broke",
        "broken",
        "cannot",
        "can't",
        "caught",
        "change",
        "changes",
        "crazy",
        "dark",
        "dead",
        "disappear",
        "don't",
        "escape",
        "every",
        "everything",
        "except",
        "failed",
        "fast",
        "finally",
        "first",
        "forever",
        "found",
        "free",
        "gone",
        "hidden",
        "huge",
        "impossible",
        "instant",
        "last",
        "lie",
        "lied",
        "lost",
        "million",
        "mistake",
        "money",
        "must",
        "never",
        "nobody",
        "nothing",
        "now",
        "only",
        "realized",
        "rule",
        "run",
        "scared",
        "secret",
        "shock",
        "silent",
        "stole",
        "stop",
        "stopped",
        "suddenly",
        "thousand",
        "trapped",
        "truth",
        "twist",
        "until",
        "vanished",
        "wait",
        "warning",
        "watch",
        "win",
        "won",
        "won't",
        "worst",
        "wrong",
        "zero",
    }
)

_WEAK_OUTRO_PHRASES = (
    "thanks for watching",
    "thank you for watching",
    "like and subscribe",
    "follow for more",
    "drop a comment",
    "comment below",
    "part two",
    "part 2",
    "see you next time",
    "hit the bell",
)

_MOTION_CYCLE = ("punch", "pan_right", "zoom_out", "pan_left", "zoom_in")


@dataclass(frozen=True, slots=True)
class Finding:
    severity: str
    category: str
    message: str
    timestamp_ms: int | None = None


@dataclass(frozen=True)
class RetentionReport:
    score: int
    grade: str
    wpm: int
    avg_cut_ms: int
    hook_ok: bool
    loop_score: int
    scene_scores: list[int]
    findings: list[Finding]
    power_words: list[str]
    titles: list[str]
    hook_tips: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DirectSummary:
    power_words_marked: int
    motions_assigned: int
    focuses_applied: int
    ducking_enabled: bool
    voice_polish_enabled: bool
    report: RetentionReport


def _clean_word(text: str) -> str:
    return re.sub(r"^[^\w$%]+|[^\w$%]+$", "", text.lower())


def _grade(score: int) -> str:
    if score >= 92:
        return "A+"
    if score >= 82:
        return "A"
    if score >= 70:
        return "B"
    if score >= 55:
        return "C"
    return "D"


def score_word_emphasis(tokens: list[Cue]) -> list[float]:
    """Score each token in [0.0, 1.0] for visual caption emphasis."""
    if not tokens:
        return []
    total_ms = max(1, tokens[-1].end)
    scores: list[float] = []
    for cue in tokens:
        raw = cue.text.strip()
        clean = _clean_word(raw)
        if not clean or (clean in _STOPWORDS and not re.search(r"\d", raw)):
            scores.append(0.0)
            continue
        score = 0.0
        if re.search(r"[\d$%]", raw):
            score += 0.55
        if clean in _IMPACT_WORDS:
            score += 0.42
        if raw.rstrip("\"'”’)]").endswith(("!", "?")):
            score += 0.35
        letters = re.sub(r"[^A-Za-z]", "", raw)
        if len(letters) >= 2 and letters.isupper():
            score += 0.35
        if len(clean) >= 7:
            score += 0.18
        if cue.start < 3000:
            score += 0.15
        progress = cue.start / total_ms
        if 0.70 <= progress <= 0.95:
            score += 0.10
        scores.append(round(min(1.0, score), 3))
    return scores


def mark_power_words(tokens: list[Cue], max_ratio: float = 0.25) -> list[Cue]:
    """Mark high-impact words with emphasis=True while keeping visual spacing."""
    if not tokens:
        return []
    scores = score_word_emphasis(tokens)
    cap = max(1, round(len(tokens) * max_ratio))
    ranked = sorted(
        ((score, i) for i, score in enumerate(scores) if score >= 0.42),
        key=lambda pair: (-pair[0], pair[1]),
    )
    chosen: set[int] = {i for i, word in enumerate(tokens) if word.emphasis}
    for score, idx in ranked:
        if len(chosen) >= cap:
            break
        raw = tokens[idx].text
        is_peak = bool(re.search(r"\d|[!?]$", raw)) and score >= 0.7
        if not is_peak and ((idx - 1) in chosen or (idx + 1) in chosen):
            continue
        chosen.add(idx)
    return [replace(cue, emphasis=(i in chosen)) for i, cue in enumerate(tokens)]


def suggest_titles(tokens: list[Cue]) -> list[str]:
    """Generate three punchy 2-5 word titles locally from salient phrases."""
    if not tokens:
        return []
    scores = score_word_emphasis(tokens)
    titles: list[str] = []

    def add(candidate: str) -> None:
        cleaned = " ".join(w.strip(".,!?;:\"'“”‘’()[]") for w in candidate.split())
        if not cleaned:
            return
        words = cleaned.split()[:5]
        label = " ".join(w.capitalize() if not w.isupper() else w for w in words)
        if label and label not in titles:
            titles.append(label)

    # 1. Strongest non-stopword bigram/trigram window.
    best_span = max(
        range(len(tokens)),
        key=lambda i: (
            sum(scores[i : i + 3])
            + (0.2 if _clean_word(tokens[i].text) not in _STOPWORDS else 0.0)
        ),
    )
    span_words = [
        tokens[j].text
        for j in range(best_span, min(len(tokens), best_span + 3))
        if tokens[j].text.strip()
    ]
    add(" ".join(span_words))

    # 2. Opening hook phrase without filler.
    hook_words = [
        t.text
        for t in tokens[:6]
        if _clean_word(t.text) not in {"so", "um", "uh", "well", "hey", "guys"}
    ]
    add(" ".join(hook_words[:4]))

    # 3. Single strongest impact word pair / contrast title.
    top_indices = sorted(
        (i for i in range(len(tokens)) if scores[i] > 0),
        key=lambda i: -scores[i],
    )
    if top_indices:
        idx = top_indices[0]
        start = max(0, idx - 1)
        end = min(len(tokens), idx + 2)
        add(" ".join(t.text for t in tokens[start:end]))
    if len(titles) < 3 and len(tokens) >= 2:
        add(" ".join(t.text for t in tokens[-3:]))
    return titles[:3]


def suggest_hook_tips(tokens: list[Cue], duration_ms: int) -> list[str]:
    """Provide concrete, actionable tips for tightening the first 3 seconds."""
    tips: list[str] = []
    if not tokens:
        return ["Add captions or a script so the local AI can inspect your hook."]
    if tokens[0].start > 350:
        tips.append(
            f"Trim the {tokens[0].start} ms lead-in before your first word for instant motion."
        )
    hook_tokens = [t for t in tokens if t.start < 3000]
    hook_text = " ".join(_clean_word(t.text) for t in hook_tokens)
    if re.match(r"^(hey|hi|hello|welcome|today|in this video|guys)\b", hook_text):
        tips.append(
            "Replace the greeting intro with the conflict, rule, or payoff immediately."
        )
    if not any(
        re.search(r"[\d!?]", t.text) or _clean_word(t.text) in _IMPACT_WORDS
        for t in hook_tokens
    ):
        tips.append("Add a concrete number, stakes word, or surprise in the first 3 seconds.")
    if duration_ms > 15_000 and len(hook_tokens) < 6:
        tips.append(
            "Speak faster or tighten spacing in the opening 3 seconds (target 8–12 words)."
        )
    if not tips:
        tips.append("Strong opening hook: fast start with clear stakes inside 3 seconds.")
    return tips


def analyze_retention(
    tokens: list[Cue],
    shots: list[Cue],
    duration_ms: int,
    style: Style,
    video: Video,
    *,
    scene_motion: Sequence[str] = (),
    dead_air: Sequence[tuple[int, int]] = (),
) -> RetentionReport:
    """Evaluate pacing, hook strength, safe zones, loop seam, and per-scene energy."""
    findings: list[Finding] = []
    safe_dur = max(1, duration_ms)
    wpm = round(len(tokens) * 60_000 / safe_dur) if tokens else 0
    avg_cut_ms = round(safe_dur / max(1, len(shots))) if shots else safe_dur
    scores = score_word_emphasis(tokens)
    power_words = list(
        dict.fromkeys(
            _clean_word(t.text) or t.text
            for t, s in zip(tokens, scores, strict=True)
            if t.emphasis or s >= 0.42
        )
    )[:10]

    total = 100
    hook_ok = True
    if not tokens:
        hook_ok = False
        total -= 25
        findings.append(
            Finding("warn", "hook", "No captions yet — add a script or transcribe.")
        )
    else:
        if tokens[0].start > 350:
            hook_ok = False
            total -= 12
            findings.append(
                Finding(
                    "warn",
                    "hook",
                    f"Slow start: first word begins at {tokens[0].start} ms.",
                    tokens[0].start,
                )
            )
        opening = " ".join(_clean_word(t.text) for t in tokens[:6])
        if re.match(r"^(hey|hi|hello|welcome|today|in this video|guys)\b", opening):
            hook_ok = False
            total -= 12
            findings.append(
                Finding("tip", "hook", "Avoid generic greeting intros; open on the hook.", 0)
            )

    if tokens:
        if wpm < 115:
            total -= 12
            findings.append(
                Finding("tip", "pacing", f"Pacing is slow ({wpm} WPM; aim 150–265).")
            )
        elif wpm > 310:
            total -= 8
            findings.append(
                Finding(
                    "warn", "pacing", f"Pacing is very fast ({wpm} WPM); check readability."
                )
            )
        else:
            findings.append(Finding("info", "pacing", f"Solid narration pace ({wpm} WPM)."))

    if shots:
        if avg_cut_ms > 4200 and duration_ms > 4500:
            total -= 12
            findings.append(
                Finding(
                    "warn",
                    "cuts",
                    f"Average scene lasts {avg_cut_ms / 1000:.1f}s; aim for 1.0–3.0s cuts.",
                )
            )
        elif avg_cut_ms > 3000 and duration_ms > 4500:
            total -= 5
            findings.append(
                Finding(
                    "tip",
                    "cuts",
                    f"Scenes average {avg_cut_ms / 1000:.1f}s — adding motion keeps energy high.",
                )
            )

    if style.position == "lower" and style.size >= 148:
        total -= 6
        findings.append(
            Finding(
                "warn",
                "safe_zone",
                f"Large lower captions ({style.size} px) may overlap Shorts/TikTok bottom HUD.",
            )
        )

    if style.animation == "none":
        total -= 5
        findings.append(
            Finding("tip", "style", "Static captions lose motion; try Pop or Bounce.")
        )

    for start, end in dead_air:
        total -= 5
        findings.append(
            Finding(
                "warn",
                "audio",
                f"Dead air gap ({end - start} ms) detected — tighten to keep retention.",
                start,
            )
        )

    # Per-scene retention heatmap scores (0–100)
    scene_scores: list[int] = []
    for i, shot in enumerate(shots):
        start = 0 if i == 0 else shot.start
        end = shots[i + 1].start if i + 1 < len(shots) else duration_ms
        scene_len = max(1, end - start)
        motion = scene_motion[i] if i < len(scene_motion) else video.motion
        sc = 92
        if scene_len > 5000:
            sc -= 38
        elif scene_len > 3000 and motion == "none":
            sc -= 24
        elif scene_len > 3000 or scene_len < 450:
            sc -= 10
        if motion != "none":
            sc += 6
        scene_tokens = [t for t in tokens if start <= t.start < end]
        if scene_tokens:
            scene_wpm = len(scene_tokens) * 60_000 / scene_len
            if scene_wpm < 110:
                sc -= 12
            if any(
                b.start - a.end > 650
                for a, b in zip(scene_tokens, scene_tokens[1:], strict=False)
            ):
                sc -= 12
        else:
            sc -= 15
        scene_scores.append(max(20, min(100, sc)))

    # Loop seam score (0–100)
    loop_score = 80
    if tokens:
        tail = " ".join(_clean_word(t.text) for t in tokens[-8:])
        if any(phrase in tail for phrase in _WEAK_OUTRO_PHRASES):
            loop_score = 35
            total -= 10
            findings.append(
                Finding(
                    "warn",
                    "loop",
                    "Weak outro phrase detected; end on a punchline or callback for replays.",
                    tokens[-1].start,
                )
            )
        else:
            first_word = _clean_word(tokens[0].text)
            if first_word and first_word in tail:
                loop_score = 96
                findings.append(Finding("info", "loop", "Strong callback loop seam detected."))
            trailing_silence = duration_ms - tokens[-1].end
            if trailing_silence > 700:
                loop_score = max(25, loop_score - 20)
                findings.append(
                    Finding(
                        "tip",
                        "loop",
                        f"Trim {trailing_silence} ms tail silence for a tighter replay loop.",
                        tokens[-1].end,
                    )
                )

    final_score = max(0, min(100, total))
    return RetentionReport(
        score=final_score,
        grade=_grade(final_score),
        wpm=wpm,
        avg_cut_ms=avg_cut_ms,
        hook_ok=hook_ok,
        loop_score=loop_score,
        scene_scores=scene_scores,
        findings=findings,
        power_words=power_words,
        titles=suggest_titles(tokens),
        hook_tips=suggest_hook_tips(tokens, duration_ms),
    )


def _unpack_s16(pcm_bytes: bytes) -> array:
    if len(pcm_bytes) < 2:
        return array("h")
    usable = pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)]
    samples = array("h", usable)
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def _frame_rms(samples: array, frame_len: int) -> list[float]:
    if not samples or frame_len <= 0:
        return []
    rms_values: list[float] = []
    for i in range(0, len(samples), frame_len):
        chunk = samples[i : i + frame_len]
        if not chunk:
            continue
        energy = sum(s * s for s in chunk) / len(chunk)
        rms_values.append(math.sqrt(energy))
    return rms_values


def detect_speech_segments(pcm_bytes: bytes, sample_rate: int = 16000) -> list[tuple[int, int]]:
    """Adaptive energy-based local VAD returning speech spans in milliseconds."""
    if sample_rate <= 0:
        raise ShortsError("sample_rate must be positive")
    samples = _unpack_s16(pcm_bytes)
    frame_ms = 20
    frame_len = max(1, sample_rate * frame_ms // 1000)
    rms = _frame_rms(samples, frame_len)
    if not rms:
        return []
    sorted_rms = sorted(rms)
    noise_floor = sorted_rms[min(len(sorted_rms) - 1, int(len(sorted_rms) * 0.15))]
    threshold = max(220.0, noise_floor * 2.8)
    hangover = 6  # 120 ms
    raw_segments: list[tuple[int, int]] = []
    in_speech = False
    start_idx = 0
    silent_run = 0
    for idx, val in enumerate(rms):
        if val >= threshold:
            if not in_speech:
                in_speech = True
                start_idx = idx
            silent_run = 0
        elif in_speech:
            silent_run += 1
            if silent_run >= hangover:
                end_idx = max(start_idx + 1, idx - silent_run + 1)
                raw_segments.append((start_idx * frame_ms, end_idx * frame_ms))
                in_speech = False
                silent_run = 0
    if in_speech:
        raw_segments.append((start_idx * frame_ms, len(rms) * frame_ms))

    # Merge gaps shorter than 140 ms.
    merged: list[tuple[int, int]] = []
    for seg_start, seg_end in raw_segments:
        if merged and seg_start - merged[-1][1] < 140:
            merged[-1] = (merged[-1][0], seg_end)
        else:
            merged.append((seg_start, seg_end))
    return merged


def detect_dead_air(
    pcm_bytes: bytes, sample_rate: int = 16000, min_gap_ms: int = 550
) -> list[tuple[int, int]]:
    """Find long silent gaps inside mono 16-bit PCM audio."""
    samples = _unpack_s16(pcm_bytes)
    if not samples or sample_rate <= 0:
        return []
    total_ms = round(len(samples) * 1000 / sample_rate)
    speech = detect_speech_segments(pcm_bytes, sample_rate)
    if not speech:
        return [(0, total_ms)] if total_ms >= min_gap_ms else []
    gaps: list[tuple[int, int]] = []
    if speech[0][0] >= max(400, min_gap_ms):
        gaps.append((0, speech[0][0]))
    for (_, prev_end), (next_start, _) in zip(speech, speech[1:], strict=False):
        if next_start - prev_end >= min_gap_ms:
            gaps.append((prev_end, next_start))
    if total_ms - speech[-1][1] >= min_gap_ms:
        gaps.append((speech[-1][1], total_ms))
    return gaps


def detect_beats(
    pcm_bytes: bytes, sample_rate: int = 16000, min_interval_ms: int = 350
) -> list[int]:
    """Detect rhythmic audio onsets / beats using positive log-energy spectral flux."""
    if sample_rate <= 0:
        raise ShortsError("sample_rate must be positive")
    samples = _unpack_s16(pcm_bytes)
    frame_ms = 20
    frame_len = max(1, sample_rate * frame_ms // 1000)
    rms = _frame_rms(samples, frame_len)
    if len(rms) < 3:
        return []
    log_e = [math.log1p(v) for v in rms]
    flux = [0.0, *(max(0.0, log_e[i] - log_e[i - 1]) for i in range(1, len(log_e)))]
    half = 15
    min_gap_frames = max(1, min_interval_ms // frame_ms)
    beats: list[int] = []
    last_idx = -min_gap_frames
    for i in range(1, len(flux) - 1):
        val = flux[i]
        if val <= 0.35 or val < flux[i - 1] or val < flux[i + 1]:
            continue
        window = flux[max(0, i - half) : min(len(flux), i + half + 1)]
        mean = sum(window) / len(window)
        var = sum((x - mean) ** 2 for x in window) / len(window)
        thresh = max(0.45, mean + 1.35 * math.sqrt(var))
        if val >= thresh and i - last_idx >= min_gap_frames:
            beats.append(i * frame_ms)
            last_idx = i
    return beats


def detect_focus_x(rgb_bytes: bytes, width: int = 160, height: int = 90) -> float:
    """Estimate horizontal subject center (0.15–0.85) from an RGB24 frame."""
    if width < 3 or height < 3 or len(rgb_bytes) != width * height * 3:
        raise ShortsError("Invalid RGB24 frame buffer dimensions")
    y0 = max(1, int(height * 0.1))
    y1 = min(height - 1, int(height * 0.9))
    weights = [0.0] * width
    row_stride = width * 3
    for y in range(y0, y1):
        row = y * row_stride
        up = (y - 1) * row_stride
        dn = (y + 1) * row_stride
        for x in range(1, width - 1):
            p = row + x * 3
            r, g, b = rgb_bytes[p], rgb_bytes[p + 1], rgb_bytes[p + 2]
            lum_l = (rgb_bytes[p - 3] * 3 + rgb_bytes[p - 2] * 6 + rgb_bytes[p - 1]) * 0.1
            lum_r = (rgb_bytes[p + 3] * 3 + rgb_bytes[p + 4] * 6 + rgb_bytes[p + 5]) * 0.1
            lum_u = (
                rgb_bytes[up + x * 3] * 3
                + rgb_bytes[up + x * 3 + 1] * 6
                + rgb_bytes[up + x * 3 + 2]
            ) * 0.1
            lum_d = (
                rgb_bytes[dn + x * 3] * 3
                + rgb_bytes[dn + x * 3 + 1] * 6
                + rgb_bytes[dn + x * 3 + 2]
            ) * 0.1
            edge = abs(lum_r - lum_l) + abs(lum_d - lum_u)
            sat = max(r, g, b) - min(r, g, b)
            warm = 20.0 if (r > 95 and g > 40 and b > 20 and r > g > b) else 0.0
            center_dist = abs((x / (width - 1)) - 0.5)
            prior = 1.0 - 0.35 * center_dist
            weights[x] += (edge + sat * 0.35 + warm) * prior
    total_w = sum(weights)
    if total_w < 1e-3:
        return 0.5
    com = sum(x * w for x, w in enumerate(weights)) / total_w / (width - 1)
    return round(max(0.15, min(0.85, com)), 2)


def tighten_words(tokens: list[Cue], max_gap_ms: int = 220) -> list[Cue]:
    """Close overly long gaps between spoken words while preserving durations."""
    if not tokens:
        return []
    result: list[Cue] = []
    shift = min(tokens[0].start, 80) if tokens[0].start > 120 else 0
    for i, cue in enumerate(tokens):
        dur = cue.end - cue.start
        if i == 0:
            start = max(0, cue.start - shift) if shift else cue.start
        else:
            prev_end = result[-1].end
            gap = cue.start - tokens[i - 1].end
            clamped_gap = min(gap, max_gap_ms) if gap > max_gap_ms else gap
            start = prev_end + max(0, clamped_gap)
        result.append(Cue(start, start + dur, cue.text, cue.emphasis))
    return result


def snap_scenes_to_beats(
    video_clips: list[Any], beats_ms: Sequence[int], tolerance_ms: int = 320
) -> list[Any]:
    """Nudge internal scene cut points onto nearby audio beats without changing total length."""
    if len(video_clips) < 2 or not beats_ms:
        return list(video_clips)
    cuts = [0]
    for clip in video_clips:
        cuts.append(cuts[-1] + clip.length)
    new_cuts = list(cuts)
    for i in range(1, len(new_cuts) - 1):
        target = new_cuts[i]
        nearest = min(beats_ms, key=lambda b: abs(b - target))
        if (
            abs(nearest - target) <= tolerance_ms
            and nearest - new_cuts[i - 1] >= 100
            and new_cuts[i + 1] - nearest >= 100
        ):
            new_cuts[i] = nearest
    return [
        replace(clip, length=new_cuts[i + 1] - new_cuts[i])
        for i, clip in enumerate(video_clips)
    ]


DIRECTION_MODES = ("balanced", "kinetic", "calm", "explain")


def auto_direct_edit(
    edit: Any,
    *,
    focus_map: Mapping[str, float] | None = None,
    beats_ms: Sequence[int] | None = None,
    mode: str = "balanced",
) -> DirectSummary:
    """Apply local AI upgrades directly to a Studio Edit (fully undoable)."""
    if mode not in DIRECTION_MODES:
        raise ShortsError("Unknown directing mode")
    ratios = {"balanced": 0.25, "calm": 0.12, "kinetic": 0.36, "explain": 0.22}
    power_marked = 0
    if edit.words:
        directed_words = mark_power_words(edit.words, ratios[mode])
        power_marked = sum(1 for c in directed_words if c.emphasis)
        edit.words = directed_words

    focuses_applied = 0
    motions_assigned = 0
    if edit.video:
        updated_video = []
        ranges = list(edit.intervals("video"))
        for i, clip in enumerate(edit.video):
            new_focus = clip.focus
            if focus_map and clip.path in focus_map:
                candidate = max(0.0, min(1.0, float(focus_map[clip.path])))
                if abs(candidate - clip.focus) >= 0.01:
                    new_focus = candidate
                    focuses_applied += 1
            new_motion = clip.motion
            if clip.motion == "none":
                a, b = ranges[i]
                hot = any(a <= w.start < b and w.emphasis for w in edit.words)
                if mode == "kinetic":
                    new_motion = "punch" if hot else ("tilt_up" if i % 2 else "zoom_in")
                elif mode == "calm":
                    new_motion = ("breathe", "zoom_out")[i % 2]
                elif mode == "explain":
                    new_motion = "zoom_in" if hot else "breathe"
                elif i == 0:
                    new_motion = "zoom_in"
                elif hot:
                    new_motion = "punch"
                else:
                    new_motion = _MOTION_CYCLE[(i - 1) % len(_MOTION_CYCLE)]
                motions_assigned += 1
            updated_video.append(replace(clip, focus=new_focus, motion=new_motion))
        if beats_ms and mode != "calm":
            snapped = snap_scenes_to_beats(updated_video, beats_ms)
            minimum = 2 * edit.settings.fade_ms if edit.settings.transition == "dip" else 1
            if all(c.length >= minimum for c in snapped):
                updated_video = snapped
        edit.video = updated_video

    voice_polish_enabled = False
    ducking_enabled = False
    new_settings = edit.settings
    if edit.voice and not edit.settings.voice_polish:
        new_settings = replace(new_settings, voice_polish=True)
        voice_polish_enabled = True
    if edit.voice and edit.fx and not edit.settings.ducking:
        new_settings = replace(new_settings, ducking=True)
        ducking_enabled = True
    edit.settings = new_settings

    if mode == "explain":
        edit.style = replace(edit.style, caption_mode="phrase", animation="fade")
    elif mode == "calm":
        edit.style = replace(edit.style, caption_mode="phrase", animation="blur")
    elif mode == "kinetic":
        edit.style = replace(edit.style, caption_mode="highlight", animation="bounce")
    elif edit.style.animation == "none":
        edit.style = replace(edit.style, animation="bounce")

    shots = [Cue(a, b, "") for a, b in edit.intervals("video")]
    report = analyze_retention(
        edit.words,
        shots,
        edit.duration,
        edit.style,
        edit.settings,
        scene_motion=tuple(c.motion for c in edit.video),
    )
    return DirectSummary(
        power_words_marked=power_marked,
        motions_assigned=motions_assigned,
        focuses_applied=focuses_applied,
        ducking_enabled=ducking_enabled,
        voice_polish_enabled=voice_polish_enabled,
        report=report,
    )


class _LoopbackOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ShortsError("Local model redirects are disabled.")


def _local_open(request, timeout):
    # Never send a local transcript through a system proxy or follow redirects.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _LoopbackOnly()).open(
        request, timeout=timeout
    )


def _object(value):
    if not isinstance(value, dict):
        raise ShortsError("Expected an object from the local model.")
    return value


def local_llm_suggest(
    script: str,
    endpoint: str = "http://127.0.0.1:11434",
    model: str = "",
    timeout: int = 12,
) -> dict[str, list[str]]:
    """Optionally query a strictly local Ollama server for hooks and titles."""
    parsed = urlparse(endpoint)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        raise ShortsError("Local AI only connects to localhost / 127.0.0.1")
    clean_script = script.strip()
    if not clean_script:
        raise ShortsError("Write a script first before asking the local model.")
    if (
        parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ShortsError("Use only a loopback host and port.")
    base = endpoint.rstrip("/")
    chosen_model = model.strip()
    try:
        if not chosen_model:
            with _local_open(f"{base}/api/tags", timeout=min(timeout, 3)) as resp:
                tags = _object(json.loads(resp.read(1_000_000).decode("utf8")))
            models = tags.get("models") or []
            if not models:
                raise ShortsError(
                    "Ollama is running, but no local models are installed (try: ollama pull llama3.2)."
                )
            if not isinstance(models, list) or not isinstance(
                _object(models[0]).get("name"), str
            ):
                raise ShortsError("Ollama returned an invalid model list.")
            chosen_model = models[0]["name"]
        prompt = (
            "Return JSON only with keys 'titles' (3 short 2-5 word viral titles) and "
            "'hooks' (3 punchy under-12-word opening sentences) for this vertical video script:\n"
            + clean_script[:2000]
        )
        payload = json.dumps(
            {"model": chosen_model, "prompt": prompt, "stream": False, "format": "json"}
        ).encode("utf8")
        req = urllib.request.Request(
            f"{base}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _local_open(req, timeout=timeout) as resp:
            raw = _object(json.loads(resp.read(1_000_000).decode("utf8")))
        data = _object(json.loads(raw.get("response", "{}")))
    except (
        urllib.error.URLError,
        TimeoutError,
        OSError,
        json.JSONDecodeError,
        TypeError,
        UnicodeError,
        RecursionError,
    ) as exc:
        raise ShortsError(
            "No local Ollama model reachable at 127.0.0.1:11434. "
            "Built-in ShortsKit AI still works offline without Ollama."
        ) from exc
    if any(
        not isinstance(data.get(k, []), list)
        or any(not isinstance(s, str) for s in data.get(k, []))
        for k in ("titles", "hooks")
    ):
        raise ShortsError("Expected title and hook lists from the local model.")
    titles = [str(x).strip() for x in data.get("titles", []) if str(x).strip()][:3]
    hooks = [str(x).strip() for x in data.get("hooks", []) if str(x).strip()][:3]
    return {"titles": titles, "hooks": hooks}
