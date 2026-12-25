import pytest

from shortskit import ShortsError
from shortskit.cli import main
from shortskit.files import staged
from shortskit.project import project
from shortskit.render import graph
from shortskit.subtitles import ass


def test_example(example, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    p = project(example)
    assert p.style.size == 136 and p.style.color == "#FFF3BD"
    assert p.cuts() == [0, 69, 150]
    assert len(p.tokens) == 6
    assert p.tokens[2].start == 1050
    script = ass(p)
    assert "&H00BDF3FF" in script and script.count("Dialogue:") == 6
    assert "0:00:02.30" in script
    args, filters = graph(p)
    assert "-stream_loop" in args
    assert "fade=out" in filters and "fade=in" in filters
    assert "outa" not in filters


@pytest.mark.parametrize(
    "bad",
    [
        'narration="absent.wav"',
        'template="absent.toml"',
        "duration=0.2",
        "max_words=true",
        "narration_gain=1",
        "extra=1",
        "effects=42",
        "[[effects]]\nscene=0",
        "[[effects]]\nscene=1\nat=0",
        "[[effects]]\nat=1",
        '[style]\nfont="bad,name"',
        '[style]\ncolor="white"',
        "[style]\nsize=999",
        '[style]\nposition="bottom"',
        '[style]\nanimation="blink"',
        "[style]\noutline=-1",
        '[video]\ntransition="custom"',
        '[video]\ntransition="dip"\nfade_ms=400',
        "[video]\nfps=0",
        "[video]\ncrf=40",
        "[video]\nsize=12",
        "[video]\nfade_ms=1",
    ],
)
def test_invalid_settings(config, bad):
    with pytest.raises(ShortsError):
        project(config(bad))


def test_frame_duration(config):
    with pytest.raises(ShortsError, match="frame"):
        project(config(captions="00:00.000 --> 00:00.030\nFast"))


@pytest.mark.parametrize(
    "animation,tag", [("rise", "move"), ("pop", "fscx"), ("fade", "fad"), ("none", "pos")]
)
def test_safe_ass(config, animation, tag):
    p = project(
        config(
            f'[style]\nanimation="{animation}"',
            r"00:00.000 --> 00:00.400" + "\n" + r"{\fs900}Hey\N!",
        )
    )
    script = ass(p)
    assert tag in script and r"\fs900" not in script and r"\N!" not in script


def test_effects(config, tmp_path):
    (tmp_path / "a.wav").touch()
    p = project(
        config(
            'narration="a.wav"\n[[effects]]\nscene=2\npath="a.wav"\ngain=0.25\n[[effects]]\nat=0.21\npath="a.wav"'
        )
    )
    assert [t.at for t in p.tracks] == [0, 400, 210]
    args, filters = graph(p)
    assert "adelay=400:all=1" in filters and "volume=0.25" in filters
    assert "amix=inputs=3" in filters and "a.wav" not in filters


def test_cli(tmp_path, capsys):
    src = tmp_path / "input.txt"
    src.write_text("One two. Three four!")
    srt = tmp_path / "file.srt"
    vtt = tmp_path / "file.vtt"
    assert main(["split", str(src), "-o", str(srt)]) == 0
    assert main(["convert", str(srt), "--words", "-o", str(vtt)]) == 0
    assert vtt.read_text().count("-->") == 4
    assert main(["convert", str(srt), "-o", str(vtt)]) == 2
    assert "already exists" in capsys.readouterr().err
    assert main(["convert", str(srt), "-o", str(srt), "--force"]) == 2
    assert "input" in capsys.readouterr().err
    assert main(["convert", str(srt), "-o", str(vtt), "--force"]) == 0
    assert main(["check", str(tmp_path / "missing")]) == 2
    assert "Traceback" not in capsys.readouterr().err


def test_staging_rollback(tmp_path):
    target = tmp_path / "file"
    target.write_bytes(b"old")
    with pytest.raises(RuntimeError), staged(target, True, ()) as path:
        path.write_bytes(b"partial")
        raise RuntimeError
    assert target.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [target]


def test_concurrent_writer(tmp_path):
    target = tmp_path / "new"
    with pytest.raises(FileExistsError), staged(target, False, ()) as path:
        path.write_bytes(b"partial")
        target.write_bytes(b"other")
    assert target.read_bytes() == b"other"


def test_effect_matches_rounded_frame(config, tmp_path):
    (tmp_path / "click.wav").touch()
    p = project(
        config(
            '[[effects]]\nscene=2\npath="click.wav"\n[video]\nfps=24',
            "00:00.000 --> 00:00.746\nOne. Two.",
        )
    )
    assert p.cuts()[1] == 9 and p.effects[0].at == 375


def test_single_frame_fade(config):
    p = project(config('[style]\nanimation="fade"', "00:00.000 --> 00:00.034\nA"))
    assert r"\fad(" not in ass(p)


def test_caption_size_guard(config):
    p = project(config(captions="00:00.000 --> 00:00.500\n" + "M" * 100))
    with pytest.raises(ShortsError, match="too long"):
        ass(p)


def test_force_symlink(tmp_path):
    target = tmp_path / "real"
    target.write_text("original")
    link = tmp_path / "link"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ShortsError), staged(link, True, ()):
        pytest.fail("opened a symlink")
    assert target.read_text() == "original"


def test_missing_background(config):
    path = config()
    path.write_text('captions="text.vtt"\nbackgrounds=["absent.png"]')
    with pytest.raises(ShortsError, match="Missing background"):
        project(path)


@pytest.mark.parametrize(
    "animation,tag,expect_accent",
    [("bounce", "fscx114", False), ("karaoke", r"\1c", True)],
)
def test_kinetic_animations(config, animation, tag, expect_accent):
    p = project(
        config(
            f'[style]\nanimation="{animation}"\naccent_color="#FF5E5B"',
            "00:00.000 --> 00:00.800\nWatch now",
        )
    )
    script = ass(p)
    assert tag in script
    if expect_accent:
        assert "&H005B5EFF" in script


def test_highlight_mode_and_emphasis(config, tmp_path):
    (tmp_path / "words.json").write_text(
        '[{"start":0,"end":0.4,"text":"Never","emphasis":true},'
        '{"start":0.4,"end":0.8,"text":"blink"}]'
    )
    image = (tmp_path / "bg.png").as_posix()
    (tmp_path / "bg.png").touch()
    toml = tmp_path / "h.toml"
    toml.write_text(
        f'captions="words.json"\nbackgrounds=["{image}"]\n'
        '[style]\ncaption_mode="highlight"\naccent_color="#00FF88"\n'
    )
    script = ass(project(toml))
    assert r"\alpha&H55&" in script and "&H0088FF00" in script


def test_motion_focus_ducking_and_polish_graph(config, tmp_path):
    (tmp_path / "v.wav").touch()
    (tmp_path / "fx.wav").touch()
    p = project(
        config(
            'narration="v.wav"\nscene_motion=["zoom_in","pan_left"]\nscene_focus=[0.25,0.75]\n'
            '[[effects]]\nat=0.1\npath="fx.wav"\n'
            "[video]\nducking=true\nvoice_polish=true\n",
            "00:00.000 --> 00:00.800\nOne. Two.",
        )
    )
    _, filters = graph(p)
    assert "zoompan=" in filters
    assert "crop=" in filters and "max(0" in filters
    assert "sidechaincompress=" in filters
    assert "highpass=f=80" in filters and "acompressor=" in filters
    p2 = project(config('scene_motion=["punch"]\nscene_focus=[0.2]'))
    assert "scale=1208:2150" in graph(p2)[1]
