"""Lyric text in any language: characters the main font lacks come from another font, and lines break between words."""
import functools
import re
import unicodedata
from PIL import ImageFont, features

# Scripts where a line may break after any character. (Korean, and lyrics in Thai, have spaces and break there.)
LOOSE = '\u1000-\u109f\u1780-\u17ff\u3005\u3040-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff'
MARKS = '\u0300-\u036f\u0e31\u0e34-\u0e3a\u0e47-\u0e4e\u0eb1\u0eb4-\u0ebc\u0ec8-\u0ecd\u3099\u309a\ufe0e\ufe0f\u200d'
AFTER = re.escape(',.!?;:%)]}') + '，。！？；：、…）」』”’》】～'       # never at the start of a line
LETTER = rf'(?:(?![{LOOSE}])[^\W_]|[*{MARKS}])'
TOKEN = re.compile(rf"(?:{LETTER}+(?:['’-]{LETTER}+)*|\s|.[{MARKS}]*)(?:(?<!\s)[{AFTER}])*", re.S)
SILENT = re.compile('[\u200b-\u200d\u2060\ufe0e\ufe0f\ufeff\U0001f3fb-\U0001f3ff]')      # joiners and skin tones: nothing to draw alone
# Joined or right-to-left letters need the Raqm layout engine, which Pillow does not have on every machine.
SHAPED = re.compile('[\u0590-\u08ff\u0900-\u0dff\u0f00-\u0fff\u1000-\u109f\u1780-\u17ff\ufb1d-\ufdff\ufe70-\ufefc]')


@functools.lru_cache(maxsize=16)
def _probe(path):
    face = ImageFont.truetype(path, 24)
    blank = face.getmask('\U0010fffe')            # what this font shows for a character it does not have
    return face, (blank.size, bytes(blank))


@functools.lru_cache(maxsize=None)
def has(path, char):
    try:
        face, blank = _probe(path)
        mask = face.getmask(char)
    except Exception:                             # no such file, or a bitmap font that cannot be scaled
        return False
    return char.isspace() or (mask.size, bytes(mask)) != blank


def undrawable(texts, paths):
    """(letters, symbols) in the texts that none of the fonts can draw."""
    letters, symbols = set(), set()
    for char in set(''.join(texts)):
        if char.isspace() or SILENT.match(char):
            continue
        if SHAPED.match(char) and not features.check('raqm'):
            letters.add(char)
        elif not any(has(p, char) for p in paths):
            (symbols if unicodedata.category(char)[0] in 'SCM' else letters).add(char)
    return sorted(letters), sorted(symbols)


class Face:
    """One size of a list of fonts: the first that has a character draws it."""

    def __init__(self, paths, size):
        self.paths, self.size = list(paths), size

    @functools.cached_property
    def main(self):
        return ImageFont.truetype(self.paths[0], self.size)

    def runs(self, text):
        out = []
        for char in SILENT.sub('', text):
            if out and (char.isspace() or unicodedata.category(char)[0] == 'M' and has(out[-1][0], char)):
                path = out[-1][0]
            else:
                path = next((p for p in self.paths if has(p, char)), None)
            if path is None:
                continue
            if out and out[-1][0] == path:
                out[-1][1] += char
            else:
                out.append([path, char])
        return [(self.main if p == self.paths[0] else _sized(p, self.size), t) for p, t in out]

    def getlength(self, text):
        return sum(face.getlength(t) for face, t in self.runs(text))

    def draw(self, canvas, xy, text, anchor='lm', **style):
        """anchor: 'lm' (starts at x) or 'mm' (centred on x); y is the middle of the row either way."""
        runs = self.runs(text)
        if len(runs) == 1 and runs[0][0] is self.main:
            canvas.text(xy, runs[0][1], font=self.main, anchor=anchor, **style)
            return
        x, y = xy
        if anchor[0] == 'm':
            x -= sum(face.getlength(t) for face, t in runs) / 2
        ascent, descent = self.main.getmetrics()
        for face, t in runs:                      # all on the main font's baseline
            canvas.text((x, y + (ascent - descent) / 2), t, font=face, anchor='ls', **style)
            x += face.getlength(t)


@functools.lru_cache(maxsize=64)
def _sized(path, size):
    return ImageFont.truetype(path, size)


def wrap(text, face, width):
    lines, current = [], ''
    for token in TOKEN.findall(text):
        if current and face.getlength((current + token).rstrip()) > width:
            lines.append(current.strip())
            current = token.lstrip()
        else:
            current += token
    if current.strip():
        lines.append(current.strip())
    return lines


def balanced_wrap(text, face, width):
    lines = wrap(text, face, width)
    if len(lines) <= 1:
        return lines
    # Find the narrowest width preserving the row count; avoids a tiny orphan row.
    low, high = width / len(lines), width
    for _ in range(14):
        middle = (low + high) / 2
        candidate = wrap(text, face, middle)
        if len(candidate) > len(lines):
            low = middle
        else:
            high = middle
    return wrap(text, face, min(width, high + face.size * .15))
