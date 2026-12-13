---
name: coverbeat
description: Make beat-reactive lyric music videos from a song, one cover image and an optional lyric sheet with the coverbeat CLI - install and self-test, first-run setup questions, checking the materials, letting the person pick a template and colours from pictures, lyric timing from an LRC/SRT file, by tapping along, or by speech recognition, a short preview, the full render and its verification. Use when someone wants a music video, lyric video, "player" video, audio visualizer or cover-art video for a song, wants to change or add a coverbeat template, or mentions coverbeat.
---

# coverbeat

coverbeat turns **one cover image + one song (+ a plain-text lyric sheet)** into a 1080p music video whose visuals react
to the music: kicks, build-ups, drops and vocal accents are detected from the audio and drive each template. The
person's lyric text is what appears on screen. *When* each line is sung comes from a timed lyric file, from the person
tapping along, or from speech recognition: **no speech model is needed to make a video.**

Talk to the person in their own language and keep it non-technical: they choose from pictures, you handle commands.

**Workspace** = the folder that holds `coverbeat.json`, `projects/`, `output/` and `cache/`. Make a new, empty one
(e.g. `coverbeat-work`) unless the person already has one; the song, cover and lyric files can stay wherever they are.
Run every command from the workspace, or pass `--workspace <dir>`.

**Reading results**: add `--json` and `--out result.json`, then read the file. The file is UTF-8 and stays readable
where a Windows console garbles Chinese paths.

## 1. Install and prove it works

Run `coverbeat doctor --json --out doctor.json` (if `coverbeat` is not found, try `python -m coverbeat ...`: the
package may be installed while its launcher is off PATH, e.g. `~/.local/bin` after `uv tool install`; do not reinstall).

Not installed → ask before installing, then (no git and no separate ffmpeg needed; about 100 MB to download):

```bash
pip install coverbeat
coverbeat skill      # puts this skill where the agents on this computer find it; skip if you are reading it from there already
```

- **Mainland China**: always add a domestic index: `pip install ... -i https://pypi.tuna.tsinghua.edu.cn/simple`
  (uv: `--default-index https://pypi.tuna.tsinghua.edu.cn/simple`). If any install shows no progress for ~3 minutes,
  stop it: a silent hang is a network problem, not slowness. "No matching distribution found
  for coverbeat" means that the mirror does not have it yet: run the same command without the index.
- **Already has a Python with stable-ts / faster-whisper / torch** (ask; many Whisper users do): install into that
  environment without touching it: `pip install --no-deps coverbeat`, then `pip install pypinyin` for Chinese.
  `doctor` then lists anything still missing. This avoids re-downloading PyTorch (1–3 GB).
- The speech-recognition extra (`coverbeat[all]`, 1–3 GB) comes later, and only if the person chooses automatic timing (section 3, step 4).
- Use plain `pip install`; do not add `--no-build-isolation`.

Then run **`coverbeat selftest --json --out selftest.json`**: it renders every template from a synthetic song, encodes and
verifies. `passed: true` proves this machine can make videos. Act on `doctor`'s `missing` and `next_steps`; never
install system software (drivers, fonts) without asking — give the command for their OS
([setup](references/setup.md)).

## 2. First run: ask once, then write coverbeat.json

When `config_file` is false, ask these **in one message**, offering the defaults, then run `coverbeat init` with the answers:

| Question | Flag | Default |
|---|---|---|
| Are you in mainland China? (domestic download mirrors) | `--mirror cn/none` | ask |
| Lyric language (zh, en, ja, ...) | `--language` | `zh` |
| Output size and frame rate | `--width --height --fps` | 1920×1080, 30 |
| Show a ♪ during the intro and instrumental breaks? | `--gap-labels on/off` | on |
| Always make a short preview before the full video? | `--sample-first on/off` | on |
| A small coverbeat badge in the bottom-right corner of the videos? | `--badge on/off` | none: let them choose |

Do not ask about speech recognition or models here: it may never be needed (section 3, step 4).

No Chinese-capable font (`cjk_font` in `missing`): ask them to download a free one (Noto Sans CJK SC / Source Han Sans SC)
into `<workspace>/fonts/`, or give you a font path (`--font`, `--font-bold`).

## 3. Make a video

