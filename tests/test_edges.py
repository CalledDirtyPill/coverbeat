"""Quick checks that need no GPU:  python tests/test_edges.py"""
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from coverbeat.engine.audio import analyze, file_hash  # noqa: E402
from coverbeat.engine.events import detect  # noqa: E402
from coverbeat.engine.gpu import fit_backdrop, set_uniform  # noqa: E402
from coverbeat import tap  # noqa: E402
from coverbeat.config import edit_project, project_id  # noqa: E402
from coverbeat.engine.text import TOKEN, Face, undrawable, wrap  # noqa: E402
from coverbeat.lyrics.pipeline import keep_hand_timing  # noqa: E402
from coverbeat.platform import encoder_args, find_fonts, other_fonts  # noqa: E402
from coverbeat.lyrics import asr, quality, reference  # noqa: E402
from coverbeat.timeline_io import is_timed, read  # noqa: E402


def test_any_song_length():
    """The last analysis window may reach past the end of the song; that once crashed for some lengths."""
    with tempfile.TemporaryDirectory() as tmp:
        song = Path(tmp) / 'song.wav'
        for fps in (24, 25, 30, 60):
            for extra in (0, 1, 10, 300, 660):
                n = 16000 * 4 + extra
                beat = np.sin(np.arange(n) * .0314) * (np.arange(n) % 8000 < 1600)
                with wave.open(str(song), 'wb') as w:
                    w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
                    w.writeframes((beat * 20000).astype('<i2').tobytes())
                detect(song, fps, tmp, file_hash(song))
                analyze(song, fps, tmp)


def test_background_whole():
    """fit=whole keeps every corner of the picture; crop fills the frame."""
    picture = Image.new('RGB', (1500, 1000), (200, 200, 200))
    for x, y in ((0, 0), (1400, 0), (0, 900), (1400, 900)):
        picture.paste((255, 0, 0), (x, y, x + 100, y + 100))
    red = lambda im: int(((np.asarray(im)[..., 0] > 200) & (np.asarray(im)[..., 1] < 60)).sum())
    for size in ((1920, 1080), (1080, 1920)):
        whole, crop = (fit_backdrop(picture, size, {'fit': f}) for f in ('whole', 'crop'))
        assert whole.size == crop.size == size
        scale = min(size[0] * .92 / 1500, size[1] * .92 / 1000)
        assert abs(red(whole) / (4 * 100 * 100 * scale * scale) - 1) < .06, 'a corner is missing'
        assert red(crop) < red(whole) or size[0] > size[1]


def lines(text, name='x.lrc', **options):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        return [(s['start'], s['text']) for s in read(path, 'Song', **options)[0]]


def test_lyric_files():
    """Timed lyric files as they are found in the wild."""
    two = [(10.0, '第一句'), (14.0, '第二句')]
    assert lines('[ti:x]\n[00:10.00]第一句\n[00:14.00]第二句\n') == two
    assert lines('[00:10.00]第一句\r\n[00:14.00]第二句\r\n'.encode('gbk')) == two
    assert lines('[0:10:00]第一句\n[00:14]第二句') == two
    assert lines('[offset:500]\n[00:10.50]第一句\n[00:14.50]第二句') == two
    assert lines('[00:10.00]<00:10.00>第<00:10.20>一句<00:11.00>\n[00:14.00]第[00:14.20]二句') == two
    assert lines('[10000,900](10000,300,0)第(10300,300,0)一句\n[14000,900](14000,300,0)第二句', 'x.yrc') == two
    assert lines('[00:00.00]Song - Band\n[00:01.00]作词：某人\n[00:10.00]第一句\n[00:14.00]第二句\n[00:20.00]未经著作权人许可') == two
    assert lines('1\n00:00:10,000 --> 00:00:12,000\n第一句\n\n2\n00:00:14,000 --> 00:00:15,000\n第二句\n', 'x.srt') == two
    assert lines('[00:14.00][00:10.00]Oh\n') == [(10.0, 'Oh'), (14.0, 'Oh')]
    both = '[00:10.00]Hello\n[00:10.00]你好\n[00:14.00]Bye\n[00:14.00]再见\n'
    assert lines(both) == [(10.0, 'Hello'), (14.0, 'Bye')]
    assert lines(both, translation='show') == [(10.0, 'Hello 你好'), (14.0, 'Bye 再见')]
    assert is_timed(both) and not is_timed('第一句\n第二句\n')


