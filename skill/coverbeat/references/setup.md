# Setup and troubleshooting

`coverbeat doctor --json` reports each item below. Give the person the command for their system; ask before running
installers yourself.

## Python package

> Tested only on Windows with an NVIDIA graphics card. macOS, Linux, AMD / Intel and integrated graphics should work, but nobody has tried
> yet: run `coverbeat selftest`, and tell the person plainly when theirs is one of those.

coverbeat is not on PyPI: install it from the address below, which needs no git. If GitHub does not answer, download that zip in a browser and
`pip install <the file>`. Updating is the same command with `--force-reinstall --no-deps`, then `coverbeat skill`.

Python 3.9+. A virtual environment is recommended: `python -m venv .venv`.

| Situation | Command |
|---|---|
| **Fresh** (recommended) | `pip install https://github.com/CalledDirtyPill/coverbeat/archive/refs/heads/main.zip`: everything except automatic recognition; lyrics come from an .lrc/.srt file or by tapping along |
| Fresh, with automatic lyric recognition | `pip install "coverbeat[all] @ https://github.com/CalledDirtyPill/coverbeat/archive/refs/heads/main.zip"` (pulls in PyTorch through stable-ts, 1–3 GB) |
| From a checkout | `pip install -e ".[all]"` |
| **Reuse an existing environment** that already has Whisper tools | `pip install --no-deps https://github.com/CalledDirtyPill/coverbeat/archive/refs/heads/main.zip`, then add only what `doctor` reports missing (often just `pip install pypinyin`) |

Minimum versions, so an existing environment can be judged without reinstalling:

| Package | Needed for | Minimum |
|---|---|---|
| moderngl | rendering | 5.8 |
| numpy | everything | 1.24 |
| scipy | audio analysis | 1.10 |
| Pillow | images, text | 10.0 |
| imageio-ffmpeg | ffmpeg, where the computer has none | 0.5 |
| stable-ts | automatic lyric timing only | 2.17 |
| faster-whisper | automatic lyric timing only | 1.0 |
| pypinyin | Chinese homophones (optional) | 0.50 |

Use plain `pip install`. Do **not** add `--no-build-isolation`: it makes the build use the environment's own,
possibly old, setuptools and fails.

The launcher `coverbeat` may not be on PATH (e.g. `uv tool install` puts it in `~/.local/bin`; `pip install --user`
in a user scripts folder). `python -m coverbeat` always works with the Python that has the package; use it instead of
reinstalling.

## Mainland China

Direct downloads from PyPI and Hugging Face often stall without any error. Use mirrors from the start:

| What | How |
|---|---|
| pip | `pip install ... -i https://pypi.tuna.tsinghua.edu.cn/simple` (or `https://mirrors.aliyun.com/pypi/simple`) |
| uv | `uv pip install ... --default-index https://pypi.tuna.tsinghua.edu.cn/simple` |
| speech model | `coverbeat init --mirror cn` (downloads go through `https://hf-mirror.com`; or set `asr.hf_endpoint`) |

If an install or download shows no progress for ~3 minutes, stop it and retry through a mirror instead of waiting.

## ffmpeg

Comes with the installation (the `imageio-ffmpeg` package): nothing to do. If the computer has an ffmpeg of its own on PATH, that one is used.
`doctor` says `ffmpeg` is missing only after `pip install --no-deps`, or where that package has no build: `pip install imageio-ffmpeg`,
or the system's own:

| OS | Command |
|---|---|
| Windows | `winget install Gyan.FFmpeg` (then reopen the terminal) |
| macOS | `brew install ffmpeg` |
| Debian/Ubuntu | `sudo apt install ffmpeg` |

Encoder: picked automatically, fastest first — NVIDIA `h264_nvenc`, Apple `h264_videotoolbox`, Intel `h264_qsv`,
AMD `h264_amf`, else software `libx264` (slower, same picture). Force one with `"video": {"encoder": "libx264"}`.

## OpenGL 3.3 (required)

Any GPU from the last decade should do; integrated graphics will be slower. Problems:

- Windows: update the graphics driver; remote desktop sessions may only offer OpenGL 1.1.
- macOS: built in (OpenGL 4.1 core).
- Linux desktop: Mesa or vendor driver. Headless servers: coverbeat falls back to EGL; install `libegl1` and a driver
  (Mesa `llvmpipe` works on CPU, slowly).

## Fonts for Chinese lyrics

Found automatically: Microsoft YaHei (Windows), PingFang / Hiragino (macOS), Noto Sans CJK / WenQuanYi (Linux).
Otherwise download Noto Sans CJK SC or Source Han Sans SC (free, SIL Open Font License) into `<workspace>/fonts/`, or set
`"fonts": {"regular": "<file>", "bold": "<file>"}` in coverbeat.json. Fonts are never bundled or downloaded by coverbeat.

