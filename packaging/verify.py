"""Run both platforms' installed-app checks, also useful for local release testing."""

import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

SAMPLE = (
    "https://raw.githubusercontent.com/cmusphinx/pocketsphinx/"
    "f20ff1b7a5db64c5e892a798479e20df86e79a35/test/data/goforward.raw"
)


def verify(exe):
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        # The application verifies the SHA-256 digest before parsing the sample.
        with urllib.request.urlopen(SAMPLE, timeout=40) as response:
            (folder / "speech.raw").write_bytes(response.read(100_000))
        result = subprocess.run(
            [str(exe.resolve()), "--self-test", work],
            cwd=work,
            env=dict(
                os.environ, QT_QPA_PLATFORM="offscreen", QT_FFMPEG_DECODING_HW_DEVICE_TYPES=","
            ),
            timeout=640,
            check=False,
        )
        failure = folder / "results/failure.txt"
        if failure.exists():
            raise RuntimeError(failure.read_text(encoding="utf8"))
        result.check_returncode()
        print((folder / "results/passed.txt").read_text())


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
