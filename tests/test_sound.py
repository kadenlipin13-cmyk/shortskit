"""Signal-driven actions and safety checks with deterministic local media."""

import json
import shutil
import struct
import wave
from dataclasses import replace

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue
from shortskit.studio import sound
from shortskit.studio.model import Clip, Edit


def samples(*parts):
    return b"".join(
        struct.pack("<hh", int(value), -int(value)) * (ms * 8) for value, ms in parts
    )


@pytest.fixture
def edit():
    e = Edit(script="Keep my\nformatting.")
    e.add("video", Clip("card.png", 2000))
    e.add("voice", Clip("speech.wav", 1600, start=100, offset=200))
    e.words = [Cue(100, 300, "One", True), Cue(300, 500, "two"), Cue(1500, 1700, "three")]
    return e


def test_analysis_and_actions(monkeypatch, edit):
    def source(path, rate, offset, length):
        assert (path, rate, offset, length) == ("speech.wav", 16000, 200, 1600)
        return samples((2000, 200), (12000, 200), (0, 1000), (2000, 200))

    monkeypatch.setattr(sound.analysis, "pcm", source)
    report = sound.analyze(edit)
    assert report["issues"] == []
    assert report["pauses"] == [(680, 1320)]
    assert report["emphasis"] == [1]
    report = json.loads(json.dumps(report))
    accented = sound.apply(edit, report, "emphasis")
    assert [w.emphasis for w in accented.words] == [True, True, False]
    shorter = sound.apply(edit, report, "pauses")
    assert shorter.script == edit.script and shorter.words[-1].start == 860
    assert shorter.voice[-1].offset == 1420
    assert len(edit.voice) == 1 and not edit.words[1].emphasis
    with pytest.raises(ShortsError, match="changed"):
        sound.apply(shorter, report, "level")


def test_fx_and_drift(monkeypatch, edit):
    signals = {
        "speech.wav": samples((6000, 400), (0, 1000), (6000, 200)),
        "sound.wav": samples((10000, 800)),
    }
    monkeypatch.setattr(sound.analysis, "pcm", lambda path, *_: signals[path])
    edit.add("fx", Clip("sound.wav", 800, start=100))
    edit.words.insert(2, Cue(960, 1030, "Missing"))
    report = sound.analyze(edit)
    assert [(i["title"], i["start"]) for i in report["issues"]] == [
        ("Effects may mask speech", 100),
        ("Check caption timing", 960),
    ]
    assert not report["pauses"]
    assert sound.apply(edit, report, "level").fx[0].gain < edit.fx[0].gain
    with pytest.raises(ShortsError, match="internal pauses"):
        sound.apply(edit, report, "pauses")


def test_peak_limits_and_overlap(monkeypatch, edit):
    monkeypatch.setattr(
        sound.analysis, "pcm", lambda *args: samples((0, 400), (20000, 200), (0, 1000))
    )
    edit.voice[0] = replace(edit.voice[0], gain=2)
    edit.add("voice", Clip("second.wav", 1600, start=1350, gain=0.01))
    report = sound.analyze(edit)
    problems = {i["title"]: (i["start"], i["end"]) for i in report["issues"]}
    assert problems["Clipping risk"] == (500, 700)
    assert problems["Voice overlap"] == (1350, 1700)
    assert "Quiet clip" in problems
    changed = sound.apply(edit, report, "level")
    assert changed.voice[0].gain == changed.voice[1].gain
    assert changed.voice[0].gain < 1


def test_silent_muted_and_invalid(monkeypatch, edit):
    with pytest.raises(ShortsError):
        sound.analyze(Edit())
    monkeypatch.setattr(sound.analysis, "pcm", lambda *_: samples((0, 1600)))
    edit.add("fx", Clip("muted.wav", 1600, gain=0))
    r = sound.analyze(edit)
    assert not r["pauses"] and not r["emphasis"]
    for action in ("level", "emphasis", "other"):
        with pytest.raises(ShortsError):
            sound.apply(edit, r, action)
    monkeypatch.setattr(sound.analysis, "pcm", lambda *_: samples((0, 500)))
    with pytest.raises(ShortsError, match="ends before"):
        sound.analyze(edit)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="Requires FFmpeg")
def test_decode_in_point(tmp_path):
    f = tmp_path / "slice.wav"
    with wave.open(str(f), "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        out.writeframes(samples((18000, 200), (1000, 500)))
    edit = Edit()
    edit.add("voice", Clip(str(f), 500, offset=200))
    r = sound.analyze(edit)
    assert r["levels"][0]["peak_db"] == pytest.approx(-30.3, abs=0.1)
    assert sound.apply(edit, r, "level").voice[0].gain == 4


def test_leave_gaps_between_takes_alone(monkeypatch, edit):
    edit.voice = [Clip("speech.wav", 200), Clip("speech.wav", 200, start=1600)]
    monkeypatch.setattr(sound.analysis, "pcm", lambda *_: samples((7200, 200)))
    assert not sound.analyze(edit)["pauses"]
