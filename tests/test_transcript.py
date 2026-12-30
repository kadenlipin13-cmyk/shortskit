"""Transcript edits remain reversible and preserve the unselected timeline."""

from copy import deepcopy

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue
from shortskit.studio.model import MAX, Clip, Edit
from shortskit.studio.transcript import GLOSSARY, flags, glossary, matches, preview


@pytest.fixture
def draft():
    edit = Edit(
        script="A separate\nscript.",
        words=[
            Cue(150, 250, "“Mars!”", True),
            Cue(350, 650, "mars"),
            Cue(700, 1000, "marsh"),
            Cue(1650, 3650, "3.14..."),
        ],
    )
    edit.add("video", Clip("night.png", 4000))
    edit.add("voice", Clip("narration.wav", 3700))
    edit.check()
    return edit


def test_find_and_readability(draft):
    words = draft.words
    hints = [flags(words, i) for i in range(len(words))]
    assert hints == [("Flash", "Dense", "Emphasis"), (), (), ("Long hold", "After pause")]
    assert matches(words, hints, "Mars") == [0, 1, 2]
    assert matches(words, hints, "Mars", case=True) == [0]
    assert matches(words, hints, flag="Dense") == [0]
    assert matches(words, hints, "mars", whole=True) == [0, 1]
    assert matches(words, hints, ".") == [3]
    with pytest.raises(ShortsError, match="one word"):
        matches(words, hints, "two words")


def test_literal_replacement_does_not_touch_original(draft):
    before = deepcopy(draft)
    rev = preview(draft, range(4), "Replace matches", term="mars", whole=True, value=r"\1")
    assert rev.changes == {0: [Cue(150, 250, "“\\1!”", True)], 1: [Cue(350, 650, "\\1")]}
    assert rev.edit.words[2:] == draft.words[2:]
    assert rev.edit.script == draft.script
    assert draft == before
    rev = preview(
        draft, [0, 1], "Replace matches", term="Mars", case=True, value="Red rock", sync=True
    )
    assert rev.edit.script == "“Red rock!” mars marsh 3.14..."
    assert rev.changes == {0: [Cue(150, 200, "“Red", True), Cue(200, 250, "rock!”", True)]}


def test_glossary_non_cascading(draft):
    result = preview(
        draft,
        [0, 1, 2],
        GLOSSARY,
        value="\n Mars = red planet\nred=blue\nmarsh = lake\n",
        sync=True,
    )
    assert result.edit.script == "“red planet!” red planet lake 3.14..."
    assert result.edit.words[1] == Cue(200, 250, "planet!”", True)
    assert result.edit.words[4] == Cue(700, 1000, "lake")
    assert glossary("straße = road") == {"strasse": "road"}


@pytest.mark.parametrize(
    "text", ["", "a=a\nA=b", "two words=one", "a=", "=word", "no delimiter", "a=" + "a" * 20000]
)
def test_bad_glossary(text):
    with pytest.raises(ShortsError):
        glossary(text)


def test_join_split_and_rewrite(draft):
    joined = preview(draft, [1, 0], "Rewrite span", value="Planet")
    assert joined.changes == {0: [Cue(150, 650, "Planet", True)], 1: []}
    assert joined.edit.words == [Cue(150, 650, "Planet", True), *draft.words[2:]]
    split = preview(joined.edit, [0], "Rewrite span", value="Go home!")
    assert split.edit.words[:2] == [Cue(150, 400, "Go", True), Cue(400, 650, "home!", True)]
    same = preview(draft, [0, 1], "Rewrite span", value="Go home!")
    assert same.edit.words[:2] == [Cue(150, 250, "Go", True), Cue(350, 650, "home!")]
    assert preview(draft, [3], "Trim punctuation").edit.words[3].text == "3.14"
    assert preview(draft, [1], "Uppercase").edit.words[1].text == "MARS"
    assert preview(draft, [0], "Lowercase").edit.words[0].text == "“mars!”"
    assert preview(draft, [0], "Clear emphasis", sync=True).edit.script == draft.script
    assert preview(draft, [1], "Add emphasis").edit.words[1].emphasis


