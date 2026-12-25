import json
from itertools import pairwise

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue, checked, dump, load, scenes, split_script, words


@pytest.mark.parametrize("ext", [".vtt", ".srt", ".json", ".SRT"])
def test_roundtrip(tmp_path, ext):
    cues = [Cue(12, 348, "¡Hola! 👋"), Cue(3600000, 3661001, "a < b & x > y -->")]
    f = tmp_path / ("words" + ext)
    f.write_bytes(b"\xef\xbb\xbf" + dump(cues, ext).replace("\n", "\r\n").encode())
    assert load(f) == cues


@pytest.mark.parametrize(
    "data,ext",
    [
        (
            "WEBVTT Title\nLanguage: en\n\nNOTE comment\nextra\n\nabc\n00:01.003 --> 00:02.456 align:start\n<b>one</b>\ntwo",
            ".vtt",
        ),
        ("1\n00:00:01,003 --> 00:00:02,456\none two", ".srt"),
        (json.dumps({"cues": [{"start": 1.003, "end": 2.456, "text": "one two"}]}), ".json"),
    ],
)
def test_import(tmp_path, data, ext):
    p = tmp_path / ("words" + ext)
    p.write_text(data, encoding="utf8")
    assert load(p) == [Cue(1003, 2456, "one two")]


@pytest.mark.parametrize(
    "bad",
    [
        "null",
        "{}",
        "{",
        "[false]",
        "[]",
        '[{"start":NaN,"end":2,"text":"hi"}]',
        '[{"start":0,"end":true,"text":"hi"}]',
        '[{"start":0,"end":0.0001,"text":"hi"}]',
        '[{"start":0,"end":1,"text":null}]',
    ],
)
def test_invalid_json(tmp_path, bad):
    p = tmp_path / "in.json"
    p.write_text(bad)
    with pytest.raises(ShortsError):
        load(p)


@pytest.mark.parametrize(
    "data,ext",
    [
        ("WEBVTT\n00:00.000 --> 00:01.000\nword", ".vtt"),
        ("00:00.000 --> 00:01.000\nword", ".vtt"),
        ("1\n00:60:12,999 --> 00:61:02,000\nword", ".srt"),
        ("1\n00:00:12,999 --> 00:00:13,000\nword\n00:00:13,000 --> 00:00:14,000\nword", ".srt"),
        ("bad\nabc", ".srt"),
        ("1", ".srt"),
        ("data", ".txt"),
    ],
)
def test_bad_subtitles(tmp_path, data, ext):
    p = tmp_path / ("captions" + ext)
    p.write_text(data)
    with pytest.raises(ShortsError):
        load(p)


@pytest.mark.parametrize(
    "cue", [Cue(1, 2, ""), Cue(-1, 1, "a"), Cue(0, 86400001, "a"), Cue(0, 1, "\0")]
)
def test_bad_cue(cue):
    with pytest.raises(ShortsError):
        checked([cue])


def test_overlaps():
    with pytest.raises(ShortsError, match="overlaps"):
        words([Cue(0, 500, "a"), Cue(499, 1000, "b")])


def test_word_precision():
    assert words([Cue(20, 120, "a b c"), Cue(900, 1200, "d")]) == [
        Cue(20, 53, "a"),
        Cue(53, 86, "b"),
        Cue(86, 120, "c"),
        Cue(900, 1200, "d"),
    ]
    with pytest.raises(ShortsError):
        words([Cue(0, 1, "a b")])


def test_segmentation():
    assert split_script("One! Two three four… five?", 120, 2) == [
        Cue(0, 500, "One!"),
        Cue(500, 1500, "Two three"),
        Cue(1500, 2500, "four… five?"),
    ]
    assert len(scenes([Cue(0, 10, "A"), Cue(660, 700, "B")], 4)) == 2
    items = split_script("yes " * 500, 179, 9)
    assert all(a.end == b.start for a, b in pairwise(items))
    assert items[-1].end == 500 * 60000 // 179


@pytest.mark.parametrize("args", [("", 100, 2), ("word", 0, 1), ("word", 100, 0)])
def test_split_errors(args):
    with pytest.raises(ShortsError):
        split_script(*args)


def test_word_limit():
    with pytest.raises(ShortsError, match="longer"):
        words([Cue(0, 100, "one two three")], limit=2)


def test_text_limit(tmp_path):
    path = tmp_path / "huge.json"
    path.write_bytes(b" " * 4_000_001)
    with pytest.raises(ShortsError, match="4 MB"):
        load(path)


def test_emphasis_markers_and_json_roundtrip(tmp_path):
    cues = [Cue(0, 400, "Never", True), Cue(400, 800, "blink", False)]
    out = tmp_path / "emph.json"
    out.write_text(dump(cues, ".json"), encoding="utf8")
    raw = json.loads(out.read_text())
    assert raw[0]["emphasis"] is True
    assert "emphasis" not in raw[1]
    assert load(out) == cues

    bad = tmp_path / "bad_emph.json"
    bad.write_text('[{"start":0,"end":1,"text":"hi","emphasis":"yes"}]')
    with pytest.raises(ShortsError, match="emphasis"):
        load(bad)

    split = split_script("*Never* blink! *100%* real", 120, 1)
    assert [(c.text, c.emphasis) for c in split] == [
        ("Never", True),
        ("blink!", False),
        ("100%", True),
        ("real", False),
    ]
