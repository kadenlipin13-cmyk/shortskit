"""Compile one FFmpeg filter graph and verify its MP4 before publishing."""

from itertools import pairwise
from pathlib import Path

from . import ShortsError
from .files import staged
from .media import IMAGE, check, input_args, probe, run
from .project import Project
from .subtitles import ass


def graph(p: Project) -> tuple[list[str], str]:
    fps = p.video.fps
    inputs = []
    filters = []
    labels = []
    cuts = p.cuts()
    for i, (a, b) in enumerate(pairwise(cuts)):
        path = p.backgrounds[i % len(p.backgrounds)]
        still = path.suffix.lower() in IMAGE
        if not still:
            inputs += ["-stream_loop", "-1"]
        inputs += ["-threads", "1", *input_args(path, "video")]
        chain = f"[{i}:V:0]setpts=PTS-STARTPTS,"
        if still:
            chain += "loop=loop=-1:size=1:start=0,setpts=N/(" + str(fps) + "*TB),"
        chain += (
            f"fps={fps},trim=end_frame={b - a},scale=1080:1920:force_original_aspect_ratio=increase:"
            "force_divisible_by=2,crop=1080:1920,setsar=1,format=yuv420p,settb=AVTB,"
            f"setpts=N/({fps}*TB)"
        )
        if p.video.transition == "dip":
            frames = p.frame(p.video.fade_ms)
            if i:
                chain += f",fade=in:s=0:n={frames}"
            if i < len(p.shots) - 1:
                chain += f",fade=out:s={b - a - frames}:n={frames}"
        labels.append(f"[v{i}]")
        filters.append(chain + labels[-1])
    filters.append(
        "".join(labels)
        + f"concat=n={len(labels)}:v=1:a=0,setpts=N/({fps}*TB),ass=words.ass[outv]"
    )
    audio = []
    for i, t in enumerate(p.tracks):
        inputs += input_args(t.path, "audio")
        audio.append(f"[a{i}]")
        filters.append(
            f"[{i + len(labels)}:a:0]asetpts=PTS-STARTPTS,aresample=48000,"
            "aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume={t.gain},adelay={t.at}:all=1" + audio[-1]
        )
    if audio:
        filters.append(
            "".join(audio) + f"amix=inputs={len(audio)}:normalize=0:duration=longest,"
            f"alimiter=limit=0.95:latency=1,apad,atrim=end_sample={p.duration * 48}[outa]"
        )
    return inputs, ";\n".join(filters)


def verify(p: Project, path: Path) -> None:
    meta = probe(path, "video")
    if (
        (meta["width"], meta["height"], meta["codec_name"], meta.get("pix_fmt"))
        != (1080, 1920, "h264", "yuv420p")
        or int(meta.get("nb_frames", 0)) != p.frame(p.duration)
        or abs(meta["ms"] - p.duration) > 1000 / p.video.fps
    ):
        raise ShortsError(f"Rendered video dimensions, format or frame count mismatch: {meta}")
    if p.tracks:
        audio = probe(path, "audio")
        if audio["codec_name"] != "aac" or abs(audio["ms"] - p.duration) > 50:
            raise ShortsError(f"Rendered audio failed synchronization check: {audio}")


def graph_option(banner: str) -> str:
    """FFmpeg 6 uses the legacy script flag, removed in newer builds."""
    if banner.startswith(("ffmpeg version 6.", "ffmpeg version n6.")):
        return "-filter_complex_script"
    return "-/filter_complex"


def render(p: Project, target: Path, force: bool = False) -> None:
    if target.suffix.lower() != ".mp4":
        raise ShortsError("Choose an output ending in .mp4")
    with staged(target, force, p.sources) as out:
        banner = check(p)
        (out.parent / "words.ass").write_text(ass(p), encoding="utf8")
        args, filters = graph(p)
        (out.parent / "graph.txt").write_text(filters, encoding="ascii")
        command = [
            "-nostdin",
            "-xerror",
            "-filter_complex_threads",
            "2",
            *args,
            graph_option(banner),
            "graph.txt",
            "-map",
            "[outv]",
            "-r",
            str(p.video.fps),
            "-c:v",
            "libx264",
            "-threads:v",
            "4",
            "-preset",
            "medium",
            "-crf",
            str(p.video.crf),
            "-pix_fmt",
            "yuv420p",
        ]
        if p.tracks:
            command += ["-map", "[outa]", "-c:a", "aac", "-b:a", "192k"]
        command += [
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-movflags",
            "+faststart",
            out.name,
        ]
        run("ffmpeg", command, out.parent, timeout=max(180, p.duration // 10))
        verify(p, out)
