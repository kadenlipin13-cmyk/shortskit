"""Transcript edits, duration planning and versioned Studio projects. No Qt required."""

import json
from collections.abc import Iterator
from pathlib import Path

from shortskit.files import read

from .cuts import splice, without
from .model import MAX, Edit, require, save_json

CURRENT = "Current cut"
LIMIT = 12
Span = tuple[int, int]


def remember(versions: dict[str, Edit], name: str, edit: Edit) -> dict[str, Edit]:
    """Edits are copy-on-write in Studio, so history can share immutable snapshots."""
    require(
        isinstance(name, str) and name.isprintable() and 1 <= len(name.strip()) <= 50,
        "Use a version name with 1–50 printable characters.",
    )
    name = name.strip()
    require(len(versions) < LIMIT, "Remove a saved version first (maximum 12).")
    require(
        all(name.casefold() != key.casefold() for key in (CURRENT, *versions)),
        "Choose a different version name.",
    )
    edit.check()
    return {**versions, name: edit}


def save_project(edit: Edit, versions: dict[str, Edit], path: Path, *, force=True):
    data = edit.to_data(path)
    assets = set(edit.assets)
    checked = {}
    for name, snapshot in versions.items():
        checked = remember(checked, name, snapshot)
        assets.update(snapshot.assets)
    if checked:
        data["versions"] = [
            {"name": name, "edit": item.to_data(path)} for name, item in checked.items()
        ]
    save_json(path, data, assets, force=force)


def load_project(path: Path) -> tuple[Edit, dict[str, Edit]]:
    data = json.loads(read(path))
    edit = Edit.from_data(data, path)
    snapshots = data.get("versions", [])
    require(isinstance(snapshots, list) and len(snapshots) <= LIMIT, "Invalid version list.")
    versions = {}
    for record in snapshots:
        require(
            isinstance(record, dict) and set(record) == {"name", "edit"}, "Invalid version."
        )
        versions = remember(versions, record["name"], Edit.from_data(record["edit"], path))
    return edit, versions


def phrases(edit: Edit) -> Iterator[Span]:
    """Sentence boundaries or pauses, with a fallback for unpunctuated ASR."""
    start = 0
    first = 0
    for i, word in enumerate(edit.words):
        if i == len(edit.words) - 1:
            yield start, edit.duration
            break
        gap = edit.words[i + 1].start - word.end
        if (
            gap >= 450
            or word.text.rstrip("\"'”’)]").endswith((".", "!", "?", "。", "！", "？"))
            or i - first >= 11
            or (i - first >= 4 and word.text.endswith((",", ";", ":")))
        ):
            end = word.end + gap // 2
            yield start, end
            start = end
            first = i + 1


def lead(edit: Edit, selection: Span, *, repeat=False) -> Edit:
    a, b = selection
    if repeat:
        return splice(edit, [(a, b), (0, edit.duration)])
    require(a > 0, "That line is already first.")
    return splice(edit, [(a, b), (0, a)] + ([(b, edit.duration)] if b < edit.duration else []))


def tighten(edit: Edit, gap: int) -> Edit:
    """Cut only internal caption gaps. Gaps are not evidence of silent audio."""
    require(type(gap) is int and 0 <= gap <= MAX, "Invalid pause length.")
    cuts = [
        (left.end + gap // 2, right.start - (gap - gap // 2))
        for left, right in zip(edit.words, edit.words[1:], strict=False)
        if right.start - left.end > gap
    ]
    require(cuts, "No internal caption gaps exceed that length.")
    return without(edit, cuts)


def ranked(edit: Edit):
    """Score phrases once, using text diversity, emphasis and direct questions."""
    index = 0
    for a, b in phrases(edit):
        first = index
        while index < len(edit.words) and edit.words[index].end <= b:
            index += 1
        words = edit.words[first:index]
        unique = len({w.text.casefold() for w in words})
        score = 2 + unique + 6 * sum(bool(w.emphasis) for w in words)
        if words[-1].text.endswith(("?", "？")):
            score += 3
        yield a, b, score


def hooks(edit: Edit, versions: dict[str, Edit]) -> dict[str, Edit]:
    """Try up to three alternative openings without changing the active timeline."""
    options = [(score, a, b) for a, b, score in ranked(edit) if a]
    require(options, "Add at least two caption phrases to generate openings.")
    require(len(versions) < LIMIT, "Remove a saved version first (maximum 12).")
    for _, a, b in sorted(options, key=lambda item: -item[0])[: min(3, LIMIT - len(versions))]:
        candidate = lead(edit, (a, b))
        if candidate == edit or candidate in versions.values():
            continue
        name = next(
            f"Hook {i:02}"
            for i in range(1, LIMIT + 1)
            if f"hook {i:02}" not in {n.casefold() for n in versions}
        )
        versions = remember(versions, name, candidate)
    return versions


def fit(edit: Edit, target: int, protect: Span | None = None) -> Edit:
    """Maximize phrase score in a bounded knapsack with exact duration checks.

    Keep one candidate per 50 ms bucket. This approximation bounds memory and
    avoids rounding up dozens of short phrases. Protected phrases are mandatory.
    """
    require(
        type(target) is int and 0 < target < edit.duration, "Set a shorter target duration."
    )
    require(edit.words, "Add timed captions first.")
    if protect:
        require(0 <= protect[0] < protect[1] <= edit.duration, "Invalid protected range.")
    groups = list(ranked(edit))
    require(len(groups) <= 300, "Select a shorter excerpt first (maximum 300 phrases).")
    locked = duration = 0
    for i, (a, b, _) in enumerate(groups):
        if protect and a < protect[1] and b > protect[0]:
            locked |= 1 << i
            duration += b - a
    require(duration <= target, "The selected phrases exceed this budget. Raise the target.")
    states = {duration // 50: (0, duration, locked)}
    for i, (a, b, score) in enumerate(groups):
        if locked & (1 << i):
            continue
        for value, used, mask in tuple(states.values()):
            cost = used + b - a
            if cost > target:
                continue
            key = cost // 50
            candidate = value + score, cost, mask | (1 << i)
            if key not in states or candidate[:2] > states[key][:2]:
                states[key] = candidate
    mask = max(states.values())[2]
    require(mask, "No whole phrase fits. Increase the target or extract words manually.")
    return splice(edit, [(a, b) for i, (a, b, _) in enumerate(groups) if mask & (1 << i)])
