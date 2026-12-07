"""Bring existing lyric timings into a project: coverbeat or older JSON timelines, LRC or SRT."""
import json
import re
from pathlib import Path

LRC = re.compile(r'\[(\d+):(\d+(?:\.\d+)?)\]')
SRT_TIME = re.compile(r'(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)')


def _from_json(data):
    rows = data.get('segments', data) if isinstance(data, dict) else data
    out = []
    for row in rows:
        text = row.get('text') or row.get('lyric') or row.get('line') or ''
        start = row.get('start', row.get('begin'))
        end = row.get('end', row.get('stop'))
        if text.strip() and start is not None:
            seg = {'start': float(start), 'end': float(end) if end is not None else None, 'text': text.strip()}
            if isinstance(row.get('display_lines'), list):
                seg['display_lines'] = row['display_lines']
            out.append(seg)
    return out


def _from_lrc(text):
    out = []
    for line in text.splitlines():
        stamps = LRC.findall(line)
        words = LRC.sub('', line).strip()
        for minutes, seconds in stamps:
            out.append({'start': int(minutes) * 60 + float(seconds), 'end': None, 'text': words})
    out.sort(key=lambda s: s['start'])
    result = []
    for i, seg in enumerate(out):      # a blank timestamped line only ends the line before it
        if seg['text']:
            seg['end'] = out[i + 1]['start'] if i + 1 < len(out) else None
            result.append(seg)
    return result


def _from_srt(text):
    out = []
    for block in re.split(r'\n\s*\n', text.strip()):
        match = SRT_TIME.search(block)
        if not match:
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(x) for x in match.groups())
        words = ' '.join(l.strip() for l in block[match.end():].splitlines() if l.strip())
        if words:
            out.append({'start': h1 * 3600 + m1 * 60 + s1 + ms1 / 1000,
                        'end': h2 * 3600 + m2 * 60 + s2 + ms2 / 1000, 'text': words})
    return out


def read(path):
    path = Path(path)
    raw = path.read_text(encoding='utf-8-sig')
    suffix = path.suffix.lower()
    status = None
    if suffix == '.json':
        data = json.loads(raw)
        segments = _from_json(data)
        status = data.get('status') if isinstance(data, dict) else None
    elif suffix == '.lrc':
        segments = _from_lrc(raw)
    elif suffix == '.srt':
        segments = _from_srt(raw)
    else:
        raise ValueError('a timeline must be .json, .lrc or .srt')
    segments.sort(key=lambda s: s['start'])
    for i, seg in enumerate(segments):
        nxt = segments[i + 1]['start'] if i + 1 < len(segments) else None
        if seg['end'] is None:
            seg['end'] = min(seg['start'] + 6.0, nxt - .02) if nxt else seg['start'] + 4.0
        if nxt is not None and seg['end'] > nxt - .02:
            seg['end'] = nxt - .02
        if seg['end'] <= seg['start']:
            seg['end'] = seg['start'] + .3
        seg['start'], seg['end'] = round(seg['start'], 3), round(seg['end'], 3)
    if not segments:
        raise ValueError(f'no timed lyric lines found in {path}')
    return segments, status


def import_into(project_file, source, status=None):
    project_file = Path(project_file)
    project = json.loads(project_file.read_text(encoding='utf-8-sig'))
    segments, found_status = read(source)
    status = status or found_status or 'imported_requires_review'
    timeline = {'song': project.get('title', ''), 'status': status, 'segments': segments,
                'source': str(Path(source).resolve()), 'method': 'imported'}
    target = project_file.parent / project.get('timeline', 'timeline.json')
    target.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    project['instrumental'] = False
    overrides = project.get('template_overrides', {})
    if overrides.get('layout', {}).get('lyrics', {}).get('enabled') is False:   # it was created as an instrumental
        overrides['layout'].pop('lyrics')
        overrides['layout'].pop('title', None)
        overrides['layout'].pop('cover_center', None)      # 0.1 also centred the artwork, which would cover the lyrics
    project['lyric_review'] = {'status': status, 'imported_from': str(Path(source).resolve())}
    project_file.write_text(json.dumps(project, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return {'segments': len(segments), 'status': status, 'timeline': str(target),
            'first': segments[0], 'last': segments[-1]}
