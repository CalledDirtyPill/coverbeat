"""Speech recognition and forced alignment through stable-ts on faster-whisper (optional dependency).

Recognition is used only to *find time*: the user's lyric text is what gets displayed.
"""
import json
import os
import re
import sys
from pathlib import Path
from .. import pip_command

INSTALL_HINT = 'Automatic lyric timing needs the speech recognition extra:  ' + pip_command('asr')


def _add_cuda_dll_dirs():
    """pip-installed NVIDIA libraries are not on the DLL path on Windows."""
    if sys.platform != 'win32':
        return
    for base in {Path(p) for p in sys.path if p.endswith('site-packages')}:
        for sub in ('nvidia/cublas/bin', 'nvidia/cudnn/bin'):
            folder = base / sub
            if folder.is_dir():
                os.environ['PATH'] = str(folder) + os.pathsep + os.environ['PATH']
                os.add_dll_directory(str(folder))


def available():
    try:
        import stable_whisper  # noqa: F401
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


CPU_HINT = ('set "asr": {"device": "cpu"} in coverbeat.json to use the CPU on purpose, or install the GPU libraries: '
            'pip install nvidia-cublas-cu12 nvidia-cudnn-cu12')


def _library_names():
    """The CUDA runtime libraries CTranslate2 loads lazily, at the first encode, not at start-up."""
    try:
        import ctranslate2
        major = int(ctranslate2.__version__.split('.')[0])
    except Exception:
        major = 4
    cuda, cudnn = ('12', '9') if major >= 4 else ('11', '8')
    if sys.platform == 'win32':
        return [f'cublas64_{cuda}.dll', f'cublasLt64_{cuda}.dll', f'cudnn64_{cudnn}.dll']
    return [f'libcublas.so.{cuda}', f'libcublasLt.so.{cuda}', f'libcudnn.so.{cudnn}']


def cuda_libraries():
    """Try to load each library for real. Returns (usable, missing names)."""
    if sys.platform == 'darwin':
        return False, ['CUDA is not available on macOS']
    if os.environ.get('COVERBEAT_SIMULATE_NO_CUDA_LIBS'):   # lets testers reproduce a GPU without its libraries
        return False, _library_names()
    import ctypes
    _add_cuda_dll_dirs()
    folders = [Path(p) for p in os.environ.get('PATH', '').split(os.pathsep) if p]
    for var in ('CUDA_PATH', 'CUDNN_PATH'):
        if os.environ.get(var):
            folders += [Path(os.environ[var]) / 'bin', Path(os.environ[var]) / 'lib64']
    for base in {Path(p) for p in sys.path if p.endswith('site-packages')}:
        folders += [base / 'nvidia' / sub / leaf for sub in ('cublas', 'cudnn') for leaf in ('bin', 'lib')]
    missing = []
    for name in _library_names():
        loaded = False
        candidates = [f / name for f in folders if (f / name).is_file()] + [name]
        for candidate in candidates:
            try:
                ctypes.CDLL(str(candidate))
                loaded = True
                break
            except OSError:
                continue
        if not loaded:
            missing.append(name)
    return not missing, missing


def is_cuda_failure(exc):
    text = str(exc).lower()
    return any(k in text for k in ('cublas', 'cudnn', 'cuda', 'libcudart', 'cannot be loaded'))


def cuda_devices():
    try:
        _add_cuda_dll_dirs()
        import ctranslate2
        return ctranslate2.get_cuda_device_count()
    except Exception:
        return 0


def model_location(asr_cfg, workspace):
    """Where the model lives, and whether it is already on disk (plain folder or Hugging Face cache layout)."""
    root = Path(asr_cfg.get('download_root', 'models')).expanduser()
    root = root if root.is_absolute() else Path(workspace) / root
    model = asr_cfg.get('model', 'large-v3')
    local = root / model
    if (local / 'model.bin').is_file():
        return root, str(local), True
    if Path(model).is_dir() and (Path(model) / 'model.bin').is_file():
        return root, model, True
    cached = list(root.glob(f'models--*--faster-whisper-{model}/snapshots/*/model.bin'))
    if cached:
        return root, str(cached[0].parent), True
    return root, model, False


SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.venv', 'venv', 'site-packages', 'Windows', 'Program Files',
             'Program Files (x86)', '$Recycle.Bin', 'AppData'}


def _model_name(folder):
    """Best guess of which Whisper size a CTranslate2 model folder holds."""
    text = folder.as_posix().lower()
    for name in ('large-v3-turbo', 'large-v3', 'large-v2', 'large-v1', 'distil-large-v3', 'medium', 'small', 'base', 'tiny'):
        if name in text:
            return name
    try:
        config = json.loads((folder / 'config.json').read_text(encoding='utf-8'))
        if config.get('num_mel_bins') == 128:
            return 'large-v3'
    except Exception:
        pass
    return 'unknown'


def default_search_roots(asr_cfg, workspace):
    # The workspace and the folder around it come first: people keep models next to their projects.
    roots = [model_location(asr_cfg, workspace)[0], Path(workspace), Path(workspace).parent]
    for var in ('HF_HUB_CACHE', 'HF_HOME', 'HUGGINGFACE_HUB_CACHE', 'XDG_CACHE_HOME'):
        if os.environ.get(var):
            roots.append(Path(os.environ[var]))
    roots += [Path.home() / '.cache' / 'huggingface' / 'hub', Path.home() / '.cache' / 'huggingface',
              Path.home() / '.cache', Path.home() / 'models']
    return roots


def find_models(roots, max_depth=5, max_dirs=30000):
    """Find faster-whisper (CTranslate2) model folders: model.bin + config.json + a vocabulary/tokenizer file."""
    found, seen, visited = [], set(), 0
    for root in roots:
        root = Path(root).expanduser()
        if not root.is_dir():
            continue
        stack = [(root, 0)]
        while stack and visited < max_dirs:
            folder, depth = stack.pop()
            visited += 1
            try:
                real = folder.resolve()
                if real in seen:
                    continue
                seen.add(real)
                names = set(os.listdir(folder))
            except Exception:
                continue
            if 'model.bin' in names and 'config.json' in names and names & {'vocabulary.json', 'vocabulary.txt', 'tokenizer.json'}:
                size = (folder / 'model.bin').stat().st_size
                found.append({'path': str(real), 'model': _model_name(real), 'size_gb': round(size / 1e9, 2)})
                continue
            if depth >= max_depth:
                continue
            for name in names:
                if name in SKIP_DIRS or name.startswith('.') and name not in ('.cache',):
                    continue
                child = folder / name
                if child.is_dir():
                    stack.append((child, depth + 1))
    order = {'large-v3': 0, 'large-v3-turbo': 1, 'large-v2': 2, 'distil-large-v3': 3, 'medium': 4, 'small': 5}
    found.sort(key=lambda m: (order.get(m['model'], 9), m['path']))
    return found


