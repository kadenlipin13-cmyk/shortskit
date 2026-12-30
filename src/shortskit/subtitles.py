"""Write generated ASS only. Never interpret input captions as ASS commands."""

import unicodedata
from bisect import bisect_right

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


def _width(text: str) -> float:
    return sum(
        1 if unicodedata.east_asian_width(c) in ("W", "F") or c in "MW@" else 0.7 for c in text
    )


def _fit_size(text: str, base_size: int, start_ms: int, max_width: int = 920) -> int:
    size = min(base_size, int(max_width / max(_width(text), 0.7)))
    if size < 16:
        raise ShortsError(f"Word at {start_ms} ms is too long for the frame. Split the token")
    return size


def _groups(project: Project, max_words: int = 3) -> list[list[Cue]]:
    """Group tokens into short highlight windows, breaking at cuts, pauses or sentences."""
    cut_starts = [s.start for s in project.shots[1:]]
    result: list[list[Cue]] = []
    bucket: list[Cue] = []
    for i, cue in enumerate(project.tokens):
        # Keep phrase lines readable before shrinking their type size.
        overlong = (
            project.style.caption_mode == "phrase"
            and sum(len(w.text) + 1 for w in bucket) + len(cue.text) > 46
        )
        if bucket and (
            overlong
            or bisect_right(cut_starts, cue.start) != bisect_right(cut_starts, bucket[-1].start)
        ):
            result.append(bucket)
            bucket = []
        bucket.append(cue)
        end_sentence = cue.text.rstrip("\"'”’)]").endswith((".", "!", "?", "。", "！", "？"))
        long_gap = i + 1 < len(project.tokens) and project.tokens[i + 1].start - cue.end >= 650
        clause = (
            project.style.caption_mode == "phrase"
            and len(bucket) >= 3
            and cue.text.endswith((",", ":", ";", "—", "，", "；"))
        )
        if (
            len(bucket) >= max_words
            or clause
            or end_sentence
            or long_gap
            or i + 1 == len(project.tokens)
        ):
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
    if name == "blur":
        return pos if frames < 3 else pos + rf"\blur9\t(0,{t},\blur0)"
    if name == "flip":
        return pos if frames < 3 else pos + rf"\frx68\t(0,{t},\frx0)"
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


def _phrase(group: list[Cue], size: int, accent: str) -> str:
    """Choose a two-line split maximizing legible type size, then visual balance."""
    raw = [_safe(cue.text) for cue in group]
    colored = [
        rf"{{\1c{accent}}}{word}{{\1c}}" if cue.emphasis else word
        for cue, word in zip(group, raw, strict=True)
    ]
    if len(group) == 1 or (len(group) <= 3 and len(" ".join(raw)) <= 15):
        split = len(group)
    else:

        def balance(i):
            left, right = _width(" ".join(raw[:i])), _width(" ".join(raw[i:]))
            return abs(left - right)

        split = min(range(1, len(group)), key=balance)
    rows = [(0, split)]
    if split < len(group):
        rows.append((split, len(group)))
    fitted = min(_fit_size(" ".join(raw[a:b]), size, group[a].start, 850) for a, b in rows)
    return rf"{{\fs{fitted}}}" + r"\N".join(" ".join(colored[a:b]) for a, b in rows)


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

    if project.video.progress:
        # Draw in the subtitle coordinate system so both heights and timing
        # scale identically from the playback proxy through 4K exports.
        last_frame = max(1, (project.frame(project.duration) - 1) * 1000 // project.video.fps)
        for layer, location, fill in (
            (-2, r"\pos(0,1904)", "&H00191410"),
            (-1, rf"\move(-1080,1904,0,1904,0,{last_frame})", accent_col),
        ):
            body = rf"{{\an7{location}\bord0\shad0\1c{fill}\p1}}m 0 0 l 1080 0 1080 16 0 16"
            lines.append(
                f"Dialogue: {layer},0:00:00.00,{stamp(project.duration)},Word,,0,0,0,,{body}"
            )

    if s.caption_mode == "phrase":
        for group in _groups(project, 6):
            start, end = group[0].start, group[-1].end
            anim = _word_anim(
                s.animation,
                end - start,
                project.frame(end) - project.frame(start),
                pos=rf"\pos(540,{y})",
                y=y,
                accent=accent_col,
                base=base_col,
            )
            text = _phrase(group, s.size, accent_col)
            lines.append(
                f"Dialogue: 0,{stamp(start)},{stamp(end)},Word,,0,0,0,,{{{anim}}}{text}"
            )
        return "\n".join(lines) + "\n"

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
