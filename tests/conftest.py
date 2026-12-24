from pathlib import Path

import pytest


@pytest.fixture
def example():
    return Path(__file__).resolve().parents[1] / "examples" / "studio" / "project.toml"


@pytest.fixture
def config(tmp_path, example):
    def write(extra="", captions="00:00.000 --> 00:00.800\nOne. Two."):
        path = tmp_path / "project.toml"
        (tmp_path / "text.vtt").write_text("WEBVTT\n\n" + captions, encoding="utf8")
        image = (example.parents[1] / "quickstart" / "midnight.png").as_posix()
        path.write_text(
            f'captions="text.vtt"\nbackgrounds=["{image}"]\n' + extra, encoding="utf8"
        )
        return path

    return write
