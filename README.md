# ShortsKit

**Turn a script or timestamped transcript into a captioned vertical video.**

ShortsKit is a local Python CLI for creators and developers making YouTube Shorts,
TikToks and Instagram Reels. Keep your timing, media and style in ordinary files.
Render a new cut with one command. No account, paid API or Python runtime
dependency is required beyond the standard library.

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
Run `python -m pip install shortskit-0.1.0-py3-none-any.whl` in the download
folder using an activated virtual environment. Run `shortskit doctor` to check FFmpeg.

For the **examples**, use Git to clone the repository as shown below. You can
also extract the **shortskit-0.1.0.tar.gz** source distribution, enter its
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
ShortsKit does not transcribe audio.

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
| Change backgrounds | Provide stills or video clips in scene order. Short clips loop and the frame is center-cropped. |
| Synchronize a mix | Narration starts at zero. Place each effect at a timestamp or use `scene = 2` to follow a cut automatically. |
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
