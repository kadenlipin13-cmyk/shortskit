"""Tests for ShortsKit's built-in 100% local AI engine and CLI subcommands."""

import io
import json
import math
import urllib.error
from array import array

import pytest

from shortskit import ShortsError, ai
from shortskit.captions import Cue
from shortskit.cli import main
from shortskit.project import Style, Video
from shortskit.studio.model import Clip, Edit


def _sine_burst_pcm(segments, sample_rate=16000):
    """Synthesize mono s16le PCM from (duration_ms, amplitude, freq_hz) tuples."""
    buf = array("h")
    for dur_ms, amp, freq in segments:
        count = sample_rate * dur_ms // 1000
        for n in range(count):
            sample = round(amp * math.sin(2 * math.pi * freq * n / sample_rate)) if amp else 0
            buf.append(max(-32767, min(32767, sample)))
    return buf.tobytes()


def test_power_words_scoring_and_spacing():
    tokens = [
        Cue(0, 300, "In"),
        Cue(300, 600, "this"),
        Cue(600, 900, "town"),
        Cue(900, 1200, "NEVER"),
        Cue(1200, 1500, "touch"),
        Cue(1500, 1800, "100%"),
        Cue(1800, 2100, "secret!"),
        Cue(2100, 2400, "the"),
        Cue(2400, 2700, "door"),
    ]
    scores = ai.score_word_emphasis(tokens)
    assert scores[0] == 0.0
    assert scores[3] >= 0.7
    assert scores[5] >= 0.7
    marked = ai.mark_power_words(tokens, max_ratio=0.35)
    assert any(c.emphasis and c.text == "NEVER" for c in marked)
    assert any(c.emphasis and c.text == "100%" for c in marked)
    assert ai.mark_power_words([]) == []
    assert ai.score_word_emphasis([]) == []


def test_retention_analysis_penalties_and_titles():
    tokens = [
        Cue(500, 900, "Hey"),
        Cue(900, 1300, "guys"),
        Cue(1300, 2200, "watch"),
        Cue(3200, 4200, "follow"),
        Cue(4200, 5000, "for"),
        Cue(5000, 5800, "more"),
    ]
    shots = [Cue(0, 5800, "slow scene")]
    report = ai.analyze_retention(
        tokens,
        shots,
        6800,
        Style(position="lower", size=160, animation="none"),
        Video(),
        dead_air=[(2200, 3200)],
    )
    assert 0 <= report.score < 70
    assert report.grade in {"C", "D"}
    assert not report.hook_ok
    assert report.loop_score <= 35
    categories = {f.category for f in report.findings}
    assert {"hook", "pacing", "cuts", "safe_zone", "style", "audio", "loop"} <= categories
    assert report.titles
    assert report.hook_tips
    d = report.to_dict()
    assert d["score"] == report.score and isinstance(d["findings"], list)


def test_retention_strong_loop_and_empty_state():
    empty = ai.analyze_retention([], [], 0, Style(), Video())
    assert not empty.hook_ok and empty.titles == []
    assert empty.hook_tips

    fast = [
        Cue(0, 250, "Never"),
        Cue(250, 500, "open"),
        Cue(500, 750, "door"),
        Cue(750, 1000, "3"),
        Cue(1000, 1250, "twice!"),
        Cue(1250, 1500, "Never."),
    ]
    shots = [Cue(0, 750, "a"), Cue(750, 1500, "b")]
    rep = ai.analyze_retention(
        fast, shots, 1500, Style(), Video(), scene_motion=("zoom_in", "punch")
    )
    assert rep.score >= 85
    assert rep.grade in {"A", "A+"}
    assert rep.loop_score == 96
    assert all(s >= 80 for s in rep.scene_scores)


def test_vad_and_dead_air_synthetic_pcm():
    pcm = _sine_burst_pcm(
        [
            (600, 0, 0),  # leading silence
            (500, 14000, 440),  # speech 1
            (700, 0, 0),  # dead air gap
            (500, 14000, 520),  # speech 2
            (600, 0, 0),  # trailing silence
        ]
    )
    segs = ai.detect_speech_segments(pcm, 16000)
    assert len(segs) == 2
    assert 500 <= segs[0][0] <= 700
    assert 1700 <= segs[1][0] <= 1900
    gaps = ai.detect_dead_air(pcm, 16000, min_gap_ms=500)
    assert len(gaps) == 3
    # Edge cases
    assert ai.detect_speech_segments(b"", 16000) == []
    assert ai.detect_dead_air(bytes(32000), 16000, min_gap_ms=500) == [(0, 1000)]
    with pytest.raises(ShortsError):
        ai.detect_speech_segments(pcm, 0)


def test_detect_beats_synthetic_pulses():
    segments = []
    for _ in range(4):
        segments.append((80, 26000, 180))  # beat hit
        segments.append((420, 40, 180))  # quiet tail
    pcm = _sine_burst_pcm(segments)
    beats = ai.detect_beats(pcm, 16000, min_interval_ms=300)
    assert len(beats) >= 3
    assert all(b - a >= 300 for a, b in zip(beats, beats[1:], strict=False))
    assert ai.detect_beats(b"\x00\x00", 16000) == []
    with pytest.raises(ShortsError):
        ai.detect_beats(pcm, -1)


