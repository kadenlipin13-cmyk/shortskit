"""Timeline edit menu, contextual actions and shortcuts shared with command search."""

from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QMenu

from shortskit.media import MOVIE

from .model import require
from .trimming import ALL, MEDIA, SOUND, apply, bounds

# Single definitions feed the timeline menu, context menu and command search.
ACTIONS = (
    ("split", "Split at playhead", "Ctrl+B", MEDIA),
    ("join", "Join with next clip", "", MEDIA),
    ("duplicate", "Duplicate after selection", "Ctrl+D", MEDIA),
    ("replace", "Replace with selected media", "", MEDIA),
    ("trim_in", "Trim start to playhead", "Alt+[", ALL),
    ("trim_out", "Trim end to playhead", "Alt+]", ALL),
    ("pin", "Move start to playhead", "", (*SOUND, "words")),
    ("earlier", "Move earlier", "Alt+Left", ALL),
    ("later", "Move later", "Alt+Right", ALL),
    ("slip_back", "Slip source back one frame", "Alt+Shift+Left", MEDIA),
    ("slip_forward", "Slip source forward one frame", "Alt+Shift+Right", MEDIA),
    ("extract", "Copy scene audio to Voice", "", ("video",)),
    ("transfer", "Move between Voice and Effects", "", SOUND),
    ("mute", "Silence clip", "Ctrl+Shift+M", SOUND),
    ("unity", "Set clip gain to 100%", "", SOUND),
    ("zoom", "Zoom to selection", "Z", ALL),
    ("snap", "Snap while dragging", "", ALL),
)


def commands(window):
    return [(label, shortcut, partial(act, window, key)) for key, label, shortcut, _ in ACTIONS]


def act(window, action):
    require(not window.locked, "Wait for the current task to finish.")
    if action == "snap":
        window.timeline.snapping = not window.timeline.snapping
        window.message("Drag snapping on" if window.timeline.snapping else "Drag snapping off")
        return
    window.pause()
    selected = window.selection
    if not selected and action == "split":
        selected = next(
            (
                ("video", i)
                for i, (a, b) in enumerate(window.edit.intervals("video"))
                if a <= window.position < b
            ),
            None,
        )
    bounds(window.edit, selected)
    if action == "zoom":
        window.timeline.zoom_to(selected)
        return
    lane, i = selected
    clip = getattr(window.edit, lane)[i]
    path = None
    if action == "replace":
        choices = window.library.selected_paths()
        require(len(choices) == 1, "Select exactly one replacement in Media.")
        path = choices[0]
    data = window.info.get(path if action == "replace" else getattr(clip, "path", None))
    candidate, target = apply(
        window.edit,
        selected,
        action,
        at=window.position,
        available=data.sound_ms if data else 0,
        asset=path,
    )
    window.commit(candidate, target)
    # Follow moved selections without moving the playhead for the next edit.
    start, end = bounds(candidate, target)
    left, right = window.timeline.x(start), window.timeline.x(end)
    bar = window.scroll.horizontalScrollBar()
    if right <= bar.value() or left >= bar.value() + window.scroll.viewport().width():
        bar.setValue(left - 32)


def _populate(menu, window):
    window.pause()
    menu.clear()
    lane, i = window.selection or (None, None)
    clip = getattr(window.edit, lane)[i] if lane else None
    still = lane == "video" and Path(clip.path).suffix.lower() not in MOVIE
    for key, label, shortcut, lanes in ACTIONS:
        if key != "snap" and lane not in lanes and not (key == "split" and not lane):
            continue
        if still and key in ("extract", "slip_back", "slip_forward"):
            continue
        if key in ("trim_in", "earlier", "slip_back", "zoom") and not menu.isEmpty():
            menu.addSeparator()
        if key == "transfer":
            label = "Move to Effects" if lane == "voice" else "Move to Voice"
        if key in ("earlier", "later"):
            label += " by one scene" if lane == "video" else " by one frame"
        if shortcut:
            label += "\t" + QKeySequence(shortcut).toString(QKeySequence.NativeText)
        item = menu.addAction(label)
        item.triggered.connect(lambda _=False, k=key: window.guard(partial(act, window, k)))
        if key == "snap":
            item.setCheckable(True)
            item.setChecked(window.timeline.snapping)
        if key == "join":
            item.setEnabled(i + 1 < len(getattr(window.edit, lane)))
        if key == "split" and not lane:
            item.setEnabled(bool(window.edit.video))
    if lane:
        menu.addSeparator()
        menu.addAction("Delete selected clip").triggered.connect(
            lambda: window.guard(window.remove)
        )


def menu_button(window):
    button = window.button("Edit", None, tip="Edit selected timeline clip", name="ghost")
    menu = QMenu(button)
    menu.aboutToShow.connect(partial(_populate, menu, window))
    button.setMenu(menu)
    return button


def install(window):
    timeline = window.timeline
    menu = QMenu(timeline)

    def show(point):
        hit = timeline.hit(point)
        if not hit:
            return
        # Right click selects without moving a carefully positioned playhead.
        window.select(*hit[1:])
        _populate(menu, window)
        menu.popup(timeline.mapToGlobal(point))

    timeline.setContextMenuPolicy(Qt.CustomContextMenu)
    timeline.customContextMenuRequested.connect(show)