def load_model(asr_cfg, workspace, allow_download=False):
    if not available():
        raise RuntimeError(INSTALL_HINT)
    _add_cuda_dll_dirs()
    import stable_whisper
    device = asr_cfg.get('device', 'auto')
    if device == 'auto':
        device = 'cuda' if cuda_devices() else 'cpu'
    if device == 'cuda':
        usable, missing = cuda_libraries()
        if not usable:
            warn(f'GPU found but its CUDA libraries are missing ({", ".join(missing)}): using the CPU (int8) instead. '
                 f'A 5-minute song takes about 1-3 minutes. To use the GPU, or to silence this: {CPU_HINT}')
            device = 'cpu'
    compute = asr_cfg.get('compute_type', 'auto')
    if compute == 'auto' or (device == 'cpu' and compute == 'float16'):
        compute = 'float16' if device == 'cuda' else 'int8'
    endpoint = asr_cfg.get('hf_endpoint')
    if endpoint:   # a model mirror: set the variable and the constant huggingface_hub already read
        os.environ['HF_ENDPOINT'] = endpoint
        try:
            import huggingface_hub.constants as hub
            hub.ENDPOINT = endpoint
            hub.HUGGINGFACE_CO_URL_TEMPLATE = endpoint + '/{repo_id}/resolve/{revision}/{filename}'
        except Exception:
            pass
    root, source, present = model_location(asr_cfg, workspace)
    model = asr_cfg.get('model', 'large-v3')
    if not present and not (allow_download or asr_cfg.get('allow_download')):
        raise RuntimeError(f'The speech model "{model}" is not on this machine and downloading is not allowed. '
                           f'Ask the user, then rerun with --allow-download (or set asr.download_root to a folder '
                           f'that already holds it). Sizes: large-v3 ~3 GB, medium ~1.5 GB, small ~0.5 GB. '
                           'Without a model: "coverbeat tap" times the lyrics by hand, "coverbeat import-timeline" uses an .lrc or .srt.')
    root.mkdir(parents=True, exist_ok=True)
    print(f'ASR model {model} on {device}/{compute}' + ('' if present else ' (downloading)'), flush=True)
    model_ = stable_whisper.load_faster_whisper(source, device=device, compute_type=compute,
                                                download_root=str(root), cpu_threads=os.cpu_count() or 4)
    model_.coverbeat_device = device
    return model_


def warn(text):
    bar = '!' * 78
    print(f'\n{bar}\n{text}\n{bar}\n', flush=True)


class Recogniser:
    """Loads the model once; if CUDA fails at run time (libraries load lazily), reloads on the CPU and retries."""
    def __init__(self, asr_cfg, workspace, allow_download=False):
        self.cfg, self.workspace, self.allow = dict(asr_cfg), workspace, allow_download
        self.model = load_model(self.cfg, workspace, allow_download)
        self.fell_back = self.model.coverbeat_device == 'cpu' and self.cfg.get('device', 'auto') in ('auto', 'cuda') and cuda_devices() > 0

    @property
    def device(self):
        return self.model.coverbeat_device

    def call(self, fn, *args, **kwargs):
        try:
            return fn(self.model, *args, **kwargs)
        except RuntimeError as exc:
            if self.device != 'cuda' or not is_cuda_failure(exc):
                raise
            warn(f'The GPU failed while running ({exc}). Switching to the CPU (int8) and retrying; '
                 f'a 5-minute song takes about 1-3 minutes. {CPU_HINT}')
            self.cfg.update(device='cpu', compute_type='int8')
            self.model = load_model(self.cfg, self.workspace, self.allow)
            self.fell_back = True
            return fn(self.model, *args, **kwargs)


def transcribe(model, audio, language, target):
    result = model.transcribe(str(audio), language=language, beam_size=5, condition_on_previous_text=False,
                              regroup=False, suppress_silence=False, temperature=0, verbose=False)
    data = result.to_dict()
    Path(target).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    return data


# What Whisper writes over music it cannot make out: subtitle credits, sign-offs, invented songwriters.
INVENTED = re.compile(
    r'字幕|李宗盛|优优独播|感谢(观看|收看|收听|聆听)|谢谢(观看|收看|收听|大家)|请不吝点赞|明镜与点点|bwd6|索兰娅|杨茜茜|^[作词曲編编詞\s:：]+$'
    r'|outro music|thank(s| you) (so much )?for (watching|listening)|work of fiction|subtitles? by|please subscribe|amara\.org|yoyo television|mbc news',
    re.I)


def _repeats(tokens):
    """Longest stretch of one token said over and over."""
    best = run = 1
    for a, b in zip(tokens, tokens[1:]):
        run = run + 1 if a == b else 1
        best = max(best, run)
    return best


