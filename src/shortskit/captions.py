"""Plain text interchange. All internal boundaries are integer milliseconds."""

import html
import json
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from . import ShortsError
from .files import read

MAX_MS = 86_400_000
FORMATS = {".json", ".srt", ".vtt"}


@dataclass(frozen=True, slots=True)
class Cue:
    start: int
    end: int
    text: str
    emphasis: bool = False


def seconds(value: object, field: str) -> int:
    if type(value) not in (int, float) or not 0 <= value <= 86400 or not math.isfinite(value):
        raise ShortsError(f"{field} must be a number between 0 and 86400 seconds")
    return round(value * 1000)


def checked(cues: Iterable[Cue]) -> list[Cue]:
    result = []
    for i, cue in enumerate(cues, 1):
        if i > 100_000:
            raise ShortsError("Text exceeds 100,000 cues")
        if not 0 <= cue.start < cue.end <= MAX_MS:
            raise ShortsError(f"Cue {i} requires 0 <= start < end <= 24 hours")
        if result and cue.start < result[-1].end:
            raise ShortsError(f"Cue {i} overlaps or precedes cue {i - 1} at {cue.start} ms")
        if not isinstance(cue.text, str) or not cue.text.strip():
            raise ShortsError(f"Cue {i} has no text")
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", cue.text):
            raise ShortsError(f"Invalid character in cue {i}")
        if type(cue.emphasis) is not bool:
            raise ShortsError(f"Cue {i} emphasis must be true or false")
        result.append(Cue(cue.start, cue.end, " ".join(cue.text.split()), cue.emphasis))
    if not result:
        raise ShortsError("No captions found")
    return result


def _json(data: str) -> Iterable[Cue]:
    try:
        rows = json.loads(data)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ShortsError(f"Invalid caption JSON: {exc}") from exc
    if isinstance(rows, dict):
        rows = rows.get("words", rows.get("cues"))
    if not isinstance(rows, list):
        raise ShortsError("Expected a JSON array of captions or an object with words or cues")
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ShortsError(f"Expected object for cue {i}")
        emphasis = row.get("emphasis", False)
        if type(emphasis) is not bool:
            raise ShortsError(f"Cue {i} emphasis must be true or false")
        yield Cue(
            seconds(row.get("start"), f"Cue {i} start"),
            seconds(row.get("end"), f"Cue {i} end"),
            row.get("text", row.get("word")),
            emphasis,
        )


def _stamp(raw: str, vtt: bool) -> int:
    pattern = (
        r"(?:(\d{2,}):)?([0-5]\d):([0-5]\d)\.(\d{3})"
        if vtt
        else r"(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})"
    )
    match = re.fullmatch(pattern, raw, flags=re.ASCII)
    if not match:
        raise ShortsError(f"Invalid timestamp: {raw!r}")
    h, m, s, ms = map(int, match.groups("0"))
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def _subtitles(data: str, vtt: bool) -> Iterable[Cue]:
    parts = re.split(r"\n(?:[ \t]*\n)+", data.strip())
    if vtt:
        if not re.match(r"WEBVTT(?:[ \t\n]|$)", parts[0]) or "-->" in parts[0]:
            raise ShortsError("Expected a WEBVTT header and blank line")
        parts = parts[1:]
    for i, block in enumerate(parts, 1):
        lines = block.split("\n")
        if vtt and re.match(r"^(NOTE(?:[ \t]|$)|STYLE$|REGION$)", lines[0]):
            continue
        if "-->" not in lines[0] and (vtt or lines[0].strip().isdigit()):
            lines = lines[1:]
        if len(lines) < 2 or any("-->" in line for line in lines[1:]):
            raise ShortsError(f"Malformed subtitle block {i}. Separate cues with a blank line")
        timing = re.fullmatch(r"\s*(\S+)\s+-->\s+(\S+)(?:[ \t]+.*)?", lines[0])
        if not timing:
            raise ShortsError(f"Invalid timing in block {i}")
        start, end = (_stamp(t, vtt) for t in timing.groups())
        text = html.unescape(re.sub(r"<[^<>]*>", "", " ".join(lines[1:])))
        yield Cue(start, end, text)


