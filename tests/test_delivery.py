"""Review packages must be portable and respect the editor's timing."""

import hashlib
import json
import os
import shutil
from threading import Event

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue, load
from shortskit.media import run
from shortskit.studio.delivery import deliver
from shortskit.studio.model import Clip, Edit


@pytest.fixture
def edit(example):
    result = Edit(words=[Cue(31, 275, "Look!", True), Cue(301, 579, "</script>")])
    for _ in range(2):
        result.add("video", Clip(str(example.parents[1] / "quickstart" / "midnight.png"), 300))
    return result


@pytest.mark.skipif(
    not os.environ.get("SHORTSKIT_REQUIRE_FFMPEG")
    and not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="Requires FFmpeg",
)
def test_real_delivery(tmp_path, edit):
    alternate = Edit()
    alternate.add("video", Clip(edit.assets[0], 400))
    label = "../outside</script><script>alert(1)</script>"
    events = []
    out = tmp_path / "Review #1"
    assert (
        deliver(
            [(label, edit), ("B", alternate)],
            out,
            width=360,
            clean=True,
            progress=events.append,
            cancel=Event(),
        )
        == out
    )
    assert "2/2" in events[-2]
    page = (out / "index.html").read_text(encoding="utf8")
    assert page.count("</script>") == 1 and label not in page and edit.assets[0] not in page
    data, _ = json.JSONDecoder().raw_decode(page.split("const versions=")[1])
    assert data[0]["name"] == label
    assert data[0]["words"][0]["start"] == 0.031
    assert data[1]["words"] == [] and data[1]["seconds"] == 0.4
    first, second = out / "01", out / "02"
    assert not list(second.glob("words.*"))
    assert load(first / "words.json") == edit.words
    for ext in (".vtt", ".srt"):
        assert load(first / ("words" + ext)) == [Cue(31, 275, "Look!"), edit.words[1]]
    assert (first / "video.mp4").read_bytes() != (first / "clean.mp4").read_bytes()
    assert (second / "video.mp4").read_bytes() == (second / "clean.mp4").read_bytes()
    for filename, size in (("cover.jpg", "360x640"), ("scenes.jpg", "544x480")):
        assert (
            run(
                "ffprobe",
                ["-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", filename],
                first,
            ).strip()
            == size
        )
    lines = (out / "SHA256SUMS").read_text().splitlines()
    assert len(lines) == 12
    for line in lines:
        checksum, name = line.split("  ")
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == checksum


def test_refuse_clobber(tmp_path, edit):
    sentinel = tmp_path / "keep"
    sentinel.write_text("untouched")
    with pytest.raises(ShortsError, match="exists"):
        deliver([("A", edit)], tmp_path)
    assert sentinel.read_text() == "untouched"


def test_validation_and_cancel(tmp_path, edit):
    folder = tmp_path / "new"
    for versions in ([], [(" ", edit)], [("A", edit), ("B", Edit())]):
        with pytest.raises(ShortsError):
            deliver(versions, folder)
        assert not folder.exists()
    flag = Event()
    with pytest.raises(ShortsError, match="cancelled"):
        deliver([("A", edit)], folder, cancel=flag, progress=lambda message: flag.set())
    assert not folder.exists()


def test_render_failure_cleanup(monkeypatch, tmp_path, edit):
    def fail(*args, **kwargs):
        raise ShortsError("Encode failed")

    monkeypatch.setattr("shortskit.studio.delivery.render", fail)
    folder = tmp_path / "review"
    with pytest.raises(ShortsError, match="Encode"):
        deliver([("A", edit)], folder)
    assert not folder.exists()
