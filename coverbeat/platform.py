"""Everything that differs between machines: OpenGL context, video encoder and CJK fonts."""
import functools
import os
import shutil
import subprocess
import sys
from pathlib import Path


# ---------------------------------------------------------------- OpenGL

def create_context():
    """A standalone OpenGL 3.3 context; falls back to EGL for headless Linux."""
    import moderngl
    errors = []
    attempts = [{}]
    if sys.platform.startswith('linux'):
        attempts.append({'backend': 'egl'})
    for kwargs in attempts:
        try:
            return moderngl.create_standalone_context(require=330, **kwargs)
        except Exception as exc:  # pragma: no cover - depends on the machine
            errors.append(f"{kwargs or 'default'}: {exc}")
    raise RuntimeError('Could not create an OpenGL 3.3 context. ' + ' | '.join(errors))


# ---------------------------------------------------------------- ffmpeg / encoders

def ensure_ffmpeg():
    """The ffmpeg of this machine; if there is none, the one that came with the imageio-ffmpeg package.

    That file has a long name of its own, and other tools look for "ffmpeg" on PATH: it gets that name in ~/.coverbeat/bin."""
    found = shutil.which('ffmpeg')
    if found:
        return found
    try:
        import imageio_ffmpeg
        bundled = Path(imageio_ffmpeg.get_ffmpeg_exe())
        size = bundled.stat().st_size
    except Exception:            # not installed, or no build for this machine
        return None
    from .config import user_dir
    folder = user_dir() / 'bin'
    target = folder / ('ffmpeg.exe' if sys.platform == 'win32' else 'ffmpeg')
    if not target.is_file() or target.stat().st_size != size:
        folder.mkdir(parents=True, exist_ok=True)
        part = target.with_name(f'{target.name}.{os.getpid()}')
        shutil.copy2(bundled, part)
        try:
            part.replace(target)
        except OSError:          # another run got there first and is using it
            part.unlink(missing_ok=True)
    os.environ['PATH'] = os.environ.get('PATH', '') + os.pathsep + str(folder)
    return shutil.which('ffmpeg')


ENCODERS = {
    'h264_nvenc': ['-c:v', 'h264_nvenc', '-preset', 'p5', '-cq', '18', '-rc', 'vbr', '-b:v', '14M',
                   '-maxrate', '24M', '-bufsize', '48M'],
    'h264_videotoolbox': ['-c:v', 'h264_videotoolbox', '-b:v', '16M', '-maxrate', '24M', '-allow_sw', '1'],
    'h264_qsv': ['-c:v', 'h264_qsv', '-global_quality', '20', '-b:v', '14M', '-maxrate', '24M'],
    'h264_amf': ['-c:v', 'h264_amf', '-quality', 'quality', '-rc', 'vbr_peak', '-b:v', '14M', '-maxrate', '24M'],
    'libx264': ['-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-maxrate', '24M', '-bufsize', '48M'],
}
PREFERENCE = ['h264_nvenc', 'h264_videotoolbox', 'h264_qsv', 'h264_amf', 'libx264']


def _encoder_works(name):
    """Listing is not enough (a driver can be missing): encode one tiny frame."""
    command = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=c=black:s=256x256:d=0.1',
               '-frames:v', '1', *ENCODERS[name][:2], '-f', 'null', '-']
    try:
        return subprocess.run(command, capture_output=True, timeout=30).returncode == 0
    except Exception:
        return False


@functools.lru_cache(maxsize=None)
def pick_encoder(preferred='auto'):
    if preferred and preferred != 'auto':
        if preferred not in ENCODERS:
            raise ValueError(f'Unknown encoder {preferred}; choose one of {", ".join(ENCODERS)}')
        return preferred
    try:
        listing = subprocess.run(['ffmpeg', '-hide_banner', '-encoders'], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        listing = ''
    for name in PREFERENCE:
        if name in listing and (name == 'libx264' or _encoder_works(name)):
            return name
    return 'libx264'


def encoder_args(name):
    return list(ENCODERS[name])


# ---------------------------------------------------------------- fonts

FONT_CANDIDATES = {
    'win32': [('C:/Windows/Fonts/msyh.ttc', 'C:/Windows/Fonts/msyhbd.ttc'),
              ('C:/Windows/Fonts/simhei.ttf', 'C:/Windows/Fonts/simhei.ttf')],
    'darwin': [('/System/Library/Fonts/PingFang.ttc', '/System/Library/Fonts/PingFang.ttc'),
               ('/System/Library/Fonts/Hiragino Sans GB.ttc', '/System/Library/Fonts/Hiragino Sans GB.ttc'),
               ('/Library/Fonts/Arial Unicode.ttf', '/Library/Fonts/Arial Unicode.ttf')],
    'linux': [('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'),
              ('/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc', '/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc'),
              ('/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc', '/usr/share/fonts/google-noto-cjk/NotoSansCJK-Bold.ttc'),
              ('/usr/share/fonts/truetype/wqy/wqy-microhei.ttc', '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc')],
}
FONT_PATTERNS = ['NotoSansCJK*Bold*', 'NotoSansSC*Bold*', 'SourceHanSans*Bold*', 'NotoSansCJK*', 'NotoSansSC*',
                 'SourceHanSans*', '*.ttc', '*.otf', '*.ttf']


def find_fonts(config=None, workspace=None):
    """Return (regular, bold) font files able to render Chinese, or (None, None)."""
    config = config or {}
    fonts = config.get('fonts', {})
    if fonts.get('regular'):
        regular = Path(fonts['regular']).expanduser()
        bold = Path(fonts.get('bold') or regular).expanduser()
        if regular.is_file() and bold.is_file():
            return str(regular), str(bold)
    env = os.environ.get('COVERBEAT_FONT')
    if env and Path(env).is_file():
        return env, os.environ.get('COVERBEAT_FONT_BOLD', env)
    if workspace:
        folder = Path(workspace) / 'fonts'
        if folder.is_dir():
            for pattern in FONT_PATTERNS:
                found = sorted(folder.glob(pattern))
                if found:
                    bold = next((f for f in found if 'bold' in f.name.lower()), found[0])
                    regular = next((f for f in sorted(folder.glob('*')) if f.suffix.lower() in ('.ttc', '.otf', '.ttf')
                                    and 'bold' not in f.name.lower()), bold)
                    return str(regular), str(bold)
    if os.environ.get('COVERBEAT_NO_SYSTEM_FONTS'):   # lets testers simulate a machine without CJK fonts
        return None, None
    key = 'win32' if sys.platform == 'win32' else 'darwin' if sys.platform == 'darwin' else 'linux'
    for regular, bold in FONT_CANDIDATES[key]:
        if Path(regular).is_file():
            return regular, bold if Path(bold).is_file() else regular
    return None, None


FONT_HELP = ('No font that can render Chinese was found. Download a free font such as Noto Sans CJK SC or '
             'Source Han Sans SC (SIL Open Font License) and either put the .otf/.ttc files in <workspace>/fonts/ '
             'or set "fonts": {"regular": "...", "bold": "..."} in coverbeat.json.')