def load(path: Path) -> list[Cue]:
    ext = path.suffix.lower()
    if ext not in FORMATS:
        raise ShortsError("Expected .srt, .vtt or .json captions")
    data = read(path)
    return checked(_json(data) if ext == ".json" else _subtitles(data, ext == ".vtt"))


def _clock(ms: int, vtt: bool) -> str:
    s, ms = divmod(ms, 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02}:{m:02}:{s:02}{'.' if vtt else ','}{ms:03}"


def dump(cues: Iterable[Cue], ext: str) -> str:
    ext = ext.lower()
    items = checked(cues)
    if ext == ".json":
        rows = []
        for c in items:
            row = {"start": c.start / 1000, "end": c.end / 1000, "text": c.text}
            if c.emphasis:
                row["emphasis"] = True
            rows.append(row)
        return json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    if ext not in FORMATS:
        raise ShortsError("Choose a .srt, .vtt or .json output")
    vtt = ext == ".vtt"
    blocks = ["WEBVTT"] if vtt else []
    for i, c in enumerate(items, 1):
        label = "" if vtt else f"{i}\n"
        blocks.append(
            f"{label}{_clock(c.start, vtt)} --> {_clock(c.end, vtt)}\n{html.escape(c.text, quote=False)}"
        )
    return "\n\n".join(blocks) + "\n"


def words(cues: Iterable[Cue], *, limit: int = 100_000) -> list[Cue]:
    result = []
    for cue in checked(cues):
        tokens = cue.text.split()
        n = len(tokens)
        if len(result) + n > limit:
            raise ShortsError(
                f"Split transcripts longer than {limit:,} words into smaller files"
            )
        if n > cue.end - cue.start:
            raise ShortsError(f"Too many words at {cue.start} ms for millisecond precision")
        for i, token in enumerate(tokens):
            a = cue.start + (cue.end - cue.start) * i // n
            b = cue.start + (cue.end - cue.start) * (i + 1) // n
            result.append(Cue(a, b, token, cue.emphasis))
    return result


def scenes(tokens: list[Cue], limit: int) -> list[Cue]:
    """Split on sentence ends, long gaps or the word budget."""
    if not 1 <= limit <= 200:
        raise ShortsError("max_words must be between 1 and 200")
    result = []
    group = []
    group_emph = False
    for i, c in enumerate(tokens):
        group.append(c.text)
        if len(group) == 1:
            start = c.start
            group_emph = c.emphasis
        else:
            group_emph = group_emph and c.emphasis
        if (
            len(group) >= limit
            or i + 1 == len(tokens)
            or tokens[i + 1].start - c.end >= 650
            or c.text.rstrip("\"'”’)]").endswith((".", "!", "?", "。", "！", "？"))
        ):
            result.append(Cue(start, c.end, " ".join(group), group_emph))
            group = []
    return result


def _parse_emphasis(token: str) -> tuple[str, bool]:
    """Unwrap inline *word* markers while preserving surrounding punctuation."""
    match = re.fullmatch(r"([\"'“‘(\[]*)\*([^\s*]+)\*([.,!?;:…\"'”’)\]]*)", token)
    if match:
        return "".join(match.groups()), True
    return token, False


def split_script(text: str, wpm: int, limit: int) -> list[Cue]:
    if not 30 <= wpm <= 400:
        raise ShortsError("wpm must be between 30 and 400")
    tokens = text.split()
    parsed = [_parse_emphasis(t) for t in tokens]
    timeline = checked(
        Cue(i * 60000 // wpm, (i + 1) * 60000 // wpm, word, emph)
        for i, (word, emph) in enumerate(parsed)
    )
    return scenes(timeline, limit)