def test_tap():
    """Tapping: the command returns at once, saving writes the lrc, a reload keeps the draft, and nobody else gets in."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp) / 'projects' / 's'
        folder.mkdir(parents=True)
        with wave.open(str(folder / 'song.wav'), 'wb') as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
            w.writeframes((np.sin(np.arange(16000 * 30) * .1) * 9000).astype('<i2').tobytes())
        (folder / 'words.txt').write_text('一\n二\n三\n四\n', encoding='utf-8')
        project = folder / 'project.json'
        project.write_text(json.dumps({'id': 's', 'title': 's', 'audio': 'song.wav', 'lyrics_source': 'words.txt'}), encoding='utf-8')
        url = tap.start(project, tmp, open_browser=False, minutes=1)['url']
        assert tap.start(project, tmp, open_browser=False)['url'] == url        # not a second page
        assert tap.status(project) == {'saved': False, 'page_running': True, 'url': url}

        def ask(where, body=None, **headers):
            request = urllib.request.Request(where, None if body is None else json.dumps(body).encode(),
                                             {'Content-Type': 'application/json', **headers})
            try:
                with urllib.request.urlopen(request, timeout=10) as answer:
                    return answer.status, answer.read()
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read()

        got = json.loads(ask(url + 'data')[1])['lines']
        assert [l['text'] for l in got] == ['一', '二', '三', '四']
        assert ask(url + 'audio', Range='bytes=0-3') == (206, b'RIFF')
        assert ask(url.replace(url.split('/')[3], 'guess'))[0] == 404 and ask(url, Host='evil.example')[0] == 404
        got[1].update(start=8.0, end=9.0)
        got[2].update(skip=True)
        got[0]['start'] = 5.0
        ask(url + 'draft', {'lines': got})
        assert json.loads(ask(url + 'data')[1])['lines'] == got
        assert ask(url + 'save', {'lines': []})[0] == 400        # nothing timed: keep waiting
        assert ask(url + 'save', {'lines': got})[0] == 200
        said = tap.status(project)
        assert said['saved'] and said['not_timed'] == ['四']
        saved = json.loads((folder / 'timeline.json').read_text(encoding='utf-8'))['segments']
        assert [(s['start'], s['end'], s['text']) for s in saved] == [(5.0, 7.98, '一'), (8.0, 9.0, '二')]
        assert (folder / 's.lrc').read_text(encoding='utf-8-sig') == '[00:05.00]一\n[00:08.00]二\n[00:09.00]\n'
        got[0]['start'] = 6.0                                    # adjust after saving, save again
        assert ask(url + 'save', {'lines': got})[0] == 200
        assert json.loads(ask(url + 'data')[1])['lines'] == got
        assert ask(url + 'quit', {})[0] == 200
        for _ in range(50):
            if not tap.status(project)['page_running']:
                break
            time.sleep(.1)
        assert tap.status(project)['saved'] and not tap.status(project)['page_running']
        assert tap._lines(json.loads(project.read_text(encoding='utf-8')), folder, False)[1] == got   # skipped lines survive


def timing(*starts, **more):
    return [{'start': float(t), 'end': float(t) + 2.5, 'vocal_end': float(t) + 2.5, 'text': f'这是第{"一二三四五六七八九十"[i % 10]}句歌词',
             'source_line': i + 1, 'match_ratio': .9, 'score': .9, **more} for i, t in enumerate(starts)]


def test_timing_check():
    """Nonsense timing is found by rule, good timing is left alone, and a person's timing is never doubted."""
    good = timing(*range(10, 70, 3))
    assert quality.assess(good)['verdict'] == 'good' and not quality.lay_out(good)
    heap = timing(10, 13, 16, 40, 40.1, 40.2, 40.3, 43, 46)                  # four lines in a third of a second
    check = quality.assess(heap)
    assert check['verdict'] == 'needs_person' and {4, 5, 6} <= set(check['doubtful_lines'])
    assert quality.assess(heap, status='timed_by_hand')['verdict'] == 'good'
    for language in ('zh', 'en'):
        said = quality.explain(check, 'song', language)
        assert 'DO NOT' in said['do_next'] and 'coverbeat tap song' in said['do_next'] and said['say_to_person']
    broken = quality.of_timeline({'segments': heap, 'method': 'imported', 'omitted_source_lines': [{'source_line': 5, 'text': 'x'}, 7]})
    assert broken['not_placed'] == [5] and '--reference' not in quality.explain(broken, 'song')['do_next']
    again = timing(10, 13, 16, 19, 22, 25, 28)
    for s, line in zip(again[4:], (2, 3, 4)):
        s['source_line'] = line                                              # the chorus once more, beyond the sheet
    assert quality.assess(again)['verdict'] == 'good'
    again[4]['source_line'], again[1]['source_line'] = 2, 9
    assert quality.assess(again)['doubtful_lines']
    quality.lay_out(heap)
    starts = [s['start'] for s in heap]
    assert starts == sorted(starts) and all(b - a > .35 for a, b in zip(starts, starts[1:]))
    assert quality.assess(heap)['verdict'] == 'needs_person'                 # spread out, but still only estimates
    unheard = timing(10, 13, 16, 60, 63, 66, 69)
    for s in unheard[3:6]:
        s['match_ratio'] = 0.0                                               # after a long hole, nothing heard
    assert quality.assess(unheard)['doubtful_lines'] == [4, 5, 6]


