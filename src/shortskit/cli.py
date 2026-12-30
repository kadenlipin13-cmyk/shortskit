"""ShortsKit CLI. Exit 2 for invalid inputs and processing errors."""

import argparse
import json
import sys
from importlib.metadata import version
from pathlib import Path

from . import ShortsError, ai, captions, media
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
    delivery = sub.add_parser(
        "deliver", help="export a Studio project and its versions as an offline review folder"
    )
    delivery.add_argument("input", type=Path, help="Studio .shortskit file")
    delivery.add_argument("-o", "--output", type=Path, required=True, help="new directory")
    delivery.add_argument("--width", type=int, choices=[1080, 2160], default=1080)
    delivery.add_argument(
        "--clean", action="store_true", help="also render caption-free masters"
    )
    ai_cmd = sub.add_parser("ai", help="run built-in local AI analysis and auto-direction")
    ai_sub = ai_cmd.add_subparsers(dest="ai_action", required=True)
    scout = ai_sub.add_parser("scout", help="find highlights and chapters in a Studio project")
    scout.add_argument("input", type=Path, help="Studio .shortskit file")
    scout.add_argument(
        "--seconds", type=int, default=30, help="maximum seconds per excerpt (1–600)"
    )
    scout.add_argument("--query", default="", help="require all topic words")
    scout.add_argument("--limit", type=int, default=5, help="maximum highlights (1–12)")
    scout.add_argument("--audio", action="store_true", help="also scan narration and effects")
    scout.add_argument(
        "--json", action="store_true", help="print the full report with millisecond boundaries"
    )
    scout.add_argument(
        "--picks", type=Path, help="save highlights as versions in a new .shortskit file"
    )
    analyze = ai_sub.add_parser("analyze", help="score pacing, hook, safe zone and loop seam")
    analyze.add_argument("input", type=Path, help="TOML project file")
    analyze.add_argument("--json", action="store_true", help="print JSON report")
    direct = ai_sub.add_parser(
        "direct", help="write an AI-directed project with power words, motion and focus"
    )
    direct.add_argument("input", type=Path, help="TOML project file")
    direct.add_argument("-o", "--output", type=Path, required=True, help="output TOML file")
    direct.add_argument(
        "--force", action="store_true", help="replace existing output after success"
    )
    beats = ai_sub.add_parser("beats", help="detect audio beat timestamps locally")
    beats.add_argument("input", type=Path, help="local audio or video file")
    beats.add_argument("-o", "--output", type=Path, help="optional JSON output file")
    beats.add_argument(
        "--force", action="store_true", help="replace existing output after success"
    )
    return root


def _optional_dead_air(p) -> list[tuple[int, int]]:
    if not p.narration:
        return []
    try:
        raw = media.decode_pcm(p.narration.path, rate=16000)
        return ai.detect_dead_air(raw, 16000)
    except ShortsError:
        return []


def _optional_focus(backgrounds: list[Path]) -> dict[str, float]:
    focus: dict[str, float] = {}
    for bg in dict.fromkeys(backgrounds):
        try:
            rgb = media.decode_rgb_frame(bg, 160, 90)
            focus[str(bg)] = ai.detect_focus_x(rgb, 160, 90)
        except ShortsError:
            continue
    return focus


def _toml_str(value: str) -> str:
    return json.dumps(value)


def _format_directed_toml(
    p,
    captions_name: str,
    scene_motion: list[str],
    scene_focus: list[float],
    *,
    ducking: bool,
    voice_polish: bool,
) -> str:
    base = [
        f"captions = {_toml_str(captions_name)}",
        "backgrounds = [" + ", ".join(_toml_str(str(bg)) for bg in p.backgrounds) + "]",
        f"duration = {p.duration / 1000:.3f}",
        "scene_motion = [" + ", ".join(_toml_str(m) for m in scene_motion) + "]",
        "scene_focus = [" + ", ".join(f"{f:.2f}" for f in scene_focus) + "]",
    ]
    if p.narration:
        base.append(f"narration = {_toml_str(str(p.narration.path))}")
        base.append(f"narration_gain = {p.narration.gain}")
    anim = "bounce" if p.style.animation == "none" else p.style.animation
    base += [
        "",
        "[style]",
        f"font = {_toml_str(p.style.font)}",
        f"size = {p.style.size}",
        f"color = {_toml_str(p.style.color)}",
        f"outline_color = {_toml_str(p.style.outline_color)}",
        f"accent_color = {_toml_str(p.style.accent_color)}",
        f"outline = {p.style.outline}",
        f"position = {_toml_str(p.style.position)}",
        f"animation = {_toml_str(anim)}",
        f"caption_mode = {_toml_str(p.style.caption_mode)}",
        "",
        "[video]",
        f"fps = {p.video.fps}",
        f"crf = {p.video.crf}",
        f"transition = {_toml_str(p.video.transition)}",
        f"fade_ms = {p.video.fade_ms}",
        f"motion = {_toml_str(p.video.motion)}",
        f"look = {_toml_str(p.video.look)}",
        f"progress = {'true' if p.video.progress else 'false'}",
        f"ducking = {'true' if ducking else 'false'}",
        f"voice_polish = {'true' if voice_polish else 'false'}",
    ]
    for fx in p.effects:
        base += [
            "",
            "[[effects]]",
            f"path = {_toml_str(str(fx.path))}",
            f"at = {fx.at / 1000:.3f}",
            f"gain = {fx.gain}",
        ]
    return "\n".join(base) + "\n"


