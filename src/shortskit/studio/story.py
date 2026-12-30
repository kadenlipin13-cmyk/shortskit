"""Extractive, offline transcript analysis. Times are half-open milliseconds.

Use local lexical cohesion to divide a transcript into chapters. Rank soundbites
independently, then avoid recommending overlapping or near-duplicate excerpts.
Scores describe the edit, not audience behavior.
"""

import math
import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import accumulate, pairwise

from shortskit.ai import _STOPWORDS, score_word_emphasis

from .model import MAX, Edit, require
from .remix import phrases

_IGNORED = _STOPWORDS | {"um", "uh", "ah", "yeah", "well", "like", "just", "really"}
_TERMS = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
_TERMINAL = (".", "!", "?", "。", "？", "！")
_CONTEXT = {"also", "anyway", "but", "because", "then", "and", "they", "that", "so"}


def _terms(text):
    clean = unicodedata.normalize("NFKC", text).replace("’", "'").casefold()
    return [term for term in _TERMS.findall(clean) if len(term) <= 64]


def _sentence_end(word):
    return word.text.rstrip("\"'”’)]").endswith(_TERMINAL)


def _boundaries(edit):
    """Translate Remix Lab's phrase times into caption indices."""
    ends = [w.end for w in edit.words]
    return [0, *(bisect_right(ends, b) for _, b in phrases(edit))]


def _vector(doc, idf):
    weights = {term: count * idf[term] for term, count in doc.items()}
    norm = math.sqrt(sum(w * w for w in weights.values())) or 1
    return {term: weight / norm for term, weight in weights.items()}