def test_reference():
    """Another recording's lyrics correct the doubtful lines, if they fit."""
    truth = [10, 13, 17, 20, 24, 27, 31, 34, 38, 41, 45, 48]
    other = [t * .9 + 7 for t in truth]                                      # another speed, another intro
    segments = timing(*truth)
    for k in (5, 6, 7):
        segments[k]['start'] = 37.9 + k / 100
    lines = [s['text'] + str(i) for i, s in enumerate(segments)]
    why = quality.doubts(segments)
    rows = [{'start': t, 'text': x} for t, x in zip(other, lines)]
    fixed = reference.correct(segments, why, lines, [], rows)
    assert fixed['used'] and {6, 7} <= set(fixed['corrected'])
    assert all(abs(s['start'] - truth[s['source_line'] - 1]) < 1 for s in segments if s.get('from_reference'))
    assert not reference.correct(timing(*truth), [''] * 12, lines, [], [{'start': t, 'text': 'nothing alike'} for t in other])['used']
    jumble = [{'start': t, 'text': x} for t, x in zip((1, 2, 19, 20, 21, 50, 51, 80, 82, 83, 99, 100), lines)]
    assert not reference.correct(timing(*truth), [''] * 12, lines, [], jumble)['used']
    guesses = timing(*truth)                                                 # its own guesses handed back as if they were a released file
    handed = [{'start': s['start'] + 3.1, 'text': x} for s, x in zip(guesses, lines)]
    result = reference.correct(guesses, [''] * 5 + ['guessed'] * 7, lines, [], handed)
    assert not result['used'] and 'own guesses' in result['reason']


def test_listening():
    """What the speech model makes up does not count, and the sheet decides the language."""
    said = {'segments': [{'text': '字幕by某某', 'words': [{'word': '字幕', 'start': 1, 'end': 2}]},
                         {'text': '第一句', 'words': [{'word': '第一句', 'start': 5, 'end': 6}]}]}
    words = asr.words_from(said)
    assert [w['text'] for w in words] == ['第一句']
    loop = words + [{'text': '哦', 'start': 10 + i / 5, 'end': 10.2 + i / 5} for i in range(80)]
    assert [w['text'] for w in asr.clean_words(loop, ['第一句'])] == ['第一句']
    assert len(asr.clean_words(loop[:9], ['第一句', '哦哦哦哦哦'])) == 9
    assert asr.sheet_language(['Into the dust', "Idol's falling down"], 'zh') == 'en'
    assert asr.sheet_language(['我们俩', 'oh yeah'], 'zh') == 'zh' and asr.sheet_language(['你好吗'], 'en') == 'zh'
    assert asr.sheet_language(['Я помню чудное мгновенье'], 'zh') == 'ru' and quality.syllables('Я помню чудное') == 6


