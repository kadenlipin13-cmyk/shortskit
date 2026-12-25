# ShortsKit Studio · desktop guide

Studio edits 9:16 video locally on your computer. The desktop installers
include Python, the editor, the English speech model and an example project.
Install the FFmpeg command-line tools separately. No account or subscription
is needed to edit or export.

## Installation

Use the **Assets** section of the [Studio release](https://github.com/kadenlipin13-cmyk/shortskit/releases/tag/v0.2.0).
Choose the file for your computer. The source archives and Python wheel
are for developers.

| System | File | Installation |
| --- | --- | --- |
| Mac with Apple silicon | ShortsKit-Studio-0.2.0-macOS-arm64.dmg | Open the disk image, drag **ShortsKit Studio** to Applications, eject the disk and start the copy in Applications. |
| Windows x64 | ShortsKit-Studio-0.2.0-Windows-x64.exe | Run Setup, choose an installation folder, then open **ShortsKit Studio** from Start. |

The Mac app has an ad hoc signature and is unnotarized. The Windows installer
is unsigned. Your system may show an unknown developer warning or prevent
launch. Use only a trusted copy. Compare the SHA-256 of your download with
the corresponding entry in the release's SHA256SUMS.txt using
`shasum -a 256 filename.dmg` or PowerShell `Get-FileHash filename.exe`.
A matching checksum checks file integrity. It cannot identify the publisher.
If macOS blocks a trusted build, review the app-specific prompt under System
Settings → Privacy & Security after trying to open it. Keep system-wide
protections enabled. If your device policy blocks unsigned software,
use the source installation where permitted.

### Set up the media tools

Studio needs **ffmpeg and ffprobe 6.1+** in the same folder with libass,
libx264 and AAC. Use a maintained full build.

- **Mac** — With Homebrew installed, run `brew install ffmpeg-full`.
  Studio checks the usual Homebrew locations. To locate the tools manually,
  run `brew --prefix ffmpeg-full` and select the **bin** subfolder.
- **Windows** — Follow the Windows builds link on the
  [FFmpeg download page](https://ffmpeg.org/download.html), download a full
  build, extract it and locate **bin** containing ffmpeg.exe and ffprobe.exe.

If the preview says **File › Media setup**, open that menu and select the
folder. Only choose trusted executables. Studio checks the tools on startup
and remembers the folder you choose.

## Try it in a minute

1. Open Studio. The **Horizon** example shows a moonlit landscape. Wait for
   **Ready**, then press Play to see six animated words and a dip through black.
   The example is silent.
2. Click a word on **Captions** in the timeline. Edit the word in the right
   panel and press Enter. Try **Signal** in the template menu. Wait for the
   updated preview and scrub with the ruler.
3. Select **1080p** or **4K**, click **Export MP4**, then choose a destination
   with space for the finished video. Studio verifies the result before saving.
4. Use **File → New project** to start your own cut.

![Studio with a local speech waveform and editable transcript](studio-light.png)

## Make your own short

**Add media.** Drop files into Media or use Import media. Double-click an image
or video to append a scene, or drag it straight to Scenes. A video contributes
its picture on Scenes. Drop it on Voice too if you want its audio. Images
start at three seconds, videos at their source length. Short videos loop
and all visuals are center-cropped. Import images in JPEG, PNG or WebP,
videos in MP4, MOV, M4V, MKV or WebM, and sound in WAV, MP3, AAC, M4A,
FLAC or OGG. The local FFmpeg build must decode the streams.

**Choose a starting point for captions.**

- For a draft, import your visuals, open Script, enter text and select
  **Build scenes**. Sentence boundaries and the word limit divide the script.
  Reading speed sets estimated timestamps. Studio cycles through the sequence
  of existing scenes, or through imported visuals if Scenes is empty.
  Rebuilding replaces the word timings and scene durations.
- For a recording, add it to **Voice** and use **Script → Transcribe voice**.
  PocketSphinx recognizes spoken US English on your computer. Use clear,
  non-overlapping recordings. Recognition and timestamps are estimates.
  Review spelling, names and timing. This replaces the script and captions,
  keeping existing scenes. Moving a recording later requires moving or
  transcribing its captions again.
- For existing timing, use **File → Import captions** with SRT, VTT or
  ShortsKit JSON. Phrases split evenly into words. Use **Export captions**
  to save the edited words separately in any of those formats.

**Edit the tracks.** Drag scenes to reorder them. Drag a word or audio clip
to change its start. Resize scenes and words from the right edge. Words
stop at their neighbors. For precise values, select a clip and use the
Clip tab. Select an audio clip in the dropdown to reach one covered by another.
Zoom with **+** or **−** and return to the full project with **Fit**.
Use the trash icon to remove a selected clip. Undo and redo are in the top bar.

**Mix and sync.** Drop a sound effect onto Effects or select media and
press **FX** at the playhead. Voice and effects use full source audio.
Waveforms show relative amplitude. Set each gain from 0 to 400% in Clip.
To snap an audio start to a cut, select the clip, seek within the desired
scene on the ruler and click **Align to current scene**. Alignment is a
one-time move. The last visual extends to cover longer captions or audio.
The speaker icon controls preview audio only.

**Built-in Local AI.** Open the **AI** tab to inspect your project's live
retention score (0–100 + grade), WPM, average cut length, loop-seam score,
power words, title ideas and hook tips. Click **Auto-Direct** to automatically
highlight power words, assign dynamic camera motion (`zoom_in`, `punch`,
`pan_left`, `pan_right`, `zoom_out`), apply smart-focus framing from image/video
saliency, snap cuts to detected audio beats, and enable voice polish and
FX auto-ducking. Everything runs locally on your computer with zero cloud calls
and can be undone in one step. You can also query a local Ollama server
(`127.0.0.1:11434` only) via **Local LLM**.

**Safe zones & loop seam.** Use the safe-zone button below the preview to
cycle through YouTube Shorts, TikTok and Instagram Reels UI overlays so captions
never hide behind buttons or descriptions. Toggle **Loop seam** to jump to the
last 1.5 seconds and preview how the ending wraps back to 0:00.

**Style the whole edit.** Choose a local font, size, text, outline and accent
colors, placement, caption mode (`Single` or 3-word `Highlight`), and `Pop`,
`Rise`, `Fade`, `Bounce`, `Karaoke` or `None`. Mark any selected word as a
**Power word** to pop it in the accent color. In **Clip**, set per-scene camera
**Motion**, horizontal **Focus** (0–100%), **Auto-duck FX**, **Voice polish**,
and `Cut` or `Dip` transitions. Try the **Pulse** or **Cinema** presets for
instant kinetic styles.

**Save and reopen.** File → Save writes a .shortskit project with references
to the original files. Keep your media with the project. Use File → Open
project to reopen it. Restore missing files to their previous paths.
Each project supports 10 minutes, 100 scenes, 250 assets, 64 audio clips
and 10,000 words. Project and caption input files must fit within 4 MB.

**Preview and export.** Edits refresh a 360 × 640 playback copy in the
background. Longer edits take time to update. Hover over the preview
status for details if a render fails. Export reads the original media
and produces H.264 MP4 at 1080 × 1920 or 2160 × 3840, with AAC when audio
is present. Use a local destination that supports hard links. Keep originals
available and avoid changing them during editing.

## Shortcuts

Use Command on macOS or Ctrl on Windows with N for new, O for open, S
for save, Shift+S for Save As, Z for undo, Shift+Z for redo and E for export.
Space toggles playback and Delete or Backspace removes a selected timeline
item when focus is outside a text field.

## Run from source

From a checkout with Python 3.11 in an activated virtual environment and
FFmpeg installed, run the following commands.

```sh
python -m pip install -e ".[studio]"
shortskit-studio
```

Studio projects use JSON. Existing CLI projects continue to use TOML.
Exchange captions and source media between them. A wheel-only installation
does not include the example media. Use a checkout or the desktop build
to open Horizon.
