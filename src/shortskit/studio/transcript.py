"""Non-destructive word, spelling and time edits for Studio transcripts."""

import re
from dataclasses import dataclass, replace

from shortskit.captions import Cue

from .model import MAX, Edit, require

FLAGS = ("Flash", "Dense", "Long hold", "After pause", "Emphasis")
TEXT = (
    "Replace matches",
    "Rewrite span",
    "Uppercase",
    "Lowercase",
    "Trim punctuation",
    "Add emphasis",
    "Clear emphasis",
)
TIMING = (
    "Shift by",
    "Fit span to",
    "Even spacing",
    "Bridge gaps up to",
    "Extend toward",
    "Cap holds at",
)
GLOSSARY = "Apply glossary"


def flags(words: list[Cue], i: int) -> tuple[str, ...]:
    """Screening hints only. A fast or emphasized cue can be intentional."""
    word = words[i]
    ms = word.end - word.start
    letters = sum(ch.isalnum() for ch in word.text)
    checks = (
        ms < 120,
        letters >= 4 and letters * 1000 > ms * 25,
        ms > 1500,
        i > 0 and word.start - words[i - 1].end >= 650,
        word.emphasis,
    )
    return tuple(name for name, active in zip(FLAGS, checks, strict=True) if active)


def _matcher(term: str, case: bool, whole: bool):
    term = term.strip()
    require(
        len(term) <= 200 and len(term.split()) == 1, "Search for one word or part of a word."
    )
    pattern = re.escape(term)
    if whole:
        pattern = rf"(?<!\w){pattern}(?!\w)"
    return re.compile(pattern, 0 if case else re.IGNORECASE)


def matches(words, labels, term="", case=False, whole=False, flag=""):
    pattern = _matcher(term, case, whole) if term.strip() else None
    return [
        i
        for i, w in enumerate(words)
        if (not flag or flag in labels[i]) and (pattern is None or pattern.search(w.text))
    ]


def glossary(text: str) -> dict[str, str]:
    """One rule per line. Map the original word once, never cascade edits."""
    require(len(text) <= 20000, "Use at most 20,000 characters in a glossary.")
    rules = {}
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        old, _, new = line.partition("=")
        old = old.strip().casefold()
        new = new.strip()
        require(
            len(old.split()) == 1 and 0 < len(new) <= 200,
            f"Line {number} needs a single word = correction (up to 200 characters).",
        )
        require(
            old not in rules, f"Duplicate word on line {number}. Use one correction per word."
        )
        rules[old] = new
    require(rules, "Enter one or more corrections, one per line.")
    return rules


def _lookup(text, rules):
    # Leave enclosing quotes, brackets and sentence punctuation in place.
    left = len(text) - len(text.lstrip("“‘«\"'([{¿¡"))
    right = len(text.rstrip("…,.?!:;”’»\"')]}"))
    replacement = rules.get(text[left:right].casefold())
    return text[:left] + replacement + text[right:] if replacement else text


