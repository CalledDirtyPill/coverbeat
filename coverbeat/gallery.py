"""Show choices as pictures: every template (or every colour preset) on the user's own cover and song, one labelled sheet."""
import json
import math
import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from . import registry
from .config import project_id
from .platform import find_fonts
from .render import frame_size, render

PRESETS = {
    'from_cover': None,
    'neon_pink':  {'primary': [1.0, 0.16, 0.55], 'secondary': [0.1, 0.8, 1.0], 'background': [0.02, 0.004, 0.025],
                   'accents': [[0.62, 0.3, 1.0], [1.0, 0.85, 0.2]]},
    'ice':        {'primary': [0.45, 0.85, 1.0], 'secondary': [0.75, 0.6, 1.0], 'background': [0.004, 0.012, 0.03],
                   'accents': [[0.9, 0.97, 1.0], [0.2, 0.45, 1.0]]},
    'sunset':     {'primary': [1.0, 0.45, 0.12], 'secondary': [1.0, 0.18, 0.45], 'background': [0.03, 0.006, 0.012],
                   'accents': [[1.0, 0.8, 0.25], [0.55, 0.2, 0.9]]},
    'gold':       {'primary': [1.0, 0.72, 0.22], 'secondary': [1.0, 0.45, 0.1], 'background': [0.02, 0.012, 0.004],
                   'accents': [[1.0, 0.92, 0.7], [0.9, 0.25, 0.15]]},
    'forest':     {'primary': [0.3, 1.0, 0.55], 'secondary': [0.1, 0.7, 0.9], 'background': [0.003, 0.02, 0.012],
                   'accents': [[0.85, 1.0, 0.3], [0.2, 0.4, 1.0]]},
    'violet':     {'primary': [0.65, 0.3, 1.0], 'secondary': [1.0, 0.3, 0.8], 'background': [0.015, 0.004, 0.03],
                   'accents': [[0.3, 0.6, 1.0], [1.0, 0.75, 0.9]]},
    'cover_multi': None,
    'rainbow':    {'primary': [1.0, 0.2, 0.3], 'secondary': [0.15, 0.6, 1.0], 'background': [0.012, 0.01, 0.02], 'mix': 'all',
                   'accents': [[1.0, 0.75, 0.1], [0.2, 0.95, 0.45], [0.7, 0.3, 1.0], [1.0, 0.45, 0.1]]},
    'candy':      {'primary': [1.0, 0.35, 0.65], 'secondary': [0.35, 0.8, 1.0], 'background': [0.02, 0.008, 0.02], 'mix': 'all',
                   'accents': [[1.0, 0.8, 0.4], [0.7, 0.5, 1.0], [0.45, 1.0, 0.8]]},
    'vaporwave':  {'primary': [1.0, 0.25, 0.75], 'secondary': [0.1, 0.9, 0.95], 'background': [0.016, 0.006, 0.035], 'mix': 'all',
                   'accents': [[0.5, 0.3, 1.0], [1.0, 0.6, 0.35], [0.2, 0.45, 1.0]]},
    'mono':       {'primary': [0.95, 0.95, 0.95], 'secondary': [0.6, 0.65, 0.75], 'background': [0.008, 0.008, 0.01],
                   'accents': [[1.0, 1.0, 1.0], [0.4, 0.45, 0.55]]},
}
PRESET_NAMES = {'from_cover': '取自封面', 'neon_pink': '霓虹粉', 'ice': '冰蓝', 'sunset': '落日', 'gold': '鎏金',
                'forest': '森绿', 'violet': '紫罗兰', 'mono': '黑白',
                'cover_multi': '封面多色', 'rainbow': '彩虹', 'candy': '糖果', 'vaporwave': '蒸汽波'}


def preset_palette(name, cover):
    from .project import many_from_cover, palette_from_cover
    if name not in PRESETS:
        raise ValueError(f'unknown preset {name}; choose from {", ".join(PRESETS)}')
    return dict(dict(PRESETS[name], chosen=True) if PRESETS[name] else (many_from_cover(cover) if name == 'cover_multi' else palette_from_cover(cover)))


def parse_hex(value):
    value = value.strip().lstrip('#')
    if len(value) != 6:
        raise ValueError(f'expected a colour like #ff3366, got {value}')
    return [round(int(value[i:i + 2], 16) / 255, 3) for i in (0, 2, 4)]