def test_install():
    """No ffprobe, no ffmpeg of one's own, and the skill copies itself without eating anybody's edits."""
    from coverbeat.engine.audio import parse_info
    from coverbeat import skillkit
    info = parse_info("""Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'a.mp4':
  Duration: 00:04:57.37, start: 0.000000, bitrate: 9000 kb/s
  Stream #0:0[0x1](und): Video: h264 (High) (avc1 / 0x31637661), yuv420p(tv, bt709, progressive), 1920x1080 [SAR 1:1 DAR 16:9], 9 kb/s, 30 fps, 30 tbr, 15360 tbn (default)
  Stream #0:1[0x2](und): Audio: aac (LC) (mp4a / 0x6134706D), 48000 Hz, stereo, fltp, 317 kb/s (default)
""")
    assert float(info['format']['duration']) == 297.37
    assert [(s['codec_type'], s['codec_name']) for s in info['streams']] == [('video', 'h264'), ('audio', 'aac')]
    assert info['streams'][0]['width'] == 1920 and info['streams'][1]['channels'] == 2 and info['streams'][1]['sample_rate'] == '48000'
    try:
        parse_info('a.mp3: Invalid data found when processing input')
        raise AssertionError('nonsense was accepted')
    except ValueError as exc:
        assert 'Invalid data' in str(exc)
    with tempfile.TemporaryDirectory() as folder:
        first = skillkit.install(folder)
        page = Path(first['installed'][0]) / 'SKILL.md'
        assert page.is_file() and skillkit.install(folder)['installed']
        page.write_text('mine', encoding='utf-8')
        assert skillkit.install(folder)['kept'] and page.read_text(encoding='utf-8') == 'mine'
        assert skillkit.install(folder, overwrite=True)['installed'] and page.read_text(encoding='utf-8') != 'mine'


def test_share():
    """The question about sharing comes once, for a template of one's own, and never after "don't ask again"."""
    from coverbeat import registry, share
    with tempfile.TemporaryDirectory() as folder:
        before, os.environ['COVERBEAT_HOME'] = os.environ.get('COVERBEAT_HOME'), str(Path(folder) / 'home')
        try:
            builtin = registry.PACKAGE / 'templates' / 'neon_pulse.json'
            data = json.loads(builtin.read_text(encoding='utf-8'))
            mine, copy, other = (Path(folder) / n for n in ('night_drive.json', 'copy.json', 'other.json'))
            copy.write_text(json.dumps({**data, 'name': 'renamed only'}), encoding='utf-8')
            data['seed'] = 99
            mine.write_text(json.dumps(data), encoding='utf-8')
            other.write_text(json.dumps(data), encoding='utf-8')
            assert not share.question(builtin) and not share.question(copy)
            assert len(share.question(mine, 'zh')['answers']) == 3 and not share.question(mine)
            share.never()
            assert not share.question(other)
            share.never(False)
            assert share.question(other)
            mine.write_text(json.dumps({**data, 'x': {'y': ['C:\\Users\\me\\a.png']}}), encoding='utf-8')
            assert any('x.y[0]' in p for p in share._check(mine, folder, {})[1])
        finally:
            os.environ.pop('COVERBEAT_HOME') if before is None else os.environ.update(COVERBEAT_HOME=before)


class Ruler:
    size = 10
    getlength = staticmethod(len)


def test_languages():
    for text in ('Tu corazón está soñando mañana', 'Я помню чудное мгновенье', '사랑해 너를 정말 많이', "don't re-do it, baby!"):
        for width in range(13, 30):
            rows = wrap(text, Ruler, width)
            assert ' '.join(rows) == text, rows                   # only ever broken at a space
    for text in ('我主张制止不了，就放任。', '夜に駆ける、僕ら', 'a 我们 bc！def 你', 'été xx'):
        assert ''.join(TOKEN.findall(text)) == text               # nothing is lost
        assert not any(row[0] in '，。、！' for w in range(3, 9) for row in wrap(text, Ruler, w))
    regular, bold = find_fonts()
    if not regular or sys.platform != 'win32':
        return
    paths = [bold] + [b for _, b in other_fonts()]
    assert undrawable(['中文 English 사랑해 corazón Любовь 日本語かな ♥ ❤️🔥 👩‍👩‍👧'], paths) == ([], [])
    assert undrawable(['𒀀'], [bold])[0]                  # cuneiform: says so instead of drawing boxes
    face = Face(paths, 40)
    assert len(face.runs('中文 English')) == 1 and len(face.runs('我 사랑해')) == 2
    assert face.getlength('我 사랑해') > face.getlength('我 ') + 60


