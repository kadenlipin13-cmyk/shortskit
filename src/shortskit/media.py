"""Bounded process calls and local media checks."""

import json
import math
import os
import shutil
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryFile
from threading import Event

from . import ShortsError
from .project import Project

IMAGE = {".jpg": "jpeg_pipe", ".jpeg": "jpeg_pipe", ".png": "png_pipe", ".webp": "webp_pipe"}
MOVIE = {".mp4": "mov", ".mov": "mov", ".mkv": "matroska", ".webm": "matroska", ".m4v": "mov"}
AUDIO = {
    ".mp3": "mp3",
    ".wav": "wav",
    ".flac": "flac",
    ".m4a": "mov",
    ".ogg": "ogg",
    ".aac": "aac",
    **MOVIE,
}


# Studio pins its selected tools instead of relying on the current directory
# search order on Windows. CLI processes retain PATH discovery.
tool_directory: Path | None = None


def executable(tool: str) -> str:
    if tool_directory is not None:
        return str(tool_directory / (tool + (".exe" if os.name == "nt" else "")))
    binary = shutil.which(tool)
    if binary is None:
        raise ShortsError(f"{tool} not found. Install a full FFmpeg build and add it to PATH")
    if Path(binary).suffix.lower() in {".bat", ".cmd"}:
        raise ShortsError(f"{tool} must be a native executable")
    return binary


def run(
    tool: str,
    args: list[str],
    cwd: Path | None = None,
    timeout: int = 30,
    *,
    cancel: Event | None = None,
) -> str:
    binary = executable(tool)
    # Resolve before changing working directory. Never execute in the asset folder.
    with TemporaryFile() as log:
        try:
            argv = [str(Path(binary).resolve()), "-hide_banner", "-v", "error", *args]
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if cancel is None:
                proc = subprocess.run(
                    argv,
                    cwd=cwd,
                    stdout=subprocess.PIPE,
                    stderr=log,
                    stdin=subprocess.DEVNULL,
                    timeout=timeout,
                    check=False,
                    creationflags=flags,
                )
                output = proc.stdout
            else:
                if cancel.is_set():
                    raise ShortsError("Preview cancelled")
                # A superseded proxy can be very long. Stop its encoder promptly.
                with subprocess.Popen(
                    argv,
                    cwd=cwd,
                    stdout=subprocess.DEVNULL,
                    stderr=log,
                    stdin=subprocess.DEVNULL,
                    creationflags=flags,
                ) as proc:
                    deadline = time.monotonic() + timeout
                    try:
                        while proc.poll() is None:
                            if cancel.wait(0.1):
                                raise ShortsError("Preview cancelled")
                            if time.monotonic() >= deadline:
                                raise subprocess.TimeoutExpired(argv, timeout)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                    output = b""
        except subprocess.TimeoutExpired as exc:
            raise ShortsError(f"{tool} exceeded {timeout} seconds") from exc
        if proc.returncode:
            log.seek(0, 2)
            log.seek(max(0, log.tell() - 2000))
            detail = log.read().decode("utf8", "replace").strip()
            raise ShortsError(f"{tool} failed (exit {proc.returncode}): {detail}")
        return output.decode("utf8", "replace")


def doctor() -> str:
    versions = [run(tool, ["-version"]).splitlines()[0] for tool in ("ffmpeg", "ffprobe")]
    for option, needed in (
        (
            "-filters",
            {
                "ass",
                "eq",
                "curves",
                "adelay",
                "amix",
                "alimiter",
                "fade",
                "concat",
                "scale",
                "crop",
                "fps",
                "loop",
                "trim",
                "atrim",
                "aformat",
                "format",
                "apad",
                "setpts",
                "asetpts",
                "aresample",
                "volume",
                "setsar",
                "settb",
                "zoompan",
                "sidechaincompress",
                "highpass",
                "acompressor",
                "asplit",
            },
        ),
        ("-encoders", {"aac", "libx264"}),
    ):
        names = {
            parts[1]
            for line in run("ffmpeg", [option]).splitlines()
            if len(parts := line.split()) >= 2
        }
        missing = needed - names
        if missing:
            raise ShortsError(
                "Install a full FFmpeg build. Missing " + ", ".join(sorted(missing))
            )
    return "\n".join(versions)


