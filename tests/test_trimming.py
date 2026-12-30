from copy import deepcopy
from dataclasses import replace

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue
from shortskit.studio.model import MAX, Clip, Edit, Marker
from shortskit.studio.trimming import apply, bounds, reorder, snap, targets


@pytest.fixture
def cut():
    edit = Edit(script="Look here.")
    edit.add("video", Clip("a.mp4", 1500, offset=200, motion="zoom_in", focus=0.7))
    edit.add("video", Clip("b.png", 1000))
    edit.add("voice", Clip("speech.wav", 2700, start=300, gain=0.4, offset=100))
    edit.add("fx", Clip("click.wav", 400, start=200, gain=0.2))
    edit.words = [Cue(400, 800, "Look", True), Cue(900, 1300, "here.")]
    edit.markers = [Marker(450, "Focus"), Marker(5000, "Past the end")]
    edit.check()
    return edit


@pytest.mark.parametrize(
    "lane, index, at, offset",
    [
        ("video", 0, 600, 800),
        ("video", 1, 2400, 0),
        ("voice", 0, 1000, 800),
        ("fx", 0, 475, 275),
    ],
)
def test_split_join(cut, lane, index, at, offset):
    before = deepcopy(cut)
    original = (lane, index)
    a, b = bounds(cut, original)
    edit, second = apply(cut, original, "split", at=at)
    assert cut == before
    assert second == (lane, index + 1)
    assert bounds(edit, original) == (a, at)
    assert bounds(edit, second) == (at, b)
    assert getattr(edit, lane)[index + 1].offset == offset
    assert edit.duration == cut.duration
    assert edit.compile().duration == cut.duration
    joined, selection = apply(edit, original, "join")
    assert selection == original and joined.compile() == cut.compile()
    assert joined.markers == before.markers


def test_gaps_and_source_changes_block_join(cut):
    split, _ = apply(cut, ("voice", 0), "split", at=1000)
    split.voice[1] = replace(split.voice[1], start=1001)
    with pytest.raises(ShortsError, match="matching"):
        apply(split, ("voice", 0), "join")
    split.voice[1] = replace(split.voice[1], start=1000, gain=0.7)
    with pytest.raises(ShortsError, match="matching"):
        apply(split, ("voice", 0), "join")


def test_duplicate_extended_visual_and_sound(cut):
    edit, target = apply(cut, ("video", 1), "duplicate")
    assert target == ("video", 2)
    assert [c.length for c in edit.video] == [1500, 1500, 1500]
    assert edit.voice == cut.voice and edit.duration == 4500
    edit, target = apply(cut, ("voice", 0), "duplicate")
    assert target == ("voice", 1)
    assert edit.voice[1] == replace(cut.voice[0], start=3000)


def test_trim_individual_lanes(cut):
    left, _ = apply(cut, ("video", 0), "trim_in", at=400)
    assert left.video[0] == replace(cut.video[0], length=1100, offset=600)
    assert left.words == cut.words
    right, _ = apply(cut, ("video", 0), "trim_out", at=500)
    assert right.video[0] == replace(cut.video[0], length=500)
    voice, _ = apply(cut, ("voice", 0), "trim_in", at=400)
    assert voice.voice[0] == replace(cut.voice[0], length=2600, start=400, offset=200)
    words, _ = apply(cut, ("words", 0), "trim_out", at=600)
    assert words.words[0] == Cue(400, 600, "Look", True)
    cut.voice = []
    still, _ = apply(cut, ("video", 1), "trim_in", at=1800)
    assert still.video[1] == Clip("b.png", 700)


def test_reordering_preserves_implicit_tail(cut):
    assert reorder(cut, 0, 0) is cut
    assert reorder(cut, 1, 0).video[0] == Clip("b.png", 1500)
    assert cut.video[1].length == 1000


