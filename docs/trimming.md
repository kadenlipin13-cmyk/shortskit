# Timeline editing

Choose a clip and use **Edit** on the timeline. Right-clicking another
clip opens its own menu and preserves the playhead position. Most actions
are also searchable via **Find**. Each edit is a single Undo step and leaves
the original media untouched.

## Make a cut

1. Open **File → Open example**. Click the ruler about a second into the
   first scene, then right-click the scene and choose **Split at playhead**.
   The new right half is selected.
2. Import another picture, select it in Media, then right-click the new
   half and choose **Replace with selected media**. This keeps the timing,
   motion and focus, and starts the replacement at its beginning.
3. Undo the replacement. Right-click the left half and choose **Join with
   next clip** to restore a single scene.

Splitting a movie or sound advances the right half's source time. A visual
split creates a scene boundary, so motion and transitions restart there.
Choose Cut if a dip would make either side too short. Join requires the
next clip in track order to meet the first clip at its end, with matching
settings, file and continuous source timing. For a still image, both
source times are zero.

## Keyboard and mouse

Click a clip to give the timeline keyboard focus. On a Mac, use Command
for Ctrl and Option for Alt. Use **Find** to see shortcuts in native notation.

| Action | Control |
| --- | --- |
| Split a scene or sound inside its visible interval | Ctrl+B |
| Duplicate a scene or sound immediately after itself | Ctrl+D |
| Trim the start or end of the selection to the playhead | Alt+[ or Alt+] |
| Move a scene one slot, or nudge sound or a caption by one frame | Alt+Left or Alt+Right |
| Slip a movie or sound one frame earlier or later in its source | Alt+Shift+Left or Alt+Shift+Right |
| Set one sound clip’s gain to zero | Ctrl+Shift+M |
| Zoom to the selected clip | Z or double-click a clip |
| Pan a zoomed timeline | Scroll or drag with the middle mouse button |
| Zoom around the pointer | Ctrl+wheel |
| Ignore drag snapping temporarily | Hold Alt while dragging |

Hover to see clip timing, plus source time and gain on sound clips. Drag
a right edge to resize. If the edge is too small to grab, zoom in first.
Dragging audio or a word snaps either end to nearby clip edges, markers
and detected beats. Right-edge resizing can snap too. A solid guide
shows the active target. **Edit → Snap while dragging** toggles this aid.
A whole scene dragged on Scenes changes slots.

## Keep the timing you want

- **Move start to playhead** places a sound clip or caption at the cursor
  without changing its length. Caption edits must respect neighboring words.
- **Trim start** keeps the portion after the playhead and **Trim end**
  keeps the portion before it. Sound clips and words stay at their original
  retained times. Scenes have no gaps, so trimming a scene shifts following
  scenes earlier while captions and sound stay in place. Studio extends
  the last scene to cover audio and captions. Shorten those tracks first
  if they would prevent a final trim.
- **Slip** changes the source in-point and keeps the full timeline interval.
  Video can loop. Audio needs enough remaining source material. Frame
  movements use the project frame rate and round to milliseconds.
- **Duplicate** adds another scene in sequence. Duplicating sound leaves
  later audio at its current time, which may mix with the new copy.
- **Copy scene audio to Voice** adds the movie's audio from its source
  in-point, aligned with that scene. The copy stops at the earlier of
  the scene end or the recording end. It does not repeat looped audio.
- **Move to Effects** or **Move to Voice** changes a sound clip's track,
  retaining its gain, timing and offset. **Set clip gain to 100%** restores
  unity gain. Use Undo to restore a previous custom level.
- **Replace with selected media** also works for sound. Choose one analyzed
  source with enough audio to fill the original duration.

For edits that move the entire mix together, use the timeline's **Range**
menu. The clip actions above operate on a single selection.
