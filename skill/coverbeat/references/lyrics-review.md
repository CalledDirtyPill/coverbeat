# Lyric timing and review

Three ways to time lyrics; only the last needs a speech model: [a file with times](#lyrics-that-already-have-times),
[tapping along](#tapping-along), and automatic recognition:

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

## The self-check

Every timing is checked by rules, not by whoever runs the tool, and `coverbeat lyrics` answers with a `verdict`. What it does by itself, in order:

1. **Listens in the sheet's language**: English lyrics in a project set to `zh` are heard in English.
2. **Ignores what the model made up**: subtitle credits, sign-offs, "oh oh oh" two hundred times over an instrumental.
3. **Finds impossible or unsupported lines**: sung faster than anyone can, out of order, or placed where nothing like them was heard.
4. **Listens again** to just those stretches, in short pieces, then once more knowing the words; keeps the result only where it is better (`listened_again` in `timeline.json`).
5. **Borrows**: a chorus that went wrong takes its line lengths from where the same words went right. With `--reference <lrc>` (found on the web by the agent, or sent by the person) the doubtful lines
   follow the rhythm of that other recording; speed, intro and breaks may differ, but the file first has to predict the lines already known,
   or it is ignored (`reference` says why).
6. **Stops**: what is left is marked `estimated` or `guessed`. Enough of it gives `needs_person`, and the full render refuses.

| `why` | Meaning |
|---|---|
| `crammed` | less time than the words can be sung in |
| `order` | comes out before a line the sheet lists earlier |
| `estimated` | the time found was impossible; this one is worked out from the neighbours |
| `guessed` | nothing like it was heard there, and the lines around it are no support |
| `weak` | the aligner could barely fit the words to the sound |

It is not all-knowing: a line heard clearly but tied to the wrong repeat of the same words passes. That is what the preview is for.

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

## Lyrics that already have times

`coverbeat new ... --lyrics <file>`, or for an existing project `coverbeat import-timeline <id> <file>`.

| Accepted | Notes |
|---|---|
| `.lrc` | several times per line, word-by-word times, `[offset:]`, GBK or UTF-8; credit lines (words by, music by, ...) are left out |
| `.srt` `.vtt` `.ass` | subtitles exported from any video editor |
| `.yrc` `.qrc` `.krc` | karaoke files in plain text; encrypted ones cannot be read |
| `.json` | coverbeat timelines and older tools' `segments` of `start`/`end`/`text` |

- `notes` in the result says what was left out and what looks wrong (lines past the end of the song: the file is probably for another
  version). Pass it on.
- Two languages: the first is shown; `--translation show` puts the second underneath.
- Everything early or late by the same amount: `--shift 0.5` when importing, or `coverbeat shift <id> -0.3` later (minus = earlier).
- Drifting further off as the song goes on means another version or tempo: shifting cannot fix that; tap it instead.
- An LRC has no line ends, so a line before a long break disappears after about the time it takes to sing. If it goes too soon or too late,
  change its `end` in `timeline.json`.

Imported timings are marked `imported_requires_review` unless the file says otherwise or you pass `--status human_verified`
because the person already checked them.

## Tapping along

`coverbeat tap <id>` starts a page on this computer only (127.0.0.1) in a process of its own, opens it and returns. Nobody waits: **Save**
writes `projects/<id>/<id>.lrc` and the timeline (the timing from before is kept as `timeline.previous.json`), and
`coverbeat tap <id> --status` says whether that happened. The page stops by itself after it has been saved and closed, or after `--timeout`
minutes without use (180). The lines are those of the sheet, or of the timeline when there is one, so the same page is how a person
**corrects** imported or automatic times. `--fresh` forgets the times and starts over; `--foreground` serves from the command itself.

- Space = this line starts; Enter = it is over (worth pressing before a long break); Backspace = undo and go back a little; arrows = seek; 0.75× for fast songs.
- A line in the sheet that is not sung: "not sung". A chorus the sheet lists once: "sung again" adds it below.
- **One line at a time**: click it. A close-up of the sound shows its start and end to drag, buttons and arrow keys move them by 0.05 s,
  a time can be typed, and "hear this line" plays just that. "Auto" lets a line stay until the next one.
- "Check it" plays the song with the lyrics. All lines can be moved by 0.1 s together: Bluetooth headphones make everything late.
- Progress is kept in `projects/<id>/lyrics_work/tap_draft.json`; running the command again carries on.

The result is marked `timed_by_hand`. As a last resort, write `timeline.json` yourself from times the person gives
(`{"segments": [{"start": 12.3, "end": 15.0, "text": "..."}]}`).
