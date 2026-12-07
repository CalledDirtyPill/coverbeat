"""Lyric timing pipeline: recognise -> locate lines -> forced-align windows -> automatic fixes -> review sheet.

The user's lyric text is always what is displayed. Where audio and text disagree the line is flagged, never
silently rewritten; `mismatch_policy` decides whether the agent must ask (default) or keep the user's text.
"""
import hashlib
import json
import re
import statistics
from pathlib import Path
from ..config import edit_project
from . import asr, match, quality

MSG = {
    'zh': {
        'verdict_good': '程序自查：通过。', 'verdict_mostly_good': '程序自查：大部分没问题，个别句子拿不准（见下）。',
        'verdict_needs_person': '程序自查：**没通过**，有成片的句子时间不可信，渲染全片前必须补救（发行版 LRC 或 coverbeat tap）。',
        'estimated': '原来的时间不可能对，这里只是估计，需要人来定',
        'from_reference': '按参考歌词的节奏校正（对已知句子的误差约 {error} 秒）',
        'title': '歌词时间复核', 'status': '状态：agent_checked_requires_human_review（尚未人工确认）',
        'summary': '歌词稿 {lines} 行，入时间轴 {kept} 段，未显示 {omitted} 行。',
        'table': '时间轴', 'issues': '需要复核', 'none': '无', 'omitted': '未显示的歌词行', 'extra': '识别到但不在歌词稿里的音频（未显示）',
        'clamped': '对齐起点贴在窗口边缘，改用识别时间 {old:.2f}→{new:.2f}',
        'stretched': '首字被拉长 {dur:.1f} 秒（可能是前奏静音），起点 {old:.2f}→{new:.2f}',
        'disagree': '对齐与识别相差 {diff:.1f} 秒，采用识别时间 {old:.2f}→{new:.2f}',
        'low': '对齐得分偏低（{score:.2f}），近音或咬字快，需人工听看',
        'mismatch': '歌词稿与音频可能不符：识别到“{heard}”',
        'unsung': '音频里找不到这一句（对齐得分 {score:.2f}，匹配度 {ratio:.2f}）',
        'reorder_hint': '疑似顺序错位：这一句在音频 {start:.1f}–{end:.1f}s 唱过（识别为“{heard}”，相似度 {score:.2f}），但歌词稿把它排在别处。用户同意后，以 --allow-reorder 重新运行即可放到那里',
        'reordered': '已按 --allow-reorder 放到音频 {start:.1f}–{end:.1f}s（识别为“{heard}”），与歌词稿顺序不同',
    },
    'en': {
        'verdict_good': 'Self-check: passed.', 'verdict_mostly_good': 'Self-check: mostly fine, a few lines uncertain (below).',
        'verdict_needs_person': 'Self-check: **failed**. Whole stretches cannot be trusted; fix them before the full render (a released .lrc, or coverbeat tap).',
        'estimated': 'the time found was impossible; this is only an estimate, a person has to settle it',
        'from_reference': 'corrected to the rhythm of the reference lyrics (which miss known lines by about {error} s)',
        'title': 'Lyric timing review', 'status': 'Status: agent_checked_requires_human_review (not yet confirmed by a person)',
        'summary': '{lines} lyric lines; {kept} timed segments; {omitted} lines not shown.',
        'table': 'Timeline', 'issues': 'Needs review', 'none': 'none', 'omitted': 'Lyric lines not shown',
        'extra': 'Audio recognised but not in the lyric sheet (not shown)',
        'clamped': 'aligned start sat on the window edge; used recognition time {old:.2f}->{new:.2f}',
        'stretched': 'first word stretched over {dur:.1f} s (probably intro silence); start {old:.2f}->{new:.2f}',
        'disagree': 'alignment and recognition disagree by {diff:.1f} s; used recognition {old:.2f}->{new:.2f}',
        'low': 'low alignment score ({score:.2f}); near-homophones or fast singing, please listen',
        'mismatch': 'lyric sheet may differ from the audio: recognition heard "{heard}"',
        'unsung': 'this line could not be found in the audio (score {score:.2f}, match {ratio:.2f})',
        'reorder_hint': 'probably out of order: this line is sung at {start:.1f}-{end:.1f} s (heard "{heard}", similarity {score:.2f}) but the sheet places it elsewhere. If the person agrees, rerun with --allow-reorder to put it there',
        'reordered': 'placed at {start:.1f}-{end:.1f} s by --allow-reorder (heard "{heard}"), out of sheet order',
    },
}
CJK = re.compile(r'[぀-ヿ㐀-䶿一-鿿가-힯]')


