# coverbeat

**One cover image + one song + a lyric sheet → a beat-reactive lyric music video.**
用一张封面、一首歌和一份歌词，生成随节奏变化的歌词播放器视频。

![Neon Pulse](https://raw.githubusercontent.com/CalledDirtyPill/coverbeat/main/docs/media/neon_pulse.webp)

coverbeat detects kicks, build-ups, drops and vocal accents in the audio and lets them drive GPU visual templates —
fluids that burst on every kick, a mosaic cover that blows apart at the drop, a festival stage, a quiet halo. Lyrics are
shown exactly as written; their times come from an `.lrc`/`.srt` file, from **tapping the space bar along with the song**, or from
optional speech recognition, which checks its own work and stops rather than render nonsense. No AI model has to be downloaded. It ships as a Python CLI plus an **agent skill** (`skill/coverbeat/`) so an AI agent can run the whole
workflow: check the machine, ask the setup questions, time the lyrics, preview, render and verify.

coverbeat 会从音频里检测底鼓、蓄力、drop 和人声重音，用它们驱动 GPU 视觉模板。画面上显示的始终是用户原文；歌词的时间可以来自现成的 LRC / SRT 文件，也可以**边听边按空格打出来**，还可以选装语音识别自动完成（会自查纠错，拿不准的句子会请你补，不会硬做）。**不下载任何模型也能做出完整的歌词视频。**项目同时提供命令行工具和 **Agent skill**，可以让 AI Agent 完成从环境检查、首次配置问答、歌词定时、样片到成片核对的整套流程。

## Templates · 模板

| | |
|---|---|
| ![](https://raw.githubusercontent.com/CalledDirtyPill/coverbeat/main/docs/media/cover_shatter.webp) `cover_shatter` 封面碎裂 | ![](https://raw.githubusercontent.com/CalledDirtyPill/coverbeat/main/docs/media/festival_drop.webp) `festival_drop` 音乐节舞台 |
| ![](https://raw.githubusercontent.com/CalledDirtyPill/coverbeat/main/docs/media/neon_marble.webp) `neon_marble` 霓虹流彩 | ![](https://raw.githubusercontent.com/CalledDirtyPill/coverbeat/main/docs/media/popart.webp) `popart` 波普漫画 |
| ![](https://raw.githubusercontent.com/CalledDirtyPill/coverbeat/main/docs/media/vinyl_spin.webp) `vinyl_spin` 黑胶唱片 | ![](https://raw.githubusercontent.com/CalledDirtyPill/coverbeat/main/docs/media/flow_gradient.webp) `flow_gradient` 流光渐变 |

| id | |
|---|---|
| `neon_pulse` | event-driven neon fluid · 节奏事件驱动的霓虹流体（推荐默认） |
| `neon_marble` | the cover as liquid paint, stirred by every kick · 霓虹流彩 |
| `neon_impact` | classic neon fluid · 经典霓虹流体 |
| `cover_shatter` | cover as a 3D mosaic that blows apart at drops · 封面碎裂 |
| `flow_gradient` | calm colour field from the cover, big lyrics · 流光渐变 |
| `vinyl_spin` | the cover as a record sleeve, a spinning vinyl with the spectrum in its grooves · 黑胶唱片 |
| `popart` | halftone comic, Warhol grid at drops · 波普漫画 |
| `festival_drop` | lasers, mirror floor, confetti · 音乐节舞台 |
| `halo_pulse` | restrained spectrum halo · 光环脉冲（收敛版） |
| `gold_vortex` | centred cover, swirling fluid · 金色涡流 |
| `camera_rush` | giant lyrics flying past the camera · 镜头推进大字歌词 |
| `instrumental_vortex` | no text, for instrumentals · 纯音乐 |

Colours, strength of every effect, lyric size, background picture, waveform (threads of light, bars, liquid) and shape
(16:9, or 9:16 for the neon templates and Vinyl Spin) can all be changed; see `skill/coverbeat/references/templates.md`.
颜色、各种效果的强弱、歌词大小、背景图、底部波形、横竖屏（竖屏限霓虹系列和黑胶唱片）都可以改。

Make your own: `coverbeat template-copy neon_pulse my_look`, then edit `<workspace>/templates/my_look.json` —
see `skill/coverbeat/references/extending.md`. Made a nice one? `coverbeat share my_look` offers it to everybody ([contributing](https://github.com/CalledDirtyPill/coverbeat/blob/main/CONTRIBUTING.md)).
做出了好看的模板，可以用 `coverbeat share` 分享给所有人，说明见 [CONTRIBUTING.md](https://github.com/CalledDirtyPill/coverbeat/blob/main/CONTRIBUTING.md)。

## Install · 安装

**With an agent · 让 Agent 来装**（Claude Code、Codex 等）。Send it this · 把这句话发给它：

> 帮我安装 coverbeat：先 `pip install coverbeat`，再运行 `coverbeat skill`，然后按它给出的 SKILL.md 带我做一个音乐视频。

**By hand · 自己装**

```bash
pip install coverbeat
coverbeat skill        # for agents; skip it if you use none · 给 Agent 用，不用 Agent 可跳过
coverbeat selftest     # about 20 s: can this computer make videos? · 约 20 秒，测试这台电脑能不能用
```

Needs Python 3.9+ and an OpenGL 3.3 graphics card; ffmpeg comes along, git is not needed. In mainland China add
`-i https://pypi.tuna.tsinghua.edu.cn/simple`. For automatic lyric recognition install `"coverbeat[all]"` instead (1–3 GB, plus a
0.5–3 GB Whisper model, downloaded only with your consent). Details: `skill/coverbeat/references/setup.md`.

需要 Python 3.9+ 和支持 OpenGL 3.3 的显卡；ffmpeg 会自动带上，不需要 git。国内安装请在后面加 `-i https://pypi.tuna.tsinghua.edu.cn/simple`，如果提示找不到这个包，是镜像还没同步，去掉这段再试。想让歌词全自动定时，改装 `"coverbeat[all]"`（1–3 GB，另需 0.5–3 GB 的识别模型，只有在你同意后才会下载）。

> **Tested on Windows with an NVIDIA graphics card, and on headless Linux with no graphics card at all** (Mesa llvmpipe renders on the
> CPU: `apt install libegl1 libegl-mesa0`; every template works, many times slower). macOS, AMD / Intel and integrated graphics may work,
> but have not been tried.
>
> **在带 NVIDIA 独立显卡的 Windows 上跑过，也在完全没有显卡的 Linux 服务器上跑过**（Mesa llvmpipe 用 CPU 渲染：`apt install libegl1 libegl-mesa0`；
> 所有模板都能出，只是慢很多）。macOS、AMD / Intel 显卡和核显也许能用，但没有测试过。

## Use by hand · 手动使用

```bash
coverbeat doctor                      # what works on this machine
coverbeat init --language zh          # writes coverbeat.json in the current folder
coverbeat templates
coverbeat new "My Song" --audio song.mp3 --cover cover.png --lyrics lyrics.txt --template neon_pulse   # or lyrics.lrc / .srt
coverbeat tap "My_Song"               # time the lyrics: press space at each line, click a line to fine-tune; saves an .lrc (not needed if you have one)
# coverbeat lyrics "My_Song"          # or automatically, if coverbeat[all] is installed; then read projects/My_Song/lyrics_review.md
# coverbeat shift "My_Song" -0.3      # all lyrics 0.3 s earlier
coverbeat gallery "My_Song"           # every template on your cover and song, one labelled picture
coverbeat template "My_Song" neon_marble               # change the template
coverbeat cover "My_Song" --preview  # a cover that is not square: whole, cropped or squashed? then --fit whole|crop|squash
coverbeat colors "My_Song" --preview  # every colour preset; apply with --preset ice / --primary "#33ccff"
coverbeat tune "My_Song" shake=0.4 fluid_amount=1.5   # weaker shake, more ink; run without changes to list every knob
coverbeat tune "My_Song" waveform=bars                # neon templates: silk (default), bars, liquid, line or none
coverbeat background "My_Song" photo.jpg              # your own picture behind the neon templates
coverbeat sample "My_Song"            # 10 s preview around the first drop + contact sheet
coverbeat render "My_Song" --aspect 9:16              # vertical, for Douyin / TikTok / Shorts (neon templates)
coverbeat render "My_Song"            # full video, .srt, .lrc, verified against the source audio; smaller file: --quality medium
                                      # a small coverbeat badge sits in a corner; --badge off for one video, or coverbeat init --badge off
```

## Test · 测试

```bash
coverbeat selftest                    # synthetic song; every template renders; software encoding works
```

Agent walkthrough scenarios (first run, existing model, refusals, mismatched lyrics, custom templates…): see
[TESTING.md](https://github.com/CalledDirtyPill/coverbeat/blob/main/TESTING.md). 用另一个 Agent 实测的步骤和场景清单见 [TESTING.md](https://github.com/CalledDirtyPill/coverbeat/blob/main/TESTING.md)。

## Before you publish a video · 发布视频前

- Templates flash and shake with the music. Strobing is kept below about 8 Hz, but consider a photosensitivity warning;
  `coverbeat tune <song> shake=0 flash=0` calms them down. 画面会随音乐闪烁和震动，建议加光敏提示。
- You need the rights to the song, the lyrics and the cover. 请确认你有权使用歌曲、歌词和封面。

## License

[Apache License 2.0](https://github.com/CalledDirtyPill/coverbeat/blob/main/LICENSE). Fonts and speech models are not included; they keep their own licenses (Noto/Source Han Sans: SIL OFL;
Whisper models: MIT).