def _handle_ai(args) -> int:
    if args.ai_action == "scout":
        from .studio import broll, editorial, remix, sound, story

        edit, versions = remix.load_project(args.input)
        report = story.analyze(
            edit, target_ms=args.seconds * 1000, query=args.query, limit=args.limit
        )
        report["cleanup"] = editorial.review(edit)
        report["checks"] = editorial.critique(edit)
        report["cutaways"] = broll.suggestions(edit)
        if args.audio:
            report["audio"] = sound.analyze(edit)
        if args.picks:
            if args.picks.suffix.lower() != ".shortskit":
                raise ShortsError("Use a new .shortskit file for picks.")
            versions = editorial.save_picks(edit, versions, report["moments"])
            remix.save_project(edit, versions, args.picks, force=False)
            print(f"Wrote {args.picks}", file=sys.stderr)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(editorial.brief(edit, report))
            if args.audio:
                print(f"Audio warnings: {report['audio']['issue_count']}")
                for issue in report["audio"]["issues"]:
                    print(f"{issue['start'] / 1000:.2f}s  {issue['title']} · {issue['detail']}")
        return 0
    if args.ai_action == "beats":
        raw = media.decode_pcm(args.input, rate=16000)
        detected = ai.detect_beats(raw, 16000)
        text = json.dumps([ms / 1000 for ms in detected], indent=2) + "\n"
        if args.output:
            with staged(args.output, args.force, (args.input,)) as out:
                out.write_text(text, encoding="utf8")
            print(f"Wrote {args.output} ({len(detected)} beats)")
        else:
            print(text, end="")
        return 0

    p = project(args.input)
    if args.ai_action == "analyze":
        report = ai.analyze_retention(
            p.tokens,
            p.shots,
            p.duration,
            p.style,
            p.video,
            scene_motion=p.scene_motion,
            dead_air=_optional_dead_air(p),
        )
        if args.json:
            print(json.dumps(report.to_dict(), indent=2))
        else:
            print(
                f"Retention {report.score}/100 ({report.grade}) · "
                f"{report.wpm} WPM · avg cut {report.avg_cut_ms / 1000:.2f}s · "
                f"loop {report.loop_score}/100"
            )
            if report.power_words:
                print("Power words:", ", ".join(report.power_words))
            if report.titles:
                print("Title ideas:", " | ".join(report.titles))
            for item in report.findings:
                where = (
                    f" @{item.timestamp_ms / 1000:.2f}s"
                    if item.timestamp_ms is not None
                    else ""
                )
                print(f"[{item.severity.upper()}] {item.category}{where}: {item.message}")
        return 0

    if args.output.suffix.lower() != ".toml":
        raise ShortsError("Choose an output TOML path ending in .toml")
    before = ai.analyze_retention(
        p.tokens, p.shots, p.duration, p.style, p.video, scene_motion=p.scene_motion
    )
    words = ai.mark_power_words(p.tokens)
    focus_map = _optional_focus(p.backgrounds)
    cycle = ("punch", "pan_right", "zoom_out", "pan_left", "zoom_in")
    scene_motion = [
        p.scene_motion[i]
        if i < len(p.scene_motion) and p.scene_motion[i] != "none"
        else ("zoom_in" if i == 0 else cycle[(i - 1) % len(cycle)])
        for i in range(len(p.shots))
    ]
    scene_focus = [
        p.scene_focus[i]
        if i < len(p.scene_focus)
        else focus_map.get(str(p.backgrounds[i % len(p.backgrounds)]), 0.5)
        for i in range(len(p.shots))
    ]
    voice_polish = p.video.voice_polish or bool(p.narration)
    ducking = p.video.ducking or bool(p.narration and p.effects)
    captions_path = args.output.parent / f"{args.output.stem}.words.json"
    toml_text = _format_directed_toml(
        p,
        captions_path.name,
        scene_motion,
        scene_focus,
        ducking=ducking,
        voice_polish=voice_polish,
    )
    with staged(args.output, args.force, p.sources) as out_toml:
        with staged(captions_path, args.force, p.sources) as out_words:
            out_words.write_text(captions.dump(words, ".json"), encoding="utf8")
        out_toml.write_text(toml_text, encoding="utf8")
    after_style = (
        p.style
        if p.style.animation != "none"
        else type(p.style)(**{**p.style.__dict__, "animation": "bounce"})
    )
    after = ai.analyze_retention(
        words, p.shots, p.duration, after_style, p.video, scene_motion=scene_motion
    )
    print(
        f"Wrote {args.output} and {captions_path} "
        f"(retention {before.score} -> {after.score}/100, "
        f"{sum(c.emphasis for c in words)} power words)"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.action == "deliver":
            from .studio.delivery import deliver
            from .studio.remix import CURRENT, load_project

            edit, versions = load_project(args.input)
            deliver(
                [(CURRENT, edit), *versions.items()],
                args.output,
                width=args.width,
                clean=args.clean,
                progress=print,
            )
            print(f"Open {args.output / 'index.html'}")
            return 0
        if args.action == "doctor":
            print(media.doctor())
            return 0
        if args.action == "ai":
            return _handle_ai(args)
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
