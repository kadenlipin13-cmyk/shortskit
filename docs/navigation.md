# Find your way around Studio

Click **Find** or press **Command+K** on Mac or **Ctrl+K** on Windows.
Try typing `split`, `beat`, `time` or `range`. Use the arrow keys and Return to
run a command. Escape closes search. The list doubles as a shortcut reference.

## Review a passage

1. Choose **File → Open Director example**. Click the ruler near the first word.
2. Press **I** to set In, jump forward with **.** and press **O** to set Out.
   The colored strip shows the range. Its duration appears next to **Move**.
   Alternatively select any clip and press **X** to use its exact boundaries.
3. Use **Shift+Space** to preview once or **Shift+L** to loop. Pause to stop.
   Choose a playback speed from 0.5× to 2× above the preview. Speed affects
   review only. The player's stop time can vary slightly with decoding.
4. **Range → Save range as version** keeps the selection in Remix Lab.
   **Keep only range**, **Ripple delete range** and **Repeat range** edit
   the current timeline. Each action uses all four tracks, including any
   uncaptioned audio. Undo restores the previous edit.
5. Use **Alt+X** to clear In and Out. They are temporary review controls.

Range cuts take the time from In up to, but excluding, Out. They can shorten
transitions, drop sub-frame captions and reconstruct the script from retained
words. Save a separate draft before editing if the script has other text.

## Shortcuts

Click the timeline to focus it first. Text fields keep their typing behavior.
On Mac, substitute Command for Ctrl and Option for Alt.

| Key | What happens |
| --- | --- |
| Ctrl+G | Jump to seconds or a time like `01:02.350`. Use `+2.5` or `-1` to jump relative to now. |
| Left / Right | Step by one project frame |
| Shift+Left / Right | Move by one second |
| Up / Down | Go to the previous or next scene |
| Home / End | Jump to the start or end |
| Comma / Period | Jump to the previous or next caption and select it |
| B / G | Find the next detected audio beat or the next caption gap of at least half a second |
| C / Z / 0 | Center the playhead, zoom to a clip or fit the full cut |
| = / - | Zoom in or out |
| Space / V | Play or pause, or mute the preview |
| F | Hide both side panels for a larger preview, or restore them |
| Shift+H / Shift+T | Toggle the inspector or timeline |
| 1 through 6 | Open Media, Script, AI, Captions, Clip or Finish |
| Ctrl+I / Ctrl+F | Import files or focus media search |

## Leave notes on a cut

Press **M** to drop a marker while playing. Use **Shift+M** to name a marker
at the playhead. Select a marker from **Markers** or press **[** and **]** to
jump between markers. At the marker, Shift+M renames it and Alt+M removes
it. Use **Copy marker timestamps** to paste a timecoded list into your notes.

Each saved cut holds up to 500 markers. Ordinary clip edits keep them at
absolute times, so a marker beyond a shortened timeline can become inactive.
Range and montage edits carry the markers inside the retained spans with
them. Earlier Studio versions can discard markers when saving a new file.

## Organize files

Search by parts of a filename, filter by type or use on the active timeline,
then sort by import order, name or length. Multi-select with Shift or
Ctrl/Command. Drag the selection to a track or press **Scene**, **Voice** or
**FX** to add files in their displayed order. Each file must fit the target
track. The bin's trash icon removes all unused entries from the active cut,
including hidden ones. It keeps the source files and other versions intact.
Undo restores the entries.

## Pick up where you left off

**File → Open recent** remembers up to ten local project paths. **Clear
history** removes this list. Studio also writes a local recovery project
after about 2.5 seconds of inactivity on an unsaved edit. It includes your
script, captions, media paths and saved versions. Keep the originals on disk.
The same 4 MB limit as normal projects applies. Saving, discarding or undoing
to the saved state clears the current recovery file.

After an interruption, use **File → Recover unsaved cut** and pick the
timestamp. The recovered copy opens without a destination so you can save
it separately. Older recovery files stay in the Recovery folder under
Studio's local app data. Remove them manually when no longer needed.
Recovery supplements regular saves. Changes just before a crash may be lost.
