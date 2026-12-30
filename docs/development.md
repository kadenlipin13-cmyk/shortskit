# Developer guide

Start with [CONTRIBUTING.md](../CONTRIBUTING.md) for setup. The command-line
interface and [file formats](projects.md) are the public contract for the CLI.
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
   and scale chain. Concatenated video runs through libass once when captions are present. Audio is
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
before tagging.

## Desktop development

Use Python 3.11 with the media tools on PATH. From the repository root
in an activated virtual environment, run the following commands.

```sh
python -m pip install -e ".[studio,dev]" pyinstaller==6.22.3
shortskit-studio
python packaging/freeze.py
```

The last command targets the native desktop OS. On an Apple silicon or Intel Mac, run
`bash packaging/macos.sh "$TMPDIR"` to create, mount and copy the DMG.
Use a fresh destination if Studio already exists there. On x64 Windows,
compile `packaging/windows.iss` with Inno Setup 6 and install the resulting
EXE. The workflow shows the noninteractive install command.
Run `python packaging/verify.py "/path/to/installed/executable"` against
the .exe or the binary inside Contents/MacOS. The test downloads the
[CMU PocketSphinx test utterance](https://github.com/cmusphinx/pocketsphinx/blob/f20ff1b7a5db64c5e892a798479e20df86e79a35/test/data/goforward.raw)
and verifies its digest before use. Normal editor operation is offline.

The optional studio package keeps Qt imports separate from the CLI.
`model.Edit` validates a timeline and compiles it to a ShortsKit Project.
A 220 ms single-shot timer coalesces preview edits. The editor cancels
obsolete encoders and checks revision numbers before displaying a result.
Qt workers handle media analysis, speech decoding and both render paths.
The CLI and editing model have a coverage threshold. Qt integration and
speech are exercised separately by `studio/smoke.py` in the installed apps.
These checks use offscreen Qt widgets, actual media playback, mouse and
drop events, speech recognition and both export sizes. Also check native
dialogs, OS prompts and sound manually before distributing signed builds.

CI tests the CLI on Linux, Windows and macOS, then installs and exercises
Studio on Windows and macOS. Routine pull requests and main builds use
macOS 15 Intel. For an Apple silicon build, run **Test ShortsKit** manually
on the same commit with **apple_silicon** selected. The two paths run the
same tests. Intel CI uses the checksum-pinned FFmpeg 6.1.1 binaries from
[eugeneware/ffmpeg-static](https://github.com/eugeneware/ffmpeg-static/releases/tag/b6.1.1)
for the test fixtures only. Apple silicon CI uses Homebrew. No FFmpeg
executables are bundled in the app. Each DMG is labeled for its native architecture, checked with
lipo, mounted and tested. An Intel result does not verify an arm64 binary.

Before releasing, verify each installer on its target architecture. If a
hosted runner cannot be allocated, build and run the same installation
checks on a Mac of that architecture at the release commit. Record the
runner issue and the local results. Verify the wheel and source archive
in fresh environments before tagging and publishing.

## Example assets

The original moonlit PNG and moving sunrise MP4 were created for this
repository from procedural gradients, disks and layered ridge lines.
The sunrise uses a small looping zoom. Both are silent and included under
the repository MIT license, along with the example captions and the frame
strip extracted from the rendered video. Desktop builds include Qt playback libraries. The render executables and fonts are external.
The source distribution includes examples. The wheel contains the CLI and
library, so keep a checkout for examples.

## Remix Lab internals

- `studio.cuts.splice` accepts ordered, half-open millisecond intervals.
  Consecutive ranges coalesce. Video cuts retain source offsets on looping
  movie backgrounds. The audio graph trims after resampling at 48 kHz.
  Sub-frame caption fragments drop out. Sub-frame scene edges merge into
  neighboring scenes. Each retained range needs at least one video frame.
- `studio.remix.fit` ranks phrases with a bounded knapsack search. It reserves
  locked phrases first and tracks exact cost within 50 ms buckets. New edits
  are validated against the same constraints as manual cuts.
- `load_project` and `save_project` in that module preserve the active Edit
  and the version map. Use these when round-tripping a complete project.
  `Edit.load` reads only the active cut. Studio treats snapshots as immutable
  and replaces the map on each change.
- `studio.delivery.deliver` accepts named edits, a new output directory,
  a progress callback and a threading.Event for cancellation. The generated
  HTML uses escaped JSON and DOM text nodes. To exercise the browser, export
  the remix example, pause on “changes” in cut 1 around 0.8 s, add a note,
  and switch to cut 2. Check for “changes” near 3 s. Click the note to return.

## Director internals

`studio.story.analyze` works on timed words. TF-IDF and cosine similarity
help detect topic changes. A bounded candidate search scores completeness,
density, duration, questions and emphasis, then removes overlaps and near
duplicates. `studio.editorial.rank` applies Gaussian kernel regression to
seven normalized structural features of rated excerpts. With no ratings it
returns the base order. This is a local preference model with no remote
training step or prediction of social metrics.

`studio.editorial.align_script` uses ordered token matches and projects
estimated replacements onto a frame-feasible timeline. `studio.broll`
weights matches against media filenames and trims the source visuals
around insertions. `studio.sound` reads bounded mono PCM, computes 20 ms
levels and rejects stale analysis before applying changes. The Qt
controller runs audio analysis in a worker.

Use `shortskit ai scout examples/studio/director.shortskit --seconds 5 --json`
to inspect millisecond ranges. Add `--query sunrise` to filter, `--audio`
for projects with recorded tracks, or `--picks new.shortskit` to save the
current edit and new versions without overwriting an existing project.
The CLI does not read Studio's private rating history.

## Studio editing modules

The timeline uses integer milliseconds. Selection actions in `trimming.py`
edit one lane. `navigation.range_edit` delegates synchronized operations to
`cuts.splice`. Each cut stores optional markers as an increasing list of
`{"ms": 1000, "label": "Intro"}` objects. A retained half-open interval
moves all its markers by the same offset, even when repeated.

`transcript.preview` returns a checked revision containing the candidate
and the before-to-after row mapping. `coach.analyze` turns the original
timed words into a report. The UI keeps these results separate from the
current cut until the user commits or creates a version.

Install both extras with `python -m pip install -e ".[dev,studio]"` on
Python 3.11 to run the optional Qt tests against repository examples. The
desktop installer jobs also drive the frozen application using the pinned
PocketSphinx utterance. The full editor test exercises the command search,
markers, range playback, scene split, transcript preview, coaching, audio
analysis and MP4 render pipeline.
