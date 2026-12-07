"""Bring existing lyric timings into a project: LRC (also word-timed and bilingual), SRT, VTT, ASS or JSON timelines.

Files from the wild are messy, so the format is recognised by content, not by name, and whatever was left out or
assumed comes back as plain sentences ("notes") for the agent to pass on.
"""
import json
import re
from pathlib import Path

STAMP = r'\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]'
LEAD = re.compile(r'\s*((?:' + r'\[\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?\]\s*' + r')+)')
WORD_STAMP = re.compile(r'[\[<](\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?[\]>]')
HOURS = re.compile(r'\[(\d{1,2}):(\d{2}):(\d{2})\.(\d{1,3})\]')
MS_LINE = re.compile(r'\s*\[(\d+),(\d+)\](.*)')                        # yrc / qrc / krc, already decrypted
MS_WORD = re.compile(r'\(\d+,\d+(?:,\d+)?\)|<\d+,\d+(?:,\d+)?>')
CUE = re.compile(r'(?:(\d+):)?(\d+):(\d+)[,.](\d+)\s*-->\s*(?:(\d+):)?(\d+):(\d+)[,.](\d+)')
TAG = re.compile(r'\s*\[(ti|ar|al|by|offset|length|re|ve):([^\]]*)\]', re.I)
CJK = re.compile(r'[぀-ヿ㐀-䶿一-鿿가-힯]')

# "作词：X" and the like, only looked for before the first and after the last sung line
CREDIT = re.compile(
    r'^(作?词|作?曲|词曲|作词作曲|填词|谱曲|编曲|原曲|原唱|翻唱|演唱|歌手|主唱|专辑|制作|监制|出品|发行|企划|统筹|策划|推广|营销|混音|混缩|母带|录音|音频|'
    r'人声|和声|和音|合音|配唱|吉他|木吉他|电吉他|贝斯|鼓|打击|键盘|钢琴|弦乐|小提琴|大提琴|二胡|笛|古筝|琵琶|合成器|程序|版权|封面|美工|调校|歌词|翻译|特别鸣谢|鸣谢|'
    r'OP|SP|ISRC)[^:：]{0,16}[:：]'
    r'|^(lyrics?|lyricist|words|music|compos\w+|written|writer|produc\w+|arrang\w+|mix\w*|master\w*|record\w*|engineer\w*|vocals?|'
    r'guitars?|bass|drums?|keyboards?|piano|strings|artist|album|title|publish\w+|copyright)\b[^:：]{0,28}([:：]|\bby\b)', re.I)
NOTICE = re.compile(r'著作权|未经.{0,12}(许可|授权)|版权所有|纯音乐.{0,3}请欣赏|没有填词的纯音乐|歌词(贡献|翻译|制作)者?')


def _seconds(minutes, seconds, fraction):
    return int(minutes) * 60 + int(seconds) + (int(fraction) / 10 ** len(fraction) if fraction else 0.0)


def is_timed(text):
    """Does this text carry times of its own (as opposed to a plain lyric sheet)?"""
    hits = sum(1 for line in text.splitlines() if LEAD.match(line) or MS_LINE.match(line) or CUE.search(line)
               or HOURS.match(line.strip()) or line.startswith('Dialogue:'))
    return hits >= 2


def singing_time(text):
    """A generous guess at how long a line takes to sing, for lines whose end nobody wrote down."""
    units = len(CJK.findall(text)) + len(re.findall(r"[A-Za-z0-9'’]+", text))
    return min(9.0, max(4.0, 2.0 + .45 * units))


def finish(segments):
    """Give every segment an end, in order and without overlaps: the rules the renderer enforces."""
    segments = sorted(segments, key=lambda s: s['start'])
    for i, seg in enumerate(segments):
        nxt = segments[i + 1]['start'] if i + 1 < len(segments) else None
        if seg.get('end') is None:
            seg['end'] = seg['start'] + singing_time(seg['text']) if nxt is None or nxt - seg['start'] > 10 else nxt - .02
        if nxt is not None and seg['end'] > nxt - .02:
            seg['end'] = nxt - .02
        if seg['end'] <= seg['start']:
            seg['end'] = seg['start'] + .3
            if nxt is not None and seg['end'] > nxt:       # two lines at almost the same moment: the next one waits
                segments[i + 1]['start'] = seg['end']
        seg['start'], seg['end'] = round(seg['start'], 3), round(seg['end'], 3)
    return segments


