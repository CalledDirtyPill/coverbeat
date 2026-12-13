"""The small coverbeat badge in a corner: a pill with four bars that move with the music, and the name.

Drawn on the finished frames, so it looks the same on every template. Off unless the person said yes to it."""
import os
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

NAME = 'coverbeat'
BANDS = ((1, 7), (7, 18), (18, 38), (38, 70))     # spectrum bins behind each bar: low to high
SUPER = 3                                          # drawn this many times larger, then scaled down: smooth edges


def _font_file(fallback):
    if sys.platform == 'win32':
        folder = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
        names = ['seguisb.ttf', 'segoeuib.ttf']
    elif sys.platform == 'darwin':
        folder, names = Path('/System/Library/Fonts'), ['SFNS.ttf', 'HelveticaNeue.ttc']
    else:
        folder, names = Path('/usr/share/fonts'), []
        names = [str(f) for n in ('Inter-SemiBold.ttf', 'DejaVuSans-Bold.ttf') for f in folder.rglob(n)][:1]
    for name in names:
        if (folder / name).is_file():
            return str(folder / name)
    return fallback


class Badge:
    def __init__(self, size, palette, fallback_font, spectrum):
        bands = np.stack([np.asarray(spectrum)[:, a:b].mean(axis=1) for a, b in BANDS], axis=1)
        self.floor, self.top = np.percentile(bands, 8, axis=0), np.percentile(bands, 97, axis=0)   # each bar uses its whole height in this song
        width, height = size
        unit = min(size) / 1080 * SUPER
        self.vertical = height > width
        pad, gap, bar, bar_gap = 13 * unit, 9 * unit, 4 * unit, 3 * unit
        pill = round(36 * unit)
        found = _font_file(fallback_font)
        face = ImageFont.truetype(found, round(17 * unit)) if found else ImageFont.load_default(round(17 * unit))
        text = face.getlength(NAME)
        self.icon_w = 4 * bar + 3 * bar_gap
        big = Image.new('RGBA', (round(2 * pad + self.icon_w + gap + text), pill))
        draw = ImageDraw.Draw(big)
        draw.rounded_rectangle([0, 0, big.width - 1, big.height - 1], pill / 2, fill=(8, 8, 14, 120),
                               outline=(255, 255, 255, 46), width=max(1, round(unit)))
        draw.text((pad + self.icon_w + gap, pill / 2), NAME, font=face, anchor='lm', fill=(255, 255, 255, 222))
        self.base = big
        self.geometry = (pad, bar, bar_gap, pill)
        colours = [np.array(palette['primary']), np.array(palette['secondary'])]
        self.colours = [tuple(round(255 * float(c)) for c in colours[0] + (colours[1] - colours[0]) * k / 3) + (255,) for k in range(4)]
        self.small = (round(big.width / SUPER), round(big.height / SUPER))
        margin = round(30 * min(size) / 1080)
        # Landscape: bottom right. Vertical: Douyin and TikTok cover the bottom right with their own buttons, so top right.
        self.at = (width - margin - self.small[0], round(.075 * height) if self.vertical else height - margin - self.small[1])

    def levels(self, spectra):
        """Bar heights 0-1 from the spectrum of this frame and the two before it (no memory: a preview matches the full video)."""
        spectrum = np.mean(np.asarray(spectra, dtype=np.float32), axis=0)
        bands = np.array([spectrum[a:b].mean() for a, b in BANDS])
        return list(np.clip((bands - self.floor) / np.maximum(self.top - self.floor, 1e-3), 0, 1))

    def layer(self, levels):
        image = self.base.copy()
        draw = ImageDraw.Draw(image)
        pad, bar, bar_gap, pill = self.geometry
        low, high = pill * .28, pill * .72
        for k, level in enumerate(levels):
            x = pad + k * (bar + bar_gap)
            top = high - (high - low) * (.22 + .78 * level)
            draw.rounded_rectangle([x, top, x + bar, high], bar / 2, fill=self.colours[k])
        return image.resize(self.small, Image.LANCZOS)

    def apply(self, rgb, size, spectra):
        frame = np.frombuffer(rgb, dtype=np.uint8).reshape(size[1], size[0], 3).copy()
        overlay = np.asarray(self.layer(self.levels(spectra)), dtype=np.float32)
        x, y = self.at
        h, w = overlay.shape[:2]
        alpha = overlay[..., 3:] / 255
        region = frame[y:y + h, x:x + w].astype(np.float32)
        frame[y:y + h, x:x + w] = np.round(region * (1 - alpha) + overlay[..., :3] * alpha).astype(np.uint8)
        return frame.tobytes()