1. **Collect and check the materials.** Audio (any format), cover image (square is best), and either a lyric sheet
   (plain text, one sung line per line), lyrics that already carry times (`.lrc`, `.srt`, `.vtt`, `.ass`, a karaoke file or a
   JSON timeline), or nothing for an instrumental. If they have a song with words, ask **"do you have lyrics with times, such as an .lrc
   or .srt file?"** Create the project; `--lyrics` takes either kind and recognises which it is:
   ```bash
   coverbeat new "<song name>" --audio <file> --cover <image> [--lyrics <txt/lrc/srt/...>] --json --out new.json
   ```
   If they did not say, ask where it will be posted: Douyin, TikTok, Reels, Shorts or Xiaohongshu → add `--aspect 9:16` (vertical;
   `coverbeat templates` shows which templates have it); Bilibili or YouTube → the default 16:9. A finished project can be
   rendered in the other shape any time by adding `--aspect` to `sample` or `render`; lyric timing is shared.
   Report `inputs` in plain words: length, cover size, number of lyric lines, how many drops were found, and every
   sentence in `inputs.problems` (non-square cover, small cover, GBK text...).
   **Cover not square** → the result has `ask_person`: run its `first` command, send the picture (whole / cropped / squashed, side by
   side), ask its `question`, and run the command of their answer. Never resize, crop or squash the cover file yourself, before or after.