def input_args(path: Path, kind: str) -> list[str]:
    # Pin demuxers as well as protocols. Never auto-open playlists or concat lists.
    ext = path.suffix.lower()
    formats = AUDIO if kind == "audio" else {**MOVIE, **IMAGE}
    if ext not in formats:
        raise ShortsError(f"Unsupported {kind} file {path}. Choose from {', '.join(formats)}")
    return ["-protocol_whitelist", "file", "-f", formats[ext], "-i", str(path)]


def probe(path: Path, kind: str) -> dict:
    args = [
        "-select_streams",
        "a:0" if kind == "audio" else "V:0",
        "-show_entries",
        "stream=codec_name,width,height,duration,nb_frames,pix_fmt,sample_rate:format=duration",
        "-of",
        "json",
        *input_args(path, kind),
    ]
    data = json.loads(run("ffprobe", args))
    if not data.get("streams"):
        raise ShortsError(f"{path} contains no {kind} stream")
    stream = data["streams"][0]
    duration = stream.get("duration", data.get("format", {}).get("duration"))
    if kind == "audio" or path.suffix.lower() in MOVIE:
        if duration is None or not math.isfinite(float(duration)) or float(duration) <= 0:
            raise ShortsError(f"Cannot determine {kind} duration for {path}")
        stream["ms"] = round(float(duration) * 1000)
    if kind == "video" and not stream.get("width", 0) * stream.get("height", 0):
        raise ShortsError(f"Cannot read video dimensions of {path}")
    return stream


def check(p: Project) -> str:
    """Validate input streams and return the detected FFmpeg version banner."""
    banner = doctor().splitlines()[0]
    for path in set(p.backgrounds):
        probe(path, "video")
    lengths = {path: probe(path, "audio")["ms"] for path in {t.path for t in p.tracks}}
    if p.narration:
        duration = lengths[p.narration.path]
        if duration + 80 < p.tokens[-1].end or duration > p.duration + 80:
            raise ShortsError(
                f"Narration lasts {duration} ms. Check caption end ({p.tokens[-1].end} ms) "
                f"and project duration ({p.duration} ms)"
            )
    for track in p.effects:
        available = lengths[track.path] - track.offset
        length = available if track.length is None else track.length
        if available <= 0 or length > available + 20:
            raise ShortsError(
                f"Audio trim exceeds source duration for {track.path}. "
                "Shorten the clip or use an earlier source offset."
            )
        if track.at + length > p.duration + 20:
            raise ShortsError(
                f"Effect {track.path} runs past project end. Move it earlier or increase duration"
            )
    return banner


def _decode(path: Path, kind: str, options: list[str], timeout: int = 120) -> bytes:
    binary = executable("ffmpeg")
    result = subprocess.run(
        [
            str(Path(binary).resolve()),
            "-v",
            "error",
            "-nostdin",
            "-threads",
            "2",
            *input_args(Path(path), kind),
            *options,
            "pipe:1",
        ],
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if result.returncode or not result.stdout:
        raise ShortsError(
            result.stderr.decode(errors="replace")[-500:] or f"Cannot decode {path}"
        )
    return result.stdout


def decode_pcm(path: Path, rate: int = 16000, max_seconds: int = 600) -> bytes:
    return _decode(
        path,
        "audio",
        ["-vn", "-t", str(max_seconds), "-ac", "1", "-ar", str(rate), "-f", "s16le"],
    )


def decode_rgb_frame(path: Path, width: int = 160, height: int = 90) -> bytes:
    return _decode(
        path,
        "video",
        [
            "-an",
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:{height}:flags=bilinear",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
        ],
    )
