"""Cached lyric cards and deterministic, upward scrolling on the original song clock."""
import bisect
import functools
import math
import re
from collections import OrderedDict
from dataclasses import dataclass
from PIL import Image, ImageDraw, ImageFont

FONTS = {'regular': None, 'bold': None}
NOTE = '♪'   # ♪ is drawn as shapes: many CJK fonts (e.g. Microsoft YaHei) have no glyph for it
LABELS = {'intro': NOTE, 'gap': NOTE, 'outro': NOTE}


def draw_note(draw, cx, cy, size, fill, shadow):
    """An eighth note: tilted head, stem and flag, centred on (cx, cy)."""
    def shape(dx, dy, colour):
        hx, hy = cx - size * .16 + dx, cy + size * .28 + dy
        draw.ellipse([hx - size * .2, hy - size * .14, hx + size * .2, hy + size * .14], fill=colour)
        stem = max(2, round(size * .07))
        sx = hx + size * .17
        draw.rectangle([sx - stem, hy - size * .7, sx, hy], fill=colour)
        draw.polygon([(sx - stem, hy - size * .7), (sx + size * .3, hy - size * .38), (sx + size * .26, hy - size * .25),
                      (sx, hy - size * .48)], fill=colour)
    shape(size * .04, size * .05, shadow)
    shape(0, 0, fill)


def configure_fonts(regular, bold=None):
    FONTS['regular'], FONTS['bold'] = regular, bold or regular
    font.cache_clear()

@functools.lru_cache(maxsize=64)
def font(size, bold=False):
    path = FONTS['bold'] if bold else FONTS['regular']
    if not path:
        raise RuntimeError('No CJK font configured; run "coverbeat doctor".')
    return ImageFont.truetype(path, size)

def wrap(text, face, width):
    tokens = re.findall(r'[\u4e00-\u9fff]|[A-Za-z0-9*]+(?:[\x27’-][A-Za-z]+)*|[^\u4e00-\u9fffA-Za-z0-9*]', text)
    lines, current = [], ''
    for token in tokens:
        if current and face.getlength(current + token) > width:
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

@dataclass(frozen=True)
class Card:
    key: tuple
    image: Image.Image

@dataclass(frozen=True)
class Placement:
    key: tuple
    rect: tuple  # Pixel coordinates, origin at the top left.
    opacity: float
    focus: float