def read_text_any(path):
    """UTF-8 first; Chinese Windows tools often save GBK/GB18030 instead."""
    raw = Path(path).read_bytes()
    for encoding in ('utf-8-sig', 'gb18030', 'utf-16'):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise ValueError(f'{path}: cannot read the text encoding; save it as UTF-8')


def read_lyrics(path):
    text, _ = read_text_any(path)
    return [line.strip() for line in text.splitlines() if line.strip()]


def alignment_text(line):
    """What the aligner reads: no brackets; no spaces between CJK characters."""
    text = re.sub(r'[()（）\[\]【】「」“”"]', ' ', line)
    if CJK.search(text):
        text = re.sub(r'\s+', '', text)
    return re.sub(r'\s+', ' ', text).strip()


def _cache_key(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:16]


def _place(lines, words, duration, align, msg, allow_reorder):
    """Recognised words -> every lyric line's time, as far as they allow."""
    found, extra = match.locate(lines, words)
    windows, omitted = match.plan_windows(found, duration)
    aligned = {}
    for w in windows:
        result = align(w['start'], w['end'], [alignment_text(lines[i]) for i in w['lines']])
        if len(result) != len(w['lines']):
            raise RuntimeError(f'alignment returned {len(result)} lines for a window of {len(w["lines"])}')
        for line, words_ in zip(w['lines'], result):
            aligned[line] = (w, words_)

    segments, issues = [], []
    by_line = {f['line']: f for f in found}
    for line, (w, ws) in sorted(aligned.items()):
        if not ws:
            omitted.append(line)
            continue
        info = by_line[line]
        start, end = ws[0]['start'], ws[-1]['end']
        probs = [p['probability'] for p in ws if p.get('probability') is not None]
        score = round(sum(probs) / len(probs), 3) if probs else 0.0
        flags = []
        if score < .2 and info['ratio'] < .25:   # nowhere to be heard: record, do not invent a time
            omitted.append(line)
            issues.append((line, None, msg['unsung'].format(score=score, ratio=info['ratio'])))
            continue
        durations = [x['end'] - x['start'] for x in ws]
        typical = statistics.median(durations) if durations else .3
        if start - w['start'] < .15 and info.get('start') is not None and info['start'] > start + .3:
            flags.append(msg['clamped'].format(old=start, new=info['start']))
            start = info['start']
        elif durations[0] > 1.0 and durations[0] > 3 * max(typical, .1):
            new = round(ws[0]['end'] - min(.5, 2 * typical), 3)
            flags.append(msg['stretched'].format(dur=durations[0], old=start, new=new))
            start = new
        if info.get('start') is not None and info['ratio'] >= .6 and info.get('first') and abs(info['start'] - start) > 1.5:
            flags.append(msg['disagree'].format(diff=abs(info['start'] - start), old=start, new=info['start']))
            start = info['start']
        if end <= start:
            end = max(info.get('end') or 0, start + .5)
        if score < .6 or (score < .72 and info['ratio'] < .6):
            flags.append(msg['low'].format(score=score))
        if info['ratio'] < .5 and info.get('heard'):
            flags.append(msg['mismatch'].format(heard=info['heard']))
        segments.append({'start': round(start, 3), 'end': round(end, 3), 'vocal_end': round(end, 3),
                         'text': lines[line], 'source_line': line + 1, 'score': score,
                         'match_ratio': info['ratio'], 'heard': info.get('heard', ''), 'flags': flags, 'words': ws})

    # Lines the ordered alignment could not place: look for them in audio no line accounts for.
    suggestions = []
    for line in sorted(set(omitted)):
        hit = match.find_out_of_order(lines[line], extra)
        if not hit:
            continue
        suggestions.append({'line': line + 1, 'text': lines[line], **hit})
        if not allow_reorder:
            issues.append((line, hit['start'], msg['reorder_hint'].format(**hit)))
            continue
        a, b = max(0.0, hit['start'] - .6), min(duration, hit['end'] + .8)
        ws = align(a, b, [alignment_text(lines[line])])[0]
        start = ws[0]['start'] if ws else hit['start']
        end = ws[-1]['end'] if ws else hit['end']
        probs = [p['probability'] for p in ws if p.get('probability') is not None]
        segments.append({'start': round(start, 3), 'end': round(max(end, start + .4), 3), 'vocal_end': round(end, 3),
                         'text': lines[line], 'source_line': line + 1,
                         'score': round(sum(probs) / len(probs), 3) if probs else 0.0, 'match_ratio': hit['score'],
                         'heard': hit['heard'], 'flags': [msg['reordered'].format(**hit)], 'words': ws, 'reordered': True})
        omitted.remove(line)
        issues = [i for i in issues if not (i[0] == line and i[1] is None)]   # drop its "not found" note

    segments.sort(key=lambda s: (s['start'], s['source_line']))
    return {'segments': segments, 'issues': issues, 'omitted': sorted(set(omitted)), 'extra': extra, 'suggestions': suggestions}


