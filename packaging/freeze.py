"""Run from the repository root with the Studio extra and build tools installed."""

import os
import shutil
import subprocess
import sys
import sysconfig
from importlib.metadata import distribution
from pathlib import Path

import PyInstaller.__main__
from PySide6.QtGui import QGuiApplication

from shortskit.studio.theme import mark


def build():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QGuiApplication([])
    root = Path("build")
    root.mkdir(exist_ok=True)
    if sys.platform == "darwin":
        icons = root / "Studio.iconset"
        icons.mkdir(exist_ok=True)
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                png = icons / f"icon_{size}x{size}{suffix}.png"
                if not mark(size * scale).save(str(png)):
                    raise RuntimeError("Cannot generate macOS icon")
        subprocess.run(["iconutil", "-c", "icns", str(icons)], check=True)
    elif not mark(256).save(str(root / "Studio.ico"), "ICO"):
        raise RuntimeError("Cannot generate Windows icon")
    app.quit()
    licenses = root / "licenses"
    shutil.copytree("packaging/licenses", licenses, dirs_exist_ok=True)
    shutil.copy("LICENSE", licenses / "ShortsKit.txt")
    py = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if not py.exists():
        py = Path(sys.base_prefix) / "LICENSE.txt"
    shutil.copy(py, licenses / "Python.txt")
    sphinx = distribution("pocketsphinx")
    for f in sphinx.files or []:
        if f.name in ("LICENSE", "AUTHORS"):
            shutil.copy(sphinx.locate_file(f), licenses / ("PocketSphinx-" + f.name + ".txt"))
    if not (licenses / "PocketSphinx-LICENSE.txt").exists():
        raise RuntimeError("PocketSphinx notices missing")
    PyInstaller.__main__.run(["--noconfirm", "packaging/studio.spec"])


if __name__ == "__main__":
    build()
