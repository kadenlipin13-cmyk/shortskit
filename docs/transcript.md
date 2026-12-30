# Transcript workbench

Open **File → Transcript** after transcribing a voice track, building scenes or
importing captions. Use **⌘⇧T** on Mac or **Ctrl+Shift+T** on Windows. The table follows your project in time order. It opens at the selected
caption or near the playhead. All processing stays on your computer.

## Find and jump

- Press **⌘F** on Mac or **Ctrl+F** on Windows to search for one word or
  fragment. Search is literal. Enable **Match case** for exact capitalization
  or **Whole word** to exclude matches inside longer words. Punctuation
  counts as a word boundary.
- Press **Enter** in the search field to move to the results. Arrow keys move
  between rows. Double-click a row or choose **Go to word** to close the
  dialog, select that caption and move the playhead to its start.
- Shift-click to select a range. **Select all shown** includes every visible
  result, even below the scroll area. **Copy text** copies the selection in
  timeline order.
- Filter with the **All words** menu. **Flash** means under 120 ms, **Dense**
  means four or more letters or digits at over 25 per second, **Long hold**
  means over 1.5 seconds and **After pause** marks the first word after a gap
  of at least 650 ms. **Emphasis** shows words with an accent mark. These
  checks are hints. Deliberate pauses and very short words can be fine.

## Preview and apply

For example, search for `mars`, enable **Whole word**, choose **Select all
shown**, then type `Mars` under **Replace matches**. Choose **Preview edits**
and compare **Word** with **After preview**. Hover for exact intervals. Blank
preview cells indicate unchanged words. Changing the selection or controls
clears the preview.

**Apply** commits the whole preview in one undoable edit and takes you to
the first change. **Close**, **Escape** and **Go to word** leave the captions
unchanged. Text edits can also update the script. When checked, **Update
script with caption text** replaces the entire script with space-separated
caption words. Studio leaves this unchecked if it detects a separate draft
or custom formatting.

### Text and glossary

- **Replace matches** substitutes all matching fragments in selected words.
  A multiword replacement divides each affected cue into equal intervals.
  The match uses the search field and respects both checkboxes.
- **Rewrite span** edits consecutive words. Select one word and type two to
  split it, or select two and type one to join them. Equal word counts keep
  times and emphasis. A different count redistributes the entire interval
  including pauses. Splits inherit emphasis and a joined word takes emphasis
  if any source word had it. Other changes in word count clear emphasis in
  that span.
- Convert selected words to uppercase or lowercase, strip trailing sentence
  punctuation, or add or clear emphasis in bulk.
- **Glossary** applies multiple one-word corrections in a single pass. Paste
  one rule per line, for example `shortskit = ShortsKit` and `nyc = New York
  City`. Rules ignore case, keep common surrounding quotes and punctuation,
  and only match original words. To use a list again, keep it in a text file.
  Studio does not store it.

### Timing

All values use milliseconds. These tools edit caption times only. The final
word can affect project duration if it extends past the media.

| Action | Result |
| --- | --- |
| Shift by | Move the selection earlier with a negative value or later with a positive one. If blocked, the message gives the allowed range. |
| Fit span to | Keep the first start and scale consecutive words and pauses to the entered duration. |
| Even spacing | Fill the whole selected span with equally timed words, including time previously occupied by pauses. |
| Bridge gaps up to | Hold each selected word until the following caption if the gap fits the limit. |
| Extend toward | Lengthen short words to the target duration where space permits, stopping at the next word or project end. |
| Cap holds at | Shorten each selected hold exceeding the target duration. |

Span actions require consecutive words, even when the search hides intervening
rows. Overlaps, out-of-bounds edits and words shorter than one frame are
rejected before anything changes.
