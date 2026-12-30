## ShortsKit Studio v0.6.0

Turn a timed transcript into a storyboard, adjust the cut with the keyboard and correct captions in batches. All new analysis runs on your device.

### Install

| Platform | Download |
| --- | --- |
| Mac with Apple silicon | [Apple silicon DMG](https://github.com/kadenlipin13-cmyk/shortskit/releases/download/v0.6.0/ShortsKit-Studio-0.6.0-macOS-arm64.dmg) |
| Mac with Intel | [Intel DMG](https://github.com/kadenlipin13-cmyk/shortskit/releases/download/v0.6.0/ShortsKit-Studio-0.6.0-macOS-x86_64.dmg) |
| Windows x64 | [Windows Setup](https://github.com/kadenlipin13-cmyk/shortskit/releases/download/v0.6.0/ShortsKit-Studio-0.6.0-Windows-x64.exe) |

Save any open project and quit Studio before upgrading. On Mac, drag Studio to Applications, eject the image and open the installed app. On Windows, run Setup. The Mac builds are ad hoc signed and unnotarized. Windows Setup is unsigned. Review any OS warnings and compare downloads against SHA256SUMS.txt.

Studio needs FFmpeg 6.1 or later with ffprobe, libass, libx264 and AAC. Install a full build, then use **File → Media setup** if needed. Studio includes the desktop runtime and English speech model. For the CLI, use Python 3.11+ and run `python -m pip install shortskit-0.6.0-py3-none-any.whl` from your download folder, followed by `shortskit doctor`. A source archive is also attached.

### Try Story coach

Choose **File → Open Director example**, then **AI → Story coach**. Type `ridge`, set Length to 5 seconds and click **Rebuild board**. Save the checked lines as a version and open it in Remix Lab. Review any removed pauses and audio before exporting.

![Story coach on the included project](https://raw.githubusercontent.com/kadenlipin13-cmyk/shortskit/v0.6.0/docs/studio-coach.png)

### 50 changes to try

**Story coach**

1. Rank transcript lines using the focus topic and related vocabulary.
2. Build a varied storyboard to a time budget.
3. Hand-pick lines and save them as a synchronized cut.
4. Compare alternative openings against the original.
5. Save a new opening while retaining the rest of the edit.
6. Estimate the narration word budget at a chosen pace.
7. Click a pace chart to inspect the corresponding passage.
8. Flag abrupt pace changes.
9. Trace questions to possible answers and review unmatched questions.
10. Jump between repeated ideas.
11. Review long sentences and possible undefined acronyms.
12. Copy an extract with suggested hashtags or export a timecoded source list.

**Transcript**

13. Search and jump through a virtualized word table.
14. Filter flashes, dense words, long holds, pauses and emphasis.
15. Preview changes next to the original wording.
16. Replace literal matches in selected captions, including multiword replacements.
17. Split, join or rewrite consecutive words.
18. Apply a glossary of corrections in one pass.
19. Batch-edit capitalization, punctuation and emphasis.
20. Preserve a separately drafted script during caption edits.
21. Shift selected captions with collision limits.
22. Stretch a span to a new duration or space words evenly.
23. Bridge short caption gaps.
24. Extend short captions or cap long holds.

**Timeline and sound**

25. Split a scene or sound at the playhead.
26. Rejoin compatible clips.
27. Duplicate clips while retaining their settings.
28. Replace a source in place.
29. Trim either edge to the playhead.
30. Move a sound or caption to the playhead.
31. Nudge sounds and words by a frame or move scenes by a slot.
32. Slip a source without moving its timeline position.
33. Copy movie audio onto Voice.
34. Transfer sounds between Voice and Effects.
35. Silence one clip or reset its gain.
36. Snap drags to clip edges, markers and detected beats.
37. Right-click a clip for contextual actions without moving the playhead.
38. Zoom around the pointer, pan with the mouse or zoom into a clip.

**Navigation and projects**

39. Search commands and shortcuts with Command+K or Ctrl+K.
40. Jump by timecode, relative seconds or individual frames.
41. Navigate by word, beat or caption gap.
42. Review at 0.5× to 2× without changing the exported speed.
43. Focus the preview and switch panels with keys.
44. Add named markers, jump between them and copy timestamped notes.
45. Set a range with I and O or select the current clip with X.
46. Play once or loop a range.
47. Keep, delete, repeat or save a range across all tracks.
48. Search, filter and sort the media bin, then drag multiple files in order.
49. Remove unused bin entries while keeping the files.
50. Reopen recent projects and recover local drafts after an interruption.

### Compatibility and limits

Back up projects before switching between versions. Older editors can discard markers. Recovery files contain project text and media paths on this computer. Story coach uses transcript statistics, word overlap and English cues. Review suggestions for meaning. Timed words and original media are still required for the corresponding edits.

[Studio guide](https://github.com/kadenlipin13-cmyk/shortskit/blob/v0.6.0/docs/studio.md) · [Keyboard shortcuts](https://github.com/kadenlipin13-cmyk/shortskit/blob/v0.6.0/docs/navigation.md) · [Source](https://github.com/kadenlipin13-cmyk/shortskit/tree/v0.6.0)
