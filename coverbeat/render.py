"""Render a project with any template: preview clip, full song or a still. Never re-aligns lyrics."""
import copy
import hashlib
import json
import math
import os
import subprocess
import time as clock
from pathlib import Path
from PIL import Image
from . import registry, tuning
from .config import project_id
from .engine.audio import analyze, features_at, file_hash, probe
from .engine.lyrics import configure_fonts
from .engine.subtitles import write_subtitles
from .engine.text import undrawable
from .platform import FONT_HELP, QUALITIES, encoder_args, find_fonts, other_fonts, pick_encoder

ENGINE_VERSION = '0.3.2'
PACKAGE = Path(__file__).resolve().parent


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


OPTIONAL = {'enabled', 'background_art', 'style', 'box', 'fill', 'stroke', 'stroke_alpha', 'stroke_width', 'shadow',
            'neighbor_blur', 'max_font_size', 'spectrum_y', 'spectrum_style', 'balanced_lines', 'accents', 'color_mode'}


def merge_template(base, overrides):
    """Keep the shared template intact; replace only declared project settings."""
    result = copy.deepcopy(base)
    if not isinstance(overrides, dict):
        raise ValueError('template_overrides must be an object')
    for key, value in overrides.items():
        if key not in base:
            if key in OPTIONAL:           # understood by every template even when its JSON does not mention it
                result[key] = copy.deepcopy(value)
                continue
            raise ValueError(f'Unknown template setting: {key}')
        if isinstance(base[key], dict):
            result[key] = merge_template(base[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def validate(project, template, timeline):
    if project.get('schema_version') != 1 or template.get('schema_version') != 1:
        raise ValueError('project and template need schema_version 1')
    if template.get('mode') not in [0, 1, 2]:
        raise ValueError('template mode must be 0 (centre vortex), 1 (side impact) or 2 (camera rush)')
    for name in ['audio_path', 'cover_path', 'timeline_path', 'background_path']:
        if name == 'background_path' and name not in project:
            continue
        if not Path(project[name]).is_file():
            raise FileNotFoundError(project[name])
    if project.get('instrumental', False):
        if timeline.get('segments') != [] or template['layout']['lyrics'].get('enabled', True):
            raise ValueError('an instrumental project needs an empty timeline and layout.lyrics.enabled = false')
    elif not timeline.get('segments'):
        raise ValueError('the timeline has no lyric segments')
    previous = 0.0
    for seg in timeline['segments']:
        if not isinstance(seg.get('text'), str) or not seg['text'].strip():
            raise ValueError('lyric text must not be empty')
        if not (0 <= seg['start'] < seg['end']) or seg['start'] < previous - .001:
            raise ValueError(f'lyric times overlap or go backwards: {seg}')
        previous = seg['end']
    for key in ['primary', 'secondary', 'background']:
        color = template['palette'][key]
        if len(color) != 3 or not all(0 <= x <= 1 for x in color):
            raise ValueError(f'palette.{key} must be three numbers between 0 and 1')
    lyrics = template['layout']['lyrics']
    viewport = lyrics.get('viewport', [0, 0, 1, 1])
    if len(viewport) != 4 or viewport[0] + viewport[2] > 1.001 or viewport[1] + viewport[3] > 1.001:
        raise ValueError('lyrics viewport must be a valid [x, y, width, height] inside the frame')
    for section in project.get('sections', []):
        if not 0 <= section['start'] < section['end'] or not 0 <= section['intensity'] <= 2:
            raise ValueError('invalid section range or intensity')


def section_intensity(project, t):
    base, result = .85, .85
    for section in project.get('sections', []):
        if section['start'] <= t < section['end']:
            distance = min(t - section['start'], section['end'] - t)
            k = min(max(distance / .65, 0), 1)
            k = k * k * (3 - 2 * k)
            result = base + (section['intensity'] - base) * k
    return result


def code_fingerprint():
    digest = hashlib.sha256()
    for path in sorted(p for p in PACKAGE.rglob('*') if p.suffix in ['.py', '.frag', '.vert', '.json'] and '__pycache__' not in p.parts):
        digest.update(path.relative_to(PACKAGE).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


ASPECTS = ('16:9', '9:16')


def frame_size(project, config=None):
    """Output size. --aspect beats the project's "aspect", which beats the width and height in coverbeat.json."""
    config = config or {}
    video = config.get('video', {})
    w, h = video.get('width', 1920), video.get('height', 1080)
    aspect = config.get('aspect') or project.get('aspect')
    if aspect is None:
        return w, h
    if aspect not in ASPECTS:
        raise ValueError(f'aspect must be one of {", ".join(ASPECTS)}')
    return (max(w, h), min(w, h)) if aspect == '16:9' else (min(w, h), max(w, h))


def load_project(project_file, template_override=None, config=None):
    pp = Path(project_file).resolve()
    project = load_json(pp)
    project['id'] = project_id(pp, project)
    for key in ['audio', 'cover', 'timeline']:
        project[key + '_path'] = str((pp.parent / project[key]).resolve())
    from .cover import prepared
    if Path(project['cover_path']).is_file():
        project['cover_path'] = str(prepared(project['cover_path'], project.get('cover_fit'), pp.parent / 'cover_work'))
    tp = registry.template_path(template_override or project['template'])
    base = load_json(tp)
    portrait = base.pop('portrait', None)
    size = frame_size(project, config)
    vertical = size[1] > size[0]
    if vertical and portrait is None:
        raise ValueError(f'{tp.stem} has no 9:16 layout yet. Templates that do: '
                         + ', '.join(t['id'] for t in registry.list_templates() if '9:16' in t['aspects']))
    generated, user = effective_overrides(project, base)
    user_portrait = user.pop('portrait', {})
    if project.get('instrumental') and abs(base['layout']['cover_center'][0] - .5) > .1:
        generated = _deep(generated, {'layout': {'cover_center': [.5, .48]}})   # no lyrics beside it: centre the artwork
    template = merge_template(_deep(base, generated), user)
    if vertical:
        if project.get('instrumental'):
            portrait = _deep(portrait, {'layout': {'cover_center': [.5, .46], 'cover_size': .43}})
        template = merge_template(_deep(template, portrait), user_portrait)
        flip = lambda r: [min(r), max(r)]
        template['fluid']['resolution'] = flip(template['fluid']['resolution'])
        if 'final_resolution' in template.get('pulse', {}):
            template['pulse']['final_resolution'] = flip(template['pulse']['final_resolution'])
    template = tuning.apply(template, project.get('tuning'))
    project['frame'] = size
    image = project.get('background', {}).get('image')
    if project.get('background') is not None:
        project['background_path'] = str((pp.parent / image).resolve()) if image else project['cover_path']
    return pp, project, tp, template


RENDERER_BLOCKS = {'festival', 'pulse', 'shatter', 'popart', 'flow', 'marble'}


def _deep(a, b):
    out = copy.deepcopy(a)
    for key, value in b.items():
        out[key] = _deep(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else copy.deepcopy(value)
    return out


def effective_overrides(project, base):
    """(generated, user): colours shaped from the project's palette for whichever template renders, then user tweaks.
    Renderer-specific blocks meant for another template are skipped, so any project can try any template."""
    from .project import overrides_for
    generated = overrides_for(base, project['palette']) if project.get('palette') else {}
    user = {k: copy.deepcopy(v) for k, v in project.get('template_overrides', {}).items() if k in base or k not in RENDERER_BLOCKS}
    return generated, user


def render(project_file, workspace, config, start=None, duration=None, full=False, still=False, quality='final',
           fps=None, output=None, overwrite=False, template_override=None, timing_confirmed=False, file_size=None, badge=None, log=print):
    pp, project, tp, template = load_project(project_file, template_override, config)
    if not Path(project['timeline_path']).is_file():
        raise ValueError(f'the lyrics of {project["id"]} have no times yet. Either: coverbeat import-timeline (an .lrc or .srt file), '
                         'coverbeat tap (by hand, press space at each line), or coverbeat lyrics (speech recognition)')
    timeline = load_json(project['timeline_path'])
    if full and not timing_confirmed:
        from .lyrics import quality as timing      # "quality" is this function's own draft/final
        check = timing.of_timeline(timeline)
        if check['verdict'] == 'needs_person':
            say = timing.explain(check, project['id'], project.get('language') or config.get('language', 'en'), timeline.get('reference'))
            raise ValueError('not rendered: the lyric timing failed its own check, the video would show lyrics at the wrong time.\n'
                             f'Say to the person: {say["say_to_person"]}\n{say["do_next"]}\n'
                             '(Only if the person has watched a preview and says the lyrics are right: add --timing-confirmed-by-person)')
    validate(project, template, timeline)
    lyrics_cfg = config.get('lyrics', {})
    if lyrics_cfg.get('labels') is not None:
        project['labels'] = lyrics_cfg['labels']
    elif not lyrics_cfg.get('show_gap_labels', True):
        project['labels'] = {'intro': '', 'gap': '', 'outro': ''}
    regular, bold = find_fonts(config, workspace)
    if not regular and timeline['segments']:
        raise RuntimeError(FONT_HELP)
    if regular:
        others = other_fonts(workspace)
        configure_fonts(regular, bold, others)
        shown = [s['text'] for s in timeline['segments']] if template['layout']['lyrics'].get('enabled', True) else []
        if template['layout']['title'].get('enabled', True):
            shown += [project.get('title', ''), project.get('subtitle', '')]
        letters, symbols = undrawable(shown, [bold] + [b for _, b in others])
        if letters:
            raise ValueError(f'this computer has no font for these characters in the lyrics or title: {"".join(letters[:30])} . Ask the person to download a '
                             f'free Noto font for that language (fonts.google.com/noto) into {Path(workspace) / "fonts"}, then try again. '
                             'Arabic, Hebrew and Indian scripts cannot be shown properly yet, even with a font.')
        if symbols:
            log(f'left out, no font has them: {" ".join(symbols)}')
    cache = Path(workspace) / 'cache'
    project['cache_dir'] = str(cache / 'audio')
    video = config['video']
    fps = fps or project.get('fps') or video['fps']
    size = project['frame']
    vertical = size[1] > size[0]
    if quality == 'draft':
        size = (720, 1280) if vertical else (1280, 720)
    data = analyze(project['audio_path'], fps, cache / 'audio')
    total = float(data['duration'])
    if timeline['segments'] and timeline['segments'][-1]['end'] > total + .05:
        raise ValueError('lyrics run past the end of the audio')
    preview = project.get('preview', {})
    start = 0.0 if full else (start if start is not None else preview.get('start', 0))
    duration = total if full else (duration if duration is not None else preview.get('duration', 10))
    if not 0 <= start < total:
        raise ValueError('start must lie inside the song')
    if duration <= 0 or start + duration > total + .001:
        raise ValueError('duration must be positive and stay inside the song')
    start_frame = round(start * fps)
    start = start_frame / fps
    frame_count = 1 if still else (math.ceil(duration * fps) if full else round(duration * fps))
    actual_duration = frame_count / fps
    suffix = '.png' if still else '.mp4'
    if output is None:
        kind = 'full' if full else (f'{start:g}s_still' if still else f'{actual_duration:g}s_preview')
        output = Path(workspace) / config.get('output_dir', 'output') / f"{project['id']}_{tp.stem}{'_9x16' if vertical else ''}_{kind}{suffix}"
    output = Path(output).resolve()
    if output.suffix.lower() != suffix:
        raise ValueError(f'output must end in {suffix}')
    if output.exists() and not overwrite:
        raise FileExistsError(f'{output} exists; pick another name or pass --overwrite')
    input_paths = [Path(project[k + '_path']) for k in ['audio', 'cover', 'timeline', 'background'] if k + '_path' in project] + [pp, tp]
    if output in input_paths:
        raise ValueError('output must not overwrite an input')
    output.parent.mkdir(parents=True, exist_ok=True)
    fingerprints = {str(p): file_hash(p) for p in input_paths}
    code_sha = code_fingerprint()
    prefix = output.with_suffix('')
    temp = output.with_name(output.stem + f'.rendering_{os.getpid()}' + output.suffix)
    log_path = prefix.with_name(prefix.name + '_encode_log.txt')
    began = clock.perf_counter()
    renderer = registry.renderer_class(template)(project, template, timeline['segments'], size, fps, quality)
    log(f'GPU: {renderer.gpu}')
    if badge is None:
        badge = bool(config.get('badge')) and not still
    if badge:
        from .engine.badge import Badge
        badge = Badge(size, template['palette'], bold or regular, data['spectrum'])
    for index in range(start_frame):   # stateful fluids pre-roll so a preview matches the full render
        t = index / fps
        renderer.fluid.step(t, features_at(data, t, fps), section_intensity(project, t))
    warmup = clock.perf_counter() - began
    encoder_name = pick_encoder(video.get('encoder', 'auto'))
    file_size = file_size or video.get('quality', 'high')
    if file_size not in QUALITIES:
        raise ValueError(f'quality must be one of {", ".join(QUALITIES)}')
    encoder = log_file = None
    if not still:
        log_file = log_path.open('wb')
        command = ['ffmpeg', '-hide_banner', '-loglevel', 'warning', '-y',
                   '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{size[0]}x{size[1]}', '-r', str(fps), '-i', 'pipe:0',
                   '-ss', str(start), '-i', project['audio_path'], '-map', '0:v:0', '-map', '1:a:0',
                   '-vf', 'scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,'
                          'setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
                   '-t', str(actual_duration), *encoder_args(encoder_name, file_size), '-pix_fmt', 'yuv420p',
                   '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709', '-color_range', 'tv',
                   '-c:a', 'aac', '-b:a', '320k', '-ar', '48000', '-movflags', '+faststart', str(temp)]
        encoder = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log_file)
    render_began = clock.perf_counter()
    last = clock.perf_counter()
    try:
        for offset in range(frame_count):
            t = (start_frame + offset) / fps
            features = features_at(data, t, fps)
            intensity = section_intensity(project, t)
            renderer.fluid.step(t, features, intensity)
            rgb = renderer.frame(t, features, intensity, features_at(data, t - 1 / fps, fps),
                                 section_intensity(project, t - 1 / fps))
            if badge:
                rgb = badge.apply(rgb, size, [features_at(data, t - k / fps, fps)['spectrum'] for k in range(3)])
            if still:
                Image.frombytes('RGB', size, rgb).save(temp)
            else:
                encoder.stdin.write(rgb)
            if clock.perf_counter() - last > 10:
                log(f'frames {offset + 1}/{frame_count}')
                last = clock.perf_counter()
        if encoder:
            encoder.stdin.close()
            if encoder.wait() != 0:
                raise RuntimeError(f'ffmpeg failed; see {log_path}')
    finally:
        if encoder and encoder.poll() is None:
            encoder.terminate()
            encoder.wait()
        if log_file:
            log_file.close()
    metrics = renderer.fluid.metrics()
    if not metrics['finite']:
        raise RuntimeError('the fluid produced non-finite values; output not published')
    for path in input_paths:
        if file_hash(path) != fingerprints[str(path)]:
            raise RuntimeError(f'input changed during the render; output not published: {path}')
    temp.replace(output)
    manifest = {'engine_version': ENGINE_VERSION, 'code_sha256': code_sha, 'project_config': str(pp),
                'template_config': str(tp), 'template': template,
                'inputs': {str(p): fingerprints[str(p)] for p in input_paths},
                'lyric_review_status': project.get('lyric_review', {}).get('status', timeline.get('status', 'unspecified')),
                'render': {'start': start, 'duration': actual_duration, 'frames': frame_count, 'fps': fps, 'size': size,
                           'quality': quality, 'gpu': renderer.gpu, 'encoder': None if still else encoder_name, 'file_size': file_size, 'badge': bool(badge),
                           'warmup_seconds': round(warmup, 2), 'render_seconds': round(clock.perf_counter() - render_began, 2)},
                'output': str(output)}
    if not still:
        manifest['media'] = probe(output)
        if timeline['segments']:
            manifest['subtitles'] = write_subtitles(timeline['segments'], prefix, start, actual_duration)
    prefix.with_name(prefix.name + '_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    if not still and log_path.exists() and log_path.stat().st_size == 0:
        log_path.unlink()
    log(f'done: {output} (encoder {manifest["render"]["encoder"]}, {manifest["render"]["render_seconds"]} s)')
    return output
