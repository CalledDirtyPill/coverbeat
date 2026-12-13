"""Writes coverbeat/assets/badge.svg, the badge put in the corner of videos. Run it only to change the design.

No font is used: every letter is drawn here from straight lines and circular arcs, so the file looks the same everywhere
and owes nothing to any font licence. "cover" is a thin line, "beat" a heavy one; the bars in the little sleeve on the
left are redrawn on every frame by coverbeat/engine/badge.py, at the music's level.
"""
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'coverbeat' / 'assets' / 'badge.svg'
PINK, CYAN = '#ff3d9a', '#33d6ff'


def arc(cx, cy, r, a0, a1, n=48):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n)))
            for k in range(n + 1)]


# x-height 1, baseline 0, y up: (advance, strokes)
LETTERS = {
    'o': (1.0, [arc(.5, .5, .5, 0, 360, 72)]),
    'c': (.92, [arc(.5, .5, .5, 42, 318, 60)]),
    'e': (1.0, [[(0.0, .5), (1.0, .5)] + arc(.5, .5, .5, 0, 318, 66)[1:]]),
    'v': (.96, [[(0, 1), (.48, 0), (.96, 1)]]),
    'r': (.62, [[(0, 0), (0, 1)], arc(.62, .38, .62, 180, 90, 24)]),
    'b': (1.0, [[(0, 1.52), (0, 0)], arc(.5, .5, .5, 0, 360, 72)]),
    'a': (1.0, [arc(.5, .5, .5, 0, 360, 72), [(1, 1), (1, 0)]]),
    't': (.62, [[(.24, 1.38), (.24, .22)] + arc(.56, .22, .32, 180, 270, 12)[1:], [(0, 1), (.62, 1)]]),
}


def word(text, x, track):
    lines = []
    for ch in text:
        advance, strokes = LETTERS[ch]
        lines += [[(x + px, py) for px, py in s] for s in strokes]
        x += advance + track
    return lines, x - track


def sleeve(x0, y0, x1, y1, r, n=10):
    pts = []
    for cx, cy, a in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        pts += [(cx + r * math.cos(math.radians(a + 90 * k / n)), cy + r * math.sin(math.radians(a + 90 * k / n))) for k in range(n + 1)]
    return [pts + [pts[0]]]


def path(lines):
    return ' '.join('M' + ' L'.join(f'{x:.3f},{-y:.3f}' for x, y in line) for line in lines)


def main():
    cover, end = word('cover', 2.05, .2)
    beat, end = word('beat', end + .3, .16)
    shown = [.42, .95, .62, .3]                          # how the bars look in the file itself
    bars = [(.38 + i * .29, .28, .28 + .95) for i in range(4)]
    parts = [('sleeve', sleeve(0, -.08, 1.62, 1.54, .34), .09, 'url(#g)'), ('cover', cover, .1, '#ffffff'),
             ('beat', beat, .21, '#ffffff')]
    margin = .25
    x0, y0, x1, y1 = -margin, -.08 - margin, end + margin, 1.54 + margin
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.3f} {-y1:.3f} {x1 - x0:.3f} {y1 - y0:.3f}">',
           f'<defs><linearGradient id="g" x1="0" x2="1.62" y1="0" y2="0" gradientUnits="userSpaceOnUse">'
           f'<stop offset="0" stop-color="{CYAN}"/><stop offset="1" stop-color="{PINK}"/></linearGradient></defs>',
           '<g fill="none" stroke-linecap="round" stroke-linejoin="round">']
    out += [f'<path id="{name}" d="{path(lines)}" stroke="{colour}" stroke-width="{width}"/>' for name, lines, width, colour in parts]
    out.append('<g id="bars" stroke="url(#g)" stroke-width=".15">')
    out += [f'<path d="M{x:.3f},{-low:.3f} L{x:.3f},{-(low + (high - low) * (.25 + .75 * v)):.3f}" data-top="{-high:.3f}"/>'
            for (x, low, high), v in zip(bars, shown)]
    out += ['</g>', '</g>', '</svg>']
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text('\n'.join(out) + '\n', encoding='utf-8')
    print(OUT)


if __name__ == '__main__':
    main()
