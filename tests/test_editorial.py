"""Editor intent, local personalization, safe project round trips and automation."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from shortskit import ShortsError, ai, cli
from shortskit.captions import Cue
from shortskit.studio import editorial as ed
from shortskit.studio import remix, story
from shortskit.studio.model import Clip, Edit

DEMO = Path(__file__).resolve().parents[1] / "examples/studio/director.shortskit"


@pytest.fixture
def edit():
    return Edit.load(DEMO)


def test_takes_and_terms():
    words = ["Well", "um", "so", "I", "think", "I", "think", "this", "this", "works."]
    edit = Edit(words=[Cue(i * 200, i * 200 + 200, w) for i, w in enumerate(words)])
    edit.add("video", Clip("camera.mov", 2000))
    edit.add("voice", Clip("mic.wav", 2000))
    items = ed.review(edit, "SO, i think")
    assert [i["kind"] for i in items] == [
        "Filler",
        "Custom",
        "Retake",
        "Custom",
        "Custom",
        "Repeat",
    ]
    result = ed.remove_suggestions(edit, [i for i in items if i["kind"] != "Custom"])
    assert result.script == "Well so I think this works."
    assert result.duration == 1200
    assert result.voice[-1].offset == 1600 and edit.voice[0].offset == 0
    with pytest.raises(ShortsError):
        ed.remove_suggestions(edit, [])
    with pytest.raises(ShortsError):
        ed.review(edit, "!!")


def test_caption_correction():
    edit = Edit(
        words=[Cue(0, 400, "mars", True), Cue(1200, 1600, "“Mars!”"), Cue(1650, 2100, "go")]
    )
    corrected = ed.fix_term(edit, "mars", "Venus")
    assert corrected.words[0] == Cue(0, 400, "Venus", True)
    assert corrected.script == "Venus “Venus!” go"
    assert ed.punctuate(edit).script == "Mars. “Mars!” Go."
    assert edit.words[0].text == "mars"
    with pytest.raises(ShortsError, match="No matching"):
        ed.fix_term(edit, "sun", "Rain")
    with pytest.raises(ShortsError, match="single"):
        ed.fix_term(edit, "mars", "two words")


def test_online_ranking():
    plain = {"score": 84, "start": 0, "end": 1800, "text": "this is my plan"}
    punch = {**plain, "score": 82, "text": "Why wait 5 days?"}
    profile = ed.rate([], punch, True)
    assert "wait" not in json.dumps(profile)
    assert profile == ed.read_profile(json.dumps(profile))
    assert ed.rank([plain, punch], [])[0]["text"] == plain["text"]
    assert ed.rank([plain, punch], profile)[0]["text"] == punch["text"]
    profile = ed.rate(profile, punch, False)
    assert len(profile) == 1 and ed.rank([plain, punch], profile)[0]["text"] == plain["text"]
    assert ed.read_profile("broken") == ed.read_profile('[["oops"]]') == []
    for i in range(100):
        profile = ed.rate(profile, {**plain, "end": i * 100 + 300}, True)
    assert len(profile) == 64


def test_assembly_and_brief(edit):
    report = story.analyze(edit, target_ms=5000)
    picks = report["moments"]
    assert len(picks) >= 3
    ordered = sorted(picks, key=lambda p: p["start"], reverse=True)
    cut = ed.assemble(edit, ordered, chronological=False)
    assert cut.words[0].text == ordered[0]["text"].split()[0]
    assert ed.assemble(edit, ordered).words[0].text == ordered[-1]["text"].split()[0]
    assert cut.duration == sum(i["end"] - i["start"] for i in picks)
    assert "CHAPTERS\n00:00 " in ed.brief(edit, report)
    assert ed.chapter_text(report["chapters"])
    assert ed.critique(edit)
    assert not edit.voice
    with pytest.raises(ShortsError, match="Room"):
        ed.save_picks(edit, {}, picks * 5)
    assert len(ed.save_picks(edit, {}, picks)) == len(picks)
    assert ed.review(edit)[0]["title"] == "Um,"
    assert any(
        c["title"].startswith("Fast read")
        for c in ed.critique(Edit(words=[Cue(0, 50, "Longword")]))
    )


@pytest.mark.parametrize("mode", ai.DIRECTION_MODES)
def test_direction_preserves_marks(edit, mode):
    edit.video = [
        Clip(edit.video[0].path, 900, motion="tilt_up"),
        Clip(edit.video[0].path, 18000),
    ]
    before = [w.start for w in edit.words if w.emphasis]
    ai.auto_direct_edit(edit, mode=mode)
    assert edit.video[0].motion == "tilt_up" and edit.video[1].motion != "none"
    assert set(before) <= {w.start for w in edit.words if w.emphasis}
    edit.compile()


def test_preserve_offsets_and_dips():
    e = Edit(script="One. Two!")
    e.add("video", Clip("a.mov", 440, motion="breathe", focus=0.32, offset=1600))
    e.add("video", Clip("b.mov", 440))
    e.settings = replace(e.settings, transition="dip", fade_ms=160)
    ai.auto_direct_edit(e, beats_ms=[156])
    assert e.video[0].length == 440
    e.breakdown()
    assert e.video[0].offset == 1600 and e.video[0].motion == "breathe"
    with pytest.raises(ShortsError, match="Unknown directing"):
        ai.auto_direct_edit(e, mode="bogus")


def test_scout_cli(tmp_path, capsys):
    output = tmp_path / "Picks.shortskit"
    args = [
        "ai",
        "scout",
        str(DEMO),
        "--query",
        "sunrise",
        "--seconds",
        "5",
        "--picks",
        str(output),
        "--json",
    ]
    assert cli.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert "sunrise" in report["moments"][0]["text"]
    edit, versions = remix.load_project(output)
    assert edit == Edit.load(DEMO) and len(versions) == 1
    original = output.read_bytes()
    assert cli.main(args) == 2 and output.read_bytes() == original
    assert cli.main(["ai", "scout", str(DEMO)]) == 0
    assert "HIGHLIGHTS" in capsys.readouterr().out
    assert cli.main(["ai", "scout", str(DEMO), "--audio"]) == 2


def test_local_bridge_rejects_redirects_and_malformed_models(monkeypatch):
    import io

    with pytest.raises(ShortsError, match="redirect"):
        ai._LoopbackOnly().redirect_request(None)
    with pytest.raises(ShortsError, match="loopback"):
        ai.local_llm_suggest("Hello", "http://other@127.0.0.1:1234")
    monkeypatch.setattr(ai, "_local_open", lambda *a, **k: io.BytesIO(b'{"models": "bad"}'))
    with pytest.raises(ShortsError, match="invalid model"):
        ai.local_llm_suggest("Hello")
    monkeypatch.setattr(
        ai,
        "_local_open",
        lambda *a, **k: io.BytesIO(json.dumps({"response": '{"titles":"wrong"}'}).encode()),
    )
    with pytest.raises(ShortsError, match="title and hook"):
        ai.local_llm_suggest("Hello", model="test")


def test_realign_written_script():
    words = [Cue(20, 290, "maybe"), Cue(350, 590, "their"), Cue(600, 890, "today", True)]
    revised, count = ed.align_script("Maybe *there* today!", words, 30)
    assert count == 2 and revised == [
        Cue(20, 290, "Maybe"),
        Cue(350, 590, "there", True),
        Cue(600, 890, "today!", True),
    ]
    longer, _ = ed.align_script("Now maybe their big day today!", words, 30)
    assert all(w.end - w.start >= 34 for w in longer)
    assert longer[-1].end == 890
    shorter, _ = ed.align_script("Maybe today.", words, 30)
    assert shorter[1].start == 600
    with pytest.raises(ShortsError, match="Too few"):
        ed.align_script("Nothing at all", words, 30)
    with pytest.raises(ShortsError, match="Too many"):
        ed.align_script("One two", [Cue(0, 45, "One")], 30)
