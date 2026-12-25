## ShortsKit Studio v0.2.0

Create vertical videos in a local desktop editor powered by the ShortsKit
Python renderer. The existing command-line workflow remains available.

![ShortsKit Studio editing Horizon](https://raw.githubusercontent.com/kadenlipin13-cmyk/shortskit/v0.2.0/docs/studio-dark.png)

### Install

1. Download the **macOS-arm64.dmg** for an Apple silicon Mac and drag Studio to
   Applications, or run the **Windows-x64.exe** installer on Windows.
2. Install full **FFmpeg 6.1+** with ffprobe, libass, libx264 and AAC.
   Use `brew install ffmpeg-full` on a Homebrew Mac or extract a full
   [Windows build](https://ffmpeg.org/download.html).
3. Launch Studio. Select the tools' bin folder under **File → Media setup**
   if prompted. Play the silent Horizon example or create a new project.

The Mac app is ad hoc signed and unnotarized. Windows Setup is unsigned.
Check SHA256SUMS.txt and review any OS prompts before opening.
[Read the installation and editing guide](https://github.com/kadenlipin13-cmyk/shortskit/blob/v0.2.0/docs/studio.md).

### Features

- Drag images, video and audio onto four editable tracks with waveforms,
  per-clip gain, sound effects and alignment to scene starts.
- Build scenes from a script, transcribe English narration locally with
  PocketSphinx, or import and export SRT, WebVTT and JSON.
- Adjust word timings, fonts, colors, outlines, placement and animations.
  Reuse templates for captions and cuts or dips through black.
- Play and scrub a 360 × 640 preview. Export from originals to H.264 MP4
  at 1080 × 1920 or 2160 × 3840, with optional AAC audio.
- Save and reopen .shortskit projects, undo and redo edits, switch between
  light and dark themes.

Review automatic transcripts for errors. Projects reference original files
and support up to ten minutes. The desktop release requires a separate FFmpeg
installation. Python is included in the desktop builds.

![Light theme and speech waveform](https://raw.githubusercontent.com/kadenlipin13-cmyk/shortskit/v0.2.0/docs/studio-light.png)

### CLI and source

With Python 3.11+ and FFmpeg on PATH, download the wheel and run
`python -m pip install shortskit-0.2.0-py3-none-any.whl` followed by
`shortskit doctor`. The source distribution includes examples, tests,
documentation and desktop packaging recipes.
