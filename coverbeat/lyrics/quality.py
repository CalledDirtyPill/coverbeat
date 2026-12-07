"""Is a lyric timing believable? Decided by rules, not by whichever agent happens to run the tool.

`assess` looks at a finished timeline and names the lines whose time cannot be trusted. The pipeline uses it to decide
what to listen to again; `render` uses it to refuse a full video with nonsense timing; the tapping page marks those lines.

The thresholds come from 16 songs whose timing had been settled by people: in good timings no line is sung faster than
0.10 s per syllable; a line recognition heard is off by more than 2 s about 3 % of the time, one it never heard 40 %.
"""
import re
import statistics
import unicodedata

CJK = re.compile(r'[぀-ヿ㐀-䶿一-鿿가-힯]')
THAI = re.compile('[\u0e00-\u0eff]')
VOWELS = re.compile('[aeiouyæøœαεηιουω]+|[аеиоуыэюяє]')      # in Cyrillic every vowel is a syllable
HUMAN = ('timed_by_hand', 'human_verified')      # a person settled these; they are not second-guessed
FASTEST = .08                                    # seconds per syllable nobody sings faster than


def syllables(text):
    count = len(CJK.findall(text)) + len(THAI.findall(text)) // 2
    words = re.findall(r"(?:[^\W\d_]|')+", THAI.sub(' ', CJK.sub(' ', text)))
    plain = lambda w: ''.join(c for c in unicodedata.normalize('NFD', w.lower().replace('й', '')) if not unicodedata.combining(c))
    return count + sum(max(1, len(VOWELS.findall(plain(w)))) for w in words)


def slots(segments):
    """How long each line has before the next one starts."""
    return [(segments[i + 1]['start'] if i + 1 < len(segments) else max(s['end'], s.get('vocal_end') or 0)) - s['start']
            for i, s in enumerate(segments)]


def pace(segments):
    """Seconds per syllable this song is usually sung at."""
    values = [t / syllables(s['text']) for s, t in zip(segments, slots(segments))
              if syllables(s['text']) >= 2 and .5 < t < 9 and not s.get('estimated')]
    return statistics.median(values) if values else .4


