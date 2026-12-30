# Story coach

Turn timed captions into a short draft, try a different opening, or find a passage that needs another listen. Story coach runs on your computer. It uses the words and times on the timeline, so build scenes, import captions or transcribe a voice track first. If you have revised a script without updating the timeline, the existing captions still supply the words.

## Try a five-second cut

1. Choose **File → Open Director example**. This example is silent.
2. Open **AI → Story coach** or **File → Story coach**. The shortcut is **Command+Shift+A** on Mac and **Ctrl+Shift+A** on Windows.
3. Type `ridge` in **Focus**, set **Length** to 5 seconds, and click **Rebuild board**. The checked lines form a suggested cut. Rebuilding replaces the selection.
4. On **Storyboard**, check or uncheck lines to refine the cut. The running total shows when you go over the target. **Clear picks** lets you start from scratch.
5. Click **Save board as version**, then **Done**. In **Remix Lab**, choose the new version and use **Edit copy** to load it. Save the project to retain the versions.

Automatic selection uses up to 12 whole lines in source order. Manual selection can exceed the requested duration. A board keeps the time from the first caption to the last caption in each checked line. **It removes the gaps between lines on every track**, including any speech, music or effects there. Audition the result for abrupt transitions. Studio enforces the same scene, audio and version limits as in Remix Lab. Saving a duplicate or a cut identical to the current edit leaves the existing versions alone.

## Compare openings

On **Openings**, compare the current first line with up to five alternatives. Select an option to see both passages, their durations and any question, number, contrast, invitation or marked emphasis that influenced its ranking. **Save opening** moves that line to the front in a new Remix Lab version, keeping the rest of the cut in order. This operates on the full timeline independently of the checked storyboard.

## Check pacing and clarity

- Click a bar on **Caption pace** to inspect the closest line on Storyboard. The dashed guide marks your chosen pace. Purple bars exceed it by more than 35%. The selected bar uses the theme accent. The word budget estimates how much new narration fits at that pace. Changing **Pace** and rebuilding updates the guidance and resets the board without retiming your media.
- **Review** pairs a question with the nearest later statement containing a shared subject word. Use **Related line** to inspect the possible payoff. A question with no match may still have an answer in the picture or in different words.
- Review also flags repeated sets of subject words, possible acronyms at first mention, sentences reaching 24 words, and pace changes. Review flags spikes more than 35% above the chosen pace and drops to half the preceding rate or less. These checks require at least four words per line.
- **Go to word** closes Coach and selects the first word of the chosen line in the editor. You can also double-click a row to jump there.

**Copy post** copies the checked text with up to five suggested hashtags. **Save notes** writes the extract, hashtags and a timecoded list of the original source lines to a UTF-8 text file. Check the wording and tags before posting. Neither action publishes anything.

## How suggestions work

Studio divides captions at sentence endings, pauses, some commas and a 12-word fallback boundary. A line can be part of a sentence. Coach uses term frequency and inverse document frequency (TF-IDF) to represent each line. It compares each line with the transcript as a whole and with lines containing any focus word. This allows related words in the same transcript to influence the order. Exact focus matches get an extra boost. With no matches, Coach uses the full transcript. Selection favors new subject words and gives a possible answer extra weight after selecting a question.

These are editorial cues. The English cue lists and punctuation rules can miss context, especially in other languages or unpunctuated transcripts. Caption timing measures the time between the first and last word boundaries in each line. It may differ from recorded speech. The tool has no audience analytics and makes no predictions about views.
