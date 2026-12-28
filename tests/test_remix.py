"""Workflow-level tests for transcript planning and project snapshots."""

import json
from dataclasses import replace

import pytest

from shortskit import ShortsError, cli
from shortskit.captions import Cue
from shortskit.studio import delivery, remix
from shortskit.studio.model import Clip, Edit


@pytest.fixture
def edit(example):
    edit = Edit(
        words=[
            Cue(0, 400, "First."),
            Cue(600, 1400, "Why?"),
            Cue(1600, 2100, "Big", True),
            Cue(2300, 2400, "idea!"),
            Cue(2600, 3000, "End."),
        ]
    )
    edit.add("video", Clip(str(example.parents[1] / "quickstart" / "midnight.png"), 3000))
    return edit


def test_budget_and_protected_selection(edit):
    assert list(remix.phrases(edit)) == [(0, 500), (500, 1500), (1500, 2500), (2500, 3000)]
    short = remix.fit(edit, 1000)
    assert short.duration == 1000 and short.script == "Big idea!"
    assert remix.fit(edit, 1000, (650, 1050)).script == "Why?"
    assert remix.fit(edit, 1500, (0, 400)).script == "First. Big idea!"
    assert remix.fit(edit, 2000, (2200, 2700)).script == "First. Big idea! End."
    assert edit.duration == 3000
    with pytest.raises(ShortsError, match="exceed"):
        remix.fit(edit, 800, (2000, 2010))
    with pytest.raises(ShortsError, match="No whole"):
        remix.fit(edit, 450)
    with pytest.raises(ShortsError, match="shorter"):
        remix.fit(edit, 3100)


def test_split_automatic_speech_and_cjk(edit):
    edit.words = [Cue(i * 100, i * 100 + 100, "word") for i in range(19)]
    assert list(remix.phrases(edit)) == [(0, 1200), (1200, 3000)]
    edit.words = [Cue(100, 200, "你好。"), Cue(300, 450, "ワード"), Cue(950, 1200, "😊")]
    assert list(remix.phrases(edit)) == [(0, 250), (250, 700), (700, 3000)]


def test_openings_and_gaps(edit):
    versions = remix.hooks(edit, {})
    assert list(versions) == ["Hook 01", "Hook 02", "Hook 03"]
    assert versions["Hook 01"].script == "Big idea! First. Why? End."
    assert versions["Hook 03"].script == "End. First. Why? Big idea!"
    assert remix.hooks(edit, versions) == versions
    assert remix.lead(edit, (600, 1400), repeat=True).duration == 3800
    with pytest.raises(ShortsError, match="already first"):
        remix.lead(edit, (0, 400))
    with pytest.raises(ShortsError, match="two caption"):
        remix.hooks(Edit(), {})
    result = remix.tighten(edit, 51)
    assert result.duration == 2404
    assert all(
        right.start - left.end == 51
        for left, right in zip(result.words, result.words[1:], strict=False)
    )
    with pytest.raises(ShortsError, match="gaps"):
        remix.tighten(result, 80)


def test_versioned_project(edit, tmp_path):
    path = tmp_path / "versions.shortskit"
    versions = remix.hooks(edit, {})
    remix.save_project(edit, versions, path)
    assert remix.load_project(path) == (edit, versions)
    assert Edit.load(path) == edit
    for name in ("", " ", "X" * 51, "HOOK 01", "current cut", "a\nb", None):
        with pytest.raises(ShortsError):
            remix.remember(versions, name, edit)
    invalid = json.loads(path.read_text())
    invalid["versions"].append({})
    path.write_text(json.dumps(invalid))
    with pytest.raises(ShortsError, match="Invalid version"):
        remix.load_project(path)
    edit.save(path)
    assert remix.load_project(path) == (edit, {})


def test_protect_snapshot_media(edit, tmp_path):
    asset = tmp_path / "saved.png"
    asset.write_bytes(b"test")
    copy = replace(edit, assets=[str(asset)], video=[Clip(str(asset), 3000)])
    with pytest.raises(ShortsError, match="replace an input"):
        remix.save_project(edit, {"Other": copy}, asset)
    assert asset.read_bytes() == b"test"


def test_deliver_cli(edit, tmp_path, monkeypatch, capsys):
    path = tmp_path / "project.shortskit"
    review = tmp_path / "Review"
    versions = remix.hooks(edit, {})
    remix.save_project(edit, versions, path)
    calls = []
    monkeypatch.setattr(
        delivery, "deliver", lambda *args, **kwargs: calls.append((args, kwargs))
    )
    args = ["deliver", str(path), "-o", str(review), "--width", "2160", "--clean"]
    assert cli.main(args) == 0
    assert calls == [
        (
            ([(remix.CURRENT, edit), *versions.items()], review),
            {"width": 2160, "clean": True, "progress": print},
        )
    ]
    assert "index.html" in capsys.readouterr().out
    path.write_text("{}")
    assert cli.main(args) == 2
    assert "Unrecognized" in capsys.readouterr().err
