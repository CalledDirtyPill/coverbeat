"""Locate the user's lyric lines in a recognition transcript, then plan forced-alignment windows.

Recognition gets words wrong (homophones, ad-libs, hallucinated credits in the intro), so lines are located by a
global sequence alignment of the whole lyric sheet against the whole transcript, not by looking each line up.
Chinese is compared character by character (and by pinyin when `pypinyin` is installed); other scripts word by word.
"""
import difflib
import re

SINGLE = '぀-ヿ㐀-䶿一-鿿가-힯\u0e00-\u0eff'          # scripts compared character by character
TOKEN = re.compile(rf"[{SINGLE}]|(?:(?![{SINGLE}])[^\W_]|['\u0300-\u036f])+")
CJK = re.compile(r'[㐀-䶿一-鿿]')

try:  # optional: homophone-aware matching for Chinese
    from pypinyin import lazy_pinyin
except Exception:  # pragma: no cover
    lazy_pinyin = None


def tokens(text):
    return TOKEN.findall(text.lower())


def _key(token):
    if lazy_pinyin and CJK.fullmatch(token):
        return lazy_pinyin(token)[0]
    return token


def similarity(a, b):
    if a['text'] == b['text']:
        return 1.0
    if CJK.fullmatch(a['text']) and CJK.fullmatch(b['text']):
        return .8 if a['key'] == b['key'] else 0.0
    if len(a['text']) > 2 and difflib.SequenceMatcher(None, a['text'], b['text']).ratio() >= .8:
        return .7
    return 0.0


def asr_tokens(words):
    """Split recognised words into tokens, sharing each word's time evenly among its tokens."""
    out = []
    for w in words:
        parts = tokens(w['text'])
        if not parts:
            continue
        step = (w['end'] - w['start']) / len(parts)
        for k, part in enumerate(parts):
            out.append({'text': part, 'key': _key(part), 'start': w['start'] + k * step, 'end': w['start'] + (k + 1) * step})
    return out


def align_sequences(user, heard, gap_user=-.7, gap_heard=-.35):
    """Semi-global alignment: unmatched recognition at either end (intros, credits, outros) costs nothing."""
    n, m = len(user), len(heard)
    neg = float('-inf')
    score = [[0.0] * (m + 1)] + [[neg] * (m + 1) for _ in range(n)]
    move = [bytearray(m + 1) for _ in range(n + 1)]   # 1 diagonal, 2 up (lyric token unheard), 3 left (extra audio)
    for i in range(1, n + 1):
        score[i][0] = score[i - 1][0] + gap_user
        move[i][0] = 2
        row, prev, u = score[i], score[i - 1], user[i - 1]
        mv = move[i]
        for j in range(1, m + 1):
            s = similarity(u, heard[j - 1])
            best, how = prev[j - 1] + (2.0 * s if s > 0 else -1.0), 1
            v = prev[j] + gap_user
            if v > best:
                best, how = v, 2
            v = row[j - 1] + gap_heard
            if v > best:
                best, how = v, 3
            row[j], mv[j] = best, how
    j = max(range(m + 1), key=lambda k: score[n][k])
    pairs = [None] * n
    i = n
    while i > 0 and j > 0:
        how = move[i][j]
        if how == 1:
            s = similarity(user[i - 1], heard[j - 1])
            pairs[i - 1] = (j - 1, s) if s > 0 else None
            i, j = i - 1, j - 1
        elif how == 2:
            i -= 1
        else:
            j -= 1
    return pairs


