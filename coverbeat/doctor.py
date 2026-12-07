"""Report what this machine can do, and what is missing, as JSON the agent can act on."""
import importlib
import platform as host
import subprocess
import sys
from pathlib import Path
from . import config as cfg
from .platform import FONT_HELP, create_context, ffmpeg_path, find_fonts, pick_encoder


def _version(module):
    try:
        mod = importlib.import_module(module)
        return getattr(mod, '__version__', 'installed')
    except Exception:
        return None


def run(workspace, search=None):
    settings, has_config = cfg.load(workspace)
    report = {'python': sys.version.split()[0], 'os': f'{host.system()} {host.release()}', 'workspace': str(Path(workspace).resolve()),
              'config_file': has_config, 'packages': {}, 'missing': [], 'next_steps': []}
    for name in ['moderngl', 'numpy', 'scipy', 'PIL', 'stable_whisper', 'faster_whisper', 'ctranslate2', 'pypinyin']:
        report['packages'][name] = _version(name)
    for name in ['moderngl', 'numpy', 'scipy', 'PIL']:
        if not report['packages'][name]:
            report['missing'].append(name)
            report['next_steps'].append('pip install "coverbeat @ git+https://github.com/CalledDirtyPill/coverbeat"  (core dependencies are missing)')
    ffmpeg, ffprobe = ffmpeg_path()
    report['ffmpeg'] = bool(ffmpeg and ffprobe)
    if report['ffmpeg']:
        first = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True).stdout.splitlines()
        report['ffmpeg_version'] = first[0] if first else ''
        report['encoder'] = pick_encoder(settings['video'].get('encoder', 'auto'))
        if report['encoder'] == 'libx264':
            report['next_steps'].append('No hardware H.264 encoder works here; renders use libx264 (slower, same look).')
    else:
        report['missing'].append('ffmpeg')
        report['next_steps'].append('Install ffmpeg and put ffmpeg/ffprobe on PATH (winget install ffmpeg | brew install ffmpeg | apt install ffmpeg).')
    try:
        ctx = create_context()
        report['opengl'] = ctx.info['GL_RENDERER'] + ' / ' + ctx.info['GL_VERSION']
        ctx.release()
    except Exception as exc:
        report['opengl'] = None
        report['missing'].append('opengl')
        report['next_steps'].append(f'OpenGL 3.3 is required for rendering: {exc}')
    regular, bold = find_fonts(settings, workspace)
    report['fonts'] = {'regular': regular, 'bold': bold}
    if not regular:
        report['missing'].append('cjk_font')
        report['next_steps'].append(FONT_HELP)
    asr_ok = bool(report['packages']['stable_whisper'] and report['packages']['faster_whisper'])
    # Two separate questions: are the packages installed, and is a model checkpoint on disk and configured?
    report['asr'] = {'packages': asr_ok, 'checkpoint': 'missing', 'model': settings['asr']['model'],
                     'configured_path': None, 'found_models': [], 'cuda_devices': 0}
    if asr_ok:
        from .lyrics.asr import cuda_devices, default_search_roots, find_models, model_location
        report['asr']['cuda_devices'] = cuda_devices()
        if report['asr']['cuda_devices']:
            from .lyrics.asr import cuda_libraries
            usable, missing = cuda_libraries()
            report['asr']['cuda_usable'] = usable
            if not usable:
                report['asr']['cuda_problem'] = 'missing ' + ', '.join(missing)
                report['next_steps'].append('An NVIDIA GPU is present but its CUDA libraries are missing (' + ', '.join(missing) + '). '
                                            'Lyric timing will fall back to the CPU automatically (a 5-minute song: ~1-3 min). '
                                            'To use the GPU: pip install nvidia-cublas-cu12 nvidia-cudnn-cu12 (with the mirror in mainland China); '
                                            'or set asr.device = "cpu" to make it explicit.')
        else:
            report['asr']['cuda_usable'] = False
        _, path, present = model_location(settings['asr'], workspace)
        found = find_models(list(search or []) + default_search_roots(settings['asr'], workspace))
        report['asr']['found_models'] = found
        if present:
            report['asr']['checkpoint'] = 'ready'
            report['asr']['configured_path'] = path
        elif found:
            report['asr']['checkpoint'] = 'found_not_configured'
            report['next_steps'].append('Speech models already on this machine: ' + '; '.join(f"{m['model']} at {m['path']}" for m in found[:5])
                                        + '. Ask the user which to use, then: coverbeat init --asr-model-path "<path>". Do not download.')
        else:
            report['next_steps'].append('No speech model found in the usual places. Before any download, ask the user whether they '
                                        'already have a faster-whisper / Whisper model folder; if they name one, run '
                                        'coverbeat doctor --json --search "<folder or its parent>". Only if they have none, '
                                        f"offer the download ({settings['asr']['model']}: large-v3 ~3 GB, medium ~1.5 GB, small ~0.5 GB) "
                                        'and pass --allow-download once they agree (mainland China: set "asr.hf_endpoint").')
        if not report['asr']['cuda_devices'] and 'large' in str(settings['asr']['model']):
            report['next_steps'].append('No CUDA GPU for recognition: large models on CPU are slow; suggest "medium" or "small".')
    else:
        report['next_steps'].append('Lyric timing is optional and needs the ASR packages. If the user already has a Python with '
                                    'stable-ts / faster-whisper, reuse it (see setup.md "Reuse an existing environment"); '
                                    'otherwise: pip install "coverbeat[asr] @ git+https://github.com/CalledDirtyPill/coverbeat" (pulls in PyTorch, 1-3 GB).')
    if not report['packages']['pypinyin']:
        report['next_steps'].append('Optional for Chinese: pip install pypinyin (better matching of homophones).')
    if not has_config:
        report['next_steps'].insert(0, 'No coverbeat.json yet: ask the user the first-run questions, then run "coverbeat init".')
    report['ready_to_render'] = not [m for m in report['missing'] if m in ('moderngl', 'numpy', 'scipy', 'PIL', 'ffmpeg', 'opengl')]
    report['ready_for_lyrics'] = report['ready_to_render'] and asr_ok and report['asr']['checkpoint'] == 'ready' and bool(regular)
    return report
