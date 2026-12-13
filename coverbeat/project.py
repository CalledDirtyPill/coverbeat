"""Create a song project: paths, template, a palette taken from the artwork, section intensities and a preview."""
import colorsys
import json
import re
from pathlib import Path
import numpy as np
from PIL import Image
from . import registry
from .registry import renderer_name
from .engine.audio import analyze, file_hash
from .engine.events import detect


def slug(name):
    text = re.sub(r'[^\w\-]+', '_', name, flags=re.UNICODE).strip('_')
    return text or 'song'


def _rel(path, folder):
    path, folder = Path(path).resolve(), Path(folder).resolve()
    try:
        return Path(path).relative_to(folder).as_posix()
    except ValueError:
        import os
        try:
            return Path(os.path.relpath(path, folder)).as_posix()
        except ValueError:          # another drive on Windows
            return path.as_posix()


def palette_from_cover(cover):
    """Two vivid hues from the artwork, lifted to neon brightness, plus a near-black tinted background."""
    image = Image.open(cover).convert('RGB').resize((96, 96))
    pixels = np.asarray(image, dtype=np.float32).reshape(-1, 3) / 255
    hsv = np.array([colorsys.rgb_to_hsv(*p) for p in pixels])
    vivid = hsv[(hsv[:, 1] > .35) & (hsv[:, 2] > .3)]
    if len(vivid) < 40:
        vivid = hsv[hsv[:, 2] > .2] if (hsv[:, 2] > .2).sum() > 40 else hsv
    bins = np.histogram(vivid[:, 0], bins=24, range=(0, 1), weights=vivid[:, 1] * vivid[:, 2])[0]
    first = int(np.argmax(bins))
    distance = np.minimum(np.abs(np.arange(24) - first), 24 - np.abs(np.arange(24) - first))
    second_bins = np.where(distance >= 5, bins, -1)
    second = int(np.argmax(second_bins)) if second_bins.max() > bins[first] * .15 else (first + 10) % 24
    hues = [(first + .5) / 24, (second + .5) / 24]
    primary = colorsys.hsv_to_rgb(hues[0], .85, 1.0)
    secondary = colorsys.hsv_to_rgb(hues[1], .8, 1.0)
    background = colorsys.hsv_to_rgb(hues[1], .7, .03)
    accents = [colorsys.hsv_to_rgb((hues[0] + .5) % 1, .7, 1.0), colorsys.hsv_to_rgb((hues[0] + .06) % 1, .75, 1.0)]
    r = lambda c: [round(float(x), 3) for x in c]
    return {'primary': r(primary), 'secondary': r(secondary), 'background': r(background), 'accents': [r(a) for a in accents]}


def many_from_cover(cover, count=6):
    """Up to `count` different hues that really occur in the artwork, strongest first, as a palette mixed all at once."""
    palette = palette_from_cover(cover)
    image = Image.open(cover).convert('RGB').resize((96, 96))
    hsv = np.array([colorsys.rgb_to_hsv(*p) for p in np.asarray(image, dtype=np.float32).reshape(-1, 3) / 255])
    hsv = hsv[(hsv[:, 1] > .25) & (hsv[:, 2] > .2)]
    bins = np.histogram(hsv[:, 0], bins=36, range=(0, 1), weights=hsv[:, 1] * hsv[:, 2])[0] if len(hsv) else np.zeros(36)
    chosen = []
    for k in np.argsort(-bins):
        if len(chosen) < count and bins[k] > bins.max() * .02 and all(min(abs(k - c), 36 - abs(k - c)) >= 3 for c in chosen):
            chosen.append(int(k))
    if len(chosen) < 3:                      # a nearly single-coloured cover: keep its two lights and their accents
        near = lambda c, shift: [round(x, 3) for x in colorsys.hsv_to_rgb((colorsys.rgb_to_hsv(*c)[0] + shift) % 1, .8, 1.0)]
        return dict(palette, mix='all', accents=[near(palette['primary'], .05), near(palette['secondary'], -.05)])
    colours = [[round(x, 3) for x in colorsys.hsv_to_rgb((k + .5) / 36, .82, 1.0)] for k in chosen]
    return {'primary': colours[0], 'secondary': colours[1], 'background': palette['background'], 'accents': colours[2:], 'mix': 'all'}


def overrides_for(template, palette):
    out = {'palette': {k: palette[k] for k in ('primary', 'secondary', 'background')}}
    colours = [palette['primary'], palette['secondary']] + list(palette.get('accents', []))
    mix = palette.get('mix', 'drop')
    for block in ('festival', 'popart', 'flow', 'vinyl'):
        if block in template:
            out[block] = {'colors': colours}
    if 'marble' in template:
        out['marble'] = {'colors': colours, 'tint': 1.0 if palette.get('chosen') else 0.0}
    if 'pulse' in template:
        out['pulse'] = {'accents': colours[2:] if 'mix' in palette else colours[2:3], 'color_mode': mix}
    elif renderer_name(template) == 'classic' and mix != 'drop':
        out['fluid'] = {'colors': colours}
    return out