def _spread(start, end, tokens, marks, frame):
    n = len(tokens)
    require(0 < n <= 10000, "Use between 1 and 10,000 words.")
    require(end - start >= frame * n, "Make the span longer to allow one frame per word.")
    points = [start + (end - start) * j // n for j in range(n + 1)]
    return [Cue(points[j], points[j + 1], token, marks[j]) for j, token in enumerate(tokens)]


@dataclass(frozen=True)
class Revision:
    edit: Edit
    # Keyed by original index. An empty list denotes a row absorbed into another.
    changes: dict[int, list[Cue]]


def preview(
    edit: Edit,
    indices,
    action: str,
    *,
    term="",
    value="",
    case=False,
    whole=False,
    ms=0,
    sync=False,
) -> Revision:
    """Create one validated candidate. Never mutate the original edit or its cues."""
    selected = sorted(set(indices))
    words = edit.words
    require(
        selected and selected[0] >= 0 and selected[-1] < len(words),
        "Select caption rows first.",
    )
    require(action in (*TEXT, *TIMING, GLOSSARY), "Choose a transcript action.")
    require(type(ms) is int and -MAX <= ms <= MAX, "Enter a time within ten minutes.")
    require(len(value) <= 20000, "Use at most 20,000 characters.")
    first, last = selected[0], selected[-1]
    start, end = words[first].start, words[last].end
    frame = (999 + edit.settings.fps) // edit.settings.fps
    changes = {}

    def update(i, replacement):
        if replacement != [words[i]]:
            changes[i] = replacement

    if action in {"Rewrite span", "Fit span to", "Even spacing"}:
        require(
            last - first + 1 == len(selected), "Select consecutive words without hidden rows."
        )
        span = words[first : last + 1]
        if action == "Rewrite span":
            tokens = value.split()
            require(tokens, "Enter the new spelling or phrase.")
            if len(tokens) == len(span):
                for i, token in zip(selected, tokens, strict=True):
                    update(i, [replace(words[i], text=token)])
            else:
                marked = (
                    len(span) == 1
                    and span[0].emphasis
                    or len(tokens) == 1
                    and any(w.emphasis for w in span)
                )
                update(first, _spread(start, end, tokens, [marked] * len(tokens), frame))
                for i in selected[1:]:
                    update(i, [])
        elif action == "Even spacing":
            cues = _spread(
                start, end, [w.text for w in span], [w.emphasis for w in span], frame
            )
            for i, cue in zip(selected, cues, strict=True):
                update(i, [cue])
        else:
            require(ms > 0, "Choose a positive duration.")

            def scale(t):
                return start + (t - start) * ms // (end - start)

            for i in selected:
                w = words[i]
                update(i, [replace(w, start=scale(w.start), end=scale(w.end))])
    elif action in TIMING:
        require(action == "Shift by" or ms > 0, "Choose a positive duration.")
        if action == "Shift by":
            chosen = set(selected)
            low = max(
                (words[i - 1].end if i else 0) - words[i].start
                for i in selected
                if i - 1 not in chosen
            )
            high = min(
                (words[i + 1].start if i + 1 < len(words) else MAX) - words[i].end
                for i in selected
                if i + 1 not in chosen
            )
            require(
                low <= ms <= high, f"These words can move {low} to {high} ms without overlaps."
            )
        for i in selected:
            w = words[i]
            boundary = words[i + 1].start if i + 1 < len(words) else edit.duration
            if action == "Shift by":
                update(i, [replace(w, start=w.start + ms, end=w.end + ms)])
            elif action == "Bridge gaps up to":
                if i + 1 < len(words) and boundary - w.end <= ms:
                    update(i, [replace(w, end=boundary)])
            elif action == "Extend toward":
                update(i, [replace(w, end=max(w.end, min(boundary, w.start + ms)))])
            else:
                update(i, [replace(w, end=min(w.end, w.start + ms))])
    else:
        pattern = _matcher(term, case, whole) if action == "Replace matches" else None
        if pattern:
            require(
                0 < len(value.strip()) <= 200, "Enter a replacement of up to 200 characters."
            )
        rules = glossary(value) if action == GLOSSARY else {}
        count, chars = len(words), 0
        for i in selected:
            w = words[i]
            text = w.text
            if action in ("Add emphasis", "Clear emphasis"):
                update(i, [replace(w, emphasis=action == "Add emphasis")])
                continue
            if pattern:
                replacement = value.strip()
                # Bound expansion before allocating a potentially huge string.
                growth = len(replacement) - len(term.strip())
                if growth > 0:
                    require(
                        len(text) + growth * sum(1 for _ in pattern.finditer(text)) <= 100000,
                        "Shorten the replacement or select fewer words.",
                    )
                text = pattern.sub(lambda _, replacement=replacement: replacement, text)
            elif rules:
                text = _lookup(text, rules)
            elif action == "Uppercase":
                text = text.upper()
            elif action == "Lowercase":
                text = text.lower()
            else:
                text = text.rstrip(".,!?…;:") or text
            if text != w.text:
                chars += len(text)
                require(chars <= 100000, "Shorten the replacement or select fewer words.")
                tokens = text.split()
                count += len(tokens) - 1
                require(count <= 10000, "This edit would exceed 10,000 caption words.")
                update(i, _spread(w.start, w.end, tokens, [w.emphasis] * len(tokens), frame))

    require(changes, "No change for this selection. Try another word or action.")
    revised = [cue for i, w in enumerate(words) for cue in changes.get(i, [w])]
    script = edit.script
    if sync and action not in TIMING and action not in ("Add emphasis", "Clear emphasis"):
        script = " ".join(w.text for w in revised)
    candidate = replace(edit, words=revised, script=script)
    candidate.check()
    return Revision(candidate, changes)
