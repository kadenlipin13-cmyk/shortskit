"""Local editorial tools shared by the Studio Director and the headless CLI."""

import json
import math
import re
from dataclasses import replace

from shortskit import ai
from shortskit.captions import Cue

from . import remix
from .cuts import splice, without
from .model import Edit, require

FILLERS = {"um", "umm", "uh", "uhh", "erm", "er", "hmm", "uhm", "ummm", "ahh"}
CATEGORIES = ("Filler", "Repeat", "Retake", "Custom")


def _key(text: str) -> str:
    return re.sub(r"^\W+|\W+$", "", text.casefold())


def review(edit: Edit, custom: str = "") -> list[dict]:
    """Find reviewable ranges. Do not change any media until a suggestion is accepted."""
    require(len(custom) <= 1000, "Use at most 1,000 characters for the custom list.")
    patterns = [
        tuple(_key(w) for w in phrase.split()) for phrase in custom.split(",") if phrase.strip()
    ]
    require(
        len(patterns) <= 40 and all(all(p) and len(p) <= 12 for p in patterns),
        "Use up to 40 comma-separated phrases of 1–12 words each.",
    )
    words = edit.words
    keys = [_key(w.text) for w in words]
    found = []

    def add(kind, i, n, why):
        part = words[i : i + n]
        found.append(
            {
                "kind": kind,
                "start": part[0].start,
                "end": part[-1].end,
                "title": " ".join(w.text for w in part),
                "detail": why,
            }
        )

    # Repeated beginnings followed by a restart. Prefer the longest adjacent match.
    i = 0
    while i < len(words):
        for n in range(min(12, (len(keys) - i) // 2), 0, -1):
            if (
                keys[i]
                and keys[i : i + n] == keys[i + n : i + 2 * n]
                and words[i + n].start - words[i + n - 1].end <= (1500 if n > 1 else 450)
            ):
                add(
                    "Retake" if n > 1 else "Repeat",
                    i,
                    n,
                    "The next take begins with the same words. Keep the second take.",
                )
                i += n
                break
        else:
            i += 1

    for i, key in enumerate(keys):
        if key in FILLERS:
            add(
                "Filler", i, 1, "Possible hesitation. Listen before cutting intentional speech."
            )
        for pattern in patterns:
            if key == pattern[0] and tuple(keys[i : i + len(pattern)]) == pattern:
                add(
                    "Custom",
                    i,
                    len(pattern),
                    "Matches your list. Removing it also cuts everything between these words.",
                )
                break
    return sorted(found, key=lambda r: (r["start"], -r["end"]))


def remove_suggestions(edit, items):
    require(items, "Select one or more suggestions first.")
    require(len(items) <= 500, "Choose at most 500 suggestions per edit.")
    spans = [(item["start"], item["end"]) for item in items]
    return without(edit, spans)


def _rewrite(edit, words):
    result = replace(edit, words=words, script=" ".join(w.text for w in words))
    result.check()
    return result


def fix_term(edit: Edit, original: str, correction: str) -> Edit:
    """Correct a recurring term while preserving timestamps, wrapping punctuation and marks."""
    require(
        all(len(s.split()) == 1 and s == s.strip() and _key(s) for s in (original, correction)),
        "Enter a single source word and a single replacement.",
    )
    source = _key(original)
    words = []
    for word in edit.words:
        if _key(word.text) == source:
            changed = re.sub(r"\w(?:.*\w)?", lambda _: correction, word.text, count=1)
            word = replace(word, text=changed)
        words.append(word)
    require(words != edit.words, "No matching change. Check spelling.")
    return _rewrite(edit, words)


def punctuate(edit):
    """Suggest simple sentence boundaries for the unpunctuated offline recognizer."""
    require(edit.words, "Add timed captions first.")
    words = []
    capital = True
    for i, cue in enumerate(edit.words):
        text = cue.text
        if capital and text.islower():
            text = re.sub(r"[^\W\d_]", lambda m: m.group().upper(), text, count=1)
        gap = edit.words[i + 1].start - cue.end if i + 1 < len(edit.words) else 1000
        if gap >= 650 and text[-1].isalnum():
            text += "."
        capital = text.rstrip("\"'”’)]").endswith((".", "!", "?", "。", "！", "？"))
        words.append(replace(cue, text=text))
    return _rewrite(edit, words)


def features(moment):
    """Structural representation only. No vocabulary or media is persisted."""
    text = moment["text"]
    words = text.split()
    seconds = max(0.001, (moment["end"] - moment["start"]) / 1000)
    return [
        round(x, 4)
        for x in (
            min(1, math.log1p(seconds) / math.log(61)),
            min(1, len(words) / (seconds * 5)),
            float(any(c in text for c in "?？")),
            float(any(c in text for c in "!！")),
            float(any(c.isdigit() for c in text)),
            len({_key(w) for w in words}) / max(1, len(words)),
            min(1, len(text) / (10 * max(1, len(words)))),
        )
    ]


def read_profile(raw):
    """Ignore corrupt or incompatible preferences. Keep up to 64 recent ratings."""
    try:
        rows = json.loads(raw)
        if (
            isinstance(rows, list)
            and len(rows) <= 64
            and all(
                isinstance(row, list)
                and len(row) == 8
                and row[0] in (-1, 1)
                and all(type(n) in (int, float) and 0 <= n <= 1 for n in row[1:])
                for row in rows
            )
        ):
            return rows
    except (ValueError, TypeError, RecursionError):
        pass
    return []


def rate(profile, moment, like):
    vector = features(moment)
    return [*[row for row in profile if row[1:] != vector][-63:], [1 if like else -1, *vector]]


def rank(moments, profile):
    """Online kernel regression with a neutral prior and bounded influence."""
    ranked = []
    for moment in moments:
        vector = features(moment)
        mass = weighted = 0.0
        for sign, *sample in profile:
            distance = sum((a - b) ** 2 for a, b in zip(sample, vector, strict=True))
            weight = math.exp(-3.5 * distance)
            mass += weight
            weighted += sign * weight
        bonus = round(18 * weighted / (mass + 0.5))
        ranked.append({**moment, "preference": bonus})
    return sorted(ranked, key=lambda m: -(m["score"] + m["preference"]))


def assemble(edit, items, *, chronological=True):
    require(items, "Select at least one highlight.")
    spans = [(item["start"], item["end"]) for item in items]
    return splice(edit, sorted(spans) if chronological else spans)


def save_picks(edit, versions, items, prefix="Pick"):
    """Build an entire set before committing the version map in Studio."""
    require(items, "Select one or more excerpts.")
    require(
        len(items) + len(versions) <= remix.LIMIT,
        f"Room for {remix.LIMIT - len(versions)} more versions. Choose fewer clips.",
    )
    for item in items:
        cut = assemble(edit, [item])
        used = {name.casefold() for name in versions}
        for i in range(1, remix.LIMIT + 1):
            name = f"{prefix} {i:02} · {item['title']}"[:50].strip()
            if name.casefold() not in used:
                versions = remix.remember(versions, name, cut)
                break
    return versions


def chapter_text(chapters):
    return "\n".join(
        f"{c['start'] // 60000:02}:{c['start'] // 1000 % 60:02} {c['title']}" for c in chapters
    )


def brief(edit, report):
    titles = ai.suggest_titles(edit.words)
    lines = [
        "TITLE IDEAS",
        *titles,
        "",
        "KEYWORDS",
        ", ".join(report["keywords"]),
        "",
        "CHAPTERS",
        chapter_text(report["chapters"]),
        "",
        "HIGHLIGHTS",
    ]
    for m in report["moments"]:
        lines.extend(
            [
                f"{m['start'] / 1000:.3f}–{m['end'] / 1000:.3f}s   {m['title']}",
                m["text"],
                m["reason"],
                "",
            ]
        )
    return "\n".join(lines)


def critique(edit):
    """Locate demanding captions, long pauses and editorial checks with real timeline bounds."""
    shots = [Cue(a, b, "") for a, b in edit.intervals("video")]
    report = ai.analyze_retention(
        edit.words,
        shots,
        edit.duration,
        edit.style,
        edit.settings,
        scene_motion=[c.motion for c in edit.video],
    )
    items = []
    for finding in report.findings:
        a = min(finding.timestamp_ms or 0, max(0, edit.duration - 100))
        items.append(
            {
                "start": a,
                "end": min(edit.duration, a + 2000),
                "title": finding.category.replace("_", " ").title(),
                "detail": finding.message,
            }
        )
    for word in edit.words:
        duration = word.end - word.start
        if len(word.text) >= 4 and len(word.text) * 1000 > duration * 28:
            items.append(
                {
                    "start": word.start,
                    "end": word.end,
                    "title": f"Fast read · {word.text}",
                    "detail": f"{duration} ms on screen. Try phrase captions or extend the word into an available gap.",
                }
            )
    return sorted(items, key=lambda item: item["start"])


def align_script(script: str, reference: list[Cue], fps: int) -> tuple[list[Cue], int]:
    """Transfer timing from speech or imported words to a corrected written script.

    Match ordered token runs, share time among replacements, then project every
    interval onto a frame-feasible timeline. Insertions can borrow neighboring
    time when the recording has no pause.
    """
    from difflib import SequenceMatcher

    from shortskit.captions import checked, split_script

    require(script.strip(), "Enter your finished script first.")
    require(reference, "Add a voice recording or import timed captions first.")
    require(12 <= fps <= 60, "Invalid project frame rate.")
    require(
        max(len(script.split()), len(reference)) <= 2000, "Sync at most 2,000 words at a time."
    )
    source = checked(reference)
    target = split_script(script, 400, 1)
    frame = (999 + fps) // fps
    end = source[-1].end
    cursor = source[0].start
    require(
        end - cursor >= len(target) * frame,
        "Too many written words for the recording. Shorten the script.",
    )
    matcher = SequenceMatcher(
        lambda t: not t,
        [_key(w.text) for w in source],
        [_key(w.text) for w in target],
        autojunk=False,
    )
    expected = []
    matches = 0
    for op, a, b, i, j in matcher.get_opcodes():
        if op == "equal":
            for word, ref in zip(target[i:j], source[a:b], strict=True):
                matches += int(bool(_key(word.text)))
                expected.append(
                    replace(
                        word,
                        start=ref.start,
                        end=ref.end,
                        emphasis=word.emphasis or ref.emphasis,
                    )
                )
        elif j > i:
            if a < b:
                low, high = source[a].start, source[b - 1].end
            else:
                low = source[a - 1].end if a else cursor
                high = source[a].start if a < len(source) else end
            for k, word in enumerate(target[i:j]):
                expected.append(
                    replace(
                        word,
                        start=low + (high - low) * k // (j - i),
                        end=low + (high - low) * (k + 1) // (j - i),
                    )
                )
    require(
        matches >= 0.35 * max(len(source), len(target)),
        "Too few matching words. Check the script or correct the reference transcript first.",
    )
    result = []
    for i, word in enumerate(expected):
        latest = end - (len(target) - i - 1) * frame
        start = min(latest - frame, max(cursor, word.start))
        cursor = min(latest, max(start + frame, word.end))
        result.append(replace(word, start=start, end=cursor))
    return checked(result), matches
