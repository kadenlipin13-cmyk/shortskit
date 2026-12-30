"""Portrait grades, motion, timed phrases and resolution-independent progress."""

import os
import shutil
import subprocess
from dataclasses import replace

import pytest

from shortskit import ShortsError
from shortskit.captions import Cue
from shortskit.project import LOOKS, project
from shortskit.render import render
from shortskit.subtitles import ass

media = pytest.mark.skipif(
    not os.environ.get("SHORTSKIT_REQUIRE_FFMPEG")
    and not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="Requires FFmpeg",
)


@pytest.mark.parametrize("line", ['look="bad"', 'look=["noir"]', "progress=1"])
def test_validate(config, line):
    with pytest.raises(ShortsError):
        project(config("[video]\n" + line))


def test_phrases(config):
    p = project(
        config(
            '[style]\ncaption_mode="phrase"\nanimation="flip"',
            "00:00.000 --> 00:02.400\nThis is a balanced pair.",
        )
    )
    script = ass(p)
    assert script.count("Dialogue:") == 1
    assert r"This is a\Nbalanced pair." in script
    assert r"\frx68" in script
    p = replace(
        p,
        shots=[Cue(0, 800, ""), Cue(800, 2400, "")],
        tokens=[
            Cue(0, 600, "First"),
            Cue(900, 1100, "other", True),
            Cue(1100, 1300, "words."),
            Cue(1300, 1500, r"{\p1}"),
            Cue(2300, 2400, "Last"),
        ],
    )
    script = ass(p)
    assert script.count("Dialogue:") == 4 and "｛＼p1｝" in script and "other" in script
    assert "0:00:00.90,0:00:01.30" in script


@media
def test_all_grades(tmp_path, config):
    colors = set()
    for i, look in enumerate(LOOKS):
        motion = ("tilt_up", "tilt_down", "breathe")[i % 3]
        p = project(
            config(
                f'[video]\nlook="{look}"\nmotion="{motion}"\n[style]\ncaption_mode="phrase"\nanimation="blur"'
            )
        )
        assert r"\blur9" in ass(p)
        path = tmp_path / f"{look}.mp4"
        render(p, path, width=360)
        frames = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-vf",
                "scale=12:12",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "-",
            ]
        )
        colors.add(frames[:432])
        assert len(frames) == p.frame(p.duration) * 432
    assert len(colors) == len(LOOKS)


@media
def test_progress_pixels_without_captions(config, tmp_path):
    p = replace(
        project(config('[video]\nprogress=true\n[style]\naccent_color="#FF0000"')), tokens=[]
    )
    path = tmp_path / "bar.mp4"
    render(p, path, width=360)
    pixels = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-vf",
            "crop=360:4:0:636",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ]
    )

    def red(frame):
        index = (frame * 4 + 2) * 360 * 3
        return sum(value > 160 for value in pixels[index : index + 1080 : 3])

    assert red(0) < 10 and 145 < red(12) < 220 and red(23) > 340
