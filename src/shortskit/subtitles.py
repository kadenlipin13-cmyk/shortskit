"""Write generated ASS only. Never interpret input captions as ASS commands."""

import unicodedata

from . import ShortsError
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


def ass(project: Project) -> str:
    s = project.style
    y = {"upper": 400, "center": 960, "lower": 1380}[s.position]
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
        f"Style: Word,{s.font},{s.size},{_bgr(s.color)},&H00000000,{_bgr(s.outline_color)},&H00000000,-1,0,0,0,100,100,0,0,1,{s.outline},0,5,0,0,0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    def stamp(ms):
        return _time(project.frame(ms) * 1000 // project.video.fps)

    for cue in project.tokens:
        text = _safe(cue.text)
        units = sum(
            1 if unicodedata.east_asian_width(c) in ("W", "F") or c in "MW@" else 0.7
            for c in text
        )
        size = min(s.size, int(920 / units))
        if size < 16:
            raise ShortsError(
                f"Word at {cue.start} ms is too long for the frame. Split the token"
            )
        t = min(130, (cue.end - cue.start) // 2)
        pos = rf"\pos(540,{y})"
        anim = {
            "none": pos,
            "fade": pos + rf"\fad({t},{t // 2})",
            "rise": rf"\move(540,{y + 42},540,{y},0,{t})",
            "pop": pos + rf"\fscx76\fscy76\t(0,{t},\fscx100\fscy100)",
        }[s.animation]
        if s.animation == "fade" and project.frame(cue.end) - project.frame(cue.start) < 3:
            anim = pos
        tags = rf"{{\fs{size}{anim}}}"
        lines.append(
            f"Dialogue: 0,{stamp(cue.start)},{stamp(cue.end)},Word,,0,0,0,,{tags}{text}"
        )
    return "\n".join(lines) + "\n"