2. **Let the person choose a template from pictures — right away, before any slow step.** Run
   `coverbeat gallery <id> --json --out gallery.json` and send them the image: every template on *their* cover and song,
   labelled, with their first lyric lines as placeholders. Suggest one with a reason from
   [the template guide](references/templates.md) (no drops detected → prefer calmer templates). **In the same message, say what
   can be changed**, or they will take the pictures as fixed: colours, how strong the shake, fluid and glow are, and lyric
   size on any template; on the neon ones also the waveform along the bottom (threads of light, bars, liquid, none), several colours at
   once, their own background picture and a vertical version. One or two plain sentences, only what applies to the
   templates you suggest ([table](references/templates.md#what-can-be-changed)). If they want to see
   options before giving you files, show [assets/templates.jpg](assets/templates.jpg). Set their choice with
   `coverbeat template <id> <template>`; do not edit `project.json` by hand.
3. **Then tell them the colours can change.** Say the colours were taken from the cover and offer
   `coverbeat colors <id> --preview --json --out colors.json`: one labelled picture per preset (from_cover, neon_pink, ice,
   sunset, gold, forest, violet, mono, and the many-coloured rainbow, candy, vaporwave, cover_multi; example [assets/colors.jpg](assets/colors.jpg)). Apply with
   `coverbeat colors <id> --preset <name>`, or exact colours with `--primary "#ff3366" --secondary "#33ccff"`. Turn
   words into colours yourself ("colder" → ice, "warmer" → sunset or gold).
4. **Lyric timing** (skip for instrumentals). Three ways, in this order:
   - **They have timed lyrics** → already imported by `new`, or `coverbeat import-timeline <id> <file>`. Pass on every sentence
     in `notes`. **Those times fit only the recording they were made for**: for a cover, remake, remix or live version ask whether the
     file is for *this* audio; if it is not, use the words and tap instead (`coverbeat tap <id> --fresh`). All lines
     equally early or late in the preview → `coverbeat shift <id> -0.3` (seconds; minus = earlier). A two-language
     file shows the first language; `--translation show` shows both.
   - **Automatic recognition is ready** (`asr.checkpoint` is `ready` in doctor) → use it, below.
   - **Neither** → let them choose, in one plain question: *tap along* (a page opens, the song plays, press space as each line starts;
     takes about as long as the song, nothing to download; recommended) or *automatic* (a download: 1–3 GB of libraries plus a 0.5–3 GB model).

   **Tapping**: `coverbeat tap <id> --json --out tap.json`. It opens a page in their browser and **returns at once**: do not wait for it,
   poll it or run it in the background. Give them the `url`; say: press space the moment each line starts, Backspace undoes, click any line
   to fine-tune it, press save at the end. Then **end your turn**. Saving writes `projects/<id>/<id>.lrc` and the timeline. When they carry
   on, run `coverbeat tap <id> --status --json --out tap.json` before the preview: `saved` must be true; mention `not_timed` lines; nothing
   needs importing. Run `tap` again to adjust; it starts from their times. Once they have tapped, do
   not run `coverbeat lyrics`: it would replace their work, and refuses to. No sheet yet? The page lets them paste one.
   If the page will not load (your harness ends processes a command leaves behind), ask them to run `coverbeat tap <id> --foreground` in
   their own terminal. If the page says it could not save, it offers the LRC as a download: bring that in with `import-timeline`.
   If you run somewhere without their screen (a remote or cloud machine), the page cannot reach them: ask for an .lrc instead.

   **Automatic**: first the [speech model](references/setup.md#speech-recognition-optional) (reuse one before downloading). Then
   `coverbeat lyrics <id> --json --out lyrics.json`. The program checks its own timing and listens again where it is not sure, so **do not
   judge the times yourself**: read `verdict` and do what `do_next` says, word for word; `say_to_person` is what to tell them.
   - `good` or `mostly_good`: carry on (pass on `say_to_person` if there is one).
   - `needs_person`: whole stretches are wrong, and `render` will refuse. **If you can search the web, first look yourself** (once, a few
     minutes) for an .lrc of the released song, or of the original when theirs is a remake; save it exactly as found and run
     `coverbeat lyrics <id> --reference <file>`. Only its times are used, a file that does not fit is recognised and ignored, so trying costs
     nothing; but never write one from memory, and never fill one in with times this program printed. Still `needs_person`, or nothing found: say `say_to_person` and wait. They send
     a file → the same command; otherwise `coverbeat tap <id>`: only the doubtful lines, already marked. Never edit the times or pass
     `--timing-confirmed-by-person` to get past this; that flag is for a person who has watched the lyrics in a preview.

   Then read `projects/<id>/lyrics_review.md` ([lyric review](references/lyrics-review.md)): with policy `ask`, show each sheet-vs-singing
   mismatch and ask; never change lyric text without their answer; tell them about lines not found and audio not in the sheet.
   - `reorder_suggestions`: a line the sheet lists in one place is sung somewhere else (a refrain moved, a bridge
     listed last). Tell them where it is sung and ask; if they agree, rerun with `--allow-reorder` (seconds: everything
     is cached). Settle this before the full render — otherwise that stretch of the video has no lyrics.
   - If the run printed that the GPU's CUDA libraries are missing, it already finished on the CPU; pass the message on
     (how to enable the GPU, or set `asr.device` to `cpu`), do not rerun.
5. **Preview**: `coverbeat sample <id> --json --out sample.json`. If the result has `lyric_timing`, do its `do_next` first. If it has
   `ask_person` (the badge was never settled), end your message with its `question` and run the command of their answer. Open the contact sheet (`contact_sheet`) yourself
   first: artwork complete, lyrics readable, nothing blown out. Send the video, say what to look for, and wait for
   approval (unless they asked for the full video straight away and `sample_first` is off).
6. **Adjust if asked**, and when you send the preview say what can be adjusted: colours (step 3, two to eight of them), how
   strong the shake, fluid, glow and lyric size are, and a picture of their own as the background.
   - "less shaking", "more fluid", "bigger lyrics": `coverbeat tune <id> shake=0.4 fluid_amount=1.5` (1 = as designed, 0 = off).
   - "change the background": `coverbeat background <id> <image>`; add `--fit whole` when none of the picture may be cut off.
   - "a different waveform" (neon templates): `coverbeat tune <id> waveform=silk`, `bars`, `liquid` or `none`.
   - anything finer: the [template guide](references/templates.md). Never edit the installed package for this. Preview again.
7. **Full render**: `coverbeat render <id> --json --out render.json`. If it answers `not rendered: the lyric timing failed its own check`, tell
   the person what it says and wait. It never overwrites; pick a new `--output`
   name rather than `--overwrite` unless the file is one you made in this session. Files are large (about 150 MB a minute); for a smaller
   one add `--quality medium` or `small`.
8. **Report**: `ok` must be true (length matches, audio correlation > 0.98, loudness unchanged). Say where the video,
   `.srt` and `.lrc` are, what you verified (the numbers, the contact sheet) and what you did not (you did not watch or
   listen to all of it). Automatic and imported lyric timing counts as unreviewed until they confirm it; tapped timing is theirs.
   If the result has `ask_person` (they used a template of their own), end that message with its `question` and its three `answers`, and run
   the command next to the answer they pick. Nothing is published before they have said yes to it.

## Rules

- The music is never changed: no trimming, speed, pitch, volume or added sounds.
- Display the person's lyric text. Recognition output is evidence for timing, not text to show.
- The artwork is never cropped or stretched unless the person chose so with `coverbeat cover`. (Cover Shatter breaks it into tiles for ~2 s at each drop; say so when suggesting it.)
- Never download models, install software or overwrite the person's files without asking.
- Never claim the lyrics are reviewed, or the video is checked beyond what you actually checked.

## Their own templates

For people who want to tinker, from easiest to hardest:

1. Per-song tweaks: `template_overrides` in project.json (every setting is in the template guide).
2. A named template of their own: `coverbeat template-copy <base_id> <new_id> --name "<display name>"` copies a
   built-in into `<workspace>/templates/` to edit; it then shows up in `templates` and `gallery` like a built-in.
3. New shaders or a renderer in Python: [extending coverbeat](references/extending.md).

Sharing one with other people: `coverbeat share <template> --json`, then do its `do_next`. Bring it up yourself only through `ask_person` above.

Trouble with installs, OpenGL, encoders, fonts, CUDA, sandboxes or garbled text: [setup](references/setup.md).