def doubts(segments):
    """Why each segment cannot be trusted ('' = fine). Reasons: crammed, order, estimated, guessed, weak."""
    n, time = len(segments), slots(segments)
    why = [''] * n
    heard = [s.get('match_ratio') is None or s['match_ratio'] >= .25 or s.get('from_reference') for s in segments]
    highest, seen = -1, set()
    for i, s in enumerate(segments):
        count = syllables(s['text'])
        line = s.get('source_line')
        if s.get('estimated'):
            why[i] = 'estimated'
        elif count >= 2 and (time[i] < .2 or time[i] / count < FASTEST):
            why[i] = 'crammed'
        elif line is not None and line < highest and line not in seen and not s.get('reordered'):      # seen: a chorus sung once more
            why[i] = 'order'
        elif not s.get('from_reference') and s.get('score') is not None and (
                s['score'] < .1 or s['score'] < .3 and s.get('match_ratio') is not None and s['match_ratio'] < .5):
            why[i] = 'weak'
        if line is not None and not s.get('reordered'):
            highest = max(highest, line)
            seen.add(line)
    # Lines recognition never heard were squeezed in by the aligner. Alone between heard lines they are usually right;
    # not in a row, next to a long hole, or next to a line that is certainly wrong.
    i = 0
    while i < n:
        if heard[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and not heard[j + 1]:
            j += 1
        before = segments[i]['start'] - ((segments[i - 1].get('vocal_end') or segments[i - 1]['end']) if i else 0.0)
        after = segments[j + 1]['start'] - (segments[j].get('vocal_end') or segments[j]['end']) if j + 1 < n else 0.0
        around = [why[k] for k in range(max(0, i - 1), min(n, j + 2)) if why[k] in ('crammed', 'order', 'estimated')]
        real = sum(syllables(segments[k]['text']) > 2 for k in range(i, j + 1))      # shouts of one or two syllables come in rows
        if around or real >= 3 or before > 8 or after > 8:
            for k in range(i, j + 1):
                why[k] = why[k] or 'guessed'
        i = j + 1
    for i in range(1, n - 1):                    # caught between two wrong lines
        if not why[i] and why[i - 1] and why[i + 1] and (segments[i].get('match_ratio') or 1) < .6:
            why[i] = 'guessed'
    return why


def runs(numbers):
    """[3, 4, 5, 9] -> [(3, 5), (9, 9)]"""
    out = []
    for x in sorted(numbers):
        if out and x == out[-1][1] + 1:
            out[-1][1] = x
        else:
            out.append([x, x])
    return [tuple(r) for r in out]


def clock(t):
    return f'{int(t // 60)}:{int(t % 60):02}'


def assess(segments, omitted=(), status=None):
    """-> {'verdict': 'good' | 'mostly_good' | 'needs_person', 'doubtful_lines', 'doubtful', 'where'}

    omitted: sheet lines that were not placed at all, as {'line': 1-based, 'text'}."""
    missing, omitted = list(omitted), [o['line'] for o in omitted]
    why = [''] * len(segments) if status in HUMAN else doubts(segments)
    doubtful = [{'line': s.get('source_line') or i + 1, 'start': s['start'], 'text': s['text'], 'why': w}
                for i, (s, w) in enumerate(zip(segments, why)) if w]
    lines = sorted({d['line'] for d in doubtful})
    total = len(segments) + len(omitted)
    # A shout ("hey!") in the wrong place spoils nothing; it is mentioned, but does not count towards stopping.
    serious = {d['line'] for d in doubtful if syllables(d['text']) > 2} | {o['line'] for o in missing if syllables(o['text']) > 2}
    trouble = len(serious)
    longest = max([b - a + 1 for a, b in runs(serious)], default=0)
    if status in HUMAN or not (doubtful or omitted):
        verdict = 'good'
    elif trouble >= 3 and (longest >= 3 or trouble >= .1 * total) or trouble >= .34 * total:
        verdict = 'needs_person'
    else:
        verdict = 'mostly_good'
    where = []
    for a, b in runs(lines):
        inside = [d['start'] for d in doubtful if a <= d['line'] <= b]
        where.append({'lines': [a, b], 'from': clock(min(inside)), 'to': clock(max(inside))})
    return {'verdict': verdict, 'lines': total, 'doubtful_lines': lines, 'doubtful': doubtful, 'where': where,
            'not_placed': list(omitted)}


def not_placed(timeline):
    """The sheet lines a timeline says it left out; timelines edited by hand name them in various ways."""
    rows = [o for o in timeline.get('omitted_source_lines') or [] if isinstance(o, dict)]
    rows = [{'line': o.get('line', o.get('source_line')), 'text': str(o.get('text', ''))} for o in rows]
    return [o for o in rows if isinstance(o['line'], int)]


def of_timeline(timeline):
    return {**assess(timeline.get('segments', []), not_placed(timeline), timeline.get('status')),
            'imported': timeline.get('method') == 'imported'}


def explain(check, project_id, language='en', reference=None):
    """The verdict as one thing to do next and the words to say, so that no agent has to work it out."""
    if check['verdict'] == 'good':
        return {'do_next': f'lyric timing passed its check: coverbeat sample {project_id}'}
    zh = language.startswith('zh')
    places = ('、' if zh else ', ').join(
        (f'第 {a} 句' if a == b else f'第 {a}–{b} 句') + f'（约 {w["from"]}）' if zh else
        (f'line {a}' if a == b else f'lines {a}-{b}') + f' (about {w["from"]})'
        for w in check['where'] for a, b in [w['lines']])
    missing = len(check['not_placed'])
    parts = []
    if check['doubtful_lines']:
        parts.append(f'{len(check["doubtful_lines"])} 句的时间拿不准：{places}' if zh else
                     f'the times of {len(check["doubtful_lines"])} are uncertain: {places}')
    if missing:
        parts.append(f'{missing} 句在歌里没找到，不会显示' if zh else f'{missing} were not found in the song and will not be shown')
    found = ('；' if zh else '; ').join(parts)
    if check['verdict'] == 'mostly_good':
        say = (f'歌词一共 {check["lines"]} 句，大部分时间没问题，只有{found}。看样片时留意一下。' if zh else
               f'Of {check["lines"]} lyric lines most are fine; {found}. Please watch for that in the preview.')
        more = ''
        if missing:
            say += '没找到的句子，需要的话我打开一个网页，你按一下空格就能补上。' if zh else ' If you want the missing ones shown, I can open a page where you tap them in.'
            more = f' (they want the missing lines: coverbeat tap {project_id})'
        return {'say_to_person': say, 'do_next': f'say the sentence above, then: coverbeat sample {project_id}{more}'}
    if check.get('imported'):
        say = (f'你给的歌词文件一共 {check["lines"]} 句，{found}。文件多半坏了，或者不是这一版的。有两个办法：① 换一份歌词文件；'
               f'② 我打开一个网页，这几句已经标好，你边听边按空格补一下，一两分钟就好。选哪个？' if zh else
               f'Of the {check["lines"]} lines in your lyrics file, {found}. The file is probably damaged or made for another version. Two ways to fix it: '
               '(1) send another file; (2) I open a page with those lines marked, and you press space as they are sung, a minute or two. Which one?')
        return {'say_to_person': say,
                'do_next': f'DO NOT render the full video and do not edit the times yourself. Say the sentence above and wait. They send a file: '
                           f'coverbeat import-timeline {project_id} <file>. Otherwise: coverbeat tap {project_id}'}
    if reference:                                # a file was tried already: only the page is left
        fits = reference.get('used')
        tried = ('对照发行版的歌词文件之后' if fits else '找来的歌词文件用不上') if zh else ('even with the released lyrics at hand' if fits else 'and the lyrics file did not help')
        say = (f'歌词一共 {check["lines"]} 句，{tried}，{found}。我打开一个网页，这几句已经标好，你边听边按空格补一下，一两分钟就好，可以吗？' if zh else
               f'Of {check["lines"]} lyric lines, {tried}, {found}. I will open a page with those lines marked; you press space as they are sung, a minute or two. All right?')
        return {'say_to_person': say, 'do_next': 'DO NOT render the full video and do not edit the times yourself. Say the sentence above and wait, '
                                                 f'then: coverbeat tap {project_id}'}
    say = (f'歌词一共 {check["lines"]} 句，自动识别之后，{found}。有两个办法：① 如果你能找到这首歌发行版（原版也行）的 LRC 歌词文件，发给我，我用它来校正；'
           f'② 我打开一个网页，这几句已经标好，你边听边按空格补一下，一两分钟就好。选哪个？' if zh else
           f'Of {check["lines"]} lyric lines, {found}. Two ways to fix it: (1) if you can find an .lrc file of the released song (the original is fine too), '
           'send it and I will correct the times with it; (2) I open a page with those lines marked, and you press space as they are sung, a minute or two. Which one?')
    return {'say_to_person': say,
            'do_next': 'DO NOT render the full video and do not edit the times yourself. 1) If you can search the web, look once, for a few minutes, for an '
                       'LRC file of the released song or its original (lines like [01:23.45]words). Save it exactly as found, never from memory, as '
                       f'reference.lrc, and run: coverbeat lyrics {project_id} --reference reference.lrc (a file that does not fit is ignored), then follow the '
                       'new do_next. 2) Cannot search, or found nothing: say the sentence above and wait. They send a file: '
                       f'coverbeat lyrics {project_id} --reference <file>. Otherwise: coverbeat tap {project_id}'}


def _usual(seg, following, known):
    """How long this line takes where the same words are sung elsewhere (best: with the same line after it)."""
    same = [(t, b) for a, b, t in known if a == seg['text']]
    exact = [t for t, b in same if following and b == following['text']]
    return statistics.median(exact or [t for t, _ in same]) if same else None


def lay_out(segments):
    """Give lines that cannot be where they are a plausible place instead: one after the other, at the song's own pace,
    from the end of the last line that can be trusted. They are marked 'estimated', so they stay doubtful."""
    why = doubts(segments)
    typical = pace([s for s, w in zip(segments, why) if not w] or segments)
    # sheet order, as the wrong lines may be in any order; lines moved on purpose stay out of it
    ordered = sorted((s for s in segments if not s.get('reordered')), key=lambda s: (s.get('source_line') or 0))
    state = {id(s): w for s, w in zip(segments, why)}
    known = [(a['text'], b['text'], b['start'] - a['start']) for a, b in zip(ordered, ordered[1:])
             if state[id(a)] in ('', 'guessed') and state[id(b)] in ('', 'guessed') and .8 < b['start'] - a['start'] < 10]
    changed, i = 0, 0
    while i < len(ordered):
        if not state[id(ordered[i])]:
            i += 1
            continue
        j = i
        while j + 1 < len(ordered) and state[id(ordered[j + 1])]:
            j += 1
        run = ordered[i:j + 1]
        if any(state[id(s)] in ('crammed', 'order') for s in run):
            need = [_usual(s, n, known) or max(1.2, min(8.0, typical * syllables(s['text']))) for s, n in zip(run, run[1:] + [None])]
            after = ordered[j + 1]['start'] if j + 1 < len(ordered) else None
            if i:
                before = ordered[i - 1]
                t = (before.get('vocal_end') or before['end']) + .2
            else:                                # at the top of the song: lead up to the first trusted line
                t = max(0.0, (after or sum(need)) - sum(need))
            if after is not None and t + sum(need) > after:
                t = min(t, after - .4 * len(run))
                need = [x * max(.4 * len(run), after - t) / sum(need) for x in need]
            for s, length in zip(run, need):
                s['start'], s['end'] = round(max(0.0, t), 3), round(max(0.0, t) + length - .02, 3)
                s['vocal_end'], s['estimated'] = s['end'], True
                s.pop('words', None)
                t = s['start'] + length
                changed += 1
        i = j + 1
    segments.sort(key=lambda s: (s['start'], s.get('source_line') or 0))
    return changed