# --- one reader per format: each returns rows of {'start', 'end' (or None), 'texts': [original, translation...]}

def _from_json(data):
    rows = data.get('segments', data) if isinstance(data, dict) else data
    out = []
    for row in rows:
        text = row.get('text') or row.get('lyric') or row.get('line') or ''
        start = row.get('start', row.get('begin'))
        end = row.get('end', row.get('stop'))
        if text.strip() and start is not None:
            seg = {'start': float(start), 'end': float(end) if end is not None else None, 'texts': [text.strip()]}
            if isinstance(row.get('display_lines'), list):
                seg['display_lines'] = row['display_lines']
            out.append(seg)
    return out


def _from_lrc(text, notes):
    offset, rows, word_timed = 0.0, [], False
    for line in text.splitlines():
        line = HOURS.sub(lambda m: f'[{int(m[1]) * 60 + int(m[2])}:{m[3]}.{m[4]}]', line)
        tag = TAG.match(line)
        if tag:
            if tag[1].lower() == 'offset':
                try:
                    offset = float(tag[2]) / 1000
                except ValueError:
                    pass
            continue
        ms = MS_LINE.match(line)
        if ms:
            start = int(ms[1]) / 1000
            rows.append({'start': start, 'end': start + int(ms[2]) / 1000, 'text': MS_WORD.sub('', ms[3]).strip()})
            word_timed = True
            continue
        lead = LEAD.match(line)
        if not lead:
            continue
        stamps = sorted({_seconds(*m) for m in re.findall(STAMP, lead[1])})
        rest, end = line[lead.end():].strip(), None
        inner = list(WORD_STAMP.finditer(rest))
        if inner:
            word_timed = True
            if inner[-1].end() == len(rest) and len(stamps) == 1:
                end = _seconds(*inner[-1].groups())
        words = re.sub(r'\s+', ' ', WORD_STAMP.sub('', rest)).strip()
        if words == '//':                      # a placeholder some players write for "no translation"
            continue
        rows += [{'start': t, 'end': end if end and end > t else None, 'text': words} for t in stamps]
    if offset:
        for row in rows:
            row['start'] = max(0.0, row['start'] - offset)
            row['end'] = row['end'] and row['end'] - offset
        notes.append(f'the file says [offset:{offset * 1000:+g}], so every line was moved {abs(offset):g} s {"earlier" if offset > 0 else "later"}')
    if word_timed:
        notes.append('the file also times single words; only the line times are used')
    return _group(rows)


def _group(rows):
    """Lines at the same moment belong together (a translation); a blank one only ends the line before it."""
    rows.sort(key=lambda r: r['start'])
    groups = []
    for row in rows:
        if groups and abs(groups[-1]['start'] - row['start']) < .02:
            group = groups[-1]
        else:
            group = {'start': row['start'], 'end': None, 'texts': []}
            groups.append(group)
        if row['text'] and row['text'] not in group['texts']:
            group['texts'].append(row['text'])
        group['end'] = group['end'] or row['end']
    for group, following in zip(groups, groups[1:]):
        if group['end'] is None and not following['texts']:
            group['end'] = following['start']
    return [g for g in groups if g['texts']]


def _clean(text):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]*>|\{[^}]*\}', '', text)).strip()


def _from_cues(text):
    """SRT and WebVTT."""
    out = []
    for block in re.split(r'\n\s*\n', text.replace('\r\n', '\n').strip()):
        match = CUE.search(block)
        if not match:
            continue
        h1, m1, s1, f1, h2, m2, s2, f2 = match.groups()
        rows = [_clean(l) for l in block[match.end():].split('\n')[1:]]
        rows = [r for r in rows if r]
        if rows:
            out.append({'start': int(h1 or 0) * 3600 + _seconds(m1, s1, f1), 'end': int(h2 or 0) * 3600 + _seconds(m2, s2, f2),
                        'texts': rows})
    return out


