# Project reference

A project is a UTF-8 TOML file. Put general settings before any table headers.
The path passed to `-o` is relative to your terminal's working directory.
Input paths resolve from the project file's directory. On Windows use forward
slashes or TOML literal strings such as `'C:\Media\voice.wav'`.

## Timeline

| General setting | Behavior |
| --- | --- |
| `captions` | Required path ending in .json, .srt or .vtt. |
| `backgrounds` | Required array of 1 to the number of scenes. Entries repeat in order, starting over at the beginning of each scene. |
| `template` | Optional TOML with only `[style]` and `[video]`. Project fields override individual template fields. |
| `max_words` | Integer from 1 to 200, default 8. Set it in both the project and `split` to reuse the same limit. |
| `duration` | Seconds, defaults to the final cue end. Increase to leave space for a tail. |
| `narration` | Optional path to a recording. Playback starts at zero. |
| `narration_gain` | Linear multiplier from 0 to 4, default 1. Requires narration. |
| `scene_motion` | Optional array of per-scene motions (`none`, `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `punch`, `breathe`, `tilt_up`, `tilt_down`). |
| `scene_focus` | Optional array of per-scene horizontal crop focus points from `0.0` (left) to `1.0` (right). |

Time starts at zero. Each word is visible from its start up to its end,
rounded to the nearest frame. ASS timestamps use a centisecond grid. Each
word must last at least one frame before rounding. Blank intervals stay
uncaptioned. The first background starts at zero. Subsequent scenes start
at their first word, leaving previous backgrounds visible through pauses.

Tokens are separated by whitespace. Labels ending in a period, question mark,
exclamation mark or their full-width equivalents start a new scene at the
next word. A gap of 650 ms or the word budget also ends a scene.
The splitter may break at abbreviations. For languages without spaces,
provide each desired display unit as its own timed cue. A subtitle cue boundary
alone does not force a cut. `shortskit check project.toml` prints the actual cuts.

## Backgrounds and audio

Use static PNG, JPEG or WebP images and MP4, M4V, MOV, MKV or WebM video.
Choose square-pixel SDR footage. The renderer takes the first ordinary video
stream and ignores its audio. Clips start at zero, scale to cover the frame
and loop as needed. Rotation and available codecs depend on the FFmpeg build.

Audio inputs may be WAV, MP3, FLAC, M4A, OGG, AAC or audio in a supported
video container. The first audio stream is used. Reuse a sound by adding
one entry per occurrence.

```toml
[[effects]]
path = "paper.wav"
scene = 2
gain = 0.3

[[effects]]
path = "paper.wav"
at = 3.75
```

Choose exactly one of `scene` (1-based, locked to the rounded cut) and `at`
(absolute seconds). Gain uses the narration range and default. Narration
should cover all captions and fit the project, allowing 80 ms of encoder
padding. Effects must fit, with 20 ms tolerance. The stereo mix uses
48 kHz, peak limiting and 192 kb/s AAC. The mix is padded or trimmed to
the project duration. Leave intentional silences in the source recording.
No audio inputs produce a silent video without an audio stream.

## Style and video defaults

```toml
[style]
font = "Arial"
size = 112
color = "#FFFFFF"
outline_color = "#101322"
accent_color = "#FFE780"
outline = 5
position = "lower"
animation = "pop"
caption_mode = "single"

[video]
fps = 30
crf = 18
transition = "cut"
fade_ms = 120
motion = "none"
ducking = false
voice_polish = false
```

- Use an installed font family. libass may substitute a font or glyph.
  Size is 20–240 in 1080 × 1920 script units. Longer tokens shrink using a
  width estimate. Inspect wide fonts and non-Latin glyphs visually. Colors
  use six hexadecimal RGB digits. Outline thickness is 0–16.
- Position is `upper`, `center` or `lower` (centered at y = 400, 960 or 1380).
  Animation is `pop`, `rise`, `fade`, `bounce`, `karaoke`, `blur`, `flip` or `none`.
  `caption_mode` is `single` (one word at a time) or `highlight` (3-word
  rolling context window with active word highlighted in `accent_color`).
  Choose `phrase` to group up to six words on one or two balanced lines.
  Groups break at scene changes, long pauses and sentence endings.
  Power words (`emphasis = true` in JSON or `*word*` in `split`) scale up
  in single-word mode and can use `accent_color`. One- and two-frame words skip fade/bounce for
  visibility. Braces and backslashes render as full-width characters.
- `motion` sets default camera motion per scene (`none`, `zoom_in`, `zoom_out`,
  `pan_left`, `pan_right`, `punch`, `breathe`, `tilt_up`, `tilt_down`). `scene_motion` and `scene_focus` override
  individual scenes.
- Set `look` to `none` (default), `amber`, `glacier`, `noir`, `matte` or
  `vivid`. Set `progress = true` to draw a bottom bar in the accent color.
  Both settings belong to `[video]` and also work in style templates.
- Set `ducking = true` to sidechain-duck effects under narration, and
  `voice_polish = true` to apply an 80 Hz high-pass filter and gentle vocal
  compression to narration.
- Use integer `fps` from 12 to 60, and integer `crf` from 0 to 35. Lower CRF
  usually produces larger files. The encoder uses libx264, yuv420p and fast start.
- Use `cut` or `dip`. The latter fades the background through black around the
  boundary without changing the timeline. Each half uses `fade_ms` (20–1000)
  and must span at least one frame. Allow two fades per scene.

## Caption files

Use UTF-8, optionally with a BOM. Separate SRT and VTT blocks with a blank line.
SRT uses `HH:MM:SS,mmm`. VTT starts with `WEBVTT` and a blank line, and uses
`HH:MM:SS.mmm` or `MM:SS.mmm`. Input is normalized to plain text, including
HTML entity decoding and whitespace collapse. Encode literal angle brackets
as `&lt;` and `&gt;`. Use JSON for literal strings that resemble markup.

JSON accepts an array or an object containing a `words` or `cues` array.
Each row has numeric `start` and `end` in seconds, plus a string `text`
or `word`. Export writes an array with `text`. Cues must be in chronological
order without overlap. Times round to milliseconds and must fit in 24 hours.
The text file limit is 4 MB. Conversion accepts up to 100,000 cues, and
word expansion up to 100,000 words. Rendering supports up to 10,000 words,
100 scenes and 64 effects. Long jobs can hit OS file, memory or command-line
limits first. Split large projects into shorter cuts.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Missing `ass` or `libx264` | Select a full FFmpeg build on PATH and run `shortskit doctor` again. |
| A word is shorter than a frame | Correct its timestamps, increase fps or give the phrase more time. |
| Narration duration mismatch | Check that timestamps are in seconds and include the same lead-in. Set `duration` to include trailing audio. |
| Missing glyph or text near the edge | Install the intended font, shorten a token or lower `size`. |
| File exists or link creation failed | Use a fresh path on a local volume with hard-link support. Use `--force` only for an output you intend to replace. |
| FFmpeg fails after a successful check | Inspect the reported decoder message. Metadata checks cannot detect every corrupt frame. Try decoding the original asset separately. |
