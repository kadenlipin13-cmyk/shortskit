# ShortsKit Studio

[![Test ShortsKit](https://github.com/kadenlipin13-cmyk/shortskit/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/kadenlipin13-cmyk/shortskit/actions/workflows/tests.yml)
[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Latest Release](https://img.shields.io/github/v/release/kadenlipin13-cmyk/shortskit)](https://github.com/kadenlipin13-cmyk/shortskit/releases)

**Edit a vertical video on your desktop, direct it with built-in offline AI, or automate batches with Python.**

ShortsKit is an open-source editor and rendering toolkit for YouTube Shorts,
TikToks and Instagram Reels. Preview, local AI analysis, speech recognition and
export all run locally. No account, paid API or subscription is required.

[GitHub Releases](https://github.com/kadenlipin13-cmyk/shortskit/releases) ·
[Remix Lab](#remix-lab) · [Built-in local AI](#built-in-local-ai) · [Studio guide](docs/studio.md) ·
[CLI quickstart](#first-render) · [Development](docs/development.md) · [MIT license](LICENSE)

![ShortsKit Studio with a live vertical preview, caption styling and the four-track timeline](docs/studio-dark.png)

## Get the desktop app

1. Get the **Apple silicon Mac .dmg** or **Windows x64 .exe** from the
   [release assets](https://github.com/kadenlipin13-cmyk/shortskit/releases/latest).
   Drag Studio to Applications on Mac or run Setup on Windows.
2. Install a full **FFmpeg 6.1+** build with ffprobe, libass, libx264 and AAC.
   The [setup guide](docs/studio.md#installation) covers both platforms.
3. Open Studio. Use **File → Media setup** if prompted. Press Play to explore
   the included Horizon example, then try **Export MP4**.

The Mac build is ad hoc signed and unnotarized. Windows Setup is unsigned.
Review the installation guide and checksums before opening downloaded files.
The desktop installers include Python and the English speech model.

| In Studio | What you can do |
| --- | --- |
| Media and timeline | Drop images, videos, voice and effects onto four tracks. Reorder scenes, view retention heatmaps and beat markers, and align sounds using waveforms. |
| Built-in Local AI | Score pacing, hooks, safe zones and loop seams offline. One-click **Auto-Direct** marks power words, adds camera motion, tracks subject focus and enables audio polish. |
| Script | Estimate scenes from text (with `*emphasis*` markers), transcribe spoken English offline, or import SRT, VTT and JSON. Check automatic captions by ear. |
| Captions and clips | Switch between Single and 3-word Highlight modes, Pop/Rise/Fade/Bounce/Karaoke animations, accent colors, smart-focus zoom/pan motion and Auto-duck FX. |
| Projects | Undo and redo, switch themes, preview Shorts/TikTok/Reels safe zones and loop seams, and reopen .shortskit files with original media intact. |
| Preview and delivery | Scrub a 360 × 640 playback copy. Export 1080 × 1920 or 2160 × 3840 MP4 from the originals. |

## Remix Lab

**Try three openings without juggling three project files.** Open Remix Lab
from the toolbar. Name your original, click **Keep cut**, then **Generate
alternate openings**. With at least two phrases, Studio can move up to three
different lines to the front. The current edit stays in place.

![Remix Lab showing the Horizon transcript, selectable phrases, time budget and alternate cuts](docs/studio-remix.png)

- Select text to extract a clip, remove a passage, move it to the front or
  repeat it as a teaser. The picture, voice, effects and captions move together.
- Highlight a must-keep line and set a time budget. **Fit phrases** builds
  a shorter edit around that line. Listen back and undo in one step.
- Choose **Export all** for an offline review folder. Switch versions at the
  same spoken word, save time-stamped notes, and take away captioned videos,
  optional clean masters, cover images and subtitle files.

[Walk through Remix Lab](docs/studio.md#remix-lab) ·
[Try the three-cut example](examples/studio/remix.shortskit)

With v0.4.0 installed and a checkout of the examples, run the following
command from the repository root. Choose a new output folder, then open
`review/index.html` in a browser.

```sh
shortskit deliver examples/studio/remix.shortskit -o review --clean
```

## Built-in local AI

ShortsKit runs its own offline AI director using pure Python — no cloud upload,
API key or subscription required. Optionally connect a strictly local
[Ollama](https://ollama.com) server (`127.0.0.1:11434` only) for extra hook and
title ideas.

```sh
shortskit ai analyze examples/studio/project.toml
shortskit ai direct examples/studio/project.toml -o renders/directed.toml
shortskit ai beats voice.wav
```

## Automate with the CLI

The original Python command-line tool runs on macOS, Windows and Linux.
It uses the standard library and external FFmpeg tools. TOML projects let
you keep timing, assets and styling under version control.

![Four frames from the studio render showing captions over a moonlit mountain range and sunrise](docs/horizon.jpg)

*Four frames from the [five-second studio example](examples/studio/project.toml).
The example is silent. Add your own narration and effects when you are ready.*

[First render](#first-render) · [Caption formats](#bring-your-own-captions) ·
[Project reference](docs/projects.md) · [Development](docs/development.md) · [MIT license](LICENSE)

## First render

You need **Python 3.11 or newer** and a full build of **FFmpeg 6.1 or newer**
with `ffprobe`, libass, libx264 and AAC. Make sure both executables are on your PATH.

| Platform | How to get FFmpeg |
| --- | --- |
| Windows | Choose a full Windows build from the [FFmpeg download page](https://ffmpeg.org/download.html), extract it and add its `bin` folder to PATH. Open a new terminal. |
| macOS | Install a full build with libass support. If you use [Homebrew](https://formulae.brew.sh/formula/ffmpeg-full), try `brew install ffmpeg-full` and follow its PATH instructions. |
| Ubuntu 24.04 | Run `sudo apt update && sudo apt install ffmpeg fonts-liberation`. |
| Other Linux distributions | Install FFmpeg, ffprobe and a font such as Liberation Sans through your distribution. |

For the CLI alone, download the **.whl** file from [GitHub Releases](https://github.com/kadenlipin13-cmyk/shortskit/releases).
Run `python -m pip install shortskit-0.4.0-py3-none-any.whl` in the download
folder using an activated virtual environment. Run `shortskit doctor` to check FFmpeg.

For the **examples**, use Git to clone the repository as shown below. You can
also extract the **shortskit-0.4.0.tar.gz** source distribution, enter its
directory and start at the virtual environment step. Substitute `python3` or
`py` for `python` if needed.

```sh
git clone https://github.com/kadenlipin13-cmyk/shortskit.git
cd shortskit
python -m venv .venv
```

Activate the environment with `source .venv/bin/activate` on macOS or Linux.
In Windows PowerShell, use `.\.venv\Scripts\Activate.ps1`.

```sh
python -m pip install .
shortskit doctor
shortskit check examples/studio/project.toml
shortskit render examples/studio/project.toml -o renders/horizon.mp4
```

Open **`renders/horizon.mp4`**. You should see six words over two scenes, with
a dip through black at 2.30 seconds. The MP4 is 1080 × 1920 at 30 fps.
Run `shortskit --help` or `python -m shortskit --help` for all commands.

## Start with a script

Write a short paragraph in a UTF-8 text file. This example estimates timing at
100 words per minute and makes two scene cues.

```sh
shortskit split examples/quickstart/script.txt --wpm 100 -o renders/scenes.srt
shortskit convert renders/scenes.srt --words -o renders/words.json
```

The supplied [quickstart](examples/quickstart/project.toml) uses the same SRT
timings and a single image. Try changing `animation` to `"fade"` and render it.

```sh
shortskit render examples/quickstart/project.toml -o renders/first.mp4
```

Scene breaks follow sentence punctuation, pauses of at least 650 ms and a
configurable word limit. Script timing is an estimate. For recorded speech,
use word timestamps from your transcript and review the result against your audio.

## Bring your own captions

Import and export plain text **SRT**, **WebVTT** and **JSON** using file extensions.

```sh
shortskit convert examples/studio/words.json -o renders/captions.vtt
shortskit convert renders/captions.vtt -o renders/captions.srt
```

JSON times are in seconds. Leave a gap between cues for silence.

```json
[
  {"start": 0.1, "end": 0.7, "text": "Watch"},
  {"start": 0.7, "end": 1.05, "text": "the"},
  {"start": 1.05, "end": 2.1, "text": "horizon."}
]
```

Word-level timings are preserved to the millisecond. Rendering and `convert --words`
divide multiword cues evenly. Plain `convert` keeps cue boundaries. Styling,
layout metadata and inline karaoke timestamps are discarded on subtitle import.
Use Studio’s Script tab for offline English transcription. The CLI accepts existing captions.

## Make it yours

Copy the entire `examples` directory if you want to edit the demos. The studio
project uses `quickstart/midnight.png` from the neighboring folder. Relative
input paths resolve from the project file's directory. For example, put the following beside your own `words.json`,
`sky.jpg`, `voice.wav` and `click.wav`. With the three-word JSON above, use a
2.1-second narration and a click shorter than 1.4 seconds.

```toml
captions = "words.json"
backgrounds = ["sky.jpg"]
narration = "voice.wav"

[[effects]]
path = "click.wav"
at = 0.7
gain = 0.35

[style]
font = "Arial"
size = 120
color = "#FFE780"
position = "lower"
animation = "pop"
```

| Task | How it works |
| --- | --- |
| Change the look | Reuse a [template](examples/studio/dusk.toml) or override its font, outline, colors, size, placement and animation. |
| Change backgrounds | Provide stills or video clips in scene order. Short clips loop, with smart-focus framing (`scene_focus`) and camera motion (`zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `punch`). |
| Synchronize a mix | Narration starts at zero. Place effects at timestamps or `scene = 2`, enable `ducking = true` to auto-duck FX under narration, and use `voice_polish = true`. |
| Direct with AI | Run `shortskit ai analyze` or `shortskit ai direct` to score retention, highlight power words, and add motion locally. |
| Find mistakes | `check` rejects overlapping cues, missing files, invalid settings, words shorter than one frame and incompatible audio durations. |
| Export | `render` burns in captions, encodes H.264 with optional AAC, and verifies the file before publishing it. |

Existing outputs are protected. Add `--force` to replace a previous export.
If a tool is missing, start with `shortskit doctor`. For supported formats,
timing limits and troubleshooting, see the [project guide](docs/projects.md).

## Project goals

Make short-form video builds reproducible, keep original media under the
creator’s control, and make style and timing easy to review in version control.
The project focuses on local editing and export. Uploading to social platforms
is a separate step.

[Contributions](CONTRIBUTING.md) are welcome. See the [code of conduct](CODE_OF_CONDUCT.md),
[security policy](SECURITY.md) and [changelog](CHANGELOG.md).
