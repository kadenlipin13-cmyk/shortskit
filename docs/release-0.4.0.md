## ShortsKit Studio v0.4.0 · Remix Lab

Create alternate openings from the same take, fit a story around a line you
want to keep, then send all your cuts out for review in one offline folder.

![Remix Lab](https://raw.githubusercontent.com/kadenlipin13-cmyk/shortskit/v0.4.0/docs/studio-remix.png)

### Try it

Open **File → Open example → Remix Lab**. Name and keep the original.
Select “Light changes everything.” Set a three-second budget and press
**Fit phrases**. Use **Export all** to compare both cuts in your browser.

- Extract, remove, move or repeat words with synchronized picture, voice,
  captions and effects. Shorten pauses or trim individual source clips.
- Generate up to three alternate openings. Keep up to 12 saved versions
  alongside the working timeline. Undo and redo version changes.
- Match a word across different cuts, search transcripts and save timed
  feedback to a text file. Export optional clean masters, caption sidecars,
  cover art, contact sheets and SHA-256 checksums.
- Existing local transcription, caption styling, motion, audio tools,
  templates, 1080p and 4K rendering, Python library and CLI remain available.

### Install

Download the **macOS-arm64.dmg** for Apple silicon and drag Studio into
Applications, or run the **Windows-x64.exe** installer on Windows. The Mac
app is ad hoc signed and unnotarized. Windows Setup is unsigned. Check
SHA256SUMS.txt. Install FFmpeg 6.1+ with ffprobe, libass, libx264 and AAC.
Use **File → Media setup** to locate the binaries if needed.

For the CLI on Python 3.11+, install the wheel in a virtual environment
with `python -m pip install shortskit-0.4.0-py3-none-any.whl`. Run
`shortskit doctor` and `shortskit deliver --help`. The .tar.gz includes
examples and source. Existing projects open in v0.4.0. Save a separate
copy before using versions or trims if you still need v0.3.0.

[Studio guide](https://github.com/kadenlipin13-cmyk/shortskit/blob/v0.4.0/docs/studio.md) ·
[Source and CLI](https://github.com/kadenlipin13-cmyk/shortskit/tree/v0.4.0)