def locate(lines, words, min_ratio=.3):
    """For every lyric line: where recognition heard it, how well it matched, and what was heard there."""
    heard = asr_tokens(words)
    user, owner = [], []
    for index, line in enumerate(lines):
        for t in tokens(line):
            user.append({'text': t, 'key': _key(t)})
            owner.append(index)
    pairs = align_sequences(user, heard) if user and heard else [None] * len(user)
    result = [{'line': i, 'text': line, 'tokens': 0, 'matched': 0.0, 'hits': []} for i, line in enumerate(lines)]
    for k, pair in enumerate(pairs):
        info = result[owner[k]]
        info['tokens'] += 1
        if info['tokens'] == 1:
            info['first'] = bool(pair)           # only then is the line's start the start of what was heard
        if pair:
            info['matched'] += pair[1]
            info['hits'].append(pair[0])
    used = set()
    for info in result:
        info['ratio'] = round(info['matched'] / max(1, info['tokens']), 3)
        hits = info.pop('hits')
        info['located'] = bool(hits) and info['ratio'] >= min_ratio
        if hits:
            a, b = min(hits), max(hits)
            first = heard[a]
            # Recognisers often stretch a segment's first word back over the preceding silence.
            onset = first['end'] - .4 if first['end'] - first['start'] > .8 else first['start']
            info['start'], info['end'] = round(onset, 3), round(heard[b]['end'], 3)
            info['heard'] = ''.join(t['text'] if CJK.fullmatch(t['text']) else ' ' + t['text'] for t in heard[a:b + 1]).strip()
            used.update(range(a, b + 1))
    # Recognised audio that no lyric line accounts for: ad-libs, hallucinated credits, extra repeats.
    extra, run = [], []
    for j, t in enumerate(heard + [None]):
        if t is not None and j not in used:
            run.append(t)
            continue
        if len(run) >= 3 and run[-1]['end'] - run[0]['start'] >= 1.0:
            extra.append({'start': round(run[0]['start'], 2), 'end': round(run[-1]['end'], 2),
                          'heard': ''.join(x['text'] if CJK.fullmatch(x['text']) else ' ' + x['text'] for x in run).strip(),
                          '_tokens': list(run)})
        run = []
    return result, extra


def _spoken(tokens_):
    return ''.join(t['text'] if CJK.fullmatch(t['text']) else ' ' + t['text'] for t in tokens_).strip()


def find_out_of_order(line, extra, min_score=.6):
    """Where, inside audio that no line accounts for, a lyric line is sung best (order ignored).

    Returns {'start', 'end', 'heard', 'score'} or None. Used for lines that the ordered alignment could not place:
    the sheet often lists a refrain in a different place, or once where it is sung several times."""
    keys = [_key(t) for t in tokens(line)]
    if len(keys) < 2:
        return None
    best = None
    for region in extra:
        heard = region.get('_tokens') or []
        for size in {len(keys) - 1, len(keys), len(keys) + 1}:
            if size < 2:
                continue
            for i in range(0, max(1, len(heard) - size + 1)):
                piece = heard[i:i + size]
                score = difflib.SequenceMatcher(None, keys, [t['key'] for t in piece]).ratio()
                if best is None or score > best['score']:
                    best = {'score': round(score, 3), 'start': round(piece[0]['start'], 2),
                            'end': round(piece[-1]['end'], 2), 'heard': _spoken(piece)}
    return best if best and best['score'] >= min_score else None


def plan_windows(found, duration, max_gap=2.0, max_span=22.0, pad_before=1.0, pad_after=1.2, bridge=10.0):
    """Group neighbouring located lines into windows; lines recognition missed ride along between neighbours."""
    groups, current = [], None
    for info in found:
        if not info['located']:
            continue
        if current and (info['start'] - current['end'] > max_gap or info['end'] - current['start'] > max_span):
            groups.append(current)
            current = None
        if current is None:
            current = {'lines': [], 'start': info['start'], 'end': info['end']}
        current['lines'].append(info['line'])
        current['end'] = max(current['end'], info['end'])
    if current:
        groups.append(current)
    # Unlocated lines: attach to the preceding group when the next located line is close enough.
    located = {line for g in groups for line in g['lines']}
    omitted = []
    for info in found:
        if info['line'] in located:
            continue
        inside = [g for g in groups if g['lines'][0] < info['line'] < g['lines'][-1]]
        if inside:
            inside[0]['lines'] = sorted(inside[0]['lines'] + [info['line']])
            continue
        before = [g for g in groups if g['lines'][-1] < info['line']]
        after = [i for i in found if i['located'] and i['line'] > info['line']]
        if before and after and after[0]['start'] - before[-1]['end'] <= bridge:
            group = before[-1]
            group['lines'] = sorted(group['lines'] + [info['line']])
            group['end'] = max(group['end'], after[0]['start'] - .1)
        elif after:
            # Nothing close before it: let it lead the next window, reaching a few seconds further back.
            group = next(g for g in groups if info['line'] < g['lines'][0])
            group['lines'] = sorted(group['lines'] + [info['line']])
            group['start'] = max(0.0, group['start'] - 6.0)
        elif before:
            group = before[-1]
            group['lines'] = sorted(group['lines'] + [info['line']])
            group['end'] = min(duration, group['end'] + 6.0)
        else:
            omitted.append(info['line'])
    windows = []
    for g in groups:
        windows.append({'start': round(max(0.0, g['start'] - pad_before), 3),
                        'end': round(min(duration, g['end'] + pad_after), 3), 'lines': g['lines']})
    return windows, omitted
