"""Regenerate the example pictures shipped with the skill (skill/coverbeat/assets/) and the clips in the README (docs/media/).

Uses a synthetic song and a generated cover (tools/demo_cover.jpg), so they carry no third-party rights.
Run after adding or changing a built-in template:  python tools/make_gallery.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from coverbeat.selftest import synth_song  # noqa: E402
from coverbeat.cli import main  # noqa: E402


CLIPS = {'neon_pulse': 800, 'cover_shatter': 480, 'festival_drop': 480, 'neon_marble': 480, 'popart': 480, 'vinyl_spin': 480, 'flow_gradient': 480}       # template: width


def clip(ws, name, width, target):
    out = target.with_suffix('.mp4')
    main(ws + ['sample', 'demo', '--template', name, '--start', '11.5', '--duration', '4', '--output', str(out), '--overwrite'])
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(out), '-vf', f'fps=15,scale={width}:-2:flags=lanczos', '-c:v', 'libwebp', '-loop', '0',
                    '-q:v', '45', '-compression_level', '6', '-an', str(target)], check=True)


def run():
    work = Path(tempfile.mkdtemp(prefix='coverbeat_gallery_'))
    synth_song(work / 'song.wav')
    shutil.copy(ROOT / 'tools' / 'demo_cover.jpg', work / 'cover.jpg')
    (work / 'lyrics.txt').write_text('让夜色跟着鼓点炸开\nLet the night explode\n', encoding='utf-8')
    ws = ['--workspace', str(work)]
    main(ws + ['init', '--language', 'zh'])
    main(ws + ['new', 'demo', '--audio', str(work / 'song.wav'), '--cover', str(work / 'cover.jpg'),
               '--lyrics', str(work / 'lyrics.txt'), '--template', 'neon_pulse', '--title', 'Demo'])
    project = work / 'projects' / 'demo'
    (project / 'timeline.json').write_text(json.dumps({'segments': [
        {'start': 9.5, 'end': 12.0, 'text': '让夜色跟着鼓点炸开'},
        {'start': 12.05, 'end': 16.0, 'text': 'Let the night explode'}]}, ensure_ascii=False), encoding='utf-8')
    assets = ROOT / 'skill' / 'coverbeat' / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    main(ws + ['gallery', 'demo', '--output', str(assets / 'templates.jpg')])
    main(ws + ['colors', 'demo', '--preview', '--template', 'neon_pulse'])
    shutil.copy(work / 'output' / 'demo_neon_pulse_colours.jpg', assets / 'colors.jpg')
    media = ROOT / 'docs' / 'media'
    media.mkdir(parents=True, exist_ok=True)
    (work / 'clips').mkdir()
    for name, width in CLIPS.items():
        clip(ws, name, width, work / 'clips' / f'{name}.webp')
        shutil.copy(work / 'clips' / f'{name}.webp', media)
    shutil.rmtree(work, ignore_errors=True)
    print('wrote', assets / 'templates.jpg', assets / 'colors.jpg')


if __name__ == '__main__':
    run()