def _similarity(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(value * b.get(term, 0.0) for term, value in a.items())


def _outline(edit, terms, boundaries):
    words = edit.words
    docs = [
        Counter(t for group in terms[a:b] for t in group if t not in _IGNORED)
        for a, b in pairwise(boundaries)
    ]
    df = Counter(term for doc in docs for term in doc)
    idf = {term: 1 + math.log((len(docs) + 1) / (count + 1)) for term, count in df.items()}

    def keywords(start, end, limit):
        counts = Counter()
        for doc in docs[start:end]:
            counts.update(doc)
        # Counts make recurring subjects outrank isolated rare words.
        vector = _vector(counts, idf)
        return sorted(vector, key=vector.get, reverse=True)[:limit]

    # Compare two adjacent phrase pairs with the lexical cohesion on either
    # side. A run of unrelated short sentences alone does not imply a change.
    vectors = [_vector(doc, idf) for doc in docs]
    candidates = []
    for i in range(1, len(docs)):
        index = boundaries[i]
        gap = words[index].start - words[index - 1].end
        pause = min(1, gap / 1500)
        left = _similarity(vectors[i - 2], vectors[i - 1]) if i >= 2 else 0
        right = _similarity(vectors[i], vectors[i + 1]) if i + 1 < len(docs) else 0
        cross = _similarity(vectors[i - 1], vectors[i])
        depth = (left + right) / 2 - cross
        strength = depth + pause
        if gap >= 1500 or strength >= 0.23:
            candidates.append((strength, i))

    # Keep neighboring topic-change signals from making tiny chapters.
    edges = [0, len(docs)]
    for _, index in sorted(candidates, key=lambda item: -item[0]):
        if len(edges) >= 17:
            break
        if all(abs(index - other) >= 2 for other in edges) or (
            not any(abs(index - other) < 2 for other in edges[2:])
            and words[boundaries[index]].start - words[boundaries[index] - 1].end >= 1500
        ):
            edges.append(index)
    chapters = []
    for i, j in pairwise(sorted(edges)):
        a, b = boundaries[i], boundaries[j]
        title = " · ".join(keywords(i, j, 3)) or words[a].text
        chapters.append(
            {
                "start": words[a].start if i else 0,
                "end": words[b].start if b < len(words) else edit.duration,
                "title": title[:80],
            }
        )
    return keywords(0, len(docs), 10), chapters


def _windows(words, terms, boundaries, target, search):
    """Sample the longest, half-length and opening phrase for each start.

    Prefer natural boundaries but allow partial sentences for tight budgets or
    when matching a topic buried in a long sentence. Never cut through a word.
    """
    ends = [w.end for w in words]
    natural = set(boundaries)
    next_hits = {}
    for i in reversed(range(len(words))):
        for term in terms[i]:
            if term in search:
                next_hits[term] = i
        if len(next_hits) != len(search):
            continue
        needed = max(next_hits.values(), default=i) + 1
        cap = bisect_right(ends, words[i].start + target)
        if cap < needed:
            continue
        if i not in natural and i > 0:
            prev = boundaries[bisect_right(boundaries, i) - 1]
            if ends[needed - 1] - words[prev].start <= target:
                continue
        first = bisect_left(boundaries, needed)
        last = bisect_right(boundaries, cap) - 1
        if first > last:
            yield i, cap, False
            continue
        mid = bisect_right(ends, words[i].start + target // 2)
        middle = max(first, bisect_right(boundaries, mid) - 1)
        for index in sorted({first, middle, last}):
            yield i, boundaries[index], i in natural


def _moments(words, terms, boundaries, target, search, limit):
    """Rank with prefix sums so long transcripts need no quadratic candidate table."""
    power = list(
        accumulate(
            (
                max(float(bool(w.emphasis)), s)
                for w, s in zip(words, score_word_emphasis(words), strict=True)
            ),
            initial=0,
        )
    )
    voiced = list(accumulate((w.end - w.start for w in words), initial=0))
    questions = list(
        accumulate((w.text.rstrip("\"'”’)]").endswith(("?", "？")) for w in words), initial=0)
    )
    candidates = []
    for a, b, whole in _windows(words, terms, boundaries, target, search):
        duration = words[b - 1].end - words[a].start
        signal = min(1, (power[b] - power[a]) / math.sqrt(b - a))
        density = (voiced[b] - voiced[a]) / duration
        complete = _sentence_end(words[b - 1])
        context = (not a or _sentence_end(words[a - 1])) and not _CONTEXT.intersection(terms[a])
        answer = (
            questions[b - 1] > questions[a] and complete and questions[b] == questions[b - 1]
        )
        score = (
            26 * duration / target
            + 14 * density
            + 18 * signal
            + 12 * context
            + 10 * complete
            + 10 * answer
            + 10 * whole
        )
        candidates.append((round(score), a, b, answer, whole, signal, complete))
    chosen = []
    signatures = []
    for score, a, b, answer, whole, signal, complete in sorted(
        candidates, key=lambda item: (-item[0], item[1], -item[2])
    ):
        start, end = words[a].start, words[b - 1].end
        if any(item["start"] < end and item["end"] > start for item in chosen):
            continue
        # Fixed-size fingerprints keep diversity checks bounded even for a
        # transcript containing thousands of identical repeated sentences.
        sample = terms[a : min(b, a + 32)] + terms[max(a, b - 32) : b]
        signature = {t for group in sample for t in group if t not in _IGNORED}
        if not signature:
            signature = {w.text.casefold() for w in words[a : min(b, a + 32)]}
        if any(len(signature & other) >= 0.85 * len(signature | other) for other in signatures):
            continue
        signatures.append(signature)
        reasons = []
        if search:
            reasons.append("topic match")
        if answer:
            reasons.append("question followed by a statement")
        if signal >= 0.55:
            reasons.append("emphatic words")
        if complete:
            reasons.append("sentence ending")
        if not whole:
            reasons.append("partial phrase")
        text = " ".join(w.text for w in words[a:b])
        title = " ".join(w.text for w in words[a : min(b, a + 8)])
        cut = len(title) < len(text) or len(title) > 64
        chosen.append(
            {
                "start": start,
                "end": end,
                "text": text,
                "score": score,
                "title": title[:64] + ("…" if cut else ""),
                "reason": ", ".join(reasons) or "phrase boundaries",
            }
        )
        if len(chosen) == limit:
            break
    return chosen


def analyze(edit: Edit, *, target_ms=30000, query="", limit=5) -> dict:
    """Suggest non-overlapping cuts of at most target_ms with all query terms.

    Chapter and keyword results always cover the full timed transcript. Relevance
    uses lexical cues and punctuation, with English stopwords. No network calls.
    """
    require(
        type(target_ms) is int and 1 <= target_ms <= MAX,
        "Choose a duration from 1 to 600000 ms.",
    )
    require(type(limit) is int and 1 <= limit <= 12, "Choose between 1 and 12 moments.")
    require(
        isinstance(query, str) and len(query) <= 200, "Use a topic of at most 200 characters."
    )
    search = set(_terms(query))
    require(not query.strip() or search, "Enter a topic containing a word or number.")
    edit.check()
    if not edit.words:
        return {"moments": [], "chapters": [], "keywords": []}
    terms = [_terms(w.text) for w in edit.words]
    boundaries = _boundaries(edit)
    keywords, chapters = _outline(edit, terms, boundaries)
    moments = _moments(edit.words, terms, boundaries, target_ms, search, limit)
    return {"moments": moments, "chapters": chapters, "keywords": keywords}