def test_projects():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / 'projects' / 'copy'
        folder.mkdir(parents=True)
        path = folder / 'project.json'
        path.write_text(json.dumps({'id': 'original', 'template': 'neon_pulse'}), encoding='utf-8')
        assert project_id(path, {'id': 'original'}) == 'copy'      # advice must not point at the project it was copied from
        edit_project(path, lambda p: p.update(template='popart'))
        assert edit_project(path, lambda p: p.update(lyric_review={}))['template'] == 'popart'
        assert [f.name for f in folder.iterdir()] == ['project.json']
        timeline = folder / 'timeline.json'
        keep_hand_timing(timeline)
        for status, refused in (('imported_requires_review', False), ('timed_by_hand', True)):
            timeline.write_text(json.dumps({'status': status, 'segments': []}), encoding='utf-8')
            try:
                keep_hand_timing(timeline)
                assert not refused
            except ValueError:
                assert refused
        keep_hand_timing(timeline, replace=True)
    for name in ('h264_nvenc', 'libx264', 'h264_qsv', 'h264_amf', 'h264_videotoolbox'):
        assert len({tuple(encoder_args(name, s)) for s in ('high', 'medium', 'small')}) == 3


def test_cover_and_badge():
    from coverbeat.cover import make_square, prepared, question
    from coverbeat.engine.badge import Badge
    wide = Image.new('RGB', (1600, 900), (255, 0, 0))
    wide.paste((0, 0, 255), (0, 0, 100, 900))                    # a blue stripe on the left edge
    blue = lambda im: int((np.asarray(im)[..., 2] > 200).sum())
    whole, crop, squash = (make_square(wide, f) for f in ('whole', 'crop', 'squash'))
    assert whole.size == squash.size == (1600, 1600) and crop.size == (900, 900)
    assert blue(whole) > 0 and blue(crop) == 0 and blue(make_square(wide, 'crop', (0, .5))) > 0
    with tempfile.TemporaryDirectory() as tmp:
        square, path = Path(tmp) / 'square.png', Path(tmp) / 'wide.png'
        Image.new('RGB', (1000, 1000)).save(square)
        wide.save(path)
        assert prepared(square, None, tmp) == square              # a square cover is used as it is
        made = prepared(path, {'fit': 'crop'}, Path(tmp) / 'work')
        assert Image.open(made).size == (900, 900) and prepared(path, {'fit': 'crop'}, Path(tmp) / 'work') == made
        assert Image.open(path).size == (1600, 900)                # the person's file is never changed
    assert len(question('x', 1600, 900, 'zh')['answers']) == 3
    spectrum = np.random.default_rng(1).random((300, 72)).astype(np.float32)
    badge = Badge((1920, 1080), spectrum)
    assert [p[0] for p in __import__('coverbeat.engine.badge', fromlist=['read']).read()[2]] == ['sleeve', 'cover', 'beat'] + ['bars'] * 4
    frame = bytes(1920 * 1080 * 3)
    out = np.frombuffer(badge.apply(frame, (1920, 1080), spectrum[:3]), dtype=np.uint8).reshape(1080, 1920, 3)
    lit = np.argwhere(out.max(axis=2) > 0)
    assert lit[:, 0].min() > 980 and lit[:, 1].min() > 1550         # bottom right, and nowhere else


def test_trimmed_uniform_arrays():
    """Mesa (llvmpipe, AMD/Intel on Linux) shortens a uniform array to the elements a shader reads; NVIDIA does not."""
    class Uniform:
        def __init__(self, array_length, dimension):
            self.array_length, self.dimension, self.value = array_length, dimension, None
    ages = [.4, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0, 99.0]
    for length, expected in ((8, ages), (3, ages[:3]), (1, .4)):
        u = Uniform(length, 1)
        set_uniform(u, ages)
        assert u.value == expected, (length, u.value)
    u = Uniform(1, 3)                                   # a plain vec3 is not an array: left alone
    set_uniform(u, (1.0, .5, 0.0))
    assert u.value == (1.0, .5, 0.0)
    u = Uniform(2, 2)                                   # vec2[4] kept as vec2[2]
    set_uniform(u, [(0, 1), (2, 3), (4, 5), (6, 7)])
    assert u.value == [(0, 1), (2, 3)]


if __name__ == '__main__':
    test_cover_and_badge()
    test_languages()
    test_projects()
    test_install()
    test_share()
    test_timing_check()
    test_reference()
    test_listening()
    test_lyric_files()
    test_tap()
    test_any_song_length()
    test_background_whole()
    test_trimmed_uniform_arrays()
    print('passed')
