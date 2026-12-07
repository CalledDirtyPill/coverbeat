# Lyric timing and review

`coverbeat lyrics <project>` times the person's lyric sheet against the song:

1. **Recognise** the whole song once (cached in `projects/<id>/lyrics_work/asr.json`; `--redo-asr` to repeat).
2. **Locate** every lyric line by a global sequence alignment of the whole sheet against the whole transcript
   (character level for Chinese, homophone-aware with `pypinyin`; word level otherwise). This survives misheard words,
   repeated choruses, hallucinated credits and ad-libs.
3. **Plan windows** of neighbouring lines and **force-align** the sheet's own text inside each window for word timing.
   Lines recognition could not find ride along with their neighbours; if the aligner cannot place them either, they
   are left out and listed.
4. **Fix** typical errors automatically and **flag** what a person should check, writing `timeline.json` and
   `lyrics_review.md` (in the project's language).

## Reading `lyrics_review.md`

| Flag | Meaning | What to do |
|---|---|---|
| start on the window edge | the aligner pinned the line to where its window began; recognition time used instead | usually fine; mention it |
| first word stretched | the first word swallowed preceding silence; start moved to just before the word ends | usually fine; it is often the line after a long instrumental |
| alignment and recognition disagree | they differ by > 1.5 s; recognition time was used | ask the person to check that line |
| low alignment score | fast or unclear singing, or the sheet differs slightly | worth a listen |
| sheet may differ from the audio, heard "…" | the words sung there do not match the sheet | **policy `ask`: show the person the sheet line and what was heard, and ask** |
| line not found in the audio | neither step could place it (often a line the singer skips) | tell the person; it is not shown |
| audio not in the lyric sheet | recognised speech outside every line: credits read in the intro (often hallucinated), ad-libs, outro chants | tell the person; nothing is shown for it |
| probably out of order, sung at A–B s | a line the ordered alignment could not place was found inside audio no line accounts for (also in `reorder_suggestions`) | **ask the person**; if they agree, rerun with `--allow-reorder` so the line is placed where it is sung |
| placed by --allow-reorder | the line now sits where it is sung, not where the sheet lists it | mention it in the report |

Never replace sheet text with recognition text on your own: recognition mishears. If the person decides the sheet is
wrong, change that segment's `text` in `timeline.json` to exactly what they say.

## Editing `timeline.json`

Each segment: `start`, `end` (seconds), `text` (displayed), `source_line` (line number in the sheet), `score`, `flags`,
`words`. Rules the renderer enforces: segments in time order, no overlaps, `start < end`, text not empty.

- Move a line: change `start` (and the previous segment's `end` if they would overlap).
- Split how a long line wraps: add `"display_lines": ["first row", "second row"]`; the rows joined (spaces ignored)
  must equal `text`.
- Add a line the pipeline left out: insert a segment with the right times; keep the order.

After a person has listened and confirmed, set `"status": "human_verified"` in `timeline.json` and
`project.json` → `lyric_review.status`. Until then, call the timing `agent_checked_requires_human_review`.

## Existing timings and no recognition

Earlier work can be reused instead of recognising again: `coverbeat import-timeline <id> <file>` (or `new ... --timeline <file>`)
accepts `.lrc`, `.srt` and JSON timelines with `segments` of `start`/`end`/`text` (older tools' formats included).
Imported timings are marked `imported_requires_review` unless the file says otherwise or you pass `--status human_verified`
because the person already checked them. Without recognition and without a file, write `timeline.json` from times the
person gives (`{"segments": [{"start": 12.3, "end": 15.0, "text": "..."}]}`).
