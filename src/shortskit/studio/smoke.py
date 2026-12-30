"""Exercise an installed application through its actual widgets and renderer."""

import hashlib
import sys
import time
import traceback
import wave
from pathlib import Path

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest

from shortskit.media import probe

from .model import Edit, require


def verify(app, folder: Path):
    from .app import Window
    from .coach_ui import Coach
    from .director import Director
    from .lab import RemixLab, start_delivery
    from .navigation_ui import Palette
    from .remix import load_project
    from .transcript_ui import Transcript
    from .trim_ui import act

    # Only accept a fresh test folder with a pre-provisioned public test utterance.
    raw = (folder / "speech.raw").read_bytes()
    require(
        hashlib.sha256(raw).hexdigest()
        == "f15c60ec54059d8b66e410d0064945a0b0a04ea56e1ddca1958e493c0cf70e71",
        "Use the documented PocketSphinx test file",
    )
    folder = folder / "results"
    folder.mkdir()
    callback_errors = []
    previous = sys.excepthook

    def failed_callback(kind, value, frames):
        callback_errors.append("".join(traceback.format_exception(kind, value, frames)))

    sys.excepthook = failed_callback
    try:
        window = Window(interactive=False)
        window.resize(1340, 880)
        window.audio.setMuted(True)
        window.show()

        def wait(condition, what, timeout=100):
            deadline = time.monotonic() + timeout
            while not condition():
                QTest.qWait(25)
                if getattr(window, "last_error", None):
                    raise RuntimeError(window.last_error)
                require(
                    time.monotonic() < deadline,
                    f"Timed out waiting for {what}. {window.status.toolTip()}",
                )
            app.processEvents()

        require(window.engine, "FFmpeg or ffprobe unavailable")
        wait(
            lambda: (
                window.preview_ready
                and not window.viewer.frame.isNull()
                and len(window.info) == 2
            ),
            "first preview",
        )
        require(window.title.text() == "Horizon", "Bundled example not recognized")
        window.seek(1100)
        window.play.click()
        wait(lambda: window.position > 1400, "moving playhead")
        window.pause()
        window.seek(1530)
        QTest.qWait(300)
        if not window.dark:
            window.toggle()
        window.grab().save(str(folder / "studio-dark.png"))
        window.search.setText("sunrise")
        require(window.library.count() == 1, "Media search failed")
        window.search.clear()
        window.library.selectAll()
        require(window.library.selected_paths() == window.edit.assets, "Batch selection failed")
        menu = Palette(window, window.navigation.commands)
        menu.query.setText("split playhead")
        require(len(menu.matches) == 1, "Command search failed")
        menu.deleteLater()
        window.navigation.mark()
        require(
            len(window.edit.markers) == 1 and window.preview_ready, "Marker interrupted preview"
        )
        window.select("video", 0)
        window.navigation.from_clip()
        window.navigation.play_range()
        wait(lambda: window.player.isPlaying(), "range playback")
        wait(lambda: not window.player.isPlaying(), "range stop")
        require(abs(window.position - window.navigation.end) < 120, "Playback missed range end")
        window.navigation.apply("keep")
        require(len(window.edit.video) == 1 and window.edit.markers, "Range lost its marker")
        window.history(False)
        window.select("video", 0)
        window.seek(1000)
        act(window, "split")
        require(len(window.edit.video) == 3, "Split failed")
        window.history(False)
        work = Transcript(window)
        work.show()
        work.tabs.setCurrentIndex(2)
        work.rules.setPlainText("Watch = See\nhorizon = skyline")
        work.all_button.click()
        work.preview_button.click()
        require(work.apply_button.isEnabled(), "Transcript preview failed")
        app.processEvents()
        work.grab().save(str(folder / "studio-transcript.png"))
        work.apply_button.click()
        require(window.edit.words[0].text == "See", "Transcript apply failed")
        window.history(False)
        window.demo()
        window.script.setPlainText("First shot. Another scene!")
        window.breakdown()
        require(
            len(window.edit.words) == 4 and len(window.edit.video) == 2,
            "Script breakdown failed",
        )
        window.back.click()
        require(len(window.edit.words) == 6, "Undo failed")
        window.forward.click()
        require(len(window.edit.words) == 4, "Redo failed")
        window.demo()
        wait(lambda: window.preview_ready, "restored example")
        timeline = window.timeline
        rect = next(rect for rect, lane, i in timeline.boxes if lane == "video" and i == 0)
        QTest.mousePress(timeline, Qt.LeftButton, pos=rect.center())
        end = rect.center()
        end.setX(timeline.x(3600))
        QTest.mouseMove(timeline, end)
        QTest.mouseRelease(timeline, Qt.LeftButton, pos=end)
        require(window.edit.video[0].path.endswith(".mp4"), "Scene drag failed")
        window.back.click()
        with wave.open(str(folder / "Voice.wav"), "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "NONE"))
            wav.writeframes(raw)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(folder / "Voice.wav"))])
        event = QDropEvent(
            QPointF(timeline.x(0), 130), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier
        )
        timeline.dropEvent(event)
        wait(lambda: len(window.edit.voice) == 1, "audio drop")
        require(max(window.info[window.edit.voice[0].path].peaks) > 0.8, "Empty waveform")
        require(
            window.library.selected_paths() == [window.edit.voice[0].path],
            "Import retained stale selection",
        )
        window.transcribe()
        wait(lambda: not window.locked, "transcription")
        require(
            window.edit.script.startswith("go forward ten"),
            f"Unexpected speech result {window.edit.script}",
        )
        draft = window.edit.script.replace("forward", "*forward*", 1)
        window.script.setPlainText(draft)
        window.sync_script_btn.click()
        wait(lambda: not window.locked, "written script timing")
        require(
            window.edit.script == draft and window.edit.words[1].emphasis,
            "Script timing failed",
        )
        window.shift("voice", 0, 100, False)
        window.shift("words", 0, 550, False)
        window.select("words", 1)
        window.set_style(color="#FFFFFF", position="center")
        window.light.click()
        wait(lambda: window.preview_ready, "audio preview")
        window.seek(950)
        QTest.qWait(450)
        window.grab().save(str(folder / "studio-light.png"))
        window.word.setText("Forward")
        window.word.editingFinished.emit()
        require(window.edit.words[1].text == "Forward", "Word correction failed")
        window.preset.setCurrentText("Paper")
        window.use_preset()
        require(window.edit.style.animation == "fade", "Template failed")
        window.back.click()
        window.append_asset("fx")
        require(len(window.edit.fx) == 1, "FX missing")
        window.audio_select.activated.emit(1)
        require(window.selection == ("fx", 0), "Audio selector failed")
        window.source_in.setValue(0.1)
        window.source_in.editingFinished.emit()
        window.length.setValue(0.7)
        window.length.editingFinished.emit()
        require(
            window.edit.fx[0].offset == 100 and window.edit.fx[0].length == 700,
            "Audio trim failed",
        )
        window.gain.setValue(25)
        window.gain.editingFinished.emit()
        require(window.edit.fx[0].gain == 0.25, "Audio level edit failed")
        director = Director(window)
        director.show()
        director.tabs.setCurrentIndex(3)
        director.scan.click()
        wait(lambda: director.scan.isEnabled(), "voice intelligence")
        require(director.audio and len(director.audio["levels"]) == 2, "Voice/FX scan failed")
        director.audio_filter.setCurrentIndex(1)
        director.populate()
        require(len(director.records) == 2, "No level recommendations")
        director.accept()
        window.look.setCurrentText("Amber")
        window.look.activated.emit(window.look.currentIndex())
        window.progress.click()
        window.mode_ctl.setCurrentText("Phrase")
        window.mode_ctl.activated.emit(window.mode_ctl.currentIndex())
        require(
            window.edit.settings.look == "amber"
            and window.edit.settings.progress
            and window.edit.style.caption_mode == "phrase",
            "Finish panel failed",
        )
        window.path = folder / "Edit.shortskit"
        window.save()
        restored = Edit.load(window.path)
        require(restored == window.edit, "Project round trip failed")
        window.reset(restored, window.path)
        for i, width in enumerate([1080, 2160]):
            target = folder / f"output-{width}.mp4"
            window.resolution.setCurrentIndex(i)
            window.export_to(target)
            wait(lambda: not window.locked, "export", 240)
            info = probe(target, "video")
            require(
                (info["width"], info["height"]) == (width, width * 16 // 9),
                "Incorrect dimensions",
            )
            require(probe(target, "audio")["codec_name"] == "aac", "Missing AAC")
        window.new()
        media = QMimeData()
        media.setUrls([QUrl.fromLocalFile(p) for p in restored.assets[:2]])
        drop = QDropEvent(
            QPointF(timeline.x(0), 45), Qt.CopyAction, media, Qt.LeftButton, Qt.NoModifier
        )
        timeline.dropEvent(drop)
        wait(
            lambda: window.preview_ready and len(window.edit.video) == 2, "video and image drop"
        )
        require(not window.edit.words, "New project retained captions")
        window.select("video", 0)
        window.length.setValue(1.25)
        window.length.editingFinished.emit()
        require(window.edit.video[0].length == 1250, "Resize failed")
        window.remove_btn.click()
        require(len(window.edit.video) == 1, "Delete failed")
        window.demo()
        wait(lambda: window.preview_ready, "AI check example")
        window.auto_direct()
        require(
            any(w.emphasis for w in window.edit.words), "Auto-Direct did not mark power words"
        )
        require(
            any(c.motion != "none" for c in window.edit.video),
            "Auto-Direct did not assign camera motion",
        )
        require(
            window.ai_report is not None and 0 <= window.ai_report.score <= 100,
            "Retention report missing",
        )
        window.cycle_safe_zone()
        require(window.viewer.safe_zone == "shorts", "Safe-zone toggle failed")
        window.back.click()
        require(all(not w.emphasis for w in window.edit.words), "Undo after Auto-Direct failed")
        if not window.dark:
            window.toggle()
        lab = RemixLab(window)
        lab.show()
        app.processEvents()
        lab.name.setText("Original")
        lab.save_btn.click()
        lab.generate.click()
        require(len(window.versions) == 2, "Alternate opening failed")
        lab.search.setText("Light")
        lab.find()
        require(lab.span == (2300, 2950), "Transcript match failed")
        QTest.mouseClick(
            lab.strip, Qt.LeftButton, pos=lab.strip.rect().center() + QPointF(35, 0).toPoint()
        )
        require(lab.span == (2300, 4850), "Phrase selection failed")
        lab.target.setValue(3)
        app.processEvents()
        lab.grab().save(str(folder / "studio-remix.png"))
        lab.fit_button.click()
        require(
            window.edit.duration == 2800 and window.edit.words[0].text == "Light",
            "Protected phrase failed",
        )
        window.back.click()
        require(window.edit.duration == 5000, "Undo budget failed")
        window.forward.click()
        window.path = folder / "Remix.shortskit"
        window.save()
        working, versions = load_project(window.path)
        window.reset(working, window.path, versions)
        lab = RemixLab(window)
        lab.versions.setCurrentText("Hook 01")
        lab.open_btn.click()
        require(
            window.edit.duration == 5000 and window.edit.words[0].text == "Light",
            "Restore alternate failed",
        )
        window.back.click()
        require(window.edit.duration == 2800, "Undo restore failed")
        lab = RemixLab(window)
        lab.select_range(2300, 2450)
        lab.actions[0].click()
        require(len(window.edit.words) == 1, "Extract failed")
        window.resolution.setCurrentIndex(0)
        window.set_versions({})
        start_delivery(window, folder / "Review", True)
        wait(lambda: not window.locked, "offline review", 180)
        require((folder / "Review" / "index.html").is_file(), "No review page")
        require(
            probe(folder / "Review" / "01" / "clean.mp4", "video")["height"] == 1920,
            "Wrong clean export size",
        )
        window.director_demo()
        wait(lambda: window.preview_ready, "Director example")
        coach = Coach(window)
        coach.show()
        coach.topic.setText("ridge")
        coach.target.setValue(5)
        coach.rebuild.click()
        require(coach.picks and coach.report.notes, "Coach returned no suggestions")
        app.processEvents()
        coach.grab().save(str(folder / "studio-coach.png"))
        coach.accept()
        coach.deleteLater()
        director = Director(window)
        director.show()
        director.target.setValue(5)
        director.populate()
        require(len(director.records) >= 3, "No highlight recommendations")
        director.list.item(0).setCheckState(Qt.Checked)
        director.list.item(1).setCheckState(Qt.Checked)
        director.up.click()
        require(
            len(director.profile) == 1 and len(director.checked()) == 2,
            "Local reranking failed",
        )
        wait(
            lambda: director.play.isEnabled() and not director.viewer.frame.isNull(),
            "Director preview",
        )
        director.play.click()
        wait(lambda: window.player.isPlaying(), "Audition")
        QTest.qWait(480)
        window.pause()
        QTest.qWait(100)
        director.grab().save(str(folder / "studio-director.png"))
        director.save.click()
        require(len(window.versions) == 2, "Saving picks failed")
        director.tabs.setCurrentIndex(4)
        require(director.records, "No chapters")
        director.tabs.setCurrentIndex(5)
        director.tabs.setCurrentIndex(2)
        require(director.records, "No cutaway")
        director.all()
        director.place()
        require(any(c.path.endswith(".mp4") for c in window.edit.video), "Place cutaway failed")
        window.history(False)
        director = Director(window)
        director.tabs.setCurrentIndex(1)
        require(any(r["kind"] == "Filler" for r in director.records), "Filler missing")
        director.all()
        director.cut.click()
        require("Um," not in window.edit.script, "Transcript cleanup failed")
        window.close()
        app.processEvents()
        require(not callback_errors, "\n".join(callback_errors))
        (folder / "passed.txt").write_text(
            "Studio installation, commands, media filters, markers, ranges, splitting, transcript, coach, playback, timeline, transcription, Director, audio scan, grade, Remix Lab, version save, review folder, 1080p and 4K passed.\n"
        )
        return 0
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf8")
        return 1
    finally:
        sys.excepthook = previous
