"""Exercise local transcript ranking and synchronized, non-destructive suggestions."""

from copy import deepcopy

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue
from shortskit.studio import coach
from shortskit.studio.model import Clip, Edit


def dialogue(text):
    return Edit(
        words=[Cue(i * 500, i * 500 + 420, token) for i, token in enumerate(text.split())]
    )


def test_focus_changes_board_and_openings():
    edit = dialogue("Cold coffee. Try coffee! Fresh lemons. Slice lemons.")
    coffee = coach.analyze(edit, topic="coffee", seconds=1)
    citrus = coach.analyze(edit, topic="lemons", seconds=1)
    assert coffee.selections == (1,)
    assert coffee.hooks[:2] == (0, 1)
    assert citrus.hooks[1] in {2, 3}
    assert citrus.selections[0] in {2, 3}
    assert citrus.lines[3].hits == ("lemons",)
    assert citrus.lines[3].first == 6
    assert citrus.lines[3].wpm == 130
    assert coach.analyze(edit, topic="absent").selections == coach.analyze(edit).selections


def test_focus_propagates_to_other_lines():
    report = coach.analyze(
        dialogue("Wind shifts. Tide rises. Blue waves. Watch the waves."), topic="Blue"
    )
    assert not report.lines[3].hits
    assert report.lines[3].importance > report.lines[1].importance
    assert report.hooks[:3] == (0, 2, 3)


def test_local_features():
    edit = dialogue("1 tip? Then try this. But use salt! Salt works.")
    edit.words[2] = Cue(1000, 1420, "Then", True)
    first, second, third, last = coach.analyze(edit).lines
    assert first.reasons == ("question", "number")
    assert second.needs_context and "marked emphasis" in second.reasons
    assert "contrast" in third.reasons
    assert not last.needs_context


def test_notes_link_nearest_related_statement():
    report = coach.analyze(
        dialogue("Why use LED? What color LED? Try red LED. A red LED! Why coffee?")
    )
    questions = [note for note in report.notes if note.label == "Possible payoff"]
    assert [(note.line, note.related) for note in questions] == [(0, 2), (1, 2)]
    assert len([n for n in report.notes if n.label == "First mention"]) == 1
    assert report.notes[-1].label == "Open question"
    assert report.notes[-1].related is None


def test_readability_and_repeat_notes():
    edit = dialogue(("red " * 24) + "blue. Learn knots. Red blue. Red blue. Learn knots.")
    report = coach.analyze(edit)
    echo = next(n for n in report.notes if n.label == "Repeated idea" and n.line == 6)
    assert echo.related == 3
    assert any(n.label == "Long sentence" for n in report.notes)
    assert len(report.selections) < len(report.lines)


def test_rate_change():
    edit = Edit(
        words=[
            Cue(i * 100, i * 100 + 100, w) for i, w in enumerate(["Run", "to", "the", "bus."])
        ]
        + [
            Cue(400 + i * 500, 900 + i * 500, w)
            for i, w in enumerate(["Sit", "by", "the", "window."])
        ]
    )
    report = coach.analyze(edit, wpm=180, seconds=1)
    assert report.word_budget == 3
    assert [n.label for n in report.notes] == ["Pace spike", "Pace drop"]
    assert report.notes[-1].related == 0
    assert report.selections == (0,)
    assert report.lines[0].wpm == 600


def test_post_text_has_plain_source_times_and_unicode_tags():
    edit = dialogue("Café & thé. Thé for 2!")
    report = coach.analyze(edit, topic="Cafe\u0301")
    assert report.lines[0].hits == ("café",)
    text, tags, source = coach.package(report.lines)
    assert text == "Café & thé. Thé for 2!"
    assert tags == "#thé #café"
    assert "00:00.00 – 00:01.42" in source and "00:01.50" in source
    with pytest.raises(ShortsError):
        coach.package([])


def test_board_version_preserves_media_and_timing():
    edit = dialogue("First line. Try the trick! Third line.")
    edit.add("video", Clip("movie.mp4", 4000, offset=15))
    edit.add("voice", Clip("voice.wav", 4000, offset=15))
    original = deepcopy(edit)
    report = coach.analyze(edit)
    versions = coach.save_version(edit, {}, report, [2, 0, 2])
    board = versions["Storyboard 01"]
    assert board.script == "First line. Third line."
    assert board.duration == 1840
    assert [c.offset for c in board.video] == [15, 2515]
    assert [c.offset for c in board.voice] == [15, 2515]
    more = coach.save_version(edit, versions, report, [1], opening=True)
    hook = more["Opening 01"]
    assert hook.script == "Try the trick! First line. Third line."
    assert hook.duration == edit.duration
    assert hook.words[0].start == 0
    assert hook.voice[0].offset == 1015
    assert edit == original and len(versions) == 1
    with pytest.raises(ShortsError, match="already exists"):
        coach.save_version(edit, versions, report, [0, 2])
    with pytest.raises(ShortsError, match="already the opening"):
        coach.save_version(edit, {}, report, [0], opening=True)
    for indices in ([], [-1], [False], [3]):
        with pytest.raises(ShortsError):
            coach.save_version(edit, {}, report, indices)