def _moment(project, folder, workspace=None):
    """A frame that shows the template at its best: just after a drop where a lyric line is being sung,
    else just after the first drop, else late in the preview window."""
    audio = (folder / project['audio']).resolve()
    preview = project.get('preview', {'start': 0, 'duration': 10})
    fallback = preview['start'] + min(7.0, preview.get('duration', 10) * .7)
    try:
        from .engine.audio import file_hash
        from .engine.events import detect
        cache = Path(workspace or folder) / 'cache' / 'audio'
        drops = detect(str(audio), 30, cache, file_hash(audio))['drops']
    except Exception:
        return audio, fallback
    timeline = folder / project.get('timeline', 'timeline.json')
    segments = json.loads(timeline.read_text(encoding='utf-8')).get('segments', []) if timeline.is_file() else []
    for d in drops:
        if any(s['start'] <= d + .6 < s['end'] for s in segments):
            return audio, d + .6
    if drops and not segments:
        return audio, drops[0] + .6
    return audio, fallback


def _load(project_file):
    project = json.loads(project_file.read_text(encoding='utf-8-sig'))
    project['id'] = project_id(project_file, project)
    return project


def _temp_project(project_file, workspace, moment):
    """A throwaway copy whose timeline shows the first lyric lines around the chosen frame, if not timed yet."""
    src = Path(project_file)
    project = _load(src)
    folder = src.parent
    temp = Path(workspace) / 'cache' / 'gallery' / project['id']
    if temp.exists():
        shutil.rmtree(temp)
    temp.mkdir(parents=True)
    for key in ('audio', 'cover', 'lyrics_source'):
        if key in project:
            project[key] = str((folder / project[key]).resolve())
    if project.get('background', {}).get('image'):
        project['background']['image'] = str((folder / project['background']['image']).resolve())
    timeline = folder / project['timeline']
    data = json.loads(timeline.read_text(encoding='utf-8')) if timeline.is_file() else {'segments': []}
    if not data.get('segments') and project.get('lyrics_source'):
        from .lyrics.pipeline import read_lyrics
        lines = read_lyrics(project['lyrics_source'])[:3]
        data = {'segments': [{'start': round(max(0.1, moment - 1.0 + 2.5 * i), 2), 'end': round(max(0.1, moment - 1.0 + 2.5 * i) + 2.4, 2),
                              'text': line} for i, line in enumerate(lines)]}
    (temp / 'timeline.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    project['timeline'] = 'timeline.json'
    project['instrumental'] = not data['segments']
    if project['instrumental']:
        project.setdefault('template_overrides', {}).setdefault('layout', {})['lyrics'] = {'enabled': False}
    target = temp / 'project.json'
    target.write_text(json.dumps(project, ensure_ascii=False), encoding='utf-8')
    return target, project


def _sheet(tiles, labels, out, columns=4, config=None, workspace=None):
    width, height = tiles[0].size
    rows = math.ceil(len(tiles) / columns)
    bar = int(height * .12) if width > height else int(width * .1)
    sheet = Image.new('RGB', (columns * width, rows * (height + bar)), (14, 14, 18))
    regular, bold = find_fonts(config or {}, workspace)
    face = ImageFont.truetype(bold, int(bar * .5)) if bold else ImageFont.load_default()
    draw = ImageDraw.Draw(sheet)
    for i, (tile, label) in enumerate(zip(tiles, labels)):
        x, y = (i % columns) * width, (i // columns) * (height + bar)
        sheet.paste(tile, (x, y))
        draw.text((x + int(bar * .4), y + height + bar // 2), label, font=face, fill=(240, 240, 240), anchor='lm')
    sheet.save(out, quality=88)
    return out


def templates_sheet(project_file, workspace, config, out=None, width=480, log=print):
    project_file = Path(project_file)
    project = _load(project_file)
    _, moment = _moment(project, project_file.parent, workspace)
    temp, temp_project = _temp_project(project_file, workspace, moment)
    tiles, labels = [], []
    w, h = frame_size(project, config)
    for t in registry.list_templates():
        if not temp_project['instrumental'] and not t['lyrics'] or h > w and '9:16' not in t['aspects']:
            continue
        still = temp.parent / f"{t['id']}.png"
        render(temp, workspace, config, start=moment, still=True, quality='draft', output=still, overwrite=True,
               template_override=t['id'], log=lambda *_: None)
        image = Image.open(still).convert('RGB')
        tiles.append(image.resize((width, int(width * image.height / image.width)) if image.width > image.height else (360, 640)))
        labels.append(f"{t['id']}  {t['name']}")
        log(f"rendered {t['id']}")
    out = Path(out or Path(workspace) / config.get('output_dir', 'output') / f"{project['id']}_templates.jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    return _sheet(tiles, labels, out, config=config, workspace=workspace)


def cover_sheet(project_file, workspace, config, out=None, width=480, log=print):
    """The three ways of making the cover square, in the project's own template."""
    from .cover import FITS, LABELS
    project_file = Path(project_file)
    project = _load(project_file)
    _, moment = _moment(project, project_file.parent, workspace)
    temp, _ = _temp_project(project_file, workspace, moment)
    language = 'zh' if (project.get('language') or config.get('language', 'en')).startswith('zh') else 'en'
    tiles, labels = [], []
    for fit in FITS:
        data = json.loads(temp.read_text(encoding='utf-8'))
        data['cover_fit'] = dict(project.get('cover_fit') or {}, fit=fit)
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        still = temp.parent / f'cover_{fit}.png'
        render(temp, workspace, config, start=moment, still=True, quality='draft', output=still, overwrite=True, log=lambda *_: None)
        image = Image.open(still).convert('RGB')
        tiles.append(image.resize((width, int(width * image.height / image.width)) if image.width > image.height else (360, 640)))
        labels.append(f'{fit}  {LABELS[language][fit].split("（")[0].split(" (")[0]}')
        log(f'rendered {fit}')
    out = Path(out or Path(workspace) / config.get('output_dir', 'output') / f"{project['id']}_cover.jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    return _sheet(tiles, labels, out, columns=3, config=config, workspace=workspace)


def palettes_sheet(project_file, workspace, config, template=None, out=None, width=480, log=print):
    project_file = Path(project_file)
    project = _load(project_file)
    _, moment = _moment(project, project_file.parent, workspace)
    temp, temp_project = _temp_project(project_file, workspace, moment)
    template = template or project['template']
    tiles, labels = [], []
    for name, preset in PRESETS.items():
        data = json.loads(temp.read_text(encoding='utf-8'))
        data['palette'] = preset_palette(name, data['cover'])
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        still = temp.parent / f'palette_{name}.png'
        render(temp, workspace, config, start=moment, still=True, quality='draft', output=still, overwrite=True,
               template_override=template, log=lambda *_: None)
        image = Image.open(still).convert('RGB')
        tiles.append(image.resize((width, int(width * image.height / image.width)) if image.width > image.height else (360, 640)))
        labels.append(f'{name}  {PRESET_NAMES[name]}')
        log(f'rendered {name}')
    out = Path(out or Path(workspace) / config.get('output_dir', 'output') / f"{project['id']}_{template}_colours.jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    return _sheet(tiles, labels, out, config=config, workspace=workspace)


def knob_sheet(project_file, workspace, config, knob, template=None, values=(0.0, .5, 1.0, 2.0), out=None, width=480, log=print):
    """The same frame with one tuning knob at several strengths."""
    from .tuning import KNOBS, WAVEFORMS
    if knob == 'waveform':
        values = [w for w in WAVEFORMS if w != 'none']
    project_file = Path(project_file)
    project = _load(project_file)
    _, moment = _moment(project, project_file.parent, workspace)
    temp, _ = _temp_project(project_file, workspace, moment)
    tiles, labels = [], []
    for value in [max(v, .4) if knob == 'lyric_size' else v for v in values]:
        data = json.loads(temp.read_text(encoding='utf-8'))
        if knob == 'waveform':
            data.setdefault('template_overrides', {}).setdefault('layout', {})['spectrum_style'] = value
        else:
            data.setdefault('tuning', {})[knob] = value
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        still = temp.parent / f'{knob}_{value}.png'
        render(temp, workspace, config, start=moment, still=True, quality='draft', output=still, overwrite=True,
               template_override=template, log=lambda *_: None)
        image = Image.open(still).convert('RGB')
        tiles.append(image.resize((width, int(width * image.height / image.width)) if image.width > image.height else (360, 640)))
        labels.append(f'{knob} {value}  {WAVEFORMS[value]}' if knob == 'waveform' else f'{knob} {value:g}  {KNOBS[knob][0]}')
    out = Path(out or Path(workspace) / config.get('output_dir', 'output') / f"{project['id']}_{knob}.jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    return _sheet(tiles, labels, out, config=config, workspace=workspace)
