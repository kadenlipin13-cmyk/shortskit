# Changelog

## 0.6.0 — Story coach and timeline editing

- Build time-limited storyboards, try different openings, inspect pacing,
  track question follow-ups and copy post text from timed words.
- Review transcript edits before applying glossary changes, replacements,
  span rewrites, emphasis or retiming.
- Split, join, replace, slip, duplicate and snap media. Preserve the full
  displayed length of a final scene when reordering it.
- Search commands, filter and multi-select media, change playback speed,
  mark and edit ranges, and recover interrupted work.
- Save markers with each version and carry them through synchronized cuts.
  Earlier editors can drop this metadata. The CLI remains compatible.

[Release notes and 50 changes](docs/release-0.6.0.md)

## 0.5.0 — Director

- Find non-overlapping highlights, search by topic, audition ranges, rerank
  using local preferences, assemble a cut or save a batch of versions.
- Align a written script, flag fillers and retakes, replace recurring terms,
  add punctuation and insert filename-matched visual cutaways.
- Measure voice and effects, check speech timing, match gains, trim quiet
  gaps and emphasize words from the recording.
- Extract keywords and chapters, write a brief, and inspect timed checks.
- Added four direction modes, five color grades, phrase captions, Blur and
  Flip entrances, vertical tilt and breathe motion, three presets and a
  progress bar. Clean masters omit the bar.
- Tighten keeps all tracks together. Auto-Direct preserves marked words and
  respects dip lengths. Local Ollama requests block redirects and proxies.
- Added the Blue hour example, `shortskit ai scout` and installer tests.

## 0.4.0 — Remix Lab

- Added transcript selections, synced extraction, removal, new openings,
  teasers, caption gap cuts and a time budget with protected phrases.
- Added non-destructive source in-points, audio trimming and source-aware
  speech decoding, waveform display and beat markers.
- Added up to 12 named versions per project and undoable alternate openings.
- Added offline batch delivery in Studio and via `shortskit deliver`. Review
  cuts at matching words, collect time-stamped notes and export clean masters,
  captions, covers, scene sheets and checksums.

## 0.3.0 — Built-In Local AI Director & Kinetic Editing

- Added a standalone, zero-dependency, 100% local AI engine (`shortskit.ai`)
  that runs offline with no API keys or cloud uploads:
  - Retention & pacing scoring (0–100 + grade), hook diagnostics, weak-outro
    loop-seam detection, and per-scene timeline retention heatmap.
  - NLP power-word classifier, local title ideas, and hook-tightening tips.
  - Local audio AI: adaptive voice-activity/dead-air detection and rhythmic
    beat/onset detection for automatic beat-synced cuts.
  - Local vision AI: per-scene visual saliency smart-focus framing (horizontal
    subject center tracking for 9:16 crops).
  - One-click **Auto-Direct** (fully undoable) and optional strictly-local
    Ollama bridge (restricted to `localhost` / `127.0.0.1` / `::1`).
- Added `shortskit ai analyze`, `shortskit ai direct`, and `shortskit ai beats`
  CLI commands.
- Added kinetic caption features: **Bounce** and **Karaoke** animations,
  3-word rolling **Highlight** caption mode, per-word **Power word** emphasis,
  inline `*word*` emphasis syntax in `split`, and customizable `accent_color`.
- Added per-scene camera motion (`zoom_in`, `zoom_out`, `pan_left`, `pan_right`,
  `punch`) and smart `scene_focus` framing in the FFmpeg renderer.
- Added **Auto-duck FX** (`sidechaincompress`) and **Voice clarity polish**
  (`highpass` + `acompressor`) audio mixing options.
- Added Shorts/TikTok/Reels **Safe-Zone overlays**, **Loop Seam Preview**
  (last 1.5s wrapping seamlessly to 0:00), beat tick markers, and **Pulse** /
  **Cinema** presets in ShortsKit Studio.

## 0.2.0 — ShortsKit Studio

- Added an optional desktop editor with four tracks, preview playback, undo,
  redo, local projects, reusable styles, and two interface themes.
- Added offline English transcription, editable word timing, waveform display,
  audio alignment and script-driven scene generation.
- Extended the shared renderer to support caption-free scenes, cancellable
  previews and vertical 4K. The CLI retains its 1080 × 1920 default.
- Added macOS arm64 disk image and Windows x64 installer recipes, installed
  application tests and the [Studio guide](docs/studio.md).

## 0.1.0 — First stable release

- Added the pip-installable CLI with script segmentation, caption conversion,
  project checks, FFmpeg diagnostics and vertical MP4 rendering.
- Added SRT, WebVTT and JSON interchange, word animations, template overrides,
  looping backgrounds, cuts and dips through black.
- Added narration and effect mixing with scene and timestamp scheduling.
- Added timing validation, output verification, atomic publication and two
  runnable example projects with original media.
- Added automated tests, a cross-platform GitHub Actions workflow and
  contributor documentation.