def _from_ass(text):
    out = []
    for line in text.splitlines():
        if line.startswith('Dialogue:'):
            parts = line.split(':', 1)[1].split(',', 9)
            if len(parts) == 10:
                times = [int(h) * 3600 + _seconds(m, s, f) for h, m, s, f in
                         (re.match(r'(\d+):(\d+):(\d+)[.,](\d+)', t.strip()).groups() for t in parts[1:3])]
                rows = [_clean(r) for r in re.split(r'\\[Nn]', parts[9])]
                rows = [r for r in rows if r]
                if rows:
                    out.append({'start': times[0], 'end': times[1], 'texts': rows})
    return out


def _bilingual(rows, cues):
    pairs = [r for r in rows if len(r['texts']) == 2]
    if cues:       # in subtitles two rows may just be one long line; a translation is in another script
        pairs = [r for r in pairs if bool(CJK.search(r['texts'][0])) != bool(CJK.search(r['texts'][1]))]
    return len(pairs) >= 2 and len(pairs) >= .4 * len(rows)


def _strip_credits(rows, title, notes):
    """Leave out credits and notices at the start and end; they are not sung."""
    def credit(row):
        return bool(CREDIT.match(row['texts'][0]) or NOTICE.search(row['texts'][0]))
    head = 0
    if rows and not credit(rows[0]):           # "Song - Artist" as the very first row
        first = rows[0]['texts'][0]
        named = title and re.sub(r'\W', '', title).lower() in re.sub(r'\W', '', first).lower()
        if re.search(r'\s[-–—/]\s', first) and (named or (len(rows) > 1 and credit(rows[1]))):
            head = 1
    while head < len(rows) and credit(rows[head]):
        head += 1
    tail = len(rows)
    while tail > head and credit(rows[tail - 1]):
        tail -= 1
    removed = [r['texts'][0] for r in rows[:head] + rows[tail:]]
    if removed and tail > head:
        notes.append(f'left out {len(removed)} line(s) that look like credits, not lyrics: ' + ' | '.join(removed))
        return rows[head:tail]
    return rows


def read(path, title='', translation='hide'):
    """-> (segments, status or None, notes)"""
    from .lyrics.pipeline import read_text_any
    path, notes, status = Path(path), [], None
    raw, encoding = read_text_any(path)
    raw = raw.lstrip('﻿')
    if encoding != 'utf-8-sig':
        notes.append(f'the file is {encoding}, not UTF-8; it was read correctly')
    cues = False
    if path.suffix.lower() == '.json':
        data = json.loads(raw)
        rows = _from_json(data)
        status = data.get('status') if isinstance(data, dict) else None
    elif CUE.search(raw):
        rows, cues = _from_cues(raw), True
    elif re.search(r'^Dialogue:', raw, re.M):
        rows, cues = _from_ass(raw), True
    else:
        found = re.search(r'^\s*\[ti:([^\]]+)\]', raw, re.M | re.I)
        title = title or (found[1].strip() if found else '')
        rows = _from_lrc(raw, notes)
    if path.suffix.lower() != '.json':
        rows = _strip_credits(sorted(rows, key=lambda r: r['start']), title, notes)
    if not rows:
        raise ValueError(f'no timed lyric lines found in {path}. For lyrics without times use --lyrics.')
    if len(rows) > 2 and len({r['start'] for r in rows}) <= len(rows) / 2 or any(len(r['texts']) > 3 and not cues for r in rows):
        raise ValueError(f'the times in {path} are not usable: most lines have the same one')
    bilingual = _bilingual(rows, cues)
    segments = []
    for row in rows:
        texts = row['texts']
        seg = {'start': row['start'], 'end': row['end'], 'text': texts[0] if bilingual and translation == 'hide' else ' '.join(texts)}
        if row.get('display_lines'):
            seg['display_lines'] = row['display_lines']
        elif bilingual and translation == 'show' and 2 <= len(texts) <= 3:
            seg['display_lines'] = texts
        segments.append(seg)
    if bilingual:
        shown = 'shown under each line' if translation == 'show' else 'not shown; ask, and add --translation show if they want it'
        notes.append(f'the file has a second language ("{next(r for r in rows if len(r["texts"]) > 1)["texts"][1]}"...): {shown}')
    return finish(segments), status, notes


def _minutes(t):
    return f'{int(t // 60)}:{t % 60:04.1f}'


