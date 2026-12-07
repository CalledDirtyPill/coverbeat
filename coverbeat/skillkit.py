"""Put the agent skill that comes with this package where agents look for it: `coverbeat skill`."""
import hashlib
import json
import shutil
from pathlib import Path
from . import __version__

MARK = '.coverbeat.json'


def source():
    here = Path(__file__).resolve().parent
    for folder in (here / 'skill', here.parent / 'skill' / 'coverbeat'):      # installed; a checkout
        if (folder / 'SKILL.md').is_file():
            return folder
    raise FileNotFoundError('the skill files are missing from this installation; reinstall coverbeat')


def targets(home=None):
    """The skills folders of the agents on this machine."""
    home = Path(home or Path.home())
    found = [home / '.claude' / 'skills'] if (home / '.claude').is_dir() else []
    if (home / '.agents' / 'skills').is_dir():
        found.append(home / '.agents' / 'skills')           # shared by Codex and others
    elif (home / '.codex').is_dir():
        found.append(home / '.codex' / 'skills')
    return found or [home / '.claude' / 'skills']


def _files(folder):
    skip = {MARK, '__init__.py'}
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob('*'))
            if p.is_file() and p.name not in skip and '__pycache__' not in p.parts}


def _mark(folder):
    try:
        return json.loads((folder / MARK).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def install(to=None, overwrite=False):
    origin = source()
    wanted = _files(origin)
    result = {'installed': [], 'kept': []}
    for skills in ([Path(to).expanduser().resolve()] if to else targets()):
        target = skills / 'coverbeat'
        if target.is_dir() and not overwrite:
            now, mark = _files(target), _mark(target)
            if now != wanted and (mark is None or any(now.get(name) not in (None, sha) for name, sha in mark['files'].items())):
                result['kept'].append({'folder': str(target), 'why': 'it holds files changed by hand, or copied there by hand; '
                                                                    'add --overwrite to replace them (ask the person first)'})
                continue
        target.mkdir(parents=True, exist_ok=True)
        for name in (_mark(target) or {'files': {}})['files']:                # gone from this version
            if name not in wanted:
                (target / name).unlink(missing_ok=True)
        for name in wanted:
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origin / name, target / name)
        (target / MARK).write_text(json.dumps({'version': __version__, 'files': wanted}, indent=1), encoding='utf-8')
        result['installed'].append(str(target))
    result['read_now'] = str(origin / 'SKILL.md')
    result['next'] = 'An agent doing this: read the file in read_now and carry on. A person: start a new conversation and ask for a music video.'
    return result


def outdated(home=None):
    """Installed copies of the skill that belong to another version of the package."""
    return [str(s / 'coverbeat') for s in targets(home) if (_mark(s / 'coverbeat') or {}).get('version', __version__) != __version__]
