"""PyInstaller recipe. Run through packaging/freeze.py from the repository root."""
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH).parent
name = "ShortsKit Studio"
mac = sys.platform == "darwin"
icon = str(root / "build" / ("Studio.icns" if mac else "Studio.ico"))
a = Analysis(
    [str(root / "packaging/launch.py")],
    datas=[
        (str(root / "examples"), "examples"),
        (str(root / "build/licenses"), "licenses"),
        *collect_data_files("pocketsphinx"),
    ],
    excludes=["tkinter", "sounddevice", "PIL"],
)
# Qt's default plugin collection includes unused PDF and virtual keyboard stacks.
excluded = ("qtvirtualkeyboard", "qt6virtualkeyboard", "qtpdf", "qt6pdf", "qpdf")
a.binaries = [
    entry for entry in a.binaries if not any(s in entry[0].lower() for s in excluded)
]
a.datas = [
    entry for entry in a.datas if not any(s in entry[0].lower() for s in excluded)
]
exe = EXE(
    PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name,
    upx=False, console=False, icon=[icon],
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name=name)
if mac:
    app = BUNDLE(
        coll, name=name + ".app", icon=icon, version="0.3.0",
        bundle_identifier="com.github.kadenlipin13-cmyk.shortskit",
        info_plist={"CFBundleVersion": "0.3.0", "NSHighResolutionCapable": True},
    )
