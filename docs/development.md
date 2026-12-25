# Developer guide

Start with [CONTRIBUTING.md](../CONTRIBUTING.md) for setup. The command-line
interface and [file formats](projects.md) are the public contract for 0.1.
The Python modules are internal and may evolve.

## How a render works

1. `cli.py` parses options and dispatches commands. Success returns 0. Usage,
   validation, I/O and render errors return 2. An interrupted render returns 130.
2. `captions.py` decodes plain text into ordered, non-overlapping `Cue`
   intervals. Internal times use integer milliseconds. `words` partitions
   each phrase by absolute boundaries so the final word ends exactly on time.
   `scenes` works on that word timeline.
3. `project.py` validates TOML, merges template fields and resolves assets.
   The project rounds absolute cuts once per boundary. A scene effect follows
   that frame. A fixed-time effect remains on the millisecond clock.
4. `media.py` checks capabilities, probes each distinct input per media type
   and checks stream durations. Probes time out after 30 seconds.
5. `subtitles.py` generates ASS events with script coordinates, a style and
   per-word override tags. Caption text is kept out of filter expressions.
6. `render.py` builds a single FFmpeg graph. Each scene has a decoder, trim
   and scale chain. Concatenated video runs through libass once. Audio is
   resampled, delayed, mixed, limited and trimmed separately. The encoder
   timeout is the larger of three minutes and 100 times project duration.
7. `files.py` stages output on the destination volume. After verifying stream
   properties, duration and exact video frame count, publish with a hard link
   for a new output or atomic replacement for `--force`.

## Extending the pipeline

For an animation, extend the style allowlist and the tag mapping in
`subtitles.ass`. Include a short-word case and a test that checks the rendered
pixel band. Keep frame rounding in sync with scene boundaries. For a new media
format, specify its demuxer, probe actual fixtures, and verify the loop or
audio behavior. Never interpolate paths, captions or arbitrary TOML into the
filter graph. Review changes against [SECURITY.md](../SECURITY.md).

## Verification

```sh
python -m ruff check .
python -m ruff format --check .
python -m pytest -q --cov=shortskit --cov-report=term-missing
python -m pip check
python -m build
```

The integration suite uses FFmpeg and ffprobe on PATH. Set
`SHORTSKIT_REQUIRE_FFMPEG=1` to fail on missing executables. Without that
variable, environments missing either program skip media tests. The WebP
fixture also needs a WebP encoder. CI installs FFmpeg on Linux, Windows and macOS, then runs
`shortskit doctor` before testing. The suite checks caption pixels
and gaps in a decoded render, dimensions and duration, silent PCM fixtures
through the AAC mixer, error paths, and output preservation.

For a release, install the built wheel in a fresh environment outside the
checkout. Run `shortskit --version`, `shortskit doctor` and both example
renders. Inspect the first and final frames, caption changes, crop, gap and
cut at 2.30 seconds. For audio, supply an original or licensed clip with a
clear onset, place it at a scene boundary, then check the decoded waveform
against that frame. Review dependencies, test results and the changelog
before tagging. For v0.1.0, a one-time GitHub Actions job publishes the wheel and source
distribution only after the test matrix passes on the first update to
`main` from the repository's initial commit. Later pushes do not publish
releases.

## Example assets

The original moonlit PNG and moving sunrise MP4 were created for this
repository from procedural gradients, disks and layered ridge lines.
The sunrise uses a small looping zoom. Both are silent and included under
the repository MIT license, along with the example captions and the frame
strip extracted from the rendered video. No font or FFmpeg binary is bundled.
The source distribution includes examples. The wheel contains the CLI and
library, so keep a checkout for examples.