def test_bounded_summary():
    edit = Edit(words=[Cue(i * 60, i * 60 + 60, f"Item{i % 500}.") for i in range(10000)])
    report = coach.analyze(edit, seconds=600)
    assert len(report.selections) == 12 and len(report.hooks) == 6
    assert len(report.notes) == 0
    assert len({report.lines[i].text for i in report.selections}) == 12
    assert report.selections == tuple(sorted(report.selections))
    repeats = coach.analyze(dialogue("Same. Same. Same."))
    assert repeats.hooks == (0,) and repeats.selections == (0,)


def test_empty_report_cases():
    report = coach.analyze(dialogue("Use a longer line."), seconds=1)
    assert report.selections == ()
    with pytest.raises(ShortsError, match="Build scenes"):
        coach.analyze(Edit())
    for kwargs in (
        {"seconds": True},
        {"seconds": 601},
        {"wpm": 20},
        {"topic": "?"},
        {"topic": None},
    ):
        with pytest.raises(ShortsError):
            coach.analyze(dialogue("Hello."), **kwargs)


def test_dialog_workflow(monkeypatch, tmp_path, example):
    # The source-only test environments have no Qt. Native build jobs can
    # also exercise this workflow with a minimal offscreen editor.
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from shortskit.studio import theme
    from shortskit.studio.coach_ui import Coach

    app = QApplication.instance() or QApplication([])

    class Editor(QWidget):
        def __init__(self):
            super().__init__()
            self.colors = theme.DARK
            self.edit = Edit.load(example.with_name("director.shortskit"))
            self.versions = {}
            self.timeline = self.scroll = self

        def choose_output(self, *args):
            return tmp_path / "notes.txt"

        def set_versions(self, data):
            self.versions = data

        def seek(self, ms):
            self.ms = ms

        def select(self, kind, i):
            self.chosen = (kind, i)

        def x(self, ms):
            return ms

        def ensureVisible(self, *args):
            self.visible = args[0]

    window = Editor()
    dialog = Coach(window)
    dialog.show()
    app.processEvents()
    dialog.topic.setText("ridge")
    dialog.target.setValue(5)
    dialog.rebuild.click()
    assert dialog.report.topic == "ridge" and dialog.picks
    assert sum(line.length for line in dialog.chosen()) <= 5000
    dialog.thin.click()
    assert not dialog.picks and not dialog.commit.isEnabled()
    dialog.items.item(1).setCheckState(Qt.Checked)
    assert dialog.picks == {1}
    dialog.commit.click()
    dialog.export.click()
    assert (tmp_path / "notes.txt").read_text(encoding="utf8").startswith("Watch the ridge")
    assert len(window.versions) == 1 and len(window.edit.words) == 47
    dialog.tabs.setCurrentIndex(1)
    dialog.items.setCurrentRow(1)
    dialog.as_hook.click()
    assert len(window.versions) == 2
    QTest.mouseClick(dialog.chart, Qt.LeftButton)
    assert dialog.tabs.currentIndex() == 0 and dialog.index > 0
    dialog.tabs.setCurrentIndex(2)
    assert dialog.neighbor.isVisible()
    dialog.neighbor.click()
    assert dialog.index == 2
    dialog.jump.click()
    assert (window.ms, window.visible) == (4214, 4214)
    assert window.chosen == ("words", 10)
    dialog.close()
    window.close()


def test_opening_without_visual_or_with_subframe_tail():
    edit = dialogue("Start here. Try walking!")
    for length in [0, edit.duration + 5]:
        if length:
            edit.add("video", Clip("mountain.png", length))
        report = coach.analyze(edit)
        first = coach.save_version(edit, {}, report, [1], opening=True)["Opening 01"]
        assert first.duration == edit.duration
        assert first.script == "Try walking! Start here."


def test_question_keeps_a_possible_payoff():
    report = coach.analyze(
        dialogue("Why bananas? Slice bread. Bananas."), seconds=2, topic="bananas"
    )
    assert report.selections == (0, 2)