def test_timing_and_move(cut):
    changed, target = apply(cut, ("video", 0), "later")
    assert target == ("video", 1)
    assert changed.video == [Clip("b.png", 1500), cut.video[0]]
    changed, _ = apply(cut, ("words", 0), "later")
    assert changed.words[0] == Cue(433, 833, "Look", True)
    changed, _ = apply(cut, ("words", 0), "pin", at=0)
    assert changed.words[0] == Cue(0, 400, "Look", True)
    changed, _ = apply(cut, ("voice", 0), "pin", at=200)
    assert changed.voice[0] == replace(cut.voice[0], start=200)
    changed, _ = apply(cut, ("fx", 0), "earlier")
    assert changed.fx[0].start == 167


@pytest.mark.parametrize("fps", [24, 30, 60])
def test_frames_without_drift(cut, fps):
    cut.settings = replace(cut.settings, fps=fps)
    edit = cut
    for _ in range(fps):
        edit, _ = apply(edit, ("fx", 0), "later")
        edit, _ = apply(edit, ("video", 0), "slip_forward")
    assert edit.fx[0] == replace(cut.fx[0], start=1200)
    assert edit.video[0] == replace(cut.video[0], offset=1200)


def test_replace_and_slip(cut):
    scene, _ = apply(cut, ("video", 0), "replace", asset="b.png")
    assert scene.video[0] == replace(cut.video[0], path="b.png", offset=0)
    audio, _ = apply(cut, ("fx", 0), "replace", asset="speech.wav", available=400)
    assert audio.fx[0] == replace(cut.fx[0], path="speech.wav")
    slipped, _ = apply(cut, ("voice", 0), "slip_back", available=2900)
    assert slipped.voice[0] == replace(cut.voice[0], offset=67)


def test_extract_gain_and_transfer(cut):
    changed, target = apply(cut, ("video", 0), "extract", available=1200)
    assert changed.voice[-1] == Clip("a.mp4", 1000, offset=200)
    assert target == ("voice", 1)
    changed, target = apply(changed, target, "transfer")
    assert changed.voice == cut.voice and target == ("fx", 1)
    muted, _ = apply(changed, target, "mute")
    assert muted.fx[1].gain == 0
    restored, _ = apply(muted, target, "unity")
    assert restored == changed
    voice, _ = apply(restored, target, "transfer")
    assert voice.fx == cut.fx


@pytest.mark.parametrize(
    "selection,action,kwargs",
    [
        (None, "split", {}),
        (("other", 0), "duplicate", {}),
        (("fx", -1), "mute", {}),
        (("voice", 0), "extract", {"available": 3000}),
        (("video", 0), "extract", {"available": 200}),
        (("video", 0), "split", {"at": 10}),
        (("video", 0), "split", {"at": 1500}),
        (("words", 1), "split", {"at": 1100}),
        (("video", 0), "earlier", {}),
        (("words", 0), "pin", {"at": 700}),
        (("video", 1), "trim_out", {"at": 2400}),
        (("words", 0), "mute", {}),
        (("video", 0), "pin", {"at": 500}),
        (("video", 0), "replace", {"asset": "speech.wav"}),
        (("fx", 0), "replace", {"asset": "speech.wav", "available": 399}),
        (("video", 0), "replace", {"asset": "unknown.jpg"}),
        (("voice", 0), "slip_forward", {"available": 2800}),
        (("fx", 0), "slip_back", {"available": 2800}),
        (("video", 1), "slip_forward", {}),
        (("video", 1), "join", {}),
        (("video", 0), "join", {}),
    ],
)
def test_rejected_change_is_atomic(cut, selection, action, kwargs):
    before = deepcopy(cut)
    with pytest.raises(ShortsError):
        apply(cut, selection, action, **kwargs)
    assert cut == before