def plan_from_events(audio, fps, cache):
    events = detect(str(audio), fps, cache, file_hash(audio))
    total = events['duration']
    points = sorted(set([0.0] + events['builds'] + events['drops'] + [round(total, 3)]))
    sections = []
    for a, b in zip(points, points[1:]):
        if b - a < .05:
            continue
        in_drop = any(abs(a - d) < .01 for d in events['drops'])
        sections.append({'start': round(a, 3), 'end': round(b, 3), 'intensity': 1.25 if in_drop else .75})
    # Preview: the build-up into the first well-prepared drop; otherwise the loudest ten seconds.
    preview = None
    for b, d in zip(events['builds'], events['drops']):
        if d - b >= 2.5 and d + 4 <= total:
            preview = {'start': round(max(0.0, d - 6.5), 2), 'duration': 10}
            break
    if preview is None and events['drops']:
        d = events['drops'][min(1, len(events['drops']) - 1)]
        preview = {'start': round(max(0.0, min(d - 3, total - 10)), 2), 'duration': 10}
    if preview is None:
        rms = analyze(audio, fps, cache)['rms']
        window = int(10 * fps)
        sums = np.convolve(rms, np.ones(window), 'valid') if len(rms) > window else [0]
        preview = {'start': round(float(np.argmax(sums)) / fps, 2), 'duration': min(10, round(total, 2))}
    return sections, preview, events


def inspect_inputs(audio, cover, lyrics=None, timeline=None):
    """Check the materials before anything slow happens; problems come back as plain sentences for the agent."""
    from .engine.audio import probe
    from .lyrics.pipeline import read_text_any
    info, problems = {}, []
    try:
        meta = probe(audio)
        stream = next(s for s in meta['streams'] if s['codec_type'] == 'audio')
        info['audio'] = {'seconds': round(float(meta['format']['duration']), 2), 'codec': stream['codec_name'],
                         'sample_rate': int(stream.get('sample_rate', 0)), 'channels': stream.get('channels')}
        if info['audio']['seconds'] < 20:
            problems.append(f"the audio is only {info['audio']['seconds']} s long")
    except Exception as exc:
        raise ValueError(f'cannot read the audio file {audio}: {exc}')
    try:
        with Image.open(cover) as image:
            w, h = image.size
            if image.getexif().get(0x0112) in (5, 6, 7, 8):     # a phone photo taken upright
                w, h = h, w
        info['cover'] = {'width': w, 'height': h}
        from .cover import is_square
        info['cover']['square'] = is_square(w, h)
        if not info['cover']['square']:
            problems.append(f'the cover is {w}x{h}, not square: until the person chooses, it is shown whole with a blurred fill (see ask_person)')
        if min(w, h) < 600:
            problems.append(f'the cover is small ({w}x{h}); it will look soft at 1080p (1000 px or more is best)')
    except Exception as exc:
        raise ValueError(f'cannot read the cover image {cover}: {exc}')
    if lyrics:
        text, encoding = read_text_any(lyrics)
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        info['lyrics'] = {'lines': len(lines), 'encoding': encoding, 'first_line': lines[0] if lines else ''}
        if encoding != 'utf-8-sig':
            problems.append(f'the lyric sheet is {encoding}, not UTF-8; it was read correctly')
        if not lines:
            raise ValueError(f'the lyric sheet {lyrics} is empty')
    if timeline:
        from .timeline_io import read
        segments, _, _ = read(timeline)
        info['lyrics'] = {'lines': len(segments), 'timed': True, 'first_line': segments[0]['text']}
    info['problems'] = problems
    return info


def create(workspace, config, name, audio, cover, lyrics=None, template=None, language=None, title=None, timeline=None, log=print):
    workspace = Path(workspace)
    inputs = inspect_inputs(audio, cover, lyrics, timeline)
    template_id = template or config['workflow'].get('default_template', 'neon_pulse')
    template_data = json.loads(registry.template_path(template_id).read_text(encoding='utf-8-sig'))
    instrumental = lyrics is None and timeline is None
    if instrumental and template_data['layout']['lyrics'].get('enabled', True):
        log(f'no lyrics given: {template_id} shows lyrics, so lyrics are switched off for this project')
    folder = workspace / 'projects' / slug(name)
    if (folder / 'project.json').exists():
        raise FileExistsError(f'{folder / "project.json"} exists')
    folder.mkdir(parents=True, exist_ok=True)
    palette = palette_from_cover(cover)
    fps = config['video']['fps']
    sections, preview, events = plan_from_events(Path(audio).resolve(), fps, workspace / 'cache' / 'audio')
    overrides = {}
    if instrumental:
        overrides['layout'] = {'lyrics': {'enabled': False}, 'title': {'enabled': False}}
    project = {'schema_version': 1, 'id': slug(name), 'title': title or name, 'subtitle': '',
               'language': language or config.get('language', 'zh'),
               'audio': _rel(audio, folder), 'cover': _rel(cover, folder),
               'timeline': 'timeline.json', 'template': template_id,
               'palette': palette, 'template_overrides': overrides,
               'instrumental': instrumental, 'preview': preview, 'sections': sections}
    if lyrics or timeline:
        if lyrics:
            project['lyrics_source'] = _rel(lyrics, folder)
        project['lyric_review'] = {'status': 'not_started'}
    else:
        (folder / 'timeline.json').write_text(json.dumps({'segments': []}) + '\n', encoding='utf-8')
    path = folder / 'project.json'
    path.write_text(json.dumps(project, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    log(f'project: {path}')
    log(f"drops at {events['drops']}; preview {preview['start']}s +{preview['duration']}s; palette {palette['primary']} / {palette['secondary']}")
    inputs['drops'] = events['drops']
    inputs['build_ups'] = [b for b, d in zip(events['builds'], events['drops']) if d - b >= 1.5]
    return path, inputs
