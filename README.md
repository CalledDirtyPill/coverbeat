# coverbeat

**One cover image + one song + a lyric sheet → a beat-reactive lyric music video.**
用一张封面、一首歌和一份歌词，生成随节奏变化的歌词播放器视频。

coverbeat detects kicks, build-ups, drops and vocal accents in the audio and lets them drive GPU visual templates —
fluids that burst on every kick, a mosaic cover that blows apart at the drop, a festival stage, a quiet halo. Lyrics are
timed automatically with speech recognition and shown exactly as written; a review sheet tells a person what to
check. It ships as a Python CLI plus an **agent skill** (`skill/coverbeat/`) so an AI agent can run the whole
workflow: check the machine, ask the setup questions, time the lyrics, preview, render and verify.

coverbeat 会从音频里检测底鼓、蓄力、drop 和人声重音，用它们驱动 GPU 视觉模板。歌词由语音识别自动定时，画面上显示的始终是用户原文，并生成复核表告诉人哪里需要听一下。项目同时提供命令行工具和 **Agent skill**，可以让 AI Agent 完成从环境检查、首次配置问答、歌词定时、样片到成片核对的整套流程。

## Templates · 模板

| id | |
|---|---|
| `neon_pulse` | event-driven neon fluid · 节奏事件驱动的霓虹流体（推荐默认） |
| `neon_marble` | the cover as liquid paint, stirred by every kick · 霓虹流彩 |
| `neon_impact` | classic neon fluid · 经典霓虹流体 |
| `cover_shatter` | cover as a 3D mosaic that blows apart at drops · 封面碎裂 |
| `flow_gradient` | calm colour field from the cover, big lyrics · 流光渐变 |
| `popart` | halftone comic, Warhol grid at drops · 波普漫画 |
| `festival_drop` | lasers, mirror floor, confetti · 音乐节舞台 |
| `halo_pulse` | restrained spectrum halo · 光环脉冲（收敛版） |
| `gold_vortex` | centred cover, swirling fluid · 金色涡流 |
| `camera_rush` | giant lyrics flying past the camera · 镜头推进大字歌词 |
| `instrumental_vortex` | no text, for instrumentals · 纯音乐 |

![templates](skill/coverbeat/assets/templates.jpg)

Colours, strength of every effect, lyric size, background picture, waveform (threads of light, bars, liquid) and shape
(16:9, or 9:16 for the neon templates) can all be changed; see `skill/coverbeat/references/templates.md`.
颜色、各种效果的强弱、歌词大小、背景图、底部波形、横竖屏（竖屏限霓虹系列）都可以改。

Make your own: `coverbeat template-copy neon_pulse my_look`, then edit `<workspace>/templates/my_look.json` —
see `skill/coverbeat/references/extending.md`.

## Install · 安装

```bash
pip install "coverbeat[all] @ git+https://github.com/CalledDirtyPill/coverbeat"        # or from this folder: pip install -e ".[all]"
```

Needs Python 3.9+, ffmpeg on PATH and OpenGL 3.3 (Windows, macOS, Linux). Lyric timing additionally downloads a
Whisper model on first use, only with your consent. Details: `skill/coverbeat/references/setup.md`.

需要 Python 3.9+、ffmpeg 和 OpenGL 3.3，支持 Windows / macOS / Linux。歌词定时首次使用时需要下载识别模型，只有在你同意后才会下载。

## Use with an agent · 配合 Agent 使用

Copy `skill/coverbeat` into your agent's skills folder (for Claude Code: `~/.claude/skills/coverbeat` or
`<project>/.claude/skills/coverbeat`), then ask for a music video. The agent starts with `coverbeat doctor`.

把 `skill/coverbeat` 复制到 Agent 的 skills 目录（Claude Code 为 `~/.claude/skills/coverbeat`），然后直接说"帮我给这首歌做个视频"。

## Use by hand · 手动使用

```bash
coverbeat doctor                      # what works on this machine
coverbeat init --language zh          # writes coverbeat.json in the current folder
coverbeat templates
coverbeat new "My Song" --audio song.mp3 --cover cover.png --lyrics lyrics.txt --template neon_pulse
coverbeat lyrics "My_Song"            # then read projects/My_Song/lyrics_review.md
coverbeat gallery "My_Song"           # every template on your cover and song, one labelled picture
coverbeat colors "My_Song" --preview  # every colour preset; apply with --preset ice / --primary "#33ccff"
coverbeat tune "My_Song" shake=0.4 fluid_amount=1.5   # weaker shake, more ink; run without changes to list every knob
coverbeat tune "My_Song" waveform=bars                # neon templates: silk (default), bars, liquid, line or none
coverbeat background "My_Song" photo.jpg              # your own picture behind the neon templates
coverbeat sample "My_Song"            # 10 s preview around the first drop + contact sheet
coverbeat render "My_Song" --aspect 9:16              # vertical, for Douyin / TikTok / Shorts (neon templates)
coverbeat render "My_Song"            # full video, .srt, .lrc, verified against the source audio
```

## Test · 测试

```bash
coverbeat selftest                    # synthetic song; every template renders; software encoding works
```

Agent walkthrough scenarios (first run, existing model, refusals, mismatched lyrics, custom templates…): see
[TESTING.md](TESTING.md). 用另一个 Agent 实测的步骤和场景清单见 [TESTING.md](TESTING.md)。

## Before you publish a video · 发布视频前

- Templates flash and shake with the music. Strobing is kept below about 8 Hz, but consider a photosensitivity warning;
  `coverbeat tune <song> shake=0 flash=0` calms them down. 画面会随音乐闪烁和震动，建议加光敏提示。
- You need the rights to the song, the lyrics and the cover. 请确认你有权使用歌曲、歌词和封面。

## License

[Apache License 2.0](LICENSE). Fonts and speech models are not included; they keep their own licenses (Noto/Source Han Sans: SIL OFL;
Whisper models: MIT).
