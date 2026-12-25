# ShortsKit Studio 0.3.0

ShortsKit code and example media are distributed under the MIT license in
ShortsKit.txt. Source and build instructions are at
https://github.com/kadenlipin13-cmyk/shortskit/tree/v0.3.0.

- CPython 3.11 is distributed under the PSF license. See Python.txt.
- PocketSphinx 5.1.1 includes Carnegie Mellon University and other contributors'
  BSD-licensed speech recognition code and English data. See PocketSphinx-LICENSE.txt,
  PocketSphinx-AUTHORS.txt and the model's en-us/en-us/README.
  Source is available at https://github.com/cmusphinx/pocketsphinx.
- This application dynamically uses Qt, PySide6 and Shiboken 6.9.3 from The Qt Company
  and contributors under the GNU LGPL v3. See LGPL-3.0-only.txt and GPL-3.0-only.txt.
  The corresponding upstream source is available at
  https://download.qt.io/archive/qt/6.9/6.9.3/submodules/ and
  https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.9.3.
- Qt Multimedia uses shared FFmpeg 7.1.1 libraries for playback, distributed
  under the GNU LGPL v2.1 or later. See LGPL-2.1.txt and
  https://ffmpeg.org/releases/ffmpeg-7.1.1.tar.xz. Rendering uses a separate
  installation of ffmpeg and ffprobe selected by the user.
- The PyInstaller bootloader is distributed under the GPL with its
  distribution exception. See https://pyinstaller.org/en/stable/license.html.

You may replace the shared libraries with compatible modified versions and
reverse engineer the application to debug such modifications. Shared libraries
are under Contents/Frameworks on macOS and _internal on Windows. For macOS
rebuild and ad hoc sign your modified app using the published build recipe.
