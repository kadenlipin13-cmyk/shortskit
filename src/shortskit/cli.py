"""ShortsKit CLI. Exit 2 for invalid inputs and processing errors."""

import argparse
import sys
from importlib.metadata import version
from pathlib import Path

from . import captions, media
from .files import read, staged
from .project import project
from .render import render
from .subtitles import ass


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="shortskit", description="Make captioned 1080 × 1920 MP4s from local media."
    )
    root.add_argument("--version", action="version", version=version("shortskit"))
    sub = root.add_subparsers(dest="action", required=True)
    sub.add_parser("doctor", help="check FFmpeg, ffprobe, encoders and filters")
    for name, help_text in [
        ("split", "turn a UTF-8 script into timed scenes"),
        ("convert", "convert SRT, WebVTT or JSON captions"),
        ("check", "validate a TOML project and inspect scene timing"),
        ("render", "encode and verify a vertical MP4"),
    ]:
        cmd = sub.add_parser(name, help=help_text, description=help_text)
        cmd.add_argument("input", type=Path, help="local input file")
        if name != "check":
            cmd.add_argument("-o", "--output", type=Path, required=True, help="output file")
            cmd.add_argument(
                "--force", action="store_true", help="replace existing output after success"
            )
        if name == "split":
            cmd.add_argument(
                "--wpm", type=int, default=150, help="words per minute (default 150)"
            )
            cmd.add_argument("--max-words", type=int, default=8, help="scene limit (default 8)")
        if name == "convert":
            cmd.add_argument(
                "--words",
                action="store_true",
                help="divide phrase durations evenly among words",
            )
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.action == "doctor":
            print(media.doctor())
            return 0
        if args.action in {"split", "convert"}:
            if args.action == "split":
                cues = captions.split_script(read(args.input), args.wpm, args.max_words)
            else:
                cues = captions.load(args.input)
                if args.words:
                    cues = captions.words(cues)
            data = captions.dump(cues, args.output.suffix)
            with staged(args.output, args.force, (args.input,)) as result:
                result.write_text(data, encoding="utf8")
        else:
            p = project(args.input)
            if args.action == "check":
                media.check(p)
                ass(p)
                print(
                    f"{len(p.tokens)} words, {len(p.shots)} scenes, {p.duration / 1000:.3f} seconds, {p.video.fps} fps"
                )
                for i, (shot, frame) in enumerate(zip(p.shots, p.cuts()[:-1], strict=True)):
                    print(
                        f"{i + 1:3}  {frame / p.video.fps:8.3f}s  {p.backgrounds[i % len(p.backgrounds)].name}  {shot.text}"
                    )
                return 0
            render(p, args.output, args.force)
        print(f"Wrote {args.output}")
        return 0
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        print(f"shortskit: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("shortskit: cancelled", file=sys.stderr)
        return 130
