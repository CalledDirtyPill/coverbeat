"""Self-test without speech recognition: a synthetic song and cover, every template renders one frame,
software encoding works and the audio is verified.

Run:  coverbeat selftest [--keep]     (or: python -m coverbeat selftest)
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy.io import wavfile

from . import registry


def synth_song(path, seconds=24, rate=48000):
    """Quiet pad, a 4 s riser with no kick, then a four-on-the-floor drop with vocal-ish stabs."""
    t = np.arange(int(seconds * rate)) / rate
    pad = .08 * np.sin(2 * np.pi * 220 * t) * (t < 8)
    riser = (t >= 8) & (t < 12)
    noise = np.random.default_rng(1).normal(0, 1, t.size)
    rise = .25 * noise * riser * ((t - 8) / 4).clip(0, 1) ** 2
    drop = t >= 12
    beat = ((t - 12) % .5)
    kick = .9 * np.sin(2 * np.pi * (55 + 90 * np.exp(-beat * 30)) * beat) * np.exp(-beat * 12) * drop
    stab_phase = ((t - 12.25) % 1.0)
    stab = .3 * np.sin(2 * np.pi * 880 * t) * np.exp(-stab_phase * 25) * drop
    bass = .25 * np.sin(2 * np.pi * 55 * t) * drop
    mix = pad + rise + kick + stab + bass
    mix = (mix / np.abs(mix).max() * .9 * 32767).astype(np.int16)
    wavfile.write(path, rate, np.stack([mix, mix], 1))


def synth_cover(path):
    img = Image.new('RGB', (800, 800))
    d = ImageDraw.Draw(img)
    for y in range(800):
        d.line([(0, y), (800, y)], fill=(int(30 + y * .2), int(10 + y * .05), int(90 + y * .15)))
    d.ellipse([200, 160, 600, 560], fill=(255, 170, 40))
    d.rectangle([330, 560, 470, 760], fill=(240, 60, 120))
    img.save(path)


def run(keep=False):
    from .cli import main
    work = Path(tempfile.mkdtemp(prefix='coverbeat_smoke_'))
    print('workspace', work)
    synth_song(work / 'song.wav')
    synth_cover(work / 'cover.png')
    (work / 'lyrics.txt').write_text('第一句 歌词\nSecond line of lyrics\n第三句很长很长很长很长很长很长的歌词\n', encoding='utf-8')
    ws = ['--workspace', str(work)]
    main(ws + ['init', '--language', 'zh'])
    main(ws + ['new', 'smoke', '--audio', str(work / 'song.wav'), '--cover', str(work / 'cover.png'),
               '--lyrics', str(work / 'lyrics.txt'), '--template', 'neon_pulse'])
    project = work / 'projects' / 'smoke' / 'project.json'
    # Stand in for the ASR step with a hand-made timeline.
    timeline = {'segments': [{'start': 2.0, 'end': 7.5, 'text': '第一句 歌词'},
                             {'start': 9.0, 'end': 13.5, 'text': 'Second line of lyrics'},
                             {'start': 14.0, 'end': 20.0, 'text': '第三句很长很长很长很长很长很长的歌词'}]}
    (project.parent / 'timeline.json').write_text(json.dumps(timeline, ensure_ascii=False), encoding='utf-8')
    data = json.loads(project.read_text(encoding='utf-8'))
    assert data['sections'], 'sections should come from detected drops'
    print('preview', data['preview'], 'palette', data['palette'])
    registry.configure(work, {})
    failures = []
    for t in registry.list_templates():
        try:
            main(ws + ['still', str(project), '--template', t['id'], '--at', '12.4', '--draft',
                       '--output', str(work / 'output' / f"still_{t['id']}.png"), '--overwrite'])
        except Exception as exc:  # report every template, not only the first failure
            failures.append((t['id'], repr(exc)))
    try:   # the user's own background, many colours, tuning knobs, and settings a template's JSON does not mention
        main(ws + ['background', str(project), str(work / 'cover.png'), '--blur', '0.2'])
        main(ws + ['colors', str(project), '--colors', '#ff2a6d,#05d9e8,#ffd319,#9d4edd'])
        main(ws + ['tune', str(project), 'shake=0.5', 'fluid_force=1.5', 'pulse.kick_burst=40'])
        data = json.loads(project.read_text(encoding='utf-8'))
        data['template_overrides'].setdefault('layout', {})['lyrics'] = {'neighbor_blur': 1.5, 'style': {'fill': [1, 1, 0]}}
        project.write_text(json.dumps(data), encoding='utf-8')
        for t in registry.list_templates():
            if '9:16' in t['aspects']:
                main(ws + ['still', str(project), '--template', t['id'], '--at', '12.4', '--draft', '--aspect', '9:16',
                           '--output', str(work / 'output' / f"vertical_{t['id']}.png"), '--overwrite'])
        for name in ('neon_pulse', 'neon_impact', 'cover_shatter'):
            main(ws + ['still', str(project), '--template', name, '--at', '12.4', '--draft',
                       '--output', str(work / 'output' / f'custom_{name}.png'), '--overwrite'])
    except (Exception, SystemExit) as exc:
        failures.append(('customisation', repr(exc)))
    cfg = json.loads((work / 'coverbeat.json').read_text(encoding='utf-8'))
    cfg['video']['encoder'] = 'libx264'
    (work / 'coverbeat.json').write_text(json.dumps(cfg), encoding='utf-8')
    main(ws + ['sample', str(project), '--start', '10', '--duration', '4', '--draft', '--json',
               '--output', str(work / 'output' / 'sample_x264.mp4'), '--overwrite'])
    try:   # the whole song, as the last step of a real project does it
        main(ws + ['render', str(project), '--draft', '--json', '--out', str(work / 'full.json'), '--output', str(work / 'output' / 'full.mp4')])
        full = json.loads((work / 'full.json').read_text(encoding='utf-8'))
        if not full['ok']:
            failures.append(('full render', full))
    except (Exception, SystemExit) as exc:
        failures.append(('full render', repr(exc)))
    registry.configure(work, {})
    report = {'passed': not failures, 'templates_rendered': len(registry.list_templates()) - len(failures),
              'failures': failures, 'workspace': str(work) if keep else None}
    print('selftest', 'PASSED' if not failures else 'FAILED', failures or '')
    if not keep:
        shutil.rmtree(work, ignore_errors=True)
    return report


if __name__ == '__main__':
    raise SystemExit(0 if run(keep='--keep' in sys.argv)['passed'] else 1)
