---
name: coverbeat
description: Make beat-reactive lyric music videos from a song, one cover image and an optional lyric sheet with the coverbeat CLI - install and self-test, first-run setup questions, checking the materials, letting the person pick a template and colours from pictures, automatic lyric timing (or importing an existing LRC/SRT/JSON timing) with a human review sheet, a short preview, the full render and its verification. Use when someone wants a music video, lyric video, "player" video, audio visualizer or cover-art video for a song, wants to change or add a coverbeat template, or mentions coverbeat.
---

# coverbeat

coverbeat turns **one cover image + one song (+ a plain-text lyric sheet)** into a 1080p music video whose visuals react
to the music: kicks, build-ups, drops and vocal accents are detected from the audio and drive each template. The
person's lyric text is what appears on screen; speech recognition is only used to find *when* each line is sung.

Talk to the person in their own language and keep it non-technical: they choose from pictures, you handle commands.

**Workspace** = the folder that holds `coverbeat.json`, `projects/`, `output/` and `cache/`. Make a new, empty one
(e.g. `coverbeat-work`) unless the person already has one; the song, cover and lyric files can stay wherever they are.
Run every command from the workspace, or pass `--workspace <dir>`.

**Reading results**: add `--json` and `--out result.json`, then read the file. The file is UTF-8 and stays readable
where a Windows console garbles Chinese paths.

## 1. Install and prove it works

Run `coverbeat doctor --json --out doctor.json` (if `coverbeat` is not found, try `python -m coverbeat ...`: the
package may be installed while its launcher is off PATH, e.g. `~/.local/bin` after `uv tool install`; do not reinstall).

Not installed → ask before installing, then:

- **Mainland China**: always add a domestic index: `pip install ... -i https://pypi.tuna.tsinghua.edu.cn/simple`
  (uv: `--default-index https://pypi.tuna.tsinghua.edu.cn/simple`). If any install shows no progress for ~3 minutes,
  stop it and retry with a mirror — a silent hang is a network problem, not slowness.
- **Already has a Python with stable-ts / faster-whisper / torch** (ask; many Whisper users do): install into that
  environment without touching it: `pip install --no-deps "coverbeat @ git+https://github.com/CalledDirtyPill/coverbeat"` then `pip install pypinyin` for Chinese.
  `doctor` then lists anything still missing. This avoids re-downloading PyTorch (1–3 GB).
- **Fresh**: `pip install "coverbeat[all] @ git+https://github.com/CalledDirtyPill/coverbeat"` (lyrics included) or `pip install "coverbeat @ git+https://github.com/CalledDirtyPill/coverbeat"` (no lyric timing).
- Use plain `pip install`; do not add `--no-build-isolation`.

Then run **`coverbeat selftest --json --out selftest.json`**: it renders every template from a synthetic song, encodes and
verifies. `passed: true` proves this machine can make videos. Act on `doctor`'s `missing` and `next_steps`; never
install system software (ffmpeg, drivers, fonts) without asking — give the command for their OS
([setup](references/setup.md)).

## 2. First run: ask once, then write coverbeat.json

When `config_file` is false, ask these **in one message**, offering the defaults, then run `coverbeat init` with the answers:

| Question | Flag | Default |
|---|---|---|
| Are you in mainland China? (domestic download mirrors) | `--mirror cn/none` | ask |
| Lyric language (zh, en, ja, ...) | `--language` | `zh` |
| Output size and frame rate | `--width --height --fps` | 1920×1080, 30 |
| Time lyrics automatically with speech recognition? | `--asr on/off` | on |
| When the lyric sheet and the singing disagree: ask each time, or always keep the sheet? | `--mismatch-policy ask/keep_user_text` | ask |
| Show a ♪ during the intro and instrumental breaks? | `--gap-labels on/off` | on |
| Always make a short preview before the full video? | `--sample-first on/off` | on |

**Speech model: reuse before downloading.** Look at `asr.checkpoint` in doctor:

- `ready`: nothing to do.
- `found_not_configured`: `found_models` lists models already on disk. Ask which to use, then
  `coverbeat init --asr-model-path "<path>"`. Never download in this case.
- `missing`: ask whether they have a Whisper / faster-whisper model anywhere; if they name a folder, run
  `coverbeat doctor --json --search "<folder or its parent>"` and use what it finds. Only if they have none: state the
  size (large-v3 ~3 GB with an NVIDIA GPU; small ~0.5 GB on CPU — base it on `asr.cuda_devices`), and with their consent
  pass `--allow-download` to the first `coverbeat lyrics` run (with `--mirror cn` it downloads from hf-mirror.com).

No Chinese-capable font (`cjk_font` in `missing`): ask them to download a free one (Noto Sans CJK SC / Source Han Sans SC)
into `<workspace>/fonts/`, or give you a font path (`--font`, `--font-bold`).

## 3. Make a video

1. **Collect and check the materials.** Audio (any format), cover image (square is best), and either a lyric sheet
   (plain text, one sung line per line), an existing timing (`.lrc`, `.srt` or a JSON timeline from earlier work), or
   nothing for an instrumental. Create the project:
   ```bash
   coverbeat new "<song name>" --audio <file> --cover <image> [--lyrics <txt> | --timeline <lrc/srt/json>] --json --out new.json
   ```
   If they did not say, ask where it will be posted: Douyin, TikTok, Reels, Shorts or Xiaohongshu → add `--aspect 9:16` (vertical;
   `coverbeat templates` shows which templates have it); Bilibili or YouTube → the default 16:9. A finished project can be
   rendered in the other shape any time by adding `--aspect` to `sample` or `render`; lyric timing is shared.
   Report `inputs` in plain words: length, cover size, number of lyric lines, how many drops were found, and every
   sentence in `inputs.problems` (non-square cover, small cover, GBK text, a sheet that is really an LRC...).
