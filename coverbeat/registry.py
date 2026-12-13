"""Templates and renderers are discovered, not hard-wired, so new looks can be added without touching core code.

A template is a JSON file. Its optional "renderer" names the class that draws it:
  - a built-in name: "classic", "festival", "pulse", "shatter", "popart", "flow", "vinyl", "marble"
  - or "package.module:ClassName" for a renderer you wrote yourself.
Templates and shaders are searched in this order: extra folders from coverbeat.json, <workspace>/templates and
<workspace>/shaders, then the built-in folders of this package. A workspace file with the same name wins.
"""
import importlib
import json
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
BUILTIN_RENDERERS = {
    'classic': 'coverbeat.engine.gpu:Renderer',
    'festival': 'coverbeat.renderers.festival:FestivalRenderer',
    'popart': 'coverbeat.renderers.festival:PopArtRenderer',
    'marble': 'coverbeat.renderers.marble:MarbleRenderer',
    'flow': 'coverbeat.renderers.festival:FlowRenderer',
    'vinyl': 'coverbeat.renderers.festival:VinylRenderer',
    'pulse': 'coverbeat.renderers.pulse:PulseRenderer',
    'shatter': 'coverbeat.renderers.shatter:ShatterRenderer',
}
_search = {'templates': [], 'shaders': []}


def configure(workspace=None, config=None):
    """Set the search folders. Called once by the CLI before anything renders."""
    config = config or {}
    for kind in ('templates', 'shaders'):
        folders = [Path(p).expanduser() for p in config.get('extra_' + kind, [])]
        if workspace:
            folders.append(Path(workspace) / kind)
        folders.append(PACKAGE / kind)
        _search[kind] = [f for f in folders if f.is_dir()]


def _folders(kind):
    return _search[kind] or [PACKAGE / kind]


def find_shader(name):
    for folder in _folders('shaders'):
        path = folder / name
        if path.is_file():
            return path
    raise FileNotFoundError(f'Shader {name} not found in: ' + ', '.join(map(str, _folders('shaders'))))


def template_path(name):
    supplied = Path(name)
    if supplied.suffix == '.json' and supplied.is_file():
        return supplied.resolve()
    for folder in _folders('templates'):
        path = folder / (name + '.json')
        if path.is_file():
            return path
    raise FileNotFoundError(f'Template {name} not found. Run "coverbeat templates" to list them.')


def list_templates():
    seen, result = set(), []
    for folder in _folders('templates'):
        for path in sorted(folder.glob('*.json')):
            if path.stem in seen:
                continue
            seen.add(path.stem)
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            result.append({'id': path.stem, 'name': data.get('name', path.stem), 'name_en': data.get('name_en', ''),
                           'renderer': renderer_name(data),
                           'aspects': ['16:9'] + (['9:16'] if 'portrait' in data else []), 'lyrics': data['layout']['lyrics'].get('enabled', True),
                           'description': data.get('description', ''), 'path': str(path)})
    return result


def renderer_name(template):
    if 'renderer' in template:
        return template['renderer']
    # Older templates declare their renderer by carrying its settings block.
    for key in ('marble', 'shatter', 'pulse', 'popart', 'flow', 'vinyl', 'festival'):
        if key in template:
            return key
    return 'classic'


def renderer_class(template):
    target = renderer_name(template)
    target = BUILTIN_RENDERERS.get(target, target)
    if ':' not in target:
        raise ValueError(f'Unknown renderer "{target}". Use one of {sorted(BUILTIN_RENDERERS)} or "module:Class".')
    module, _, name = target.partition(':')
    return getattr(importlib.import_module(module), name)
