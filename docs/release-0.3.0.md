## ShortsKit Studio v0.3.0

Edit vertical videos on your desktop, direct them with built-in 100% offline AI,
or automate batches with the Python CLI. No account, API key or subscription is
required.

![ShortsKit Studio editing Horizon](https://raw.githubusercontent.com/kadenlipin13-cmyk/shortskit/v0.3.0/docs/studio-dark.png)

### Install

1. Download the **ShortsKit-Studio-0.3.0-macOS-arm64.dmg** for an Apple silicon
   Mac and drag Studio to Applications, or run
   **ShortsKit-Studio-0.3.0-Windows-x64.exe** on Windows.
2. Install full **FFmpeg 6.1+** with ffprobe, libass, libx264 and AAC.
   Use `brew install ffmpeg-full` on a Homebrew Mac or extract a full
   [Windows build](https://ffmpeg.org/download.html).
3. Launch Studio. Select the tools' bin folder under **File → Media setup**
   if prompted. Play the silent Horizon example or create a new project.

The Mac app is ad hoc signed and unnotarized. Windows Setup is unsigned.
Check `SHA256SUMS.txt` and review any OS prompts before opening.
[Read the installation and editing guide](https://github.com/kadenlipin13-cmyk/shortskit/blob/v0.3.0/docs/studio.md).

### What's new in v0.3.0

- **Built-in 100% Local AI Director (`shortskit.ai`):** Zero-dependency, offline
  AI scoring for retention (0–100 + grade), pacing (WPM & cut rhythm), hook
  strength, weak-outro loop seams, and a per-scene **Timeline Retention
  Heatmap**.
- **NLP Power Words, Audio AI & Vision AI:** Highlights high-impact words with
  spacing, generates local title ideas and hook tips, detects dead air and
  audio beats for **beat-synced cuts** and timeline beat markers, and computes
  horizontal visual-saliency **smart-focus framing** for 9:16 crops.
- **One-Click Auto-Direct & Optional Local LLM:** Applies power words, camera
  motion, smart focus, beat snapping, voice polish, and FX auto-ducking in one
  undoable step. Optional Ollama integration strictly restricts requests to
  `127.0.0.1` / `localhost` / `::1`.
- **New `shortskit ai` CLI Commands:** `shortskit ai analyze`,
  `shortskit ai direct`, and `shortskit ai beats`.
- **Kinetic Captions:** **Bounce** and **Karaoke** animations, 3-word rolling
  **Highlight** mode, customizable `accent_color`, per-word **Power word**
  emphasis, and inline `*word*` syntax in `split`.
- **Camera Motion & Audio Polish:** Per-scene `zoom_in`, `zoom_out`, `pan_left`,
  `pan_right`, and `punch` motion; **Auto-duck FX** (`sidechaincompress`); and
  **Voice clarity polish** (`highpass` + `acompressor`).
- **Creator Preview Tools & Presets:** Toggleable **YouTube Shorts / TikTok /
  Instagram Reels safe-zone overlays**, **Loop Seam Preview** (last 1.5 s
  wrapping back to 0:00), and new **Pulse** and **Cinema** presets.
- **macOS Path Fix:** Resolved symlinks before computing relative asset paths in
  `.shortskit` project save/load (fixing projects saved inside symlinked folders
  such as `/var/folders`).

![Light theme and speech waveform](https://raw.githubusercontent.com/kadenlipin13-cmyk/shortskit/v0.3.0/docs/studio-light.png)

### CLI and source

With Python 3.11+ and FFmpeg on PATH, download the wheel and run
`python -m pip install shortskit-0.3.0-py3-none-any.whl` followed by
`shortskit doctor`. The source distribution includes examples, tests,
documentation and desktop packaging recipes.

### Verification

All 5 GitHub Actions matrix checks passed across Ubuntu 24.04 (Python 3.11 &
3.14), Windows x64 (Python 3.11 & 3.14 + EXE installer smoke test), and Apple
silicon macOS (Python 3.11 & 3.14 + DMG installer smoke test), with 136 tests
passing and >90% code coverage.