def clean_words(words, lines):
    """Drop stuck loops ("oh oh oh ..." two hundred times): evidence of music, not of where a line is sung."""
    from .match import tokens
    limit = max([10] + [_repeats(tokens(x)) * 2 + 4 for x in lines])
    flat = [(k, t) for k, w in enumerate(words) for t in tokens(w['text'])]
    drop = set()
    for size in (1, 2, 3, 4):
        i = 0
        while i + size < len(flat):
            j = i + size
            while j < len(flat) and flat[j][1] == flat[j - size][1]:
                j += 1
            if (j - i) // size > limit // (1 if size == 1 else 2):
                drop.update(k for k, _ in flat[i:j])
            i = max(i + 1, j - size + 1) if j > i + size else i + 1
    return [w for k, w in enumerate(words) if k not in drop]


def sheet_language(lines, language):
    """The language to listen in: what the sheet is written in wins over a wrong setting (English lyrics, language zh)."""
    text = ' '.join(lines)
    han, kana, hangul = (len(re.findall(p, text)) for p in (r'[㐀-䶿一-鿿]', r'[぀-ヿ]', r'[가-힯]'))
    latin = len(re.findall(r'[A-Za-zÀ-ɏ]{2,}', text))
    cyrillic, thai = len(re.findall(r'[Ѐ-ӿ]{2,}', text)), len(re.findall(r'[\u0e00-\u0e7f]{2,}', text))
    total = max(1, han + kana + hangul + latin + cyrillic + thai)
    if hangul > .4 * total:
        return 'ko'
    if kana > .15 * total:
        return 'ja'
    if cyrillic > .5 * total and language[:2] in ('zh', 'ja', 'ko', 'yu', 'en', 'th'):
        return 'ru'
    if thai > .5 * total:
        return 'th'
    if han + kana + hangul < .15 * total:
        return 'en' if language[:2] in ('zh', 'ja', 'ko', 'yu') else language
    if han > .5 * total and language[:2] not in ('zh', 'ja', 'yu'):
        return 'zh'
    return language


def relisten(model, samples, start, end, language, prompt=None, piece=25.0):
    """Recognise one stretch again in short pieces, each with a fresh start: this gets unstuck what the whole song did not."""
    import numpy as np
    out, t = [], start
    while t < end - .5:
        stop = min(end, t + piece)
        if end - stop > .5:                     # cut at the quietest moment nearby, not inside a word
            at = np.arange(int((stop - 3) * 16000), int(stop * 16000), 800)
            level = [float(np.abs(samples[a:a + 3200]).mean()) for a in at]
            stop = (at[int(np.argmin(level))] + 1600) / 16000
        result = model.transcribe(samples[int(t * 16000):int(stop * 16000)], language=language, beam_size=5, initial_prompt=prompt,
                                  condition_on_previous_text=False, regroup=False, suppress_silence=False,
                                  temperature=(0.0, .2, .4, .6), verbose=None)
        for w in words_from(result.to_dict()):
            out.append({'text': w['text'], 'start': round(t + w['start'], 3), 'end': round(t + w['end'], 3)})
        t = stop
    return out


def words_from(asr):
    words = []
    for seg in asr['segments']:
        if INVENTED.search(seg.get('text', '')):
            continue
        for w in seg.get('words', []):
            text = w['word'].strip()
            if text:
                words.append({'text': text, 'start': float(w['start']), 'end': float(w['end'])})
    return words


def decode(audio):
    from faster_whisper.audio import decode_audio
    return decode_audio(str(audio), sampling_rate=16000)


def align_window(model, samples, start, end, lines, language):
    """Forced alignment of known lines inside [start, end); returns per-line words in song time."""
    piece = samples[max(0, round(start * 16000)):round(end * 16000)]
    text = '\n'.join(lines)
    result = model.align(piece, text, language=language, original_split=True, token_step=160, fast_mode=False,
                         suppress_silence=False, nonspeech_skip=None, verbose=False)
    out = []
    for seg in result.to_dict()['segments']:
        words = [{'text': w['word'].strip(), 'start': round(start + w['start'], 3), 'end': round(start + w['end'], 3),
                  'probability': w.get('probability')} for w in seg['words']]
        out.append(words)
    return out