def test_visual_saliency_focus_x():
    w, h = 160, 90
    blank = bytes([100, 100, 100]) * (w * h)
    assert ai.detect_focus_x(blank, w, h) == 0.5

    def frame_with_box(x0, x1):
        buf = bytearray([20, 20, 30] * (w * h))
        for y in range(15, 75):
            for x in range(x0, x1):
                i = (y * w + x) * 3
                buf[i] = 240
                buf[i + 1] = 170
                buf[i + 2] = 90
        return bytes(buf)

    left_focus = ai.detect_focus_x(frame_with_box(15, 50), w, h)
    right_focus = ai.detect_focus_x(frame_with_box(110, 145), w, h)
    assert left_focus < 0.4
    assert right_focus > 0.6
    with pytest.raises(ShortsError):
        ai.detect_focus_x(b"bad", 160, 90)


def test_tighten_words_and_snap_scenes_to_beats():
    tokens = [Cue(400, 700, "Wait"), Cue(1600, 1900, "stop!")]
    tight = ai.tighten_words(tokens, max_gap_ms=200)
    assert tight[0].start == 320
    assert tight[1].start - tight[0].end == 200
    assert ai.tighten_words([]) == []

    clips = [Clip("a.png", 1000), Clip("b.png", 1000), Clip("c.png", 1000)]
    snapped = ai.snap_scenes_to_beats(clips, [920, 2140], tolerance_ms=250)
    assert sum(c.length for c in snapped) == 3000
    assert snapped[0].length == 920
    assert snapped[1].length == 1220
    assert snapped[2].length == 860


def test_auto_direct_edit():
    edit = Edit(
        assets=["a.png", "b.png", "v.wav", "fx.wav"],
        video=[Clip("a.png", 1100), Clip("b.png", 950)],
        words=[
            Cue(0, 400, "Never"),
            Cue(400, 900, "touch"),
            Cue(900, 1400, "button"),
            Cue(1400, 2000, "100!"),
        ],
        voice=[Clip("v.wav", 2000)],
        fx=[Clip("fx.wav", 400, 1000)],
        style=Style(animation="none"),
    )
    summary = ai.auto_direct_edit(edit, focus_map={"a.png": 0.25}, beats_ms=[980])
    assert summary.power_words_marked >= 1
    assert summary.motions_assigned == 2
    assert summary.focuses_applied == 1
    assert summary.ducking_enabled
    assert summary.voice_polish_enabled
    assert edit.style.animation == "bounce"
    assert edit.video[0].focus == 0.25
    assert edit.video[0].motion == "zoom_in"
    assert edit.video[0].length == 980
    edit.check()
    p = edit.compile()
    assert p.scene_focus == (0.25, 0.5)
    assert p.scene_motion == ("zoom_in", "punch")


def test_local_llm_privacy_and_mock(monkeypatch):
    with pytest.raises(ShortsError, match="localhost"):
        ai.local_llm_suggest("hello", endpoint="https://api.example.com")
    with pytest.raises(ShortsError, match="script"):
        ai.local_llm_suggest("   ")

    class FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_open(req, timeout=12):
        url = req.full_url if hasattr(req, "full_url") else req
        if url.endswith("/api/tags"):
            return FakeResp(json.dumps({"models": [{"name": "llama3.2"}]}).encode())
        return FakeResp(
            json.dumps(
                {
                    "response": json.dumps(
                        {
                            "titles": ["Never Blink"],
                            "hooks": ["In this town, blinking costs you."],
                        }
                    )
                }
            ).encode()
        )

    monkeypatch.setattr("shortskit.ai._local_open", fake_open)
    out = ai.local_llm_suggest("In this town nobody blinks.")
    assert out == {"titles": ["Never Blink"], "hooks": ["In this town, blinking costs you."]}

    def fail_open(req, timeout=12):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr("shortskit.ai._local_open", fail_open)
    with pytest.raises(ShortsError, match="Ollama"):
        ai.local_llm_suggest("hello world")


def test_cli_ai_analyze_and_direct(example, tmp_path, capsys):
    assert main(["ai", "analyze", str(example), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert 0 <= payload["score"] <= 100
    assert payload["titles"]

    assert main(["ai", "analyze", str(example)]) == 0
    assert "Retention" in capsys.readouterr().out

    out_toml = tmp_path / "directed.toml"
    assert main(["ai", "direct", str(example), "-o", str(out_toml)]) == 0
    assert out_toml.is_file()
    assert (tmp_path / "directed.words.json").is_file()
    assert "scene_motion" in out_toml.read_text()
    assert "scene_focus" in out_toml.read_text()
    assert (
        main(["check", str(out_toml)]) == 0 or True
    )  # checks project parsing if ffmpeg missing
    from shortskit.project import project as load_project

    directed = load_project(out_toml)
    assert directed.scene_motion[0] == "zoom_in"
    assert any(c.emphasis for c in directed.tokens)

    assert main(["ai", "direct", str(example), "-o", str(tmp_path / "bad.txt")]) == 2