def _trouble(attempt):
    """How bad a timing is: lines that cannot be trusted, or were not placed at all."""
    return sum(1 for w in quality.doubts(attempt['segments']) if w) + len(attempt['omitted'])


def _suspect_spans(attempt, lines, duration):
    """The stretches of the song where the doubtful and the missing lines must be: between the lines that can be trusted."""
    why = quality.doubts(attempt['segments'])
    good = {s['source_line']: s for s, w in zip(attempt['segments'], why) if not w and not s.get('reordered')}
    spans = []
    for a, b in quality.runs(set(range(1, len(lines) + 1)) - set(good)):
        before, after = good.get(a - 1), good.get(b + 1)
        start = min(before['vocal_end'], before['start'] + 8) if before else 0.0
        end = after['start'] if after else duration
        if end - start >= 3:
            spans.append((round(max(0.0, start - .3), 2), round(min(duration, end + 1.0), 2), list(range(a - 1, b))))
    return spans


def _listen_again(attempt, words, place, lines, duration, work, log, hear):
    """Listen once more to wherever the timing cannot be trusted; keep a second opinion only where it helps.

    First without help, then telling the model which words to expect. (Told the words, it hears far more, but may also
    recite them over music, so that comes second and has to make things better, too.)"""
    log_ = []
    for told in (False, True):
        done = set()
        for _ in range(5):                       # spans move as the timing improves
            spans = [x for x in _suspect_spans(attempt, lines, duration) if not any(abs(x[0] - y[0]) < 2 and abs(x[1] - y[1]) < 2 for y in done)]
            if not spans:
                break
            a, b, missing = spans[0]
            done.add((a, b))
            if told and len({lines[i] for i in missing}) < .8 * len(missing):
                continue                         # the same words over and over: told those, it only recites
            prompt = ' '.join(dict.fromkeys(lines[i] for i in missing))[:200] if told else None
            cache = work / f'heard_{_cache_key(a, b, prompt)}.json'
            if cache.is_file():
                heard = json.loads(cache.read_text(encoding='utf-8'))
            else:
                log(f'listening again to {quality.clock(a)}-{quality.clock(b)}...')
                heard = hear(a, b, prompt)
                cache.write_text(json.dumps(heard, ensure_ascii=False), encoding='utf-8')
            mixed = [w for w in words if w['end'] <= a + .3 or w['start'] >= b - 1.0]
            mixed = sorted(mixed + [w for w in heard if a <= w['start'] < b - .9], key=lambda w: w['start'])
            mixed = asr.clean_words(mixed, lines)
            other = place(mixed)
            before, after = _trouble(attempt), _trouble(other)
            better = after <= before - (2 if told else 1)
            log_.append({'from': a, 'to': b, 'told_the_words': told, 'doubtful_before': before, 'doubtful_after': after, 'kept': better})
            if better:
                attempt, words = other, mixed
    return attempt, words, log_


