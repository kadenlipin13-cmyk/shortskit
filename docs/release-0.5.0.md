## ShortsKit Studio v0.5.0 · Director

Start with a recording, find the moments worth keeping and audition them before
you cut. Director works on your computer. The built-in tools require no account,
cloud inference service, subscription or API key.

![Studio Director with two highlights checked](https://raw.githubusercontent.com/kadenlipin13-cmyk/shortskit/v0.5.0/docs/studio-director.png)

### Choose your installer

| Computer | Download | Install |
| --- | --- | --- |
| Apple silicon Mac | [Apple silicon DMG](https://github.com/kadenlipin13-cmyk/shortskit/releases/download/v0.5.0/ShortsKit-Studio-0.5.0-macOS-arm64.dmg) | Drag Studio to Applications. |
| Intel Mac | [Intel DMG](https://github.com/kadenlipin13-cmyk/shortskit/releases/download/v0.5.0/ShortsKit-Studio-0.5.0-macOS-x86_64.dmg) | Drag Studio to Applications. |
| Windows x64 | [Windows Setup](https://github.com/kadenlipin13-cmyk/shortskit/releases/download/v0.5.0/ShortsKit-Studio-0.5.0-Windows-x64.exe) | Run Setup and open Studio from Start. |

The Mac apps are ad hoc signed and unnotarized. Windows Setup is unsigned.
Verify downloads against SHA256SUMS.txt. Install FFmpeg 6.1+ with ffprobe,
libass, libx264, AAC, curves and eq. Use **File → Media setup** if prompted.

### Try the new tools

Choose **File → Open Director example**. Open **Director**, set the maximum
clip length to five seconds and click **Find highlights**. Listen to your own
recordings or use this silent Blue hour sample to try the controls.

- **Highlights** finds non-overlapping excerpts and explains its ranking.
  Search by topic, play a range, rate a clip, save picks as versions or build
  a montage in chronological or ranked order.
- **Clean up** finds fillers, retakes, repetitions and custom phrases.
  Check the ranges before cutting. Correct recurring words, add punctuation
  and match a written script to speech or existing captions.
- **Cutaways** matches unused visuals by filename, inserts the picture and
  resumes the original video in sync.
- **Audio** flags potential clipping, low levels, narration overlap, masking
  and caption gaps. Match clip levels, trim internal pauses or accent
  words using the voice recording.
- **Chapters and Checks** extract keywords, create a timestamped outline,
  export a text brief and link pacing or readability warnings to the timeline.
- **Auto-Direct** offers Balanced, Kinetic, Calm and Explain. The new Finish
  panel adds five color grades and an optional progress bar. Try Phrase
  captions, Blur and Flip animation, three new camera moves, and Ember,
  Frost or Ink templates.

Ratings remain in local app preferences. Edit scores and voice measurements
are estimates. Review cuts and script timings before exporting. Keep a copy
of your project if you also use v0.4.0. Earlier editors may reject new settings.

### Developers

Install the Python 3.11+ wheel in a virtual environment with
`python -m pip install shortskit-0.5.0-py3-none-any.whl`. Run `shortskit doctor`
and `shortskit ai scout --help`. The source distribution includes examples
and tests. The CLI still has no third-party Python runtime dependencies.

[Studio guide](https://github.com/kadenlipin13-cmyk/shortskit/blob/v0.5.0/docs/studio.md) ·
[CLI and source](https://github.com/kadenlipin13-cmyk/shortskit/tree/v0.5.0) ·
[Changelog](https://github.com/kadenlipin13-cmyk/shortskit/blob/v0.5.0/CHANGELOG.md)
