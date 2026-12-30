"""Build local editorial suggestions from the currently timed words.

The lexical model is fitted to a single transcript. Scores are used only to
order suggestions. They have no statistical relationship to viewer behavior.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

from . import remix, story
from .cuts import splice
from .model import MAX, Edit, require, timecode

_IGNORE = story._IGNORED | {
    "how",
    "what",
    "when",
    "where",
    "which",
    "why",
    "who",
    "can",
    "do",
    "does",
    "did",
    "would",
    "could",
    "should",
    "will",
    "now",
    "not",
    "don't",
    "get",
    "one",
    "here",
    "here's",
    "it's",
    "i'm",
    "let's",
    "that's",
    "still",
    "before",
    "after",
}
_DEPENDENT = {"also", "then", "and", "because", "him", "them", "she", "he", "they", "it"}
_CUES = {"try", "watch", "see", "use", "keep", "make", "stop", "avoid", "look", "start"}
_CONTRAST = {"instead", "but", "except", "without", "until", "never", "actually"}
_QUESTION = ("?", "？")


@dataclass(frozen=True)
class Line:
    first: int
    count: int
    start: int
    end: int
    text: str
    keys: frozenset[str]
    hits: tuple[str, ...]
    importance: float
    reasons: tuple[str, ...]
    needs_context: bool

    @property
    def length(self):
        return self.end - self.start

    @property
    def wpm(self):
        return round(self.count * 60000 / self.length)

    @property
    def hook_score(self):
        return (
            self.importance
            + 0.45 * len(self.reasons)
            - 1.1 * self.needs_context
            - 0.25 * max(0, self.length / 1000 - 4)
            - 1.0 * (self.count == 1)
        )


@dataclass(frozen=True)
class Note:
    line: int
    label: str
    message: str
    related: int | None = None


@dataclass(frozen=True)
class Report:
    lines: tuple[Line, ...]
    hooks: tuple[int, ...]
    selections: tuple[int, ...]
    notes: tuple[Note, ...]
    topic: str
    seconds: int
    wpm: int

    @property
    def word_budget(self):
        return self.seconds * self.wpm // 60


def _rank(edit, query):
    """Weight a phrase by its projection onto the topic and transcript centroid.

    Expand a query with words that occur alongside it in this same edit.
    Exact matches always receive a separate boost.
    """
    words = edit.words
    terms = [story._terms(w.text) for w in words]
    bounds = list(pairwise(story._boundaries(edit)))
    groups = [[t for ts in terms[a:b] for t in ts] for a, b in bounds]
    docs = [Counter(t for t in group if t not in _IGNORE or t in query) for group in groups]
    df = Counter(t for doc in docs for t in doc)
    idf = {t: 1 + math.log((1 + len(docs)) / (1 + n)) for t, n in df.items()}
    vectors = [story._vector(doc, idf) for doc in docs]
    centroid = Counter()
    focused = Counter()
    for v in vectors:
        centroid.update(v)
        if query.intersection(v):
            focused.update(v)

    # Centroids are already IDF weighted. Normalize without weighting twice.
    def unit(counts):
        norm = math.sqrt(sum(v * v for v in counts.values())) or 1
        return {t: v / norm for t, v in counts.items()}

    center, focus = unit(centroid), unit(focused)
    for (a, b), group, keys, vector in zip(bounds, groups, docs, vectors, strict=True):
        first, last = words[a], words[b - 1]
        text = " ".join(w.text for w in words[a:b])
        hits = tuple(sorted(query.intersection(keys)))
        dependent = bool(group) and group[0] in _DEPENDENT
        reasons = []
        if last.text.rstrip("\"'”’)]").endswith(_QUESTION):
            reasons.append("question")
        if any(ch.isdecimal() for ch in text):
            reasons.append("number")
        if group and group[0] in _CUES:
            reasons.append("invitation")
        if _CONTRAST.intersection(group):
            reasons.append("contrast")
        if any(w.emphasis for w in words[a:b]):
            reasons.append("marked emphasis")
        relevance = (
            story._similarity(vector, center)
            + 1.3 * story._similarity(vector, focus)
            + 2.5 * len(hits) / max(1, len(query))
            + 0.3 * story._sentence_end(last)
            + 0.25 * min(1, len(keys) / 3)
        )
        yield Line(
            a,
            b - a,
            first.start,
            last.end,
            text,
            frozenset(keys),
            hits,
            relevance,
            tuple(reasons),
            dependent,
        )


def _board(lines, seconds, links):
    """Greedy, time-bounded summary with a penalty for redundant language."""
    remaining = seconds * 1000
    chosen = []
    used = set()
    pending = set()
    pool = [i for i, line in enumerate(lines) if line.length <= remaining]
    # Twelve excerpts keeps the short-form assembly readable and bounds the
    # number of whole-transcript passes even on long, unpunctuated captions.
    while pool and len(chosen) < 12:

        def value(i):
            line = lines[i]
            novelty = len(line.keys - used) / max(1, len(line.keys))
            return (
                line.importance * (0.25 + 0.75 * novelty)
                + 1.8 * (i in pending)
                + 0.15 * len(line.reasons)
                - 0.3 * line.needs_context
                + 0.1 * (i in (0, len(lines) - 1))
            )

        index = max(pool, key=value)
        best = lines[index]
        remaining -= best.length
        used.update(best.keys)
        chosen.append(index)
        if index in links:
            pending.add(links[index])
        pool = [
            i
            for i in pool
            if lines[i].length <= remaining
            and i not in chosen
            and (i in pending or lines[i].keys - used)
        ]
    return tuple(sorted(chosen))


def _questions(lines):
    """Link questions to the nearest later statement that shares a subject."""
    next_mention = {}
    links = {}
    for i in reversed(range(len(lines))):
        line = lines[i]
        if "question" in line.reasons:
            links[i] = min(
                (next_mention[t] for t in line.keys if t in next_mention), default=None
            )
        else:
            for term in line.keys:
                next_mention[term] = i

    return links


def _diagnose(edit, lines, wpm, links):
    first_use = set()
    echoes = {}
    sentence = 0
    for i, line in enumerate(lines):
        if i in links:
            j = links[i]
            if j is None:
                yield Note(
                    i,
                    "Open question",
                    "No later statement repeats a subject word. Check for an answer, a visual reveal or a deliberate cliffhanger.",
                )
            else:
                shared = ", ".join(sorted(line.keys & lines[j].keys)[:4])
                yield Note(
                    i,
                    "Possible payoff",
                    f"“{shared}” comes back {(lines[j].start - line.end) / 1000:.1f}s later. Check that this answers your question.",
                    j,
                )
        if line.count >= 4 and line.wpm > wpm * 1.35:
            extra = line.count * 60 / wpm - line.length / 1000
            yield Note(
                i, "Pace spike", f"Allow {extra:.1f}s more at {wpm} WPM, or simplify this line."
            )
        if (
            i
            and lines[i - 1].count >= 4
            and line.count >= 4
            and lines[i - 1].wpm >= 2 * line.wpm
        ):
            yield Note(
                i,
                "Pace drop",
                f"From {lines[i - 1].wpm} to {line.wpm} WPM. Check whether the change feels intentional.",
                i - 1,
            )
        sentence += line.count
        if sentence >= 24:
            yield Note(
                i,
                "Long sentence",
                f"{sentence} words without an earlier sentence break. Consider splitting the thought.",
            )
            sentence = 0
        if story._sentence_end(edit.words[line.first + line.count - 1]):
            sentence = 0
        if line.keys:
            earlier = echoes.setdefault(line.keys, i)
            if i - earlier > 1 and len(line.keys) >= 2:
                yield Note(
                    i,
                    "Repeated idea",
                    "These lines share exactly the same subject words. Keep both if the second adds context.",
                    earlier,
                )
        acronyms = []
        for token in line.text.split():
            key = token.strip(".,!?()[]“”\"'’")
            if (
                key not in first_use
                and re.fullmatch("[A-Z]{2,6}", key)
                and key.lower() not in _IGNORE
            ):
                acronyms.append(key)
                first_use.add(key)
        if acronyms:
            yield Note(
                i,
                "First mention",
                f"Check whether {', '.join(acronyms)} needs a definition. Uppercase words may just be emphasis.",
            )


def analyze(edit: Edit, *, topic="", seconds=15, wpm=160) -> Report:
    edit.check()
    require(edit.words, "Build scenes, import captions or transcribe before opening Coach.")
    require(
        type(seconds) is int and 1 <= seconds <= MAX // 1000, "Use a target of 1–600 seconds."
    )
    require(type(wpm) is int and 30 <= wpm <= 400, "Use a pace of 30–400 WPM.")
    require(
        isinstance(topic, str) and len(topic) <= 100, "Use a focus of up to 100 characters."
    )
    query = set(story._terms(topic))
    require(not topic.strip() or query, "Enter a focus containing a word or number.")
    lines = tuple(_rank(edit, query))
    hooks = [0]
    seen = {lines[0].text.casefold()}
    for i in sorted(range(1, len(lines)), key=lambda i: -lines[i].hook_score):
        text = lines[i].text.casefold()
        if text not in seen:
            hooks.append(i)
            seen.add(text)
        if len(hooks) == 6:
            break
    links = _questions(lines)
    return Report(
        lines,
        tuple(hooks),
        _board(lines, seconds, links),
        tuple(_diagnose(edit, lines, wpm, links)),
        topic.strip(),
        seconds,
        wpm,
    )


def package(lines):
    """Produce a copy-ready extract and a reproducible source list for selected lines."""
    require(lines, "Check at least one line on Storyboard.")
    # Keep hashtags on-topic and avoid turning arbitrary punctuation into markup.
    counts = Counter(
        t for line in lines for t in sorted(line.keys) if t.isalpha() and 2 < len(t) <= 25
    )
    tags = " ".join("#" + word for word, _ in counts.most_common(5))
    body = " ".join(line.text for line in lines)
    source = "\n".join(
        f"{timecode(line.start)} – {timecode(line.end)}   {line.text}" for line in lines
    )
    return body, tags, source


def save_version(edit, versions, report, indices, *, opening=False):
    """Keep the current edit intact, and use Studio's synchronized splice and history."""
    require(indices and (not opening or len(indices) == 1), "Choose lines to save.")
    require(
        all(type(i) is int and 0 <= i < len(report.lines) for i in indices),
        "Choose valid lines.",
    )
    lines = [report.lines[i] for i in sorted(set(indices))]
    if opening:
        line = lines[0]
        require(line.first, "This is already the opening line.")
        # A trailing blank after moving the last words is unrepresentable
        # without a picture track. Keep the inter-line pause with those words.
        a, b = line.start, line.end
        if not edit.video and b == edit.duration:
            a = edit.words[line.first - 1].end
        if 0 < edit.duration - b < (999 + edit.settings.fps) // edit.settings.fps:
            b = edit.duration
        cut = remix.lead(edit, (a, b))
    else:
        cut = splice(edit, [(line.start, line.end) for line in lines])
    require(cut != edit and cut not in versions.values(), "This cut already exists.")
    prefix = "Opening" if opening else "Storyboard"
    used = {name.casefold() for name in versions}
    name = next(
        f"{prefix} {i:02}"
        for i in range(1, len(used) + 2)
        if f"{prefix} {i:02}".casefold() not in used
    )
    return remix.remember(versions, name, cut)
