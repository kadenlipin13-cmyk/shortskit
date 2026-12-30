import os
from types import SimpleNamespace

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue
from shortskit.studio import navigation as nav
from shortskit.studio import remix
from shortskit.studio.model import Clip, Edit, Marker


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1", 1000),
        ("0:02.345", 2345),
        ("1,25", 1250),
        ("+0.4", 1900),
        ("-1.5", 0),
        ("00:03", 3000),
    ],
)
def test_go(value, expected):
    assert nav.parse_time(value, 1500, 3000) == expected


@pytest.mark.parametrize("value", ["00:60", "-2", "123.4567", "NaN", "3:5", "", "+20", "00:-1"])
def test_reject_time(value):
    with pytest.raises(ShortsError):
        nav.parse_time(value, 1500, 3000)


def test_step():
    ms = 1
    for _ in range(30):
        ms = nav.step_frame(ms, 1, 30)
    assert ms == 1000
    assert nav.step_frame(ms, -1, 30) == 967
    assert nav.step_frame(0, -1, 30) == 0
    assert nav.adjacent([2, 3, 15], 4, -1) == 2
    assert nav.adjacent([4, 6, 9], 4, 1) == 6
    with pytest.raises(ShortsError):
        nav.adjacent([], 4, 1)
    assert nav.match_commands([("Keep range", "", 1), ("Set range In", "I", 2)], "in set") == [
        ("Set range In", "I", 2)
    ]


def project():
    return Edit(
        assets=["clip.mp4", "img.png", "a.wav"],
        video=[Clip("clip.mp4", 5000)],
        words=[Cue(500, 750, "hello"), Cue(1300, 1900, "there")],
        voice=[Clip("a.wav", 4000)],
    )


def test_filters():
    e = project()
    assert nav.filter_assets(e, "clip P4", "Used", "Added", {}) == ["clip.mp4"]
    assert nav.filter_assets(e, "", "Unused", "Name", {}) == ["img.png"]
    assert nav.filter_assets(e, "", "Audio", "Added", {}) == ["a.wav"]
    assert nav.filter_assets(e, "", "All", "Name", {}) == ["a.wav", "clip.mp4", "img.png"]
    assert (
        nav.filter_assets(e, "", "All", "Longest", {"img.png": SimpleNamespace(length=3000)})[0]
        == "img.png"
    )
    assert list(nav.gap_points(e)) == [0, 750, 1900]


def test_markers_and_ranges():
    e = project()
    nav.put_marker(e, 1000, "first")
    nav.put_marker(e, 2000, "end")
    nav.put_marker(e, 1000, " new ")
    assert nav.chapter_text(e.markers) == "00:01.000  new\n00:02.000  end"
    cut = nav.range_edit(e, 1000, 2000, "keep")
    assert cut.duration == 1000 and cut.video[0].offset == 1000
    assert cut.markers == [Marker(0, "new")]
    assert cut.words[0].start == 300
    repeated = nav.range_edit(e, 1000, 2000, "repeat")
    assert [m.ms for m in repeated.markers] == [1000, 2000, 3000]
    assert repeated.duration == 6000
    removed = nav.range_edit(e, 1000, 2000, "remove")
    assert removed.duration == 4000 and removed.markers == [Marker(1000, "end")]
    assert removed.voice[1].offset == 2000
    assert e.duration == 5000
    with pytest.raises(ShortsError):
        nav.range_edit(e, None, 10, "keep")
    with pytest.raises(ShortsError):
        nav.range_edit(e, 0, 20, "invalid")


def test_marker_persistence(tmp_path):
    target = tmp_path / "cut.shortskit"
    original = Edit()
    assert "markers" not in original.to_data(target)
    e = Edit(markers=[Marker(31, "Intro")])
    remix.save_project(e, {"working": e}, target)
    assert remix.load_project(target) == (e, {"working": e})
    for entries in (
        [{"label": "x", "ms": -1}],
        ["hi"],
        [{"ms": 1, "label": "a"}] * 2,
        ["bad"] * 501,
        None,
        [{"ms": 0, "label": "a\nb"}],
    ):
        with pytest.raises(ShortsError):
            Edit.from_data({**e.to_data(target), "markers": entries}, target)


def test_desktop_shortcuts_history(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from shortskit.studio import app
    from shortskit.studio.navigation_ui import Palette
    from shortskit.studio.session_ui import Session

    qt = QApplication.instance() or QApplication([])
    monkeypatch.setattr(app, "choose_engine", lambda *_: "")
    w = app.Window(interactive=False)
    w.prefs = QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat)
    w.session = Session(w, tmp_path / "drafts")
    w.show()
    w.activateWindow()
    w.timeline.setFocus()
    qt.processEvents()
    navui = w.navigation
    try:
        w.select("video", 0)
        w.seek(800)
        QTest.keyClick(w.timeline, Qt.Key_M)
        assert len(w.edit.markers) == 1
        assert w.session.timer.isActive()
        w.session.snapshot()
        draft = w.session.path
        assert remix.load_project(draft)[0] == w.edit
        assert not w.session.drafts()
        w.search.setFocus()
        QTest.keyClicks(w.search, "moi")
        QTest.keyClick(w.search, Qt.Key_D, Qt.ControlModifier)
        QTest.keyClick(w.search, Qt.Key_Backspace)
        assert w.search.text() == "mo" and len(w.edit.markers) == 1 and len(w.edit.video) == 2
        assert navui.end is None
        w.search.clear()
        w.timeline.setFocus()
        QTest.keyClick(w.timeline, Qt.Key_I)
        w.seek(1700)
        QTest.keyClick(w.timeline, Qt.Key_O)
        assert navui.start == 800 and navui.end == 1700
        navui.apply("repeat")
        assert w.edit.duration == 5900
        w.history(False)
        navui.next_point("marker", -1)
        assert w.position == 800
        palette = Palette(w, navui.commands)
        palette.query.setText("frame")
        assert len(palette.matches) >= 4
        palette.query.setText("next word")
        assert len(palette.matches) == 1
        palette.close()
        w.path = tmp_path / "test.shortskit"
        w.save()
        assert not draft.exists() and w.session.recent() == [str(w.path)]
        w.commit(lambda e: setattr(e, "script", "unsaved"), draft=True)
        w.session.snapshot()
        w.session = Session(w, tmp_path / "drafts")
        assert w.session.drafts()[0][1] == draft
        w.open_path(draft, recover=True)
        assert w.path is None and w.saved is None and w.edit.script == "unsaved"
        assert draft.exists()
    finally:
        w.close()
        w.deleteLater()
        qt.processEvents()
