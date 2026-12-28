"""Non-destructive editing, source offsets, looped media and sample alignment."""

import os
import shutil
import subprocess
from array import array
from dataclasses import replace

import pytest

from shortskit import ShortsError, media
from shortskit.captions import Cue
from shortskit.project import Video
from shortskit.render import render
from shortskit.studio.analysis import pcm
from shortskit.studio.cuts import splice, without
from shortskit.studio.model import MAX, Clip, Edit


@pytest.fixture
def edit():
    e = Edit(script="First last.")
    e.add("video", Clip("a.mp4", 500, motion="zoom_in", focus=0.25, offset=200))
    e.add("video", Clip("b.png", 300))
    e.add("voice", Clip("voice.wav", 1000, offset=120))
    e.add("fx", Clip("hit.wav", 300, start=300, gain=0.2))
    e.words = [Cue(100, 400, "First"), Cue(550, 800, "last.", True)]
    return e


def test_repeat_and_reorder_all_lanes(edit):
    out = splice(edit, [(550, 1000), (200, 450), (550, 1000)])
    assert out.duration == 1150
    assert out.video == [
        Clip("b.png", 450),
        replace(edit.video[0], length=250, offset=400),
        Clip("b.png", 450),
    ]
    assert out.words == [
        Cue(0, 250, "last.", True),
        Cue(450, 650, "First"),
        Cue(700, 950, "last.", True),
    ]
    assert out.script == "last. First last."
    assert [(c.start, c.offset, c.length) for c in out.voice] == [
        (0, 670, 450),
        (450, 320, 250),
        (700, 670, 450),
    ]
    assert out.fx == [
        Clip("hit.wav", 50, 0, 0.2, offset=250),
        Clip("hit.wav", 150, 550, 0.2),
        Clip("hit.wav", 50, 700, 0.2, offset=250),
    ]
    p = out.compile()
    assert p.scene_offsets == (0, 400, 0)
    assert (p.effects[0].offset, p.effects[0].length) == (670, 450)
    assert edit.duration == 1000 and edit.script == "First last."
    assert edit.assets is not out.assets
    assert splice(out, [(500, 700)]).video[0].offset == 450


def test_remove_unsorted_overlaps(edit):
    out = without(edit, [(300, 500), (100, 350), (800, 1000)])
    assert out.duration == 400
    assert out.words == [Cue(150, 400, "last.", True)]
    assert out.compile().video.fade_ms == 50
    assert out.video[0].offset == 200
    assert out.voice[1].offset == 620
    assert splice(edit, [(0, 350), (350, 1000)]).words == edit.words


def test_identity_preserves_draft(edit):
    edit.script = "First\nlast."
    clone = without(edit, [])
    assert clone == edit and clone.video is not edit.video
    assert splice(edit, [(0, 500), (500, 1000)]) == edit


def test_transcribe_only_selected_audio(monkeypatch):
    from shortskit.studio import analysis

    def silence(path, rate, offset, length):
        assert (path, rate, offset, length) == ("take.wav", 16000, 400, 500)
        return bytes(16000)

    monkeypatch.setattr(analysis, "pcm", silence)
    with pytest.raises(ShortsError, match="silent"):
        analysis.transcribe(Clip("take.wav", 500, start=750, offset=400))


def test_short_edges(edit):
    out = splice(edit, [(370, 510), (550, 600)])
    assert out.compile().video.transition == "cut"
    assert [clip.length for clip in out.video] == [140, 50]
    assert out.words == [Cue(140, 190, "last.", True)]
    assert splice(edit, [(490, 700)]).video == [Clip("b.png", 210)]


@pytest.mark.parametrize(
    "ranges",
    [
        [],
        [(0, 0)],
        [(False, 200)],
        [(1.5, 200)],
        [(-1, 500)],
        [(900, 1001)],
        [(0, 30)],
        [(10,)],
        [(0, 1000)] * 33,
    ],
)
def test_invalid_ranges(edit, ranges):
    with pytest.raises(ShortsError):
        splice(edit, ranges)
    with pytest.raises(ShortsError):
        without(edit, [(0, 1000)])


@pytest.mark.parametrize("offset", [-1, True, MAX + 1, 0.1])
def test_bad_offset(edit, offset):
    edit.fx[0] = replace(edit.fx[0], offset=offset)
    with pytest.raises(ShortsError, match="Source offset"):
        edit.check()


def test_serialized_in_points(tmp_path):
    src = tmp_path / "video.mp4"
    src.touch()
    path = tmp_path / "project.json"
    e = Edit()
    e.add("video", Clip(str(src), 400, offset=200))
    e.add("voice", Clip(str(src), 400, offset=200))
    data = e.to_data(path)
    assert data["assets"] == ["video.mp4"]
    assert Edit.from_data(data, path) == e
    assert not path.exists()
    e.save(path)
    assert Edit.load(path) == e


@pytest.mark.skipif(
    not os.environ.get("SHORTSKIT_REQUIRE_FFMPEG")
    and not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="Install FFmpeg and ffprobe for the trimmed export test",
)
def test_looped_video_and_trimmed_sound(tmp_path):
    # One second, red then blue. A short tone only during the blue half.
    movie = str(tmp_path / "colors.mp4")
    sound = str(tmp_path / "tone.wav")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=red:s=54x96:r=30:d=0.5[r];color=blue:s=54x96:r=30:d=0.5[b];[r][b]concat=n=2:v=1:a=0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=300:duration=0.5:sample_rate=48000,adelay=500",
            "-map",
            "0:v",
            "-c:v",
            "libx264",
            movie,
            "-map",
            "1:a",
            sound,
        ],
        check=True,
    )
    e = Edit(settings=Video())
    e.add("video", Clip(movie, 2000))
    e.add("voice", Clip(sound, 1000, start=1000))
    out = splice(e, [(1600, 1900), (1100, 1300), (0, 200)])
    target = tmp_path / "result.mp4"
    render(out.compile(), target, width=360)
    assert media.probe(target, "video")["ms"] == 700
    rgb = media.decode_rgb_frame(target, 16, 16)
    assert rgb[2] > 200 and rgb[0] < 50
    samples = array("h", pcm(target, 16000))
    assert max(samples[500:4000]) > 500
    assert max(samples[5500:10500]) < 50
    assert max(array("h", pcm(sound, 16000, 600, 100))) > 500
    e.voice[0] = replace(e.voice[0], offset=500)
    with pytest.raises(ShortsError, match="trim exceeds"):
        media.check(e.compile())


def test_trim_and_extend_recording(edit):
    from shortskit.studio.model import move, trim_audio

    clip = edit.fx[0]
    assert trim_audio(clip, 520, offset=300) == replace(clip, offset=300, length=220)
    move(edit, "fx", 0, 430, edge=True, available=520)
    assert edit.fx[0].length == 130
    move(edit, "fx", 0, 3000, edge=True, available=520)
    assert edit.fx[0].length == 520
    with pytest.raises(ShortsError, match="end of the recording"):
        trim_audio(clip, 520, offset=520)
    with pytest.raises(ShortsError, match="waveform"):
        trim_audio(clip, 0, offset=0)
