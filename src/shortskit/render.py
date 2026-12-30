"""Compile one FFmpeg filter graph and verify its MP4 before publishing."""

from itertools import pairwise
from pathlib import Path
from threading import Event

from . import ShortsError
from .files import staged
from .media import IMAGE, check, input_args, probe, run
from .project import Project
from .subtitles import ass


def dimensions(width: int) -> tuple[int, int]:
    if width not in (360, 1080, 2160):
        raise ShortsError("Choose a 360p preview, 1080p or 4K portrait frame")
    return width, width * 16 // 9


# Grade the picture once after concatenation, before rendering captions.
_GRADES = {
    "none": "",
    "amber": ",curves=r='0/0 0.45/0.52 1/1':b='0/0.02 0.5/0.44 1/0.94'",
    "glacier": ",curves=r='0/0 0.4/0.34 1/1':g='0/0.02 1/1':b='0/0.06 0.6/0.69 1/1'",
    "noir": ",eq=saturation=0:contrast=1.18:brightness=-0.015",
    "matte": ",curves=all='0/0.075 0.35/0.37 0.75/0.73 1/0.95',eq=saturation=0.81",
    "vivid": ",eq=saturation=1.26:contrast=1.07",
}


def _scene_framing(
    width: int, height: int, fps: int, frames: int, motion: str, focus: float
) -> str:
    """Build per-scene smart-focus cropping and kinetic camera motion."""
    if motion == "none" and abs(focus - 0.5) < 1e-4:
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=increase:"
            f"force_divisible_by=2,crop={width}:{height}"
        )
    if motion == "none":
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=increase:"
            f"force_divisible_by=2,crop={width}:{height}:round((iw-{width})*{focus:.4f}):(ih-{height})/2"
        )
    if motion == "punch":
        zw = (int(width * 1.12) // 2) * 2
        zh = (int(height * 1.12) // 2) * 2
        return (
            f"scale={zw}:{zh}:force_original_aspect_ratio=increase:"
            f"force_divisible_by=2,crop={width}:{height}:round((iw-{width})*{focus:.4f}):(ih-{height})/2"
        )
    denom = max(1, frames - 1)
    # Ease the start and stop of vertical moves.
    if motion in ("tilt_up", "tilt_down"):
        zw = int(width * 1.14) // 2 * 2
        zh = int(height * 1.14) // 2 * 2
        sign = "+" if motion == "tilt_up" else "-"
        return (
            f"scale={zw}:{zh}:force_original_aspect_ratio=increase:"
            f"force_divisible_by=2,crop={width}:{height}:x='(iw-ow)*{focus:.4f}':"
            f"y='(ih-oh)*(1{sign}cos(PI*n/{denom}))/2'"
        )
    if motion in ("pan_right", "pan_left"):
        zw = (int(width * 1.14) // 2) * 2
        zh = (int(height * 1.14) // 2) * 2
        prog = rf"min(1\,n/{denom})" if motion == "pan_right" else rf"max(0\,1-n/{denom})"
        return (
            f"scale={zw}:{zh}:force_original_aspect_ratio=increase:"
            f"force_divisible_by=2,crop={width}:{height}:x='(iw-ow)*{prog}':y='(ih-oh)/2'"
        )
    # zoom_in / zoom_out / breathe
    z_expr = (
        rf"min(1.12\,1+0.12*on/{denom})"
        if motion == "zoom_in"
        else rf"max(1\,1.12-0.12*on/{denom})"
    )
    if motion == "breathe":
        z_expr = f"1.04-0.04*cos(2*PI*on/{denom})"
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase:"
        f"force_divisible_by=2,crop={width}:{height}:round((iw-{width})*{focus:.4f}):(ih-{height})/2,"
        f"zoompan=z='{z_expr}':d=1:x='(iw-iw/zoom)*{focus:.4f}':y='(ih-ih/zoom)/2':"
        f"s={width}x{height}:fps={fps},trim=end_frame={frames}"
    )


def graph(p: Project, width: int = 1080) -> tuple[list[str], str]:
    width, height = dimensions(width)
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
        scene_frames = b - a
        motion = p.scene_motion[i] if i < len(p.scene_motion) else p.video.motion
        focus = p.scene_focus[i] if i < len(p.scene_focus) else 0.5
        chain = f"[{i}:V:0]setpts=PTS-STARTPTS,"
        if still:
            chain += "loop=loop=-1:size=1:start=0,setpts=N/(" + str(fps) + "*TB),"
        elif i < len(p.scene_offsets) and p.scene_offsets[i]:
            # Trim on the looped stream so source in-points can cross its EOF.
            chain += f"trim=start={p.scene_offsets[i] / 1000:.3f},setpts=PTS-STARTPTS,"
        chain += (
            f"fps={fps},trim=end_frame={scene_frames},"
            + _scene_framing(width, height, fps, scene_frames, motion, focus)
            + f",setsar=1,format=yuv420p,settb=AVTB,setpts=N/({fps}*TB)"
        )
        if p.video.transition == "dip":
            frames = p.frame(p.video.fade_ms)
            if i:
                chain += f",fade=in:s=0:n={frames}"
            if i < len(p.shots) - 1:
                chain += f",fade=out:s={scene_frames - frames}:n={frames}"
        labels.append(f"[v{i}]")
        filters.append(chain + labels[-1])
    grade = _GRADES[p.video.look]
    subtitles = ",ass=words.ass" if p.tokens or p.video.progress else ""
    filters.append(
        "".join(labels)
        + f"concat=n={len(labels)}:v=1:a=0,setpts=N/({fps}*TB){grade}{subtitles}[outv]"
    )
    samples = p.duration * 48
    voice_labels = []
    fx_labels = []
    audio = []
    for i, t in enumerate(p.tracks):
        inputs += input_args(t.path, "audio")
        label = f"[a{i}]"
        audio.append(label)
        chain = (
            f"[{i + len(labels)}:a:0]asetpts=PTS-STARTPTS,aresample=48000,"
            "aformat=sample_fmts=fltp:channel_layouts=stereo"
        )
        if t.offset or t.length is not None:
            chain += f",atrim=start_sample={t.offset * 48}"
            if t.length is not None:
                chain += f":end_sample={(t.offset + t.length) * 48}"
            chain += ",asetpts=PTS-STARTPTS"
        if p.video.voice_polish and t.role == "voice":
            chain += ",highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=8:release=120"
        chain += f",volume={t.gain},adelay={t.at}:all=1" + label
        filters.append(chain)
        if t.role == "voice":
            voice_labels.append(label)
        else:
            fx_labels.append(label)
    if p.video.ducking and voice_labels and fx_labels:
        if len(voice_labels) > 1:
            filters.append(
                "".join(voice_labels)
                + f"amix=inputs={len(voice_labels)}:normalize=0:duration=longest,"
                f"apad,atrim=end_sample={samples},asplit=2[vmix][vsc]"
            )
        else:
            filters.append(
                f"{voice_labels[0]}apad,atrim=end_sample={samples},asplit=2[vmix][vsc]"
            )
        if len(fx_labels) > 1:
            filters.append(
                "".join(fx_labels)
                + f"amix=inputs={len(fx_labels)}:normalize=0:duration=longest,"
                f"apad,atrim=end_sample={samples}[fxraw]"
            )
        else:
            filters.append(f"{fx_labels[0]}apad,atrim=end_sample={samples}[fxraw]")
        filters.append(
            "[fxraw][vsc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=250:makeup=1[fxduck]"
        )
        filters.append(
            "[vmix][fxduck]amix=inputs=2:normalize=0:duration=longest,"
            f"alimiter=limit=0.95:latency=1,apad,atrim=end_sample={samples}[outa]"
        )
    elif audio:
        filters.append(
            "".join(audio) + f"amix=inputs={len(audio)}:normalize=0:duration=longest,"
            f"alimiter=limit=0.95:latency=1,apad,atrim=end_sample={samples}[outa]"
        )
    return inputs, ";\n".join(filters)


def verify(p: Project, path: Path, width: int = 1080) -> None:
    meta = probe(path, "video")
    if (
        (meta["width"], meta["height"], meta["codec_name"], meta.get("pix_fmt"))
        != (*dimensions(width), "h264", "yuv420p")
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


def render(
    p: Project,
    target: Path,
    force: bool = False,
    *,
    width: int = 1080,
    cancel: Event | None = None,
) -> None:
    if target.suffix.lower() != ".mp4":
        raise ShortsError("Choose an output ending in .mp4")
    with staged(target, force, p.sources) as out:
        banner = check(p)
        (out.parent / "words.ass").write_text(ass(p), encoding="utf8")
        args, filters = graph(p, width)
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
            "ultrafast" if width == 360 else "medium",
            "-crf",
            "22" if width == 360 else str(p.video.crf),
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
        run("ffmpeg", command, out.parent, timeout=max(180, p.duration // 10), cancel=cancel)
        verify(p, out, width)
