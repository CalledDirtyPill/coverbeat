"""Workspace settings in coverbeat.json. The agent fills these in by asking the user on first run."""
import copy
import json
import os
from pathlib import Path

CONFIG_NAME = 'coverbeat.json'
DEFAULTS = {
    'schema_version': 1,
    'language': 'zh',                 # lyric language default: zh | en (other Whisper codes work for ASR)
    'video': {'width': 1920, 'height': 1080, 'fps': 30, 'encoder': 'auto',
              'quality': 'high'},        # high (about 150 MB a minute) | medium | small
    'fonts': {'regular': '', 'bold': ''},
    'asr': {
        'enabled': True,
        'model': 'large-v3',          # large-v3 (best, ~3 GB, wants a GPU) | medium | small (CPU-friendly)
        'device': 'auto',             # auto | cuda | cpu
        'compute_type': 'auto',       # auto -> float16 on cuda, int8 on cpu
        'download_root': 'models',
        'allow_download': False,      # never fetch a model unless the user agreed
        'hf_endpoint': '',            # model mirror, e.g. https://hf-mirror.com in mainland China
    },
    'lyrics': {
        'mismatch_policy': 'ask',     # ask | keep_user_text | follow_audio
        'show_gap_labels': True,      # a ♪ between lyric lines (intro, instrumental breaks, outro)
        'labels': None,               # override, e.g. {"intro": "", "gap": "", "outro": ""}
    },
    'workflow': {'sample_first': True, 'sample_seconds': 10, 'default_template': 'neon_pulse'},
    'badge': None,                    # the small coverbeat badge in a corner: None = not asked yet (then off), True, False
    'mirror': 'none',                 # none | cn (cn: models via hf-mirror.com; agents use a domestic pip index)
    'output_dir': 'output',
    'extra_templates': [],
    'extra_shaders': [],
}


def merged(base, override):
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merged(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load(workspace):
    path = Path(workspace) / CONFIG_NAME
    data = json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else {}
    return merged(DEFAULTS, data), path.is_file()


def save(workspace, data):
    path = Path(workspace) / CONFIG_NAME
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return path


def edit_project(path, change):
    """Change a project.json: change(project) edits what is in the file *now*, so nothing another command wrote meanwhile is lost."""
    path = Path(path)
    project = json.loads(path.read_text(encoding='utf-8-sig'))
    change(project)
    part = path.with_name(f'{path.name}.{os.getpid()}')
    part.write_text(json.dumps(project, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    part.replace(path)
    return project


def project_id(path, project):
    """What commands call this project: the name of its folder, also when the folder was copied from another project."""
    folder = Path(path).resolve().parent
    return folder.name if folder.parent.name == 'projects' else project.get('id') or folder.name


def user_dir():
    """What belongs to the person rather than to one workspace."""
    return Path(os.environ.get('COVERBEAT_HOME') or Path.home() / '.coverbeat')


def load_user():
    try:
        data = json.loads((user_dir() / 'settings.json').read_text(encoding='utf-8-sig'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_user(data):
    user_dir().mkdir(parents=True, exist_ok=True)
    (user_dir() / 'settings.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def resolve(workspace, value):
    path = Path(value).expanduser()
    return path if path.is_absolute() else Path(workspace) / path
