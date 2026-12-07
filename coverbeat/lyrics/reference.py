"""Correct doubtful lines with the timing of another recording, such as the released original's .lrc.

The other recording need not run at the same speed or have the same intro and breaks: only its *rhythm of lines* is used,
tied to this song by the lines that can be trusted. Before anything is corrected, the file has to prove itself by
predicting the trusted lines from each other.
"""
import difflib
import statistics
from .match import _key, tokens


def pair_lines(lines, rows):
    """For each sheet line the index of the same line in the reference, in order, or None."""
    a, b = [[[_key(t) for t in tokens(x)] for x in side] for side in (lines, rows)]
    n, m = len(a), len(b)
    same = [[difflib.SequenceMatcher(None, x, y).ratio() if x and y else 0.0 for y in b] for x in a]
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s = same[i - 1][j - 1]
            best[i][j] = max(best[i - 1][j], best[i][j - 1], best[i - 1][j - 1] + (s if s >= .6 else 0.0))
    pairs, i, j = [None] * n, n, m
    while i and j:
        s = same[i - 1][j - 1]
        if s >= .6 and abs(best[i][j] - best[i - 1][j - 1] - s) < 1e-9:
            pairs[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif best[i][j] == best[i - 1][j]:
            i -= 1
        else:
            j -= 1
    return pairs


def _speed(anchors):
    """How fast this recording runs against the other: the median over many pairs of lines, so one wrong line is outvoted."""
    slopes = [(q[1] - p[1]) / (q[0] - p[0]) for k, p in enumerate(anchors) for q in anchors[k + 1:] if 6 < q[0] - p[0] < 45]
    slopes = [x for x in slopes if .5 < x < 2]
    return statistics.median(slopes) if slopes else 1.0


def _predict(t, anchors, speed):
    """Where reference time t falls in this song, and how far that is from a line that is known."""
    sides = []
    for side in ([x for x in anchors if x[0] <= t][-4:][::-1], [x for x in anchors if x[0] > t][:4]):
        near = [x for x in side if abs(x[0] - side[0][0]) < 20] if side else []
        if near:
            sides.append((abs(t - near[0][0]), t * speed + statistics.median(y - x * speed for x, y in near)))
    if not sides:
        return None, None
    if len(sides) == 2:
        (a, before), (b, after) = sides
        if abs(before - after) < max(1.5, .06 * (a + b)):    # both sides agree: the same music in between
            return (before * b + after * a) / max(a + b, 1e-6), min(a, b)
    return min(sides)[1], min(sides)[0]                      # a break was added or cut: hold on to the nearer side


def _echo(by_line, pairs, reference):
    """Are the times in the file this program's own guesses, handed back? Nobody else would guess the same gaps to a few hundredths."""
    guessed = [(s['start'], reference[pairs[i]]['start']) for i, (s, w) in sorted(by_line.items()) if w and pairs[i] is not None]
    same = [abs((b[0] - a[0]) - (b[1] - a[1])) < .03 for a, b in zip(guessed, guessed[1:])]
    run = best = 0
    for x in same:
        run = run + 1 if x else 0
        best = max(best, run)
    return best >= 4


def correct(segments, why, lines, omitted, reference):
    """Move doubtful segments, and add omitted lines, using reference rows of {'start', 'text'}.

    segments: changed in place. why: reasons from quality.doubts. omitted: 0-based sheet lines not placed.
    -> {'used': bool, 'error': seconds, 'corrected': [1-based lines], 'reason': str}"""
    pairs = pair_lines(lines, [r['text'] for r in reference])
    by_line = {s['source_line'] - 1: (s, w) for s, w in zip(segments, why) if not s.get('reordered')}
    anchors = sorted((reference[pairs[i]]['start'], s['start']) for i, (s, w) in by_line.items()
                     if not w and pairs[i] is not None and (s.get('match_ratio') is None or s['match_ratio'] >= .5))
    kept = []
    for x in anchors:                                        # song time must run forward too
        if not kept or x[0] > kept[-1][0] and x[1] > kept[-1][1]:
            kept.append(x)
    anchors = kept
    result = {'used': False, 'corrected': [], 'error': None,
              'matched': sum(p is not None for p in pairs), 'lines': len(lines)}
    if result['matched'] < .4 * len(lines):
        result['reason'] = 'the words in the file are too different from the lyric sheet: probably another song'
        return result
    if _echo(by_line, pairs, reference):
        result['reason'] = ("the times in the file are this program's own guesses, not those of a released recording: a file found on the web or sent "
                            'by the person is needed, never one that was written or filled in')
        return result
    if len(anchors) < 4:
        result['reason'] = 'too few trusted lines to tie the file to this recording'
        return result
    speed = _speed(anchors)
    errors = []
    for k in range(len(anchors)):                            # does it predict the lines we already know?
        rest = anchors[:k] + anchors[k + 1:]
        guess, distance = _predict(anchors[k][0], rest, speed)
        if guess is not None and distance < 20:
            errors.append(abs(guess - anchors[k][1]))
    error = statistics.median(errors) if errors else 99.0
    result['error'] = round(error, 2)
    if error > 1.2:
        result['reason'] = f'this recording is sung to a different rhythm (the file misses lines already known by {error:.1f} s)'
        return result
    result.update(used=True, speed=round(speed, 3))
    for i in sorted([i for i, (s, w) in by_line.items() if w] + list(omitted)):
        if pairs[i] is None:
            continue
        guess, distance = _predict(reference[pairs[i]]['start'], anchors, speed)
        if guess is None or distance > 30 or guess < 0:
            if i not in by_line:
                result.setdefault('too_far', []).append(i + 1)      # from any line that is known: the file may be half a minute off there
            continue
        length = max(1.0, min(8.0, .3 * max(1, len(tokens(lines[i])))))
        if i in by_line:
            seg = by_line[i][0]
        else:
            seg = {'text': lines[i], 'source_line': i + 1, 'score': 0.0, 'match_ratio': 0.0, 'heard': '', 'flags': []}
            segments.append(seg)
        seg.update(start=round(guess, 3), end=round(guess + length, 3), vocal_end=round(guess + length, 3), from_reference=True,
                   estimated=not (distance < 10 or error < .6))    # far from anything known, a rough fit is only an estimate
        seg.pop('words', None)
        result['corrected'].append(i + 1)
    segments.sort(key=lambda s: (s['start'], s['source_line']))
    return result