def test_retime_noncontiguous_groups(draft):
    before = deepcopy(draft)
    results = preview(draft, [0, 1, 3], "Shift by", ms=50, sync=True)
    assert [(w.start, w.end) for w in results.edit.words] == [
        (200, 300),
        (400, 700),
        (700, 1000),
        (1700, 3700),
    ]
    assert results.edit.script == draft.script
    assert results.edit.video == draft.video
    assert results.edit.voice == draft.voice
    with pytest.raises(ShortsError, match=r"-150 to 50 ms"):
        preview(draft, [0, 1, 3], "Shift by", ms=51)
    with pytest.raises(ShortsError, match="overlap"):
        preview(draft, [0, 1, 3], "Shift by", ms=-151)
    assert draft == before


def test_timing_span_and_holds(draft):
    fit = preview(draft, [0, 1], "Fit span to", ms=400)
    assert fit.edit.words[:2] == [Cue(150, 230, "“Mars!”", True), Cue(310, 550, "mars")]
    even = preview(draft, [0, 1], "Even spacing")
    assert even.edit.words[:2] == [Cue(150, 400, "“Mars!”", True), Cue(400, 650, "mars")]
    bridge = preview(draft, range(4), "Bridge gaps up to", ms=100)
    assert [w.end for w in bridge.edit.words] == [350, 700, 1000, 3650]
    extend = preview(draft, range(4), "Extend toward", ms=200)
    assert [w.end for w in extend.edit.words] == [350, 650, 1000, 3650]
    assert preview(draft, [3], "Extend toward", ms=2500).edit.words[-1].end == 4000
    cap = preview(draft, range(4), "Cap holds at", ms=500)
    assert cap.edit.words[3].end == 2150


@pytest.mark.parametrize(
    ("selection", "action", "options", "message"),
    [
        ([], "Uppercase", {}, "Select"),
        ([4], "Uppercase", {}, "Select"),
        ([0], "unknown", {}, "Choose"),
        ([0], "Shift by", {"ms": MAX + 1}, "ten minutes"),
        ([0, 2], "Rewrite span", {"value": "hello"}, "consecutive"),
        ([0], "Rewrite span", {"value": " "}, "spelling"),
        ([0], "Rewrite span", {"value": "one two three four five six seven"}, "one frame"),
        ([1], "Replace matches", {"term": "mars"}, "replacement"),
        ([1], "Replace matches", {"term": "earth", "value": "star"}, "No change"),
        ([1], "Replace matches", {"term": "mars", "value": "a\x00"}, "Invalid character"),
        ([0, 1], "Fit span to", {"ms": 580}, "overlaps"),
        ([0], "Fit span to", {}, "positive"),
        ([0], "Cap holds at", {}, "positive"),
        ([0], "Cap holds at", {"ms": 1}, "one frame"),
    ],
)
def test_validation(draft, selection, action, options, message):
    with pytest.raises(ShortsError, match=message):
        preview(draft, selection, action, **options)


def test_expansion_limit():
    edit = Edit(words=[Cue(0, 200, "a" * 99999)])
    with pytest.raises(ShortsError, match="Shorten"):
        preview(edit, [0], "Replace matches", term="a", value="b" * 200)


def test_workbench(monkeypatch):
    """If native dependencies are installed, drive the actual Studio controls."""
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from shortskit.studio.app import Window
    from shortskit.studio.transcript_ui import Transcript

    app = QApplication.instance() or QApplication([])
    window = Window(interactive=False)
    try:
        work = Transcript(window)
        work.show()
        app.processEvents()
        work.find.setText("two words")
        assert not work.preview_button.isEnabled()
        work.find.setText("horizon")
        work.value.setText("stars")
        work.preview_button.click()
        assert work.model.revision.edit.words[2].text == "stars."
        work.whole.click()
        assert not work.apply_button.isEnabled()
        work.tabs.setCurrentIndex(2)
        work.rules.setPlainText("horizon = new day")
        work.preview_button.click()
        assert work.model.revision.edit.words[2].text == "new"
        work.apply_button.click()
        assert window.selection == ("words", 2)
        assert window.position == window.edit.words[2].start
        window.history(False)
        assert window.edit.words[2].text == "horizon."
        work = Transcript(window)
        work.tabs.setCurrentIndex(1)
        work.all_button.click()
        work.ms.setValue(-101)
        work.preview_button.click()
        assert not work.apply_button.isEnabled()
        work.ms.setValue(-100)
        work.preview_button.click()
        assert work.model.revision.edit.words[0].start == 0
        work.apply_button.click()
        assert window.position == 0
    finally:
        window.close()
