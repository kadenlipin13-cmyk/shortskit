"""The editing model and render adapter must also work in a CLI-only install."""

import json

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue
from shortskit.project import Video
from shortskit.render import dimensions, graph
from shortskit.studio.model import MAX, PRESETS, Clip, Edit, move, save_json, timecode


def test_script_and_timeline():
    edit = Edit(assets=["a.jpg", "b.mp4"], script="One two. Three!", wpm=120)
    edit.breakdown()
    assert [c.text for c in edit.words] == ["One", "two.", "Three!"]
    assert list(edit.intervals("video")) == [(0, 1000), (1000, 1500)]
    assert edit.compile().cuts() == [0, 30, 45]
    move(edit, "video", 0, 1)
    move(edit, "video", 0, 800, edge=True)
    assert edit.video[0] == Clip("b.mp4", 800)
    edit.add("voice", Clip("x.wav", 2000))
    edit.add("fx", Clip("a.mp3", 300, 100, 0.4))
    move(edit, "voice", 0, 900)
    assert list(edit.intervals("voice")) == [(900, 2900)]
    p = edit.compile()
    assert p.duration == 2900 and p.shots[-1].end == 2900
    assert p.tracks[1].gain == 0.4 and p.tracks[0].at == 900
    assert "adelay=900" in graph(p)[1]
    assert timecode(61030) == "01:01.03"


def test_resize_and_clamp():
    edit = Edit(words=[Cue(0, 100, "One"), Cue(250, 400, "two"), Cue(500, 600, "three")])
    move(edit, "words", 1, 50)
    assert edit.words[1] == Cue(100, 250, "two")
    move(edit, "words", 1, 800)
    move(edit, "words", 1, 900, edge=True)
    assert edit.words[1] == Cue(350, 500, "two")
    move(edit, "words", 1, 100, edge=True)
    assert edit.words[1].end == 384
    edit.check()


def test_empty_and_uncaptioned():
    e = Edit()
    with pytest.raises(ShortsError, match="image"):
        e.compile()
    e.add("video", Clip("first.png", 500))
    p = e.compile()
    for width in (360, 1080, 2160):
        _, filters = graph(p, width)
        assert "ass=" not in filters and f"crop={width}:{width * 16 // 9}" in filters
    with pytest.raises(ShortsError):
        dimensions(720)
    e.add("video", Clip("second.png", 150))
    with pytest.raises(ShortsError, match="dip"):
        e.compile()
    e.settings = Video()
    assert len(e.compile().shots) == 2


@pytest.mark.parametrize("name", list(PRESETS))
def test_style_roundtrip(name, tmp_path):
    style, settings = PRESETS[name]
    path = tmp_path / "template.skstyle"
    save_json(path, Edit(style=style, settings=settings).template(), [])
    edit = Edit()
    edit.apply_template(json.loads(path.read_text()))
    assert (edit.style, edit.settings) == (style, settings)
    with pytest.raises(ShortsError):
        edit.apply_template({"style": {"font": "A,\\pos"}, "video": {}})


def test_project_relocation(tmp_path):
    folder = tmp_path / "First"
    folder.mkdir()
    src = folder / "sample file.mp4"
    src.touch()
    e = Edit(script="Hello world.")
    e.add("video", Clip(str(src.resolve()), 2000))
    e.add("voice", Clip(str(src.resolve()), 1900))
    e.breakdown()
    path = folder / "Test.shortskit"
    e.save(path)
    assert Edit.load(path) == e
    assert json.loads(path.read_text())["assets"] == ["sample file.mp4"]
    with pytest.raises(ShortsError, match="input"):
        e.save(src)
    folder = folder.rename(tmp_path / "Moved")
    path = folder / path.name
    assert Edit.load(path).compile().backgrounds == [(folder / src.name).resolve()]
    (folder / src.name).unlink()
    with pytest.raises(ShortsError, match="Missing"):
        Edit.load(path)


