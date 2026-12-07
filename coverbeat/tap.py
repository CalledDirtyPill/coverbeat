"""Time lyrics by hand, without any speech model: a local page plays the song and the person presses space at each line.

`coverbeat tap` starts the page in a process of its own and returns at once: nothing waits on the person, so no agent
harness has to keep a command open or be woken up. Saving writes <project>/<id>.lrc and the timeline; whoever needs to
know looks for the file (or asks `coverbeat tap <project> --status`). The page is served on 127.0.0.1 only, under a
random path, and keeps a draft, so closing it by accident loses nothing.
"""
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import numpy as np
from .config import project_id
from .engine.subtitles import lrc_text
from .lyrics import quality
from .timeline_io import finish, write

PAGE = Path(__file__).resolve().parent / 'web' / 'tap.html'
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))    # never send 127.0.0.1 through a proxy


def _project(project_file):
    project_file = Path(project_file)
    project = json.loads(project_file.read_text(encoding='utf-8-sig'))
    project['id'] = project_id(project_file, project)
    return project_file.resolve().parent, project


def _draft_file(folder):
    return folder / 'lyrics_work' / 'tap_draft.json'


def _state_file(folder):
    return folder / 'lyrics_work' / 'tap_page.json'


def _read_state(folder):
    try:
        return json.loads(_state_file(folder).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.part')
    temporary.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
    os.replace(temporary, path)


def _signature(lines):
    """Tells whether a draft was made from these lines and times, or the timeline has changed under it since."""
    return [[l['text'], l['start']] for l in lines]


def _lines(project, folder, fresh):
    """The lines to time, with the times already known: from the draft, else the timeline, else the plain sheet."""
    from .lyrics.pipeline import read_lyrics
    target = folder / project.get('timeline', 'timeline.json')
    segments = json.loads(target.read_text(encoding='utf-8-sig')).get('segments', []) if target.is_file() else []
    sheet = read_lyrics((folder / project['lyrics_source']).resolve()) if project.get('lyrics_source') else []
    timeline = json.loads(target.read_text(encoding='utf-8-sig')) if target.is_file() else {}
    check = quality.of_timeline(timeline)
    unsure = {d['line'] for d in check['doubtful']}
    timed = [{'text': s['text'], 'start': s['start'], 'end': s['end'], **({'doubt': True} if (s.get('source_line') or i) in unsure else {}),
              **({'display_lines': s['display_lines']} if s.get('display_lines') else {})} for i, s in enumerate(segments, 1)]
    left_out = quality.not_placed(timeline)
    for missing in sorted(left_out, key=lambda o: o['line']):     # not found: a person may hear it
        at = sum((s.get('source_line') or 0) < missing['line'] for s in segments)
        at += sum(o['line'] < missing['line'] for o in left_out)
        timed.insert(min(at, len(timed)), {'text': missing['text'], 'start': None, 'end': None, 'doubt': True})
    plain = [{'text': t, 'start': None, 'end': None} for t in sheet or [s['text'] for s in segments]]
    base = plain if fresh else timed or plain
    draft = _draft_file(folder)
    if not fresh and draft.is_file():
        try:
            saved = json.loads(draft.read_text(encoding='utf-8'))
            if saved['base'] == _signature(base) and saved['lines']:
                return base, saved['lines']
        except (ValueError, KeyError, TypeError):
            pass
    return base, base


def check(lines, total):
    """What the page sent -> segments. Only plain, sane values get through."""
    segments, left = [], []
    for line in lines:
        text = str(line.get('text') or '').strip()
        start, end = line.get('start'), line.get('end')
        if not text or line.get('skip'):
            continue
        if not isinstance(start, (int, float)) or isinstance(start, bool) or not 0 <= start < total - .3:
            left.append(text)
            continue
        ok = isinstance(end, (int, float)) and not isinstance(end, bool) and start < end <= total + 1
        seg = {'start': float(start), 'end': float(end) if ok else None, 'text': text}
        rows = line.get('display_lines')
        if isinstance(rows, list) and ''.join(''.join(map(str, rows)).split()) == ''.join(text.split()):
            seg['display_lines'] = [str(r) for r in rows]
        segments.append(seg)
    segments = finish(segments)
    if segments:
        segments[-1]['end'] = min(segments[-1]['end'], round(total, 3))
    return segments, left


def _peaks(wav, rate=100):
    """Loudness 100 times a second: the whole song as a strip, and one line close up."""
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(wav), '-ac', '1', '-ar', '4000', '-f', 'f32le', 'pipe:1'])
    x = np.abs(np.frombuffer(raw, '<f4'))
    step = 4000 // rate
    level = x[:len(x) // step * step].reshape(-1, step).max(axis=1)
    return np.round(level / max(float(level.max()), 1e-6) * 100).astype(int).tolist(), rate, len(x) / 4000


def _alive(url):
    try:
        with LOCAL.open(url + 'ping', timeout=2) as answer:
            return answer.status == 200
    except (OSError, ValueError):
        return False


def status(project_file):
    """Has the person saved since the page was started?"""
    folder, project = _project(project_file)
    state = _read_state(folder)
    open_ = bool(state.get('url')) and _alive(state['url'])
    result = {'saved': bool(state.get('saved')), 'page_running': open_}
    if open_:
        result['url'] = state['url']
    if state.get('saved'):
        result.update({k: state[k] for k in ('saved_at', 'segments', 'not_timed', 'lrc', 'timeline') if k in state})
    elif _draft_file(folder).is_file():
        result['draft_kept'] = True
    return result


def start(project_file, workspace, fresh=False, open_browser=True, port=0, minutes=180):
    """Start the page in a process of its own (or find the one already running) and return."""
    folder, project = _project(project_file)
    lrc = folder / f'{project["id"]}.lrc'
    state = _read_state(folder)
    if state.get('url') and _alive(state['url']):
        if fresh:
            _quit(state['url'])
        else:
            if open_browser:
                webbrowser.open(state['url'])
            return {'url': state['url'], 'lrc': str(lrc), 'already_running': True, 'saved': bool(state.get('saved'))}
    _state_file(folder).unlink(missing_ok=True)
    (folder / 'lyrics_work').mkdir(exist_ok=True)
    log = folder / 'lyrics_work' / 'tap_page.log'
    command = [sys.executable, '-m', 'coverbeat', '--workspace', str(Path(workspace).resolve()), 'tap', str(Path(project_file).resolve()),
               '--foreground', '--no-open', '--port', str(port), '--timeout', str(minutes)] + (['--fresh'] if fresh else [])
    package = str(Path(__file__).resolve().parents[1])
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    with log.open('wb') as out:
        options = dict(stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env, cwd=package)       # -m finds this very coverbeat there
        if os.name == 'nt':
            quiet = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            try:                                   # outlive a harness that ends everything the command started
                child = subprocess.Popen(command, creationflags=quiet | 0x01000000, **options)    # CREATE_BREAKAWAY_FROM_JOB
            except OSError:
                child = subprocess.Popen(command, creationflags=quiet, **options)
        else:
            child = subprocess.Popen(command, start_new_session=True, **options)
    deadline = time.time() + 180
    while not _read_state(folder).get('url'):
        if child.poll() is not None or time.time() > deadline:
            child.kill()
            raise RuntimeError('the tapping page did not start:\n' + log.read_text(encoding='utf-8', errors='replace')[-1500:])
        time.sleep(.1)
    url = _read_state(folder)['url']
    if open_browser:
        webbrowser.open(url)
    return {'url': url, 'lrc': str(lrc), 'saved': False,
            'next': 'give the person this address and stop; do not wait. Saving writes the lrc file and the timeline; '
                    'when they carry on, check with: coverbeat tap <project> --status'}


def _quit(url):
    try:
        LOCAL.open(urllib.request.Request(url + 'quit', b'{}', {'Content-Type': 'application/json'}), timeout=5).close()
        time.sleep(.5)
    except OSError:
        pass


def serve(project_file, workspace, fresh=False, open_browser=True, port=0, minutes=180):
    """Serve the page in this process until it has been idle for `minutes`, or was saved and then closed."""
    project_file = Path(project_file)
    folder, project = _project(project_file)
    base, lines = _lines(project, folder, fresh)
    lrc = folder / f'{project["id"]}.lrc'
    cache = Path(workspace) / 'cache'
    cache.mkdir(parents=True, exist_ok=True)
    for old in cache.glob('tap_*'):             # left behind by a run that was killed
        if time.time() - old.stat().st_mtime > 86400:
            shutil.rmtree(old, ignore_errors=True)
    # A plain WAV plays in every browser and seeks to the exact sample; some MP3s do neither.
    with tempfile.TemporaryDirectory(prefix='tap_', dir=cache, ignore_cleanup_errors=True) as tmp:
        wav = Path(tmp) / 'song.wav'
        subprocess.check_call(['ffmpeg', '-v', 'error', '-y', '-i', str((folder / project['audio']).resolve()),
                               '-vn', '-ac', '2', '-ar', '44100', '-c:a', 'pcm_s16le', str(wav)])
        peaks, rate, total = _peaks(wav)
        data = {'title': project.get('title', ''), 'duration': total, 'peaks': peaks, 'rate': rate, 'lines': lines,
                'lrc': str(lrc)}
        state, result = {}, {'saved': False}
        signature = _signature(base)

        def save(payload):
            nonlocal signature
            segments, left = check(payload['lines'], total)
            if not segments:
                raise ValueError('no line has a time yet')
            # keep the timing from before this page, not the one saved a minute ago
            target = write(project_file, segments, 'timed_by_hand', 'tapped', backup=not result['saved'])
            lrc.write_text(lrc_text(segments), encoding='utf-8-sig')
            signature = _signature(segments)
            _write_json(_draft_file(folder), {'base': signature, 'lines': payload['lines']})
            data['lines'] = payload['lines']
            result.update(saved=True, saved_at=time.strftime('%Y-%m-%d %H:%M:%S'), segments=len(segments), not_timed=left,
                          lrc=str(lrc), timeline=str(target))
            _write_json(_state_file(folder), {**state, **result})
            return {'segments': len(segments), 'not_timed': len(left), 'lrc': str(lrc)}

        def draft(payload):
            _write_json(_draft_file(folder), {'base': signature, 'lines': payload['lines']})
            data['lines'] = payload['lines']    # reloading the page carries on from here too
            return {}

        server = _server(port, data, wav, {'save': save, 'draft': draft})
        url = f'http://127.0.0.1:{server.server_port}/{server.token}/'
        threading.Thread(target=server.serve_forever, daemon=True).start()
        state.update(url=url, pid=os.getpid())
        _write_json(_state_file(folder), {**state, **result})
        print(f'Time the lyrics here: {url}\nSave writes {lrc}. Ctrl+C stops the page.', flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            while not server.quit.wait(.5):
                now = time.time()
                if now - server.seen > minutes * 60 or (result['saved'] and server.closed and now - server.closed > 60):
                    break
        except KeyboardInterrupt:
            pass
        server.shutdown()
        server.server_close()
    return result


def _server(port, data, wav, actions):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *args):
            pass

        def route(self):
            host = self.headers.get('Host', '').split(':')[0]
            prefix = f'/{self.server.token}/'
            if host not in ('127.0.0.1', 'localhost') or not self.path.startswith(prefix):
                self.close_connection = True
                self.reply(404, b'not found', 'text/plain')
                return None
            name = self.path[len(prefix):].split('?')[0]
            if name not in ('ping', 'bye'):
                self.server.seen, self.server.closed = time.time(), None
            return name

        def reply(self, code, body, kind, **headers):
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            for key, value in headers.items():
                self.send_header(key.replace('_', '-'), value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            name = self.route()
            try:
                if name == '':
                    self.reply(200, PAGE.read_bytes(), 'text/html; charset=utf-8')
                elif name == 'data':
                    self.reply(200, json.dumps(data, ensure_ascii=False).encode(), 'application/json')
                elif name == 'audio':
                    self.audio()
                elif name == 'ping':
                    self.reply(200, b'{}', 'application/json')
                elif name is not None:
                    self.reply(404, b'not found', 'text/plain')
            except (ConnectionError, TimeoutError):      # the browser stopped listening, e.g. after a seek
                self.close_connection = True

        def audio(self):
            size = wav.stat().st_size
            first, last = 0, size - 1
            wanted = self.headers.get('Range', '')
            if wanted.startswith('bytes='):
                a, _, b = wanted[6:].split(',')[0].partition('-')
                if a:
                    first, last = int(a), min(int(b), last) if b else last
                elif b:
                    first = max(0, size - int(b))
            if first > last:
                self.reply(416, b'', 'audio/wav', Content_Range=f'bytes */{size}')
                return
            self.send_response(206 if wanted else 200)
            self.send_header('Content-Type', 'audio/wav')
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Length', str(last - first + 1))
            if wanted:
                self.send_header('Content-Range', f'bytes {first}-{last}/{size}')
            self.end_headers()
            while first <= last:
                with wav.open('rb') as f:       # not held open while the browser dawdles, so the folder can be removed
                    f.seek(first)
                    chunk = f.read(min(1 << 18, last - first + 1))
                if not chunk:
                    break
                first += len(chunk)
                self.wfile.write(chunk)

        def do_POST(self):
            name = self.route()
            if name is None:
                return
            size = int(self.headers.get('Content-Length') or 0)
            known = name in actions or name in ('bye', 'quit')
            if not known or size > 4_000_000 or 'json' not in self.headers.get('Content-Type', ''):
                self.close_connection = True
                self.reply(400, b'{"error":"bad request"}', 'application/json')
                return
            body = self.rfile.read(size)
            try:
                if name == 'bye':
                    self.server.closed, answer = time.time(), {}
                elif name == 'quit':
                    answer = {}
                else:
                    answer = actions[name](json.loads(body))
            except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
                self.reply(400, json.dumps({'error': str(exc)}, ensure_ascii=False).encode(), 'application/json')
                return
            self.reply(200, json.dumps(answer, ensure_ascii=False).encode(), 'application/json')
            if name == 'quit':
                self.server.quit.set()

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = True
    server.token = secrets.token_urlsafe(9)
    server.seen, server.closed, server.quit = time.time(), None, threading.Event()
    return server
