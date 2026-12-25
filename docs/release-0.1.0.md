ShortsKit turns local scripts, timestamped captions and media into vertical videos for Shorts, Reels and TikTok. This first release includes a Python CLI, two runnable example projects and an MIT license.

## Install

Use Python 3.11 or later. For video rendering, install FFmpeg 6.1 or later with ffprobe, libass, libx264 and AAC. Put both programs on PATH. See the [platform instructions](https://github.com/kadenlipin13-cmyk/shortskit/blob/v0.1.0/README.md#first-render).

In an activated virtual environment, install the wheel directly and check your setup.

```sh
python -m pip install https://github.com/kadenlipin13-cmyk/shortskit/releases/download/v0.1.0/shortskit-0.1.0-py3-none-any.whl
shortskit --version
shortskit doctor
```

For the examples, download and extract **shortskit-0.1.0.tar.gz**. From the extracted directory, run the commands below. You can skip the installation step if you installed the wheel.

```sh
python -m pip install .
shortskit check examples/studio/project.toml
shortskit render examples/studio/project.toml -o renders/horizon.mp4
```

The studio example produces a silent five-second video. The [project guide](https://github.com/kadenlipin13-cmyk/shortskit/blob/v0.1.0/docs/projects.md) explains how to add your own recordings and effects.

## Supported features

- Split scripts into scenes by punctuation, pauses and word count.
- Import and export plain-text SRT, WebVTT and JSON captions.
- Animate individual words with pop, rise or fade, or keep them static. Customize font, color, size, outline and placement in TOML templates.
- Combine images and looping video backgrounds with cuts or dips through black.
- Mix narration and sound effects at timestamps or scene boundaries.
- Validate assets, overlapping captions, timing and output streams.
- Export 1080 × 1920 H.264 MP4 with optional stereo AAC on Windows, macOS and Linux.

Supply a word-timed transcript for accurate speech synchronization. Script timing is estimated, and multiword cues are divided evenly. ShortsKit does not transcribe audio. No paid API is required.