2. **Let the person choose a template from pictures — right away, before any slow step.** Run
   `coverbeat gallery <id> --json --out gallery.json` and send them the image: every template on *their* cover and song,
   labelled, with their first lyric lines as placeholders. Suggest one with a reason from
   [the template guide](references/templates.md) (no drops detected → prefer calmer templates). **In the same message, say what
   can be changed**, or they will take the pictures as fixed: colours, how strong the shake, fluid and glow are, and lyric
   size on any template; on the neon ones also the waveform along the bottom (threads of light, bars, liquid, none), several colours at
   once, their own background picture and a vertical version. One or two plain sentences, only what applies to the
   templates you suggest ([table](references/templates.md#what-can-be-changed)). If they want to see
   options before giving you files, show [assets/templates.jpg](assets/templates.jpg). Set the choice in
   `project.json` → `template`.
3. **Then tell them the colours can change.** Say the colours were taken from the cover and offer
   `coverbeat colors <id> --preview --json --out colors.json`: one labelled picture per preset (from_cover, neon_pink, ice,
   sunset, gold, forest, violet, mono, and the many-coloured rainbow, candy, vaporwave, cover_multi; example [assets/colors.jpg](assets/colors.jpg)). Apply with
   `coverbeat colors <id> --preset <name>`, or exact colours with `--primary "#ff3366" --secondary "#33ccff"`. Turn
   words into colours yourself ("colder" → ice, "warmer" → sunset or gold).
4. **Lyric timing** (skip for instrumentals and imported timings):
   `coverbeat lyrics <id> --json --out lyrics.json`, then read `projects/<id>/lyrics_review.md` and act on it as in
   [lyric review](references/lyrics-review.md): with policy `ask`, show each sheet-vs-singing mismatch and ask; never
   change lyric text without their answer; tell them about lines not found and audio not in the sheet.
   - `reorder_suggestions`: a line the sheet lists in one place is sung somewhere else (a refrain moved, a bridge
     listed last). Tell them where it is sung and ask; if they agree, rerun with `--allow-reorder` (seconds: everything
     is cached). Settle this before the full render — otherwise that stretch of the video has no lyrics.
   - If the run printed that the GPU's CUDA libraries are missing, it already finished on the CPU; pass the message on
     (how to enable the GPU, or set `asr.device` to `cpu`), do not rerun.
   An existing timing can be brought in any time: `coverbeat import-timeline <id> <file>`.
5. **Preview**: `coverbeat sample <id> --json --out sample.json`. Open the contact sheet (`contact_sheet`) yourself
   first: artwork complete, lyrics readable, nothing blown out. Send the video, say what to look for, and wait for
   approval (unless they asked for the full video straight away and `sample_first` is off).
6. **Adjust if asked**, and when you send the preview say what can be adjusted: colours (step 3, two to eight of them), how
   strong the shake, fluid, glow and lyric size are, and a picture of their own as the background.
   - "less shaking", "more fluid", "bigger lyrics": `coverbeat tune <id> shake=0.4 fluid_amount=1.5` (1 = as designed, 0 = off).
   - "change the background": `coverbeat background <id> <image>`; add `--fit whole` when none of the picture may be cut off.
   - "a different waveform" (neon templates): `coverbeat tune <id> waveform=silk`, `bars`, `liquid` or `none`.
   - anything finer: the [template guide](references/templates.md). Never edit the installed package for this. Preview again.
7. **Full render**: `coverbeat render <id> --json --out render.json`. It never overwrites; pick a new `--output`
   name rather than `--overwrite` unless the file is one you made in this session.
8. **Report**: `ok` must be true (length matches, audio correlation > 0.98, loudness unchanged). Say where the video,
   `.srt` and `.lrc` are, what you verified (the numbers, the contact sheet) and what you did not (you did not watch or
   listen to all of it). The lyric timing stays `agent_checked_requires_human_review` until they confirm it.

## Rules

- The music is never changed: no trimming, speed, pitch, volume or added sounds.
- Display the person's lyric text. Recognition output is evidence for timing, not text to show.
- The artwork is never cropped. (Cover Shatter breaks it into tiles for ~2 s at each drop; say so when suggesting it.)
- Never download models, install software or overwrite the person's files without asking.
- Never claim the lyrics are reviewed, or the video is checked beyond what you actually checked.

## Their own templates

For people who want to tinker, from easiest to hardest:

1. Per-song tweaks: `template_overrides` in project.json (every setting is in the template guide).
2. A named template of their own: `coverbeat template-copy <base_id> <new_id> --name "<display name>"` copies a
   built-in into `<workspace>/templates/` to edit; it then shows up in `templates` and `gallery` like a built-in.
3. New shaders or a renderer in Python: [extending coverbeat](references/extending.md).

Trouble with installs, OpenGL, encoders, fonts, CUDA, sandboxes or garbled text: [setup](references/setup.md).
