"""Decode bounded local thumbnails, audio envelopes and speech on worker threads."""

import subprocess
import sys
from array import array
from dataclasses import dataclass
from pathlib import Path

from shortskit import ShortsError, ai
from shortskit.captions import Cue, checked
from shortskit.media import AUDIO, IMAGE, MOVIE, decode_rgb_frame, executable, input_args, probe

from .model import MAX, require


@dataclass
class Media:
    kind: str
    length: int
    thumbnail: bytes = b""
    peaks: tuple = ()
    sound_ms: int = 0
    focus_x: float = 0.5
    beats: tuple = ()


def decode(path, kind, options):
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
        timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if result.returncode or not result.stdout:
        raise ShortsError(
            result.stderr.decode(errors="replace")[-500:] or f"Cannot decode {path}"
        )
    return result.stdout


def pcm(path, rate, offset=0, length=MAX):
    return decode(
        path,
        "audio",
        [
            "-vn",
            "-ss",
            str(offset / 1000),
            "-t",
            str(length / 1000),
            "-ac",
            "1",
            "-ar",
            str(rate),
            "-f",
            "s16le",
        ],
    )


def _waveform_from_pcm(raw):
    values = array("h", raw)
    if sys.byteorder == "big":
        values.byteswap()
    peaks = []
    for i in range(0, len(values), 200):
        part = values[i : i + 200]
        peaks.append(max(max(part), -min(part)))
    maximum = max(max(peaks, default=0), 1)
    return tuple((v / maximum) ** 0.65 for v in peaks)


def waveform(path):
    return _waveform_from_pcm(pcm(path, 8000))


def inspect(path):
    path = Path(path)
    require(path.is_file(), f"Missing file: {path}")
    ext = path.suffix.lower()
    image = ext in IMAGE
    video = ext in MOVIE
    require(image or video or ext in AUDIO, f"Unsupported media: {path.name}")
    info = Media("Image" if image else "Video" if video else "Audio", 3000)
    if image or video:
        info.length = probe(path, "video").get("ms", 3000)
        info.thumbnail = decode(
            path,
            "video",
            [
                "-an",
                "-frames:v",
                "1",
                "-vf",
                "scale=192:192:force_original_aspect_ratio=decrease",
                "-f",
                "image2pipe",
                "-c:v",
                "png",
            ],
        )
        try:
            rgb = decode_rgb_frame(path, 160, 90)
            info.focus_x = ai.detect_focus_x(rgb, 160, 90)
        except ShortsError:
            info.focus_x = 0.5
    if not image:
        try:
            info.sound_ms = probe(path, "audio")["ms"]
        except ShortsError:
            if not video:
                raise
        if not video:
            info.length = info.sound_ms
        if info.sound_ms and info.sound_ms <= MAX:
            raw_audio = pcm(path, 8000)
            info.peaks = _waveform_from_pcm(raw_audio)
            info.beats = tuple(ai.detect_beats(raw_audio, 8000))
    return info


def transcribe(clip):
    """PocketSphinx frame positions use inclusive end points at 100 Hz."""
    raw = pcm(clip.path, 16000, clip.offset, clip.length)
    # The language model can emit words on a silent clip in full-utterance mode.
    # Reject silence and near-zero digital noise before initializing the decoder.
    levels = array("h", raw)
    if sys.byteorder == "big":
        levels.byteswap()
    require(
        max(max(levels, default=0), -min(levels, default=0)) >= 32,
        "No speech detected. The recording is silent or too quiet.",
    )
    del levels
    from pocketsphinx import Decoder, Endpointer

    decoder = Decoder(samprate=16000, loglevel="ERROR")
    ep = Endpointer()
    result = []
    active = False
    origin = 0

    def finish():
        decoder.end_utt()
        for segment in decoder.seg() or []:
            token = segment.word.split("(")[0]
            if not token or token.startswith(("<", "[")):
                continue
            start = max(
                result[-1].end if result else clip.start, origin + segment.start_frame * 10
            )
            end = min(clip.end, origin + (segment.end_frame + 1) * 10)
            if end - start >= 40:
                result.append(Cue(start, end, token))

    if len(raw) <= 30 * 32000:
        origin = clip.start
        decoder.start_utt()
        decoder.process_raw(raw, False, True)
        finish()
        raw = b""
    for i in range(0, len(raw), ep.frame_bytes):
        block = raw[i : i + ep.frame_bytes]
        data = ep.process(block) if len(block) == ep.frame_bytes else ep.end_stream(block)
        if data:
            if not active:
                decoder.start_utt()
                origin = clip.start + round(ep.speech_start * 1000)
                active = True
            decoder.process_raw(data, False, False)
        if active and not ep.in_speech:
            finish()
            active = False
    if active:
        finish()
    require(bool(result), "No speech detected. Try a clear recording of spoken English.")
    return checked(result)
