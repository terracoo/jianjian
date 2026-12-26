# Review subtitles (required when there are subtitles)

Do this after the filler review ([fillers-review.md](fillers-review.md)), once the cut is final, so subtitle fixes aren't redone after
fillers are removed.

The automatic subtitles are well timed but not publish-ready: expect wrong proper names (film
titles, people, brands), a few mishearings, and about 1 in 10 lines mistranslated. The local model's
translation is a first draft: you, the agent, rewrite it before the user sees the subtitles. Review
all of `cues.json`, then rerun with `--cues` as below. That rerun only rebuilds the subtitles and MP4, about
2 min for 15 min of video. Don't put names into the transcription prompt: it made Whisper loop.


- **Translations** (whenever a translated track is shown): read all of `<out>/cues.json` (fields: id,
  lang, text, translation) for context, then go through every line, not only the ones that look wrong:
  - Compare it with the original: meaning, numbers, names and negations must match. Add nothing.
  - Rewrite it as a native speaker would say it. Correct but stiff, word-for-word lines count as weak.
  - A sentence often spans several lines. Translate the whole sentence, then split it so each line
    reads well and stays close to what is said at that moment.
  - Use one translation for each term all through. Keep lines about as short as the draft's.
  - Fill in empty translations (`failed_ids` in `report.json` lists lines the model failed on).

  At the `subtitles` checkpoint, tell the user you rewrote the draft and list the lines you are unsure
  of. If the user doesn't want you to rewrite, say that the translation is an unreviewed draft.

  Write `{"<id>": "better translation", ...}` to `<out>/fixes.json`, then rerun with
  `--translations <out>/fixes.json` (fast: transcription is cached).
- **Transcript typos / names**: in a copy of cues.json, fix `text` (and its `translation`) and rerun
  with `--cues reviewed.json`. Translations you write there are kept; lines with an empty
  `translation` are translated again locally. Don't change ids or timings.
- **Explainer cards** (secondary feature): read the transcript (`<out>/<name>.original-timeline.srt`),
  pick a few terms a general audience wouldn't know, and write `cards.json`:
  `[{"at": <source seconds>, "duration": 6, "title": "术语", "text": "一句话解释"}]` then rerun with
  `--cards cards.json`. Keep it to a handful; cards appear top-right and are editable text in the editor (a second subtitle layer in Kdenlive).