class Lyrics:
    def __init__(self, project, template, segments, size):
        self.project, self.template, self.segments, self.size = project, template, segments, size
        self.cfg = template['layout']['lyrics']
        self.scale = min(size) / 1080
        self.cards = OrderedDict()
        self.viewport = tuple(self.cfg.get('viewport', [0, 0, 1, 1]))
        self.events = [(0.0, ('intro', -1))]
        for index, seg in enumerate(segments):
            self.events.append((seg['start'], ('line', index)))
            if index + 1 < len(segments):
                gap = segments[index + 1]['start'] - seg['end']
                if gap >= 1.5:
                    self.events.append((seg['end'] + .25, ('gap', index)))
            else:
                self.events.append((seg['end'] + .25, ('outro', index)))
        self.events.sort(key=lambda entry: entry[0])
        self.times = [entry[0] for entry in self.events]
        self.state_indices = {key: index for index, (_, key) in enumerate(self.events)}

    def title_layer(self):
        image = Image.new('RGBA', self.size)
        if not self.template['layout']['title'].get('enabled', True):
            return image
        draw = ImageDraw.Draw(image)
        title = self.template['layout']['title']
        primary = tuple(round(255 * c) for c in self.template['palette']['primary'])
        x, y = title['position'][0] * self.size[0], title['position'][1] * self.size[1]
        label = self.project['title']
        if self.project.get('subtitle'):
            label += '  /  ' + self.project['subtitle']
        draw.text((x, y), label,
                  font=font(round(title['font_size'] * self.scale)), fill=primary + (255,),
                  anchor='mm' if title['align'] == 'center' else 'lm',
                  stroke_width=max(1, round(2 * self.scale)), stroke_fill=(0, 0, 0, 140))
        return image

    def card(self, key):
        if key in self.cards:
            self.cards.move_to_end(key)
            return self.cards[key]
        kind, index = key
        labels = self.project.get('labels') or LABELS
        text = self.segments[index]['text'] if kind == 'line' else labels.get(kind, '')
        display_lines = self.segments[index].get('display_lines') if kind == 'line' else None
        if display_lines is not None:
            if (not isinstance(display_lines, list) or not 1 <= len(display_lines) <= 3
                    or any(not isinstance(line, str) or not line.strip() for line in display_lines)
                    or re.sub(r'\s+', '', ''.join(display_lines)) != re.sub(r'\s+', '', text)):
                raise ValueError('display_lines may only split the lyric text into rows; it must not change the words')
        width = round(self.cfg['width'] * self.size[0])
        padding = max(8, round(15 * self.scale))
        fontsize = round(self.cfg['font_size'] * self.scale)
        maximum = round(self.cfg.get('max_font_size', self.cfg['font_size']) * self.scale)
        if kind == 'line' and maximum > fontsize:
            measure = font(fontsize, True).getlength(text)
            fontsize = max(fontsize, min(maximum, round(fontsize * width * .80 / max(measure, 1))))
        if kind != 'line':
            fontsize = min(fontsize, round(50 * self.scale))
        minimum = max(12, round(fontsize * .4))
        center_y = self.cfg['center'][1] * self.size[1]
        top = self.viewport[1] * self.size[1]
        bottom = (self.viewport[1] + self.viewport[3]) * self.size[1]
        max_height = 2 * min(center_y - top, bottom - center_y)
        if not text:
            result = Card(key, Image.new('RGBA', (8, 8)))
            self.cards[key] = result
            return result
        if text.strip() == NOTE:
            size = round(fontsize * 1.1)
            image = Image.new('RGBA', (width + padding * 2, size + padding * 2))
            centered = self.cfg['align'] == 'center'
            cx = image.width / 2 if centered else padding + size * .4
            style = self.cfg.get('style', {})
            ink = tuple(round(255 * c) for c in style.get('fill', [1.0, .976, .922])) + (235,)
            draw_note(ImageDraw.Draw(image), cx, image.height / 2, size, ink, (0, 0, 0, 150 if style.get('shadow', True) else 0))
            result = Card(key, image)
            self.cards[key] = result
            return result
        # Optional caption box behind each line (comic balloon / label): text area shrinks by its padding.
        box = self.cfg.get('style', {}).get('box')
        pad_x = round(box.get('pad', [26, 12])[0] * self.scale) if box else 0
        pad_y = round(box.get('pad', [26, 12])[1] * self.scale) if box else 0
        drop = round(box.get('shadow_offset', 8) * self.scale) if box else 0
        room = width - 2 * pad_x - drop
        while True:
            wrapper = balanced_wrap if self.cfg.get('balanced_lines') else wrap
            lines = display_lines if display_lines is not None else wrapper(text, font(fontsize, True), room)
            height = math.ceil(len(lines) * fontsize * 1.4) + padding * 2 + 2 * pad_y + drop
            widest = max(font(fontsize, True).getlength(line) for line in lines)
            if (len(lines) <= 3 and height <= max_height and widest <= room) or fontsize <= minimum:
                break
            fontsize -= 1
        image = Image.new('RGBA', (width + padding * 2, height))
        draw = ImageDraw.Draw(image)
        centered = self.cfg['align'] == 'center'
        x, anchor = ((image.width / 2, 'mm') if centered else (padding + pad_x, 'lm'))
        first_y = (image.height - drop) / 2 - (len(lines) - 1) * fontsize * .7
        if box:
            text_w = max(font(fontsize, True).getlength(line) for line in lines)
            left = (image.width - drop - text_w) / 2 - pad_x if centered else padding
            right = left + text_w + 2 * pad_x
            top, bottom = padding, image.height - padding - drop
            radius = round(box.get('radius', 14) * self.scale)
            border = max(1, round(box.get('border_width', 5) * self.scale))
            colour = lambda key, default: tuple(round(255 * c) for c in box.get(key, default)) + (255,)
            draw.rounded_rectangle([left + drop, top + drop, right + drop, bottom + drop], radius, fill=colour('shadow', [0, 0, 0]))
            draw.rounded_rectangle([left, top, right, bottom], radius, fill=colour('fill', [1, 1, 1]),
                                   outline=colour('border', [0, 0, 0]), width=border)
        style = self.cfg.get('style', {})
        fill = tuple(round(255 * c) for c in style.get('fill', [1.0, .976, .922])) + (255,)
        stroke = tuple(round(255 * c) for c in style.get('stroke', [.04, .024, .07])) + (round(255 * style.get('stroke_alpha', .75)),)
        stroke_width = max(0, round(style.get('stroke_width', 2) * self.scale))
        for j, line in enumerate(lines):
            y = first_y + j * fontsize * 1.4
            if style.get('shadow', True):
                draw.text((x, y + 4 * self.scale), line, font=font(fontsize, True), anchor=anchor,
                          fill=(0, 0, 0, 170), stroke_width=max(1, round(5 * self.scale)), stroke_fill=(0, 0, 0, 80))
            draw.text((x, y), line, font=font(fontsize, True), anchor=anchor,
                      fill=fill, stroke_width=stroke_width, stroke_fill=stroke)
        result = Card(key, image)
        self.cards[key] = result
        if len(self.cards) > 12:
            self.cards.popitem(last=False)
        return result

    def neighbors(self, key):
        index = self.state_indices[key]
        return (self.events[index - 1][1] if index else None,
                self.events[index + 1][1] if index + 1 < len(self.events) else None)

    def place(self, key, center_y, scale, opacity, focus):
        image = self.card(key).image
        w, h = image.width * scale, image.height * scale
        center_x = self.cfg['center'][0] * self.size[0]
        if self.cfg['align'] == 'center':
            x = center_x - w / 2
        else:
            padding = max(8, round(15 * self.scale))
            x = center_x - self.cfg['width'] * self.size[0] / 2 - padding * scale
        return Placement(key, (x, center_y - h / 2, w, h), opacity, focus)

    def whole(self, placed):
        """A neighbouring line the lyric area cuts through (a tall line in the middle pushes it out) is not shown at all."""
        image, (x, y, w, h) = self.card(placed.key).image, placed.rect
        ink = image.getchannel('A').getbbox()
        if not ink:
            return placed
        top, bottom = y + ink[1] / image.height * h, y + ink[3] / image.height * h
        first, last = self.viewport[1] * self.size[1], (self.viewport[1] + self.viewport[3]) * self.size[1]
        cut = max(0, first - top) + max(0, bottom - last)
        return Placement(placed.key, placed.rect, 0, placed.focus) if cut > .15 * (bottom - top) else placed

    def resting(self, key):
        cy = self.cfg['center'][1] * self.size[1]
        current = self.place(key, cy, 1, 1, 1)
        result = {key: current}
        previous, upcoming = self.neighbors(key)
        adjacent_scale = self.cfg.get('neighbor_scale', .5)
        gap = self.cfg.get('row_gap', 24) * self.scale
        if previous and self.cfg.get('previous_line', True):
            height = self.card(previous).image.height * adjacent_scale
            y = current.rect[1] - gap - height / 2
            result[previous] = self.whole(self.place(previous, y, adjacent_scale, .36, 0))
        if upcoming and self.cfg.get('next_line', True):
            height = self.card(upcoming).image.height * adjacent_scale
            y = current.rect[1] + current.rect[3] + gap + height / 2
            result[upcoming] = self.whole(self.place(upcoming, y, adjacent_scale, .66, 0))
        return result

    def transition_bounds(self, event_index):
        boundary = self.times[event_index]
        duration = self.cfg.get('scroll_duration', .42)
        if event_index > 0:
            duration = min(duration, max(0, boundary - self.times[event_index - 1]) * .85)
        if event_index + 1 < len(self.events):
            duration = min(duration, (self.times[event_index + 1] - boundary) * .85)
        lead = self.cfg.get('scroll_lead', .5)
        return boundary - duration * lead, boundary + duration * (1 - lead)

    def at(self, time):
        if not self.cfg.get('enabled', True):
            return []
        index = max(0, bisect.bisect_right(self.times, time) - 1)
        event = None
        for candidate in [index, index + 1]:
            if 0 < candidate < len(self.events):
                start, end = self.transition_bounds(candidate)
                if start <= time < end and end > start:
                    event = candidate
                    break
        if event is None:
            return list(self.resting(self.events[index][1]).values())
        before = self.resting(self.events[event - 1][1])
        after = self.resting(self.events[event][1])
        start, end = self.transition_bounds(event)
        progress = (time - start) / (end - start)
        # Quintic easing has zero speed and acceleration at each end.
        p = progress ** 3 * (progress * (progress * 6 - 15) + 10)
        keys = sorted(set(before) | set(after), key=self.state_indices.__getitem__)
        gap = self.cfg.get('row_gap', 24) * self.scale
        # Extend each endpoint's stack before interpolation. Variable-height lines
        # then retain their order and spacing throughout the entire movement.
        for key in keys:
            if key not in before:
                x, y, w, h = after[key].rect
                bottom = max(item.rect[1] + item.rect[3] for item in before.values())
                viewport_bottom = (self.viewport[1] + self.viewport[3]) * self.size[1]
                before[key] = Placement(key, (x, max(bottom + gap, viewport_bottom + 8 * self.scale), w, h), 0, after[key].focus)
        for key in reversed(keys):
            if key not in after:
                x, y, w, h = before[key].rect
                top = min(item.rect[1] for item in after.values())
                viewport_top = self.viewport[1] * self.size[1]
                after[key] = Placement(key, (x, min(top - gap - h, viewport_top - h - 8 * self.scale), w, h), 0, before[key].focus)
        result = []
        for key in keys:
            a, b = before[key], after[key]
            rect = tuple(x + (y - x) * p for x, y in zip(a.rect, b.rect))
            result.append(Placement(key, rect, a.opacity + (b.opacity - a.opacity) * p,
                                    a.focus + (b.focus - a.focus) * p))
        return result
