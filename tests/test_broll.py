from dataclasses import replace

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue
from shortskit.studio.broll import apply, suggestions
from shortskit.studio.model import Clip, Edit


@pytest.fixture
def edit():
    e = Edit(
        words=[
            Cue(150, 350, "Watch."),
            Cue(400, 600, "Ocean"),
            Cue(600, 900, "waves!"),
            Cue(920, 1100, "Watch."),
        ],
        script="Original draft",
    )
    e.add("video", Clip("watch.mov", 1200, offset=120, motion="zoom_in"))
    e.add("voice", Clip("ocean.wav", 1250))
    e.add("fx", Clip("waves.wav", 1100))
    e.assets.extend(["ocean_sky.png", "OceanWaves.mp4", "watching.png"])
    return e


def test_match_and_resume(edit):
    (item,) = suggestions(edit)
    assert item["path"] == "OceanWaves.mp4"
    assert "ocean" in item["detail"]
    result = apply(edit, [item])
    assert [v.length for v in result.video] == [400, 500, 350]
    assert result.video[-1] == replace(edit.video[0], length=350, offset=1020)
    assert result.duration == edit.duration
    assert result.script == edit.script and result.words == edit.words
    assert result.voice == edit.voice and result.fx == edit.fx
    assert result.compile().scene_offsets == (120, 0, 1020)
    assert suggestions(result)[0]["path"] == "ocean_sky.png"
    assert len(edit.video) == 1


def test_subframe_and_dips(edit):
    (item,) = suggestions(edit)
    result = apply(edit, [dict(item, start=100, end=1240), dict(item, start=15, end=90)])
    assert [c.length for c in result.video] == [90, 1160]
    assert result.settings.fade_ms == 45
    result = apply(edit, [dict(item, start=400, end=440)])
    assert result.settings.transition == "cut"
    result.compile()


def test_weight_and_empty(edit):
    edit.assets.remove("OceanWaves.mp4")
    edit.assets.append("waves.png")
    edit.words[2] = replace(edit.words[2], emphasis=True)
    assert suggestions(edit)[0]["path"] == "waves.png"
    assert suggestions(Edit()) == []
    edit.assets = edit.assets[:3]
    assert suggestions(edit) == []


def test_invalid(edit):
    (item,) = suggestions(edit)
    for items in (
        [],
        [item, item],
        [{}],
        [dict(item, path="waves.wav")],
        [dict(item, end=402)],
    ):
        with pytest.raises(ShortsError):
            apply(edit, items)
