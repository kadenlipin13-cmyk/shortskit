import os
import shutil
import subprocess
import wave
from pathlib import Path

import pytest

from shortskit import ShortsError, media
from shortskit.cli import main
from shortskit.project import project
from shortskit.render import render, verify

needs_ffmpeg = pytest.mark.skipif(
    not os.environ.get("SHORTSKIT_REQUIRE_FFMPEG")
    and not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="Install FFmpeg with ffprobe to exercise the encoder",
)


def silent_fixture(path, ms):
    """PCM silence for checking sample counts, channel mapping and clock alignment."""
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        stream.writeframes(bytes(32 * ms))


def test_missing_encoder(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda tool: None)
    with pytest.raises(ShortsError, match="not found"):
        media.doctor()


def test_missing_filter(monkeypatch):
    monkeypatch.setattr(media, "run", lambda *args: "partial build")
    with pytest.raises(ShortsError, match="ass"):
        media.doctor()


def test_timeout(monkeypatch):
    def hang(*args, **kwargs):
        raise subprocess.TimeoutExpired("ffmpeg", 1)

    monkeypatch.setattr(shutil, "which", lambda tool: "ffmpeg")
    monkeypatch.setattr(subprocess, "run", hang)
    with pytest.raises(ShortsError, match="exceeded"):
        media.run("ffmpeg", [])


def test_unsupported():
    with pytest.raises(ShortsError, match="Unsupported"):
        media.input_args(Path("stream.m3u8"), "video")


def test_wrong_stream(monkeypatch, tmp_path):
    monkeypatch.setattr(media, "run", lambda *args: '{"streams":[]}')
    with pytest.raises(ShortsError, match="no audio"):
        media.probe(tmp_path / "silent.mp4", "audio")


def test_verification(monkeypatch, example, tmp_path):
    info = {
        "width": 1080,
        "height": 1920,
        "codec_name": "h264",
        "pix_fmt": "yuv420p",
        "ms": 5000,
        "nb_frames": "139",
    }
    monkeypatch.setattr("shortskit.render.probe", lambda *args: info)
    with pytest.raises(ShortsError, match="frame count"):
        verify(project(example), tmp_path / "bad.mp4")


def test_wrong_extension(example, tmp_path):
    with pytest.raises(ShortsError, match="mp4"):
        render(project(example), tmp_path / "out.mov")


@needs_ffmpeg
def test_real_render(example, tmp_path):
    out = tmp_path / "dir ' [] ," / "video.mp4"
    assert main(["doctor"]) == 0
    assert main(["check", str(example)]) == 0
    assert main(["render", str(example), "-o", str(out)]) == 0
    video = media.probe(out, "video")
    assert video["ms"] == 5000 and video["nb_frames"] == "150"
    assert (video["width"], video["height"]) == (1080, 1920)
    # Sample the caption band at the start, during the first word and in the gap.
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(out),
        "-vf",
        r"select=eq(n\,0)+eq(n\,12)+eq(n\,66)+eq(n\,80),crop=900:240:90:1260,scale=90:24,format=gray",
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "-",
    ]
    data = subprocess.check_output(cmd)
    frame = 90 * 24
    assert len(data) == 4 * frame
    assert [max(data[i : i + frame]) > 150 for i in range(0, len(data), frame)] == [
        False,
        True,
        False,
        True,
    ]
    subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-i", str(out), "-f", "null", "-"], check=True
    )


@needs_ffmpeg
def test_real_audio(config, tmp_path):
    silent_fixture(tmp_path / "narration.wav", 800)
    silent_fixture(tmp_path / "fx.wav", 120)
    path = config(
        'narration="narration.wav"\n[[effects]]\npath="fx.wav"\nscene=2\ngain=0.5\n[video]\nfps=25'
    )
    output = tmp_path / "a.mp4"
    render(project(path), output)
    audio = media.probe(output, "audio")
    assert audio["codec_name"] == "aac" and abs(audio["ms"] - 800) < 30
    assert audio["sample_rate"] == "48000"
    assert media.probe(output, "video")["nb_frames"] == "20"


@needs_ffmpeg
@pytest.mark.parametrize(
    "extra,match",
    [
        ('narration="short.wav"', "Narration"),
        ('[[effects]]\npath="short.wav"\nat=0.78', "past project end"),
    ],
)
def test_sync(config, tmp_path, extra, match):
    silent_fixture(tmp_path / "short.wav", 150)
    with pytest.raises(ShortsError, match=match):
        media.check(project(config(extra)))


@needs_ffmpeg
def test_bad_input(config, tmp_path):
    (tmp_path / "bad.wav").write_bytes(b"not audio")
    target = tmp_path / "save.mp4"
    target.write_bytes(b"keep")
    with pytest.raises(ShortsError, match="ffprobe failed"):
        render(project(config('narration="bad.wav"')), target, True)
    assert target.read_bytes() == b"keep"


@pytest.mark.parametrize("ext", ["jpg", "webp"])
@needs_ffmpeg
def test_other_images(example, tmp_path, ext):
    source = example.parents[1] / "quickstart" / "midnight.png"
    dest = tmp_path / ("cover." + ext)
    if ext == "webp" and "libwebp" not in media.run("ffmpeg", ["-encoders"]):
        pytest.skip("Test fixture requires WebP encoding")
    media.run("ffmpeg", ["-i", str(source), "-frames:v", "1", str(dest)])
    assert media.probe(dest, "video")["width"] == 540


@needs_ffmpeg
def test_non_integer_boundaries(config, tmp_path):
    path = config("[video]\nfps=24", "00:00.000 --> 00:01.131\nOne. Two. Three.")
    out = tmp_path / "timing.mp4"
    render(project(path), out)
    assert media.probe(out, "video")["nb_frames"] == "27"


@pytest.mark.parametrize(
    "version,flag",
    [
        ("6.1.1-3ubuntu5", "-filter_complex_script"),
        ("n6.1.2", "-filter_complex_script"),
        ("7.1.1-Jellyfin", "-/filter_complex"),
        ("9.1-essentials_build", "-/filter_complex"),
        ("N-12345-git", "-/filter_complex"),
    ],
)
def test_filter_graph_cli_compatibility(version, flag):
    from shortskit.render import graph_option

    assert graph_option("ffmpeg version " + version) == flag


@needs_ffmpeg
def test_real_kinetic_render_with_motion_and_ducking(config, tmp_path):
    silent_fixture(tmp_path / "voice.wav", 1200)
    silent_fixture(tmp_path / "fx.wav", 400)
    path = config(
        'narration="voice.wav"\nscene_motion=["zoom_in","punch"]\nscene_focus=[0.25,0.75]\n'
        '[[effects]]\npath="fx.wav"\nat=0.2\ngain=0.6\n'
        '[style]\nanimation="bounce"\ncaption_mode="highlight"\naccent_color="#FFE780"\n'
        "[video]\nfps=30\nducking=true\nvoice_polish=true\n",
        "00:00.000 --> 00:01.200\nNever blink. Watch now!",
    )
    out = tmp_path / "kinetic.mp4"
    render(project(path), out)
    video = media.probe(out, "video")
    assert video["nb_frames"] == "36"
    assert (video["width"], video["height"]) == (1080, 1920)
    audio = media.probe(out, "audio")
    assert audio["codec_name"] == "aac" and abs(audio["ms"] - 1200) < 40
    assert main(["ai", "beats", str(tmp_path / "voice.wav")]) == 0