@pytest.mark.parametrize(
    "change",
    [
        {"assets": ["//server/share/file.mp4"]},
        {"video": [{"path": -1, "length": 3000}]},
        {"words": [{"start": 0, "end": 100, "text": "two words"}]},
        {"words": [{"start": 100, "end": 101, "text": "short"}]},
        {"limit": True},
        {"format": "bad"},
        {"settings": {"fps": 0}},
        {"words": [None]},
        {"wpm": 500},
        {"script": False},
    ],
)
def test_corrupt_project(tmp_path, change):
    path = tmp_path / "invalid.shortskit"
    Edit().save(path)
    path.write_text(json.dumps(json.loads(path.read_text()) | change))
    with pytest.raises(ShortsError):
        Edit.load(path)


@pytest.mark.parametrize(
    "clip",
    [
        Clip("x.wav", 100, MAX),
        Clip("x.wav", 1, 0, float("nan")),
        Clip("x.png", 1000),
    ],
)
def test_bad_track(clip):
    e = Edit()
    e.add("voice", clip)
    with pytest.raises(ShortsError):
        e.check()


def test_superseded_preview(tmp_path, monkeypatch):
    import sys
    from threading import Event

    from shortskit import media

    cancelled = Event()
    cancelled.set()
    monkeypatch.setattr(media, "executable", lambda _: sys.executable)
    with pytest.raises(ShortsError, match="cancelled"):
        media.run("ffmpeg", [], tmp_path, cancel=cancelled)


@pytest.mark.parametrize("sample", [b"\x00\x00", b"\x02\x00", b"\xfd\xff"])
def test_silent_recordings_never_produce_captions(monkeypatch, sample):
    from shortskit.studio import analysis

    monkeypatch.setattr(analysis, "pcm", lambda *args: sample * 16000)
    with pytest.raises(ShortsError, match="silent"):
        analysis.transcribe(Clip("silence.wav", 1000))


def test_project_save_through_symlinked_dir(tmp_path):
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    src = media_dir / "clip.png"
    src.touch()
    real_dir = tmp_path / "deep" / "nested" / "projects"
    real_dir.mkdir(parents=True)
    link_dir = tmp_path / "link"
    try:
        link_dir.symlink_to(real_dir, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    e = Edit()
    e.add("video", Clip(str(src.resolve()), 2000))
    path = link_dir / "Edit.shortskit"
    e.save(path)
    assert Edit.load(path) == e


def test_clip_motion_focus_emphasis_roundtrip_and_v02_compat(tmp_path):
    src = tmp_path / "scene.png"
    src.touch()
    e = Edit(
        words=[Cue(0, 400, "Never", True), Cue(400, 800, "blink", False)],
        style=PRESETS["Pulse"][0],
        settings=PRESETS["Cinema"][1],
    )
    e.add("video", Clip(str(src.resolve()), 800, motion="zoom_in", focus=0.25))
    path = tmp_path / "v03.shortskit"
    e.save(path)
    assert Edit.load(path) == e

    # Backward compatibility: v0.2.0 project JSON missing emphasis, motion, focus, ducking, accent_color
    legacy = tmp_path / "legacy.shortskit"
    legacy.write_text(
        json.dumps(
            {
                "format": "shortskit/1",
                "script": "Hello",
                "limit": 8,
                "wpm": 150,
                "assets": ["scene.png"],
                "video": [{"path": 0, "length": 1000, "start": 0, "gain": 1.0}],
                "voice": [],
                "fx": [],
                "words": [{"start": 0, "end": 500, "text": "Hello"}],
                "style": {
                    "font": "Arial",
                    "size": 120,
                    "color": "#FFFFFF",
                    "outline_color": "#101322",
                    "outline": 4,
                    "position": "lower",
                    "animation": "pop",
                },
                "settings": {"fps": 30, "crf": 18, "transition": "cut", "fade_ms": 100},
            }
        )
    )
    loaded = Edit.load(legacy)
    assert loaded.video[0].motion == "none" and loaded.video[0].focus == 0.5
    assert loaded.words[0].emphasis is False
    assert loaded.settings.ducking is False and loaded.style.caption_mode == "single"