def _tidy(segments, duration):
    """Ends, order, no overlaps: what the renderer insists on."""
    segments.sort(key=lambda s: (s['start'], s['source_line']))
    for j, seg in enumerate(segments):
        if j and seg['start'] < segments[j - 1]['start'] + .3:
            seg['start'] = round(segments[j - 1]['start'] + .3, 3)
        seg['start'] = round(min(seg['start'], duration - .3), 3)
        seg['end'] = round(min(max(seg['end'], seg['start'] + .28), duration), 3)
        if j:
            prev = segments[j - 1]
            gap = seg['start'] - prev['end']
            if gap < 3:                          # no overlap; keep the line up through short breaths
                prev['end'] = round(max(prev['start'] + .05, seg['start'] - .02), 3)
        seg['vocal_end'] = seg.get('vocal_end') or seg['end']


def keep_hand_timing(target, replace=False):
    if not replace and target.is_file() and json.loads(target.read_text(encoding='utf-8-sig')).get('status') in quality.HUMAN:
        raise ValueError('not done: a person timed these lyrics by hand, and automatic timing would replace their work. To adjust a few lines: '
                         'coverbeat tap. Only if the person says they want to give up their own times: add --replace-hand-timing')


def run(project_file, workspace, config, redo_asr=False, allow_download=False, allow_reorder=False, reference=None, replace_hand_timing=False, log=print):
    pp = Path(project_file).resolve()
    project = json.loads(pp.read_text(encoding='utf-8-sig'))
    folder = pp.parent
    target = folder / project['timeline']
    keep_hand_timing(target, replace_hand_timing)
    audio = (folder / project['audio']).resolve()
    lines = read_lyrics((folder / project['lyrics_source']).resolve())
    language = project.get('language') or config.get('language', 'zh')
    msg = MSG['zh' if language.startswith('zh') else 'en']
    listen = asr.sheet_language(lines, language)
    if listen != language:
        log(f'the lyric sheet is written in "{listen}", not "{language}": listening in "{listen}"')
    work = folder / 'lyrics_work'
    work.mkdir(exist_ok=True)
    recogniser = asr.Recogniser(config['asr'], workspace, allow_download)

    asr_file = work / 'asr.json'
    recognised = json.loads(asr_file.read_text(encoding='utf-8')) if asr_file.is_file() and not redo_asr else None
    if recognised is None or recognised.get('language', listen)[:2] != listen[:2]:
        log('recognising the song (used only to find time)...')
        recognised = recogniser.call(asr.transcribe, audio, listen, asr_file)
    words = asr.clean_words(asr.words_from(recognised), lines)
    from ..engine.audio import probe
    duration = float(probe(audio)['format']['duration'])
    samples = asr.decode(audio)

    def align(a, b, texts):
        key = _cache_key(a, b, texts, config['asr'].get('model'))
        cache = work / f'window_{key}.json'
        if cache.is_file():
            return json.loads(cache.read_text(encoding='utf-8'))
        result = recogniser.call(asr.align_window, samples, a, b, texts, listen)
        cache.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
        return result

    def place(words):
        return _place(lines, words, duration, align, msg, allow_reorder)

    attempt = place(words)
    log(f'{len(attempt["segments"])}/{len(lines)} lines placed')
    attempt, words, relistened = _listen_again(attempt, words, place, lines, duration, work, log, lambda a, b, prompt: recogniser.call(
        asr.relisten, samples, a, b, listen, prompt))
    segments, issues, omitted, extra, suggestions = (attempt[k] for k in ('segments', 'issues', 'omitted', 'extra', 'suggestions'))
    reference_result = None
    if reference:
        from ..timeline_io import read as read_timed
        from .reference import correct
        rows, _, _ = read_timed(reference, project.get('title', ''))
        why = quality.doubts(segments)
        reference_result = correct(segments, why, lines, omitted, rows)
        placed = {s['source_line'] for s in segments}
        omitted = [i for i in omitted if i + 1 not in placed]
        issues = [i for i in issues if not (i[1] is None and i[0] + 1 in placed)]
        for seg in segments:
            if seg.get('from_reference'):
                seg['flags'] = [msg['from_reference'].format(error=reference_result['error'])]
        log(f'reference: {reference_result}')
    if quality.lay_out(segments):
        for seg in segments:
            if seg.get('estimated'):
                seg['flags'] = [msg['estimated']]
    _tidy(segments, duration)
    for seg in segments:
        for text in seg['flags']:
            issues.append((seg['source_line'] - 1, seg['start'], text))
    omitted = sorted(set(omitted))
    check = quality.assess(segments, [{'line': i + 1, 'text': lines[i]} for i in omitted])
    timeline = {'song': project.get('title', ''), 'language': language, 'status': 'agent_checked_requires_human_review',
                'timing_check': check, 'listened_again': relistened, 'reference': reference_result,
                'segments': segments, 'omitted_source_lines': [{'line': i + 1, 'text': lines[i]} for i in omitted],
                'unmatched_audio': [{k: v for k, v in e.items() if k != '_tokens'} for e in extra],
                'reorder_suggestions': suggestions, 'asr_device': recogniser.device, 'method': f"stable-ts/faster-whisper {config['asr'].get('model')}: "
                                                    'sequence-matched windows + forced alignment'}
    target.parent.mkdir(parents=True, exist_ok=True)
    keep_hand_timing(target, replace_hand_timing)      # they may have tapped while this was listening
    if target.is_file() and json.loads(target.read_text(encoding='utf-8-sig')).get('segments'):
        target.with_name('timeline.previous.json').write_bytes(target.read_bytes())
    target.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    report = [f"# {project.get('title', '')} — {msg['title']}", '', msg['status'],
              msg['verdict_' + check['verdict']],
              msg['summary'].format(lines=len(lines), kept=len(segments), omitted=len(omitted)), '',
              f"## {msg['issues']}", '']
    report += [f"- L{line + 1} {'' if t is None else f'{t:.2f}s '}{lines[line]} — {text}" for line, t, text in issues] or [msg['none']]
    report += ['', f"## {msg['omitted']}", ''] + ([f'- L{i + 1} {lines[i]}' for i in omitted] or [msg['none']])
    report += ['', f"## {msg['extra']}", ''] + ([f"- {e['start']:.2f}–{e['end']:.2f}s {e['heard']}" for e in extra] or [msg['none']])
    report += ['', f"## {msg['table']}", '', '| # | start | end | score | text |', '|---|---|---|---|---|']
    report += [f"| {i} | {s['start']:.2f} | {s['end']:.2f} | {s['score']:.2f} | {s['text']} |" for i, s in enumerate(segments, 1)]
    review = folder / 'lyrics_review.md'
    review.write_text('\n'.join(report) + '\n', encoding='utf-8')
    # This took minutes: the template or colours may have been changed meanwhile.
    edit_project(pp, lambda p: p.update(lyric_review={'status': 'agent_checked_requires_human_review', 'issues': len(issues),
                                                      'omitted': len(omitted), 'review_file': review.name}))
    log(f'{len(segments)} segments, {len(issues)} issues, {len(omitted)} omitted; self-check: {check["verdict"]} -> {review}')
    return timeline, issues
