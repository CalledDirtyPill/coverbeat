"""Regenerate the example pictures shipped with the skill (skill/coverbeat/assets/).

Uses a synthetic song and a generated cover, so the pictures carry no third-party rights.
Run after adding or changing a built-in template:  python tools/make_gallery.py
"""
import json
import math
import shutil
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from coverbeat.selftest import synth_song  # noqa: E402
from coverbeat.cli import main  # noqa: E402


def demo_cover(path, size=1000):
    """An abstract 'album cover': dusk gradient, a sun, layered hills and a figure, all drawn in code."""
    img = Image.new('RGB', (size, size))
    d = ImageDraw.Draw(img)
    for y in range(size):
        k = y / size
        d.line([(0, y), (size, y)], fill=(int(40 + 180 * k), int(20 + 60 * k), int(110 - 40 * k)))
    d.ellipse([size * .3, size * .22, size * .7, size * .62], fill=(255, 196, 92))
    for i, (h, c) in enumerate([(.62, (120, 40, 110)), (.7, (80, 25, 90)), (.8, (40, 12, 60))]):
        pts = [(x, size * h + math.sin(x / size * 6 + i * 2) * size * .04) for x in range(0, size + 1, 10)]
        d.polygon(pts + [(size, size), (0, size)], fill=c)
    d.ellipse([size * .47, size * .6, size * .53, size * .66], fill=(15, 6, 25))
    d.rectangle([size * .475, size * .66, size * .525, size * .78], fill=(15, 6, 25))
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    img.save(path)


def run():
    work = Path(tempfile.mkdtemp(prefix='coverbeat_gallery_'))
    synth_song(work / 'song.wav')
    demo_cover(work / 'cover.png')
    (work / 'lyrics.txt').write_text('示例歌词 第一句\nExample lyric line\n', encoding='utf-8')
    ws = ['--workspace', str(work)]
    main(ws + ['init', '--language', 'zh'])
    main(ws + ['new', 'demo', '--audio', str(work / 'song.wav'), '--cover', str(work / 'cover.png'),
               '--lyrics', str(work / 'lyrics.txt'), '--template', 'neon_pulse', '--title', 'Demo'])
    project = work / 'projects' / 'demo'
    (project / 'timeline.json').write_text(json.dumps({'segments': [
        {'start': 9.5, 'end': 12.0, 'text': '示例歌词 第一句'},
        {'start': 12.05, 'end': 16.0, 'text': 'Example lyric line'}]}, ensure_ascii=False), encoding='utf-8')
    assets = ROOT / 'skill' / 'coverbeat' / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    main(ws + ['gallery', 'demo', '--output', str(assets / 'templates.jpg')])
    main(ws + ['colors', 'demo', '--preview', '--template', 'neon_pulse'])
    shutil.copy(work / 'output' / 'demo_neon_pulse_colours.jpg', assets / 'colors.jpg')
    shutil.rmtree(work, ignore_errors=True)
    print('wrote', assets / 'templates.jpg', assets / 'colors.jpg')


if __name__ == '__main__':
    run()