def write(project_file, segments, status, method, source=None, backup=True):
    """Store segments as the project's timeline. An older timeline is kept next to it as timeline.previous.json."""
    project_file = Path(project_file)
    project = json.loads(project_file.read_text(encoding='utf-8-sig'))
    target = project_file.parent / project.get('timeline', 'timeline.json')
    if backup and target.is_file() and json.loads(target.read_text(encoding='utf-8-sig')).get('segments'):
        target.with_name('timeline.previous.json').write_bytes(target.read_bytes())
    timeline = {'song': project.get('title', ''), 'status': status, 'segments': segments, 'method': method}
    if source:
        timeline['source'] = source
    target.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    project['instrumental'] = False
    overrides = project.get('template_overrides', {})
    if overrides.get('layout', {}).get('lyrics', {}).get('enabled') is False:   # it was created as an instrumental
        overrides['layout'].pop('lyrics')
        overrides['layout'].pop('title', None)
        overrides['layout'].pop('cover_center', None)      # 0.1 also centred the artwork, which would cover the lyrics
    project['lyric_review'] = {'status': status, 'method': method}
    if source:
        project['lyric_review']['imported_from'] = source
    project_file.write_text(json.dumps(project, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return target


def move(segments, seconds):
    """Every line later (or, with a negative number, earlier)."""
    out = [dict(s, start=s['start'] + seconds, end=s['end'] + seconds) for s in segments]
    return finish([dict(s, start=max(0.0, s['start'])) for s in out if s['end'] > .1])


def import_into(project_file, source, status=None, shift=0.0, translation='hide'):
    from .engine.audio import probe
    project_file = Path(project_file)
    project = json.loads(project_file.read_text(encoding='utf-8-sig'))
    segments, found_status, notes = read(source, project.get('title', ''), translation)
    if shift:
        segments = move(segments, shift)
    total = float(probe((project_file.parent / project['audio']).resolve())['format']['duration'])
    late = [s for s in segments if s['start'] > total - .3]
    if late:
        segments = [s for s in segments if s['start'] <= total - .3]
        notes.insert(0, f'{len(late)} line(s) are timed after the song ends ({_minutes(total)}), the last at {_minutes(late[-1]["start"])}: '
                        'the file was very likely made for another version of the song')
        if not segments:
            raise ValueError(notes[0])
    elif segments[-1]['end'] < total * .6:
        notes.insert(0, f'the last line ends at {_minutes(segments[-1]["end"])} but the song runs to {_minutes(total)}: '
                        'check that the file is complete and made for this version')
    segments[-1]['end'] = min(segments[-1]['end'], round(total, 3))
    status = status or found_status or 'imported_requires_review'
    from .lyrics import quality
    bad = [d for d in quality.assess(segments, status=status)['doubtful']]
    if bad:
        notes.insert(0, f'{len(bad)} line(s) have times nobody could sing, crammed together around {_minutes(bad[0]["start"])}: '
                        'the file is damaged; another file, or coverbeat tap, is needed')
    target = write(project_file, segments, status, 'imported', str(Path(source).resolve()))
    return {'segments': len(segments), 'status': status, 'timeline': str(target),
            'first': segments[0], 'last': segments[-1], 'notes': notes}


def shift_project(project_file, seconds):
    project_file = Path(project_file)
    project = json.loads(project_file.read_text(encoding='utf-8-sig'))
    target = project_file.parent / project.get('timeline', 'timeline.json')
    timeline = json.loads(target.read_text(encoding='utf-8-sig')) if target.is_file() else {}
    if not timeline.get('segments'):
        raise ValueError('this project has no timed lyrics yet')
    words = [w for s in timeline['segments'] for w in s.get('words') or [] if isinstance(w, dict)]
    timeline['segments'] = move(timeline['segments'], seconds)
    for word in words:
        for key in ('start', 'end'):
            if isinstance(word.get(key), (int, float)):
                word[key] = round(max(0.0, word[key] + seconds), 3)
    target.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return {'moved': f'{abs(seconds):g} s {"later" if seconds > 0 else "earlier"}', 'segments': len(timeline['segments']),
            'first': {k: timeline['segments'][0][k] for k in ('start', 'end', 'text')}}
