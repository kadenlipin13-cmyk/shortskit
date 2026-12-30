# ShortsKit Studio · desktop guide

Studio edits 9:16 video locally on your computer. The desktop installers
include Python, the editor, the English speech model and an example project.
Install the FFmpeg command-line tools separately. No account or subscription
is needed to edit or export.

## Installation

Use the **Assets** section of the [Studio release](https://github.com/kadenlipin13-cmyk/shortskit/releases/latest).
Choose the file for your computer. The source archives and Python wheel
are for developers.

| System | File | Installation |
| --- | --- | --- |
| Mac with Apple silicon | ShortsKit-Studio-0.6.0-macOS-arm64.dmg | Open the disk image, drag **ShortsKit Studio** to Applications, eject the disk and start the copy in Applications. |
| Intel Mac | ShortsKit-Studio-0.6.0-macOS-x86_64.dmg | Open the disk image and drag Studio into Applications. |
| Windows x64 | ShortsKit-Studio-0.6.0-Windows-x64.exe | Run Setup, choose an installation folder, then open **ShortsKit Studio** from Start. |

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

## Faster editing in 0.6.0

**Find** opens command search and shows shortcuts. Start with one of these guides.

- [Move around the timeline, mark ranges and recover work](navigation.md)
- [Trim, replace, slip and move clips](trimming.md)
- [Build a storyboard and compare openings](coach.md)
- [Review and batch-edit timed captions](transcript.md)

![Previewing glossary changes before applying them](studio-transcript.png)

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
to change its start. Resize a clip or word from its right edge. Words
stop at their neighbors. For precise values, select a clip and use the
Clip tab. Select an audio clip in the dropdown to reach one covered by another.
Zoom with **+** or **−** and return to the full project with **Fit**.
Use the trash icon to remove a selected clip. Undo and redo are in the top bar.

**Mix and sync.** Drop a sound effect onto Effects or select media and
press **FX** at the playhead. Voice and effects start with full source audio.
Use **Clip → Source in** to start partway into a video or recording. An audio
clip ends at the source boundary even if you enter a longer duration.
Movie backgrounds loop. These single-track changes leave other tracks in place.
Waveforms show relative amplitude. Set each gain from 0 to 400% in Clip.
To snap an audio start to a cut, select the clip, seek within the desired
scene on the ruler and click **Align to current scene**. Alignment is a
one-time move. The last visual extends to cover longer captions or audio.
The speaker icon controls preview audio only.

**Built-in Local AI.** Open the **AI** tab to inspect your project's live
edit score (0–100 + grade), WPM, average cut length, loop-seam score,
power words, title ideas and hook tips. Click **Auto-Direct** to automatically
highlight power words, assign dynamic camera motion (`zoom_in`, `punch`,
`pan_left`, `pan_right`, `zoom_out`), apply smart-focus framing from image/video
saliency, snap cuts to detected audio beats, and enable voice polish and
FX auto-ducking. Everything runs locally on your computer with zero cloud calls
and can be undone in one step. You can also query a local Ollama server
(`127.0.0.1:11434` only) via **Local LLM**.

**Safe zones & loop seam.** Use the safe-zone button below the preview to
cycle through YouTube Shorts, TikTok and Instagram Reels UI overlays to estimate where buttons
or descriptions might cover captions. Toggle **Loop seam** to jump to the
last 1.5 seconds and preview how the ending wraps back to 0:00.

**Style the whole edit.** Choose a local font, size, text, outline and accent
colors, placement, caption mode (`Single`, 3-word `Highlight` or up to 6 words in `Phrase`), and `Pop`,
`Rise`, `Fade`, `Bounce`, `Karaoke`, `Blur`, `Flip` or `None`. Mark any selected word as a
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

## Director

Choose **File → Open Director example** to try Blue hour. This silent sample
has timed text, a hesitation and an unused sunrise clip. Open **Director**
in the toolbar or press Command+Shift+D on Mac, Ctrl+Shift+D on Windows.
If you have your own material, add a visual and timed captions first.
All automatic edits can be undone from the main window. Use **Remix Lab →
Keep cut** before experimenting if you also want a saved copy.

![Director with ranked clips, range preview and local feedback](studio-director.png)

### Find clips

1. In **Highlights**, set a maximum length and click **Find highlights**.
   Enter a topic to require all its words, in any order. For Blue hour,
   try five seconds and “sunrise”. Leave the field empty to scan everything.
2. Select a row or colored block. **Play range** auditions the current edit.
   **Go to edit** returns to that spot in the timeline. Scores reflect editing
   signals including timing, emphasis and sentence endings. Partial phrases
   can appear under tight time limits. Listen for missing context.
3. Use **More like this** or **Less** to adjust the order. The adjacent
   plus or minus value shows the effect. The last 64 examples are stored as
   numeric features in the app preferences, without words, filenames or audio.
   **Reset** clears the profile. No ratings go into a shared project.
4. Check several rows. **Save picks** adds individual versions in Remix Lab.
   **Assemble** edits the active timeline in chronological or ranked order.
   With no checkmarks these actions use the selected row. Save your project
   to retain versions. There is room for 12 alongside the active cut.

### Correct speech and choose takes

**Script → Sync written script** keeps the draft and retimes its captions.
With a Voice track it uses offline English recognition. With no Voice it uses
the existing timed words, including imported captions. At least 35% of the
longer sequence must match, with at most 2,000 words per sequence. Unmatched
words receive estimated times. Check fast passages and names. Scene timing
stays intact. **Transcribe voice** still replaces the script.

In **Clean up**, review English filler candidates, repeats or adjacent restarts.
Enter custom words or phrases separated by commas and press **Scan**.
**Cut selected** removes only checked intervals across all tracks. Caps,
punctuation and adjacent repeated takes are estimates. **Punctuate** uses
long pauses and sentence boundaries. **Replace all** corrects one recurring
word without changing its timing. Text changes rewrite the script from captions
and leave the original recording unchanged.

**Cutaways** looks for transcript words in the filenames of unused imported
visuals. A file like `sunrise.mp4` can illustrate “before sunrise”. Check
matches and press **Place cutaways**. The original video resumes at the
corresponding source time. Playback before applying shows your current cut.
Short scene edges can be absorbed into neighbors and transitions may shorten.

### Analyze sound

Add audio, then choose **Audio → Scan recording**. **Warnings** can locate
clipping risks, quiet tracks, overlapping narration, effects masking speech
and captions without nearby speech. **Levels** lists current and proposed gain.
**Match levels** targets active mono RMS of −18 dBFS for voice and −26 dBFS for
effects with headroom and a 400% gain cap. These are estimates before mastering.
Check the mix by ear, especially for stereo recordings. Scans support up to
40 minutes of combined source ranges.

**Accents** shows words with strong delivery. **Mark stressed words** adds
emphasis and preserves existing marks. **Pauses** shows the ranges that
**Trim safe gaps** removes across tracks. It checks internal quiet stretches
of at least 700 ms, preserves 180 ms on each side and excludes captions and
effects. Quiet speech can still be lost. The AI tab’s **Tighten** command
instead cuts all internal caption gaps down to 220 ms, including any
uncaptioned sound. Use Undo to compare.

### Plan, check and finish

**Chapters** segments the transcript using vocabulary and pauses. Copy chapter
times or keywords, save checked chapters as cuts, or choose **Save brief**
for a text file with titles, keywords, chapter labels and highlights.
**Checks** locates pacing and fast-reading warnings. Review the estimates
before sharing. These scores do not measure actual viewer behavior.

On the **AI** tab choose a direction before **Auto-Direct**. Balanced uses
a varied motion sequence. Kinetic adds punches, tilts and bouncing highlights.
Calm uses slower motion and blurred phrase entrances without beat snapping.
Explain uses phrase fades and emphasis-aware zooms. Existing explicit clip
motion and marked words are preserved. Under **Finish**, choose Amber,
Glacier, Noir, Matte or Vivid, and optionally enable the accent progress
bar. Clean masters keep the grade and omit the bar and captions.

## Remix Lab

Open **Remix Lab** from the top bar or use Command+Shift+R on Mac and
Ctrl+Shift+R on Windows. Start with timed captions. Review the timings by ear
first, especially for estimated speech. Each edit uses the selected word
boundaries and rebuilds the script from the resulting captions. Keep a version
first if you want to preserve a separate draft script.

![Remix Lab with a protected closing line](studio-remix.png)

### Make a new cut

1. Open **File → Open example**. In Remix Lab enter “Original” and click
   **Keep cut**. Click **Generate alternate openings**. Horizon has two
   phrases, so you get one alternate. **Edit copy** loads a version onto the
   main timeline. The saved copy stays intact.
2. In the original, click the second colored block to select “Light changes
   everything.” Set a 3-second target and click **Fit phrases**. The result
   runs 2.8 seconds, including some space around the words. Use Undo to
   return to the five-second timeline.
3. Try **Next** to search the transcript or drag across text. **Seek** goes to
   the first selected word. **Extract** keeps only the selection. **Remove**
   closes the gap, **Lead with** moves the selection to the beginning and
   **Teaser** copies it there. All four tracks follow. Originals stay on disk.
4. **Cut gaps** shortens internal gaps between captions to your chosen maximum.
   It removes media, including any uncaptioned speech, effects or music there.
   Listen before exporting. A short transition may shrink or become a hard cut.

Studio splits on sentence punctuation, longer pauses and word limits.
The planner favors varied vocabulary, questions and emphasized words.
The selected phrases are required. The other retained phrases keep their
order. The target is a maximum, and the fit is approximate. It considers
up to 300 phrases. This is a timing aid, so check the result for meaning.
If a cut would exceed a track limit, try a shorter excerpt first.

### Save and compare

**Keep cut** stores up to 12 named versions in the same project, alongside
your current timeline. **Forget** removes one. Both support Undo and Redo.
Use **File → Save** to write the whole set to disk. Keep all source files,
including those used only by versions. The combined file must fit within
4 MB. Projects from earlier versions open in v0.6.0. Keep a backup if
you also use an older editor, which may reject trims or discard versions.

Choose **1080p** or **4K** in the main toolbar. In Remix Lab, **Export all**
renders the current cut first, then every saved version, even if two are
identical. Each needs a visual. Select a parent directory on a local disk.
Studio creates a new review folder. Allow room for one MP4 per version, or
two with **Include caption-free masters**. Cancel stops the batch and removes
its incomplete output.

Open **index.html** locally in a browser that plays H.264. Click a word to
seek or type to filter the transcript. Pause during a word and switch cuts.
The page matches the word and its neighbors and seeks to the same fractional
position in that word. If there is no unique match it starts at the beginning.
Uncheck the option to always compare from the beginning. Type a note, click
**Add note**, then click it later to jump back to that version and time.
**Save notes (.txt)** before closing or reloading. No feedback is uploaded.

Share the whole folder, including the numbered subfolders. Each contains
a video, a cover and a sheet of up to 12 scene stills. Captioned cuts include
SRT, VTT and JSON. The top-level SHA256SUMS lists the generated files.
The folder contains your export and transcript. Check for private content
before sharing.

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
