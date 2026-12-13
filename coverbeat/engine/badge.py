"""The coverbeat badge in a corner of the video, drawn from the fixed file assets/badge.svg (made by tools/make_badge.py).

The file holds only stroked lines, so it is drawn here directly, the same on every machine and with no font. The bars in
the little sleeve move with the music. Off unless the person said yes to it."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FILE = Path(__file__).resolve().parents[1] / 'assets' / 'badge.svg'
BANDS = ((1, 7), (7, 18), (18, 38), (38, 70))     # spectrum bins behind each bar: low to high
SUPER = 4                                          # drawn this many times larger, then scaled down: smooth edges
HEIGHT = 46                                        # pixels, in a 1080p frame
NS = '{http://www.w3.org/2000/svg}'


def _colour(text):
    text = text.lstrip('#')
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def read(file=FILE):
    """-> viewBox, gradient, [(name, lines, width, paint, top)]: only what tools/make_badge.py writes."""
    root = ET.parse(file).getroot()
    box = [float(v) for v in root.get('viewBox').split()]
    grad = root.find(f'.//{NS}linearGradient')
    gradient = (float(grad.get('x1')), float(grad.get('x2')), [_colour(s.get('stop-color')) for s in grad.findall(f'{NS}stop')])
    parts = []

    def walk(node, width, paint, group):
        width, paint = float(node.get('stroke-width', width)), node.get('stroke', paint)
        group = node.get('id', group) if node.tag == f'{NS}g' else group
        if node.tag == f'{NS}path':
            lines = [[tuple(map(float, p.split(','))) for p in re.findall(r'-?[\d.]+,-?[\d.]+', piece)]
                     for piece in node.get('d').split('M') if piece.strip()]
            top = node.get('data-top')
            parts.append((group if top else node.get('id'), lines, width, paint, float(top) if top else None))
        for child in node:
            walk(child, width, paint, group)
    walk(root, 1.0, 'none', None)
    return box, gradient, parts


class Badge:
    def __init__(self, size, spectrum, file=FILE):
        width, height = size
        self.box, gradient, parts = read(file)
        x0, y0, w, h = self.box
        self.scale = HEIGHT * min(size) / 1080 * SUPER / h
        self.big = (round(w * self.scale), round(h * self.scale))
        ramp = np.clip((np.arange(self.big[0]) / self.scale + x0 - gradient[0]) / (gradient[1] - gradient[0]), 0, 1)
        a, b = (np.array(c, dtype=np.float32) for c in gradient[2][:2])
        rgb = (a + (b - a) * ramp[:, None]).astype(np.uint8)
        self.gradient = Image.fromarray(np.repeat(np.dstack([rgb[None], np.full((1, len(ramp), 1), 255, np.uint8)]), self.big[1], 0), 'RGBA')
        self.bars = [p for p in parts if p[0] == 'bars']
        fixed = Image.new('RGBA', self.big)
        for _, lines, stroke, paint, _ in (p for p in parts if p[0] != 'bars'):
            self._stroke(fixed, lines, stroke, paint)
        self.fixed = fixed
        self.size = (round(self.big[0] / SUPER), round(self.big[1] / SUPER))
        # a soft dark glow behind everything (bars at full height), so it reads on bright frames too
        full = fixed.copy()
        for _, lines, stroke, paint, top in self.bars:
            self._stroke(full, [[lines[0][0], (lines[0][0][0], top)]], stroke, paint)
        self.pad = pad = round(self.size[1] * .45)           # room for the glow to fade out, so it never shows an edge
        glow = Image.new('L', (self.size[0] + 2 * pad, self.size[1] + 2 * pad))
        glow.paste(full.getchannel('A').resize(self.size, Image.LANCZOS), (pad, pad))
        glow = glow.filter(ImageFilter.GaussianBlur(self.size[1] / 8))
        self.shadow = np.asarray(glow.point(lambda v: min(140, int(v * 1.8))), dtype=np.float32)[..., None] / 255
        bands = np.stack([np.asarray(spectrum)[:, i:j].mean(axis=1) for i, j in BANDS], axis=1)
        self.floor, self.top = np.percentile(bands, 8, axis=0), np.percentile(bands, 97, axis=0)   # each bar uses its whole height in this song
        margin = round(30 * min(size) / 1080)
        # Landscape: bottom right. Vertical: Douyin and TikTok cover the bottom right with their own buttons, so top right.
        self.at = (width - margin - self.size[0], round(.075 * height) if height > width else height - margin - self.size[1])

    def _stroke(self, image, lines, width, paint):
        x0, y0 = self.box[:2]
        mask = Image.new('L', self.big)
        draw = ImageDraw.Draw(mask)
        r = width * self.scale / 2
        for line in lines:
            pts = [((x - x0) * self.scale, (y - y0) * self.scale) for x, y in line]
            draw.line(pts, fill=255, width=round(width * self.scale), joint='curve')
            for px, py in (pts[0], pts[-1]):
                draw.ellipse([px - r, py - r, px + r, py + r], fill=255)
        layer = self.gradient if paint.startswith('url(') else Image.new('RGBA', self.big, _colour(paint) + (255,))
        image.paste(layer, (0, 0), mask)

    def levels(self, spectra):
        """Bar heights 0-1 from the spectrum of this frame and the two before it (no memory: a preview matches the full video)."""
        spectrum = np.mean(np.asarray(spectra, dtype=np.float32), axis=0)
        bands = np.array([spectrum[i:j].mean() for i, j in BANDS])
        return list(np.clip((bands - self.floor) / np.maximum(self.top - self.floor, 1e-3), 0, 1) ** .55)   # quiet bands still show

    def layer(self, levels):
        image = self.fixed.copy()
        for (_, lines, stroke, paint, top), level in zip(self.bars, levels):
            (x, low), _ = lines[0][0], lines[0][-1]
            self._stroke(image, [[(x, low), (x, low + (top - low) * (.15 + .85 * level))]], stroke, paint)
        return image.resize(self.size, Image.LANCZOS)

    def apply(self, rgb, size, spectra):
        frame = np.frombuffer(rgb, dtype=np.uint8).reshape(size[1], size[0], 3).copy()
        overlay = np.asarray(self.layer(self.levels(spectra)), dtype=np.float32)
        x, y = self.at
        h, w = overlay.shape[:2]
        p = self.pad
        frame[y - p:y + h + p, x - p:x + w + p] = np.round(frame[y - p:y + h + p, x - p:x + w + p] * (1 - self.shadow)).astype(np.uint8)
        alpha = overlay[..., 3:] / 255
        region = frame[y:y + h, x:x + w].astype(np.float32)
        frame[y:y + h, x:x + w] = np.round(region * (1 - alpha) + overlay[..., :3] * alpha).astype(np.uint8)
        return frame.tobytes()