def test_limits(cut):
    with pytest.raises(ShortsError, match="dip"):
        apply(cut, ("video", 0), "split", at=100)
    with pytest.raises(ValueError, match="Unknown"):
        apply(cut, ("voice", 0), "chop")
    cut.fx = [Clip("click.wav", 100, start=MAX - 100)]
    with pytest.raises(ShortsError):
        apply(cut, ("fx", 0), "duplicate")
    cut.fx = [Clip("click.wav", 100)] * 63
    with pytest.raises(ShortsError):
        apply(cut, ("fx", 0), "split", at=50)


def test_snap_selection_marker_beat_and_edges(cut):
    points = targets(cut, ("fx", 0), beats=[700, 700])
    assert points == [0, 300, 400, 450, 700, 800, 900, 1300, 1500, 3000]
    assert snap(points, 703, 0, 5) == (700, 700)
    assert snap(points, 442, 0, 5) == (442, None)
    assert snap(points, 304, 145, 5) == (305, 450)
    assert snap(points, 304, 390, 5) == (300, 300)
    assert snap([10], 1, 11, 6) == (1, None)
    assert snap([], 1000, 0, 10) == (1000, None)


def test_timeline_menu_gestures_and_undo(cut, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from shortskit.studio import app, trim_ui

    qt = QApplication.instance() or QApplication([])
    monkeypatch.setattr(app, "choose_engine", lambda *args: "")
    win = app.Window(demo=False, interactive=False)
    try:
        win.reset(cut)
        win.show()
        qt.processEvents()
        timeline = win.timeline
        word = next(box for box, lane, i in timeline.boxes if lane == "words" and i == 0)
        QTest.mouseClick(timeline, Qt.LeftButton, pos=word.center())
        assert win.selection == ("words", 0)
        QTest.mouseDClick(timeline, Qt.LeftButton, pos=word.center())
        assert timeline.zoom > 1
        win.fit()
        qt.processEvents()
        cursor = QPointF(600, 40)
        anchor = timeline.ms(cursor.x())
        wheel = QWheelEvent(
            cursor,
            cursor,
            QPoint(),
            QPoint(0, 120),
            Qt.NoButton,
            Qt.ControlModifier,
            Qt.NoScrollPhase,
            False,
        )
        qt.sendEvent(timeline, wheel)
        qt.processEvents()
        scrollbar = win.scroll.horizontalScrollBar()
        assert timeline.zoom > 1
        assert abs(timeline.ms(scrollbar.value() + cursor.x()) - anchor) <= 3
        win.fit()
        qt.processEvents()
        actions = {label: fn for label, _, fn in trim_ui.commands(win)}
        actions["Snap while dragging"]()
        assert timeline.snapping is False
        win.select("video", 0)
        win.seek(500)
        button = trim_ui.menu_button(win)
        menu = button.menu()
        menu.aboutToShow.emit()
        split = next(item for item in menu.actions() if item.text().startswith("Split"))
        split.trigger()
        assert len(win.edit.video) == 3 and win.selection == ("video", 1)
        win.history(False)
        assert win.edit == cut
        qt.processEvents()
        # Track drag reorders scenes without a spurious seek on secondary click.
        video = next(box for box, lane, i in timeline.boxes if lane == "video" and i == 0)
        before = win.position
        QTest.mouseClick(timeline, Qt.RightButton, pos=video.center())
        assert win.position == before
        QTest.mousePress(timeline, Qt.LeftButton, pos=video.center())
        QTest.mouseMove(timeline, QPoint(timeline.x(2100), video.center().y()))
        QTest.mouseRelease(
            timeline, Qt.LeftButton, pos=QPoint(timeline.x(2100), video.center().y())
        )
        assert win.edit.video[0] == Clip("b.png", 1500)
        win.library.selectAll()
        with pytest.raises(ShortsError, match="exactly one"):
            actions["Replace with selected media"]()
        win.library.clearSelection()
        win.library.item(0).setSelected(True)
        win.select("video", 0)
        actions["Replace with selected media"]()
        assert win.edit.video[0] == Clip("a.mp4", 1500)
    finally:
        win.close()
        win.deleteLater()
        qt.processEvents()
