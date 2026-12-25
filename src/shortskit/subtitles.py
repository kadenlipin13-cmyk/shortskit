"""Write generated ASS only. Never interpret input captions as ASS commands."""

import unicodedata

from . import ShortsError
from .captions import Cue
from .project import Project


def _bgr(color: str) -> str:
    return "&H00" + color[5:7] + color[3:5] + color[1:3]


def _time(ms: int) -> str:
    # Select the nearest video frame first, then floor to libass's 10 ms grid.
    seconds, cs = divmod(ms // 10, 100)
    minutes, s = divmod(seconds, 60)
    h, m = divmod(minutes, 60)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def _safe(token: str) -> str:
    # ASS has no portable literal escape for every override character.
    return token.translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"}))


def _fit_size(text: str, base_size: int, start_ms: int, max_width: int = 920) -> int:
    units = sum(
        1 if unicodedata.east_asian_width(c) in ("W", "F") or c in "MW@" else 0.7 for c in text
    )
    size = min(base_size, int(max_width / max(units, 0.7)))
    if size < 16:
        raise ShortsError(f"Word at {start_ms} ms is too long for the frame. Split the token")
    return size


def _groups(project: Project, max_words: int = 3) -> list[list[Cue]]:
    """Group tokens into short highlight windows, breaking at cuts, pauses or sentences."""
    cut_starts = {s.start for s in project.shots[1:]}
    result: list[list[Cue]] = []
    bucket: list[Cue] = []
    for i, cue in enumerate(project.tokens):
        if bucket and cue.start in cut_starts:
            result.append(bucket)
            bucket = []
        bucket.append(cue)
        end_sentence = cue.text.rstrip("\"'”’)]").endswith((".", "!", "?", "。", "！", "？"))
        long_gap = i + 1 < len(project.tokens) and project.tokens[i + 1].start - cue.end >= 650
        if len(bucket) >= max_words or end_sentence or long_gap or i + 1 == len(project.tokens):
            result.append(bucket)
            bucket = []
    return result


def _word_anim(
    name: str,
    dur: int,
    frames: int,
    *,
    pos: str = "",
    y: int = 0,
    accent: str = "",
    base: str = "",
) -> str:
    t = min(130, dur // 2)
    if name == "none":
        return pos
    if name == "fade":
        return pos if frames < 3 else pos + rf"\fad({t},{t // 2})"
    if name == "rise":
        return (
            rf"\move(540,{y + 42},540,{y},0,{t})"
            if pos
            else rf"\fscx92\fscy92\t(0,{t},\fscx100\fscy100)"
        )
    if name == "bounce":
        if frames < 3:
            return pos
        t1 = max(20, min(90, dur // 3))
        t2 = max(t1 + 20, min(170, dur * 2 // 3))
        return pos + rf"\fscx64\fscy64\t(0,{t1},\fscx114\fscy114)\t({t1},{t2},\fscx100\fscy100)"
    if name == "karaoke":
        return pos + rf"\fscx88\fscy88\1c{base}\t(0,{t},\fscx106\fscy106\1c{accent})"
    return pos + rf"\fscx76\fscy76\t(0,{t},\fscx100\fscy100)"


def ass(project: Project) -> str:
    s = project.style
    y = {"upper": 400, "center": 960, "lower": 1380}[s.position]
    base_col = _bgr(s.color)
    accent_col = _bgr(s.accent_color)
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "ScaledBorderAndShadow: yes",
        "WrapStyle: 2",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Word,{s.font},{s.size},{base_col},&H00000000,{_bgr(s.outline_color)},&H00000000,-1,0,0,0,100,100,0,0,1,{s.outline},0,5,0,0,0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    def stamp(ms):
        return _time(project.frame(ms) * 1000 // project.video.fps)

    if s.caption_mode == "highlight":
        for group in _groups(project):
            joined = " ".join(_safe(w.text) for w in group)
            base_size = _fit_size(joined, s.size, group[0].start, max_width=940)
            for idx, cue in enumerate(group):
                dur = cue.end - cue.start
                frames = project.frame(cue.end) - project.frame(cue.start)
                parts = []
                for j, w in enumerate(group):
                    word = _safe(w.text)
                    if j == idx:
                        active_size = min(
                            240, round(base_size * (1.14 if cue.emphasis else 1.08))
                        )
                        anim = _word_anim(
                            s.animation, dur, frames, accent=accent_col, base=base_col
                        )
                        parts.append(rf"{{\r\fs{active_size}\1c{accent_col}{anim}}}{word}")
                    elif w.emphasis:
                        parts.append(rf"{{\r\fs{base_size}\1c{accent_col}\alpha&H33&}}{word}")
                    else:
                        parts.append(rf"{{\r\fs{base_size}\alpha&H55&}}{word}")
                body = rf"{{\pos(540,{y})}}" + " ".join(parts)
                lines.append(
                    f"Dialogue: 0,{stamp(cue.start)},{stamp(cue.end)},Word,,0,0,0,,{body}"
                )
        return "\n".join(lines) + "\n"

    for cue in project.tokens:
        text = _safe(cue.text)
        target_size = min(240, round(s.size * 1.12)) if cue.emphasis else s.size
        size = _fit_size(text, target_size, cue.start, max_width=920)
        dur = cue.end - cue.start
        frames = project.frame(cue.end) - project.frame(cue.start)
        pos = rf"\pos(540,{y})"
        anim = _word_anim(
            s.animation, dur, frames, pos=pos, y=y, accent=accent_col, base=base_col
        )
        color_tag = rf"\1c{accent_col}" if cue.emphasis and s.animation != "karaoke" else ""
        tags = rf"{{\fs{size}{color_tag}{anim}}}"
        lines.append(
            f"Dialogue: 0,{stamp(cue.start)},{stamp(cue.end)},Word,,0,0,0,,{tags}{text}"
        )
    return "\n".join(lines) + "\n"