## Speech recognition (optional)

Only for timing lyrics automatically. Not needed with an .lrc/.srt file or `coverbeat tap` ([lyric timing](lyrics-review.md)).

**Reuse a model before downloading one.** Look at `asr.checkpoint` in doctor:

- `ready`: nothing to do.
- `found_not_configured`: `found_models` lists models already on disk. Ask which to use, then
  `coverbeat init --asr-model-path "<path>"`. Never download in this case.
- `missing`: ask whether they have a Whisper / faster-whisper model anywhere; if they name a folder, run
  `coverbeat doctor --json --search "<folder or its parent>"` and use what it finds. Only if they have none: state the
  size (large-v3 ~3 GB with an NVIDIA GPU; small ~0.5 GB on CPU; base it on `asr.cuda_devices`), and with their consent
  pass `--allow-download` to the first `coverbeat lyrics` run (with `--mirror cn` it downloads from hf-mirror.com).

`pip install "coverbeat[asr] @ https://github.com/CalledDirtyPill/coverbeat/archive/refs/heads/main.zip"` installs stable-ts and faster-whisper (stable-ts pulls in PyTorch, a large download).

- Model: `asr.model` = `large-v3` (best; ~3 GB; wants an NVIDIA GPU), `medium` (~1.5 GB), `small` (~0.5 GB; fine on CPU).
  Downloads go to `asr.download_root` (default `<workspace>/models`) and only happen with `--allow-download` or
  `"allow_download": true`. Point `download_root` at a folder that already holds a faster-whisper model to reuse it.
- NVIDIA GPU: recognition needs the CUDA 12 cuBLAS and cuDNN 9 libraries, which a CPU build of PyTorch does not bring.
  `doctor` loads them for real and reports `asr.cuda_usable`; if they are missing, lyric timing falls back to the CPU
  (int8) by itself and says so. To use the GPU: `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12` (coverbeat adds them
  to the DLL path on Windows itself); to make the CPU choice explicit: `"asr": {"device": "cpu"}`.
- No GPU: `"device": "cpu"` (automatic) with `small` or `medium`.
- Apple Silicon: runs on CPU; `small` or `medium` recommended.

## Common errors

| Symptom | Fix |
|---|---|
| install sits at "Resolving" / no output for minutes | network stall: stop it, use a mirror (see Mainland China) |
| `coverbeat: command not found` right after installing | use `python -m coverbeat`; the package is there, its launcher is not on PATH |
| every shell command fails, even `echo`, with `SetNamedSecurityInfoW failed (Win32 5)` or `grantWrite(...)`, while file reading tools work | the agent's sandbox cannot set permissions on that folder (common with non-ASCII paths on Windows). Use a workspace with an ASCII-only path such as `C:\coverbeat-work`, or ask the person to allow the folder / run without the sandbox |
| Chinese paths print as `????` or `����` | the console code page, not the files: pass `--out result.json` and read the file, or run `chcp 65001` first (Windows) |
| `selftest` fails but `doctor` looks fine | read the failing template's error in the selftest result; usually OpenGL or the encoder |
| `Library cublas64_12.dll is not found or cannot be loaded` (or `libcublas.so.12`, `cudnn`) | GPU present, CUDA libraries missing. Current versions fall back to the CPU automatically; to use the GPU install `nvidia-cublas-cu12 nvidia-cudnn-cu12`, or set `"asr": {"device": "cpu"}` |
| `Could not create an OpenGL 3.3 context` | see OpenGL above |
| `No CJK font configured` | see Fonts |
| `speech model ... not on this machine and downloading is not allowed` | offer `coverbeat tap` or an .lrc file; or ask the person, then `--allow-download` |
| `the lyrics of ... have no times yet` | time them first: .lrc/.srt file, `coverbeat tap`, or `coverbeat lyrics` |
| `not rendered: the lyric timing failed its own check` | not a fault to work around: say the sentence it gives to the person, then `coverbeat tap <id>`, or `coverbeat lyrics <id> --reference <lrc>` |
| the tapping page does not open | open the printed `http://127.0.0.1:...` address by hand, on the computer coverbeat runs on; if nothing answers there, run `coverbeat tap <id> --foreground` in a terminal of your own and keep it open |
| `Unknown template setting: X` | the key is not in that template; check spelling (see templates guide) |
| `exists; pick another name or pass --overwrite` | choose a new `--output` |
| `the fluid produced non-finite values` | lower `pulse`/`fluid` force settings |
