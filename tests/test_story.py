"""Exercise excerpt, search and chapter behavior with actual caption timings."""

from copy import deepcopy
from itertools import combinations

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue
from shortskit.studio.cuts import splice
from shortskit.studio.model import Edit
from shortskit.studio.story import analyze


def transcript(script):
    return Edit(words=[Cue(i * 500, i * 500 + 400, w) for i, w in enumerate(script.split())])


def test_topics_and_splice():
    edit = transcript(
        "Basil loves sunlight. Basil needs watering. Cameras need lenses. Cameras record light."
    )
    orig = deepcopy(edit)
    report = analyze(edit, target_ms=3000)
    assert orig == edit
    assert {"basil", "cameras"} <= set(report["keywords"])
    a, b = report["chapters"]
    assert "basil" in a["title"] and "cameras" in b["title"]
    assert a["start"] == 0 and a["end"] == b["start"] == 3000 and b["end"] == edit.duration
    moments = report["moments"]
    assert len(moments) >= 2
    for left, right in combinations(moments, 2):
        assert left["score"] >= right["score"]
        assert left["start"] >= right["end"] or right["start"] >= left["end"]
    for m in moments:
        assert 0 <= m["score"] <= 100 and m["reason"] and m["title"]
        assert 0 < m["end"] - m["start"] <= 3000
        assert splice(edit, [(m["start"], m["end"])]).script == m["text"]
    assert analyze(edit, target_ms=3000, limit=1)["moments"] == moments[:1]


def test_search_context():
    edit = transcript("Want a café? Try café 東京! Keep it bright.")
    report = analyze(edit, target_ms=3000, query="東京 CAFE\u0301")
    (m,) = report["moments"]
    assert m["text"] == "Want a café? Try café 東京!"
    assert "question" in m["reason"] and "topic match" in m["reason"]
    assert analyze(edit, query="caf")["moments"] == []
    assert not analyze(edit, query="bright 東京", target_ms=1000)["moments"]
    assert analyze(edit, target_ms=500, query="東京")["moments"][0]["text"] == "東京!"
    assert analyze(edit, target_ms=250)["moments"] == []
    assert analyze(edit, query="unknown")["chapters"] == report["chapters"]


def test_gaps_and_duplicates():
    edit = Edit(words=[Cue(100, 500, "Why?"), Cue(2500, 3100, "Why?")])
    report = analyze(edit, target_ms=800)
    assert len(report["chapters"]) == 2
    assert len(report["moments"]) == 1
    result = analyze(transcript("The. The. The. The."), target_ms=800)
    assert len(result["moments"]) == 1 and result["keywords"] == []
    assert analyze(Edit()) == {"moments": [], "chapters": [], "keywords": []}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"query": "..."},
        {"query": "o" * 201},
        {"query": 5},
        {"limit": 0},
        {"limit": 13},
        {"target_ms": True},
        {"target_ms": 600001},
    ],
)
def test_bad_input(kwargs):
    with pytest.raises(ShortsError):
        analyze(Edit(), **kwargs)


def test_long_unpunctuated_speech():
    edit = transcript(" ".join(f"item{i}" for i in range(1100)))
    result = analyze(edit, query="item512", target_ms=1800)
    assert "item512" in result["moments"][0]["text"]


def test_long_repetition_has_bounded_output():
    edit = Edit(words=[Cue(i * 60, i * 60 + 60, "Again.") for i in range(10000)])
    result = analyze(edit, target_ms=2000)
    assert len(result["moments"]) == 1
    assert len(result["chapters"]) == 1
