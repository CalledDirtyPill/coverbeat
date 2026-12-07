"""Offer a template someone made to everybody: when to ask, what would become public, and the pull request itself.

Asking is decided here and not by the agent: once per template, only for a template of their own that has just carried a
full video, and never again after "don't ask again". Nothing leaves the machine without `--submit`.
"""
import base64
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import quote
from . import config as cfg
from . import registry

REPO = 'CalledDirtyPill/coverbeat'
TEXTS = ('name', 'name_en', 'description')


def _look(template):
    """What a template looks like, whatever it is called."""
    return {k: v for k, v in template.items() if k not in TEXTS}


def is_their_own(path):
    path = Path(path)
    builtin = registry.PACKAGE / 'templates'
    if path.resolve().parent == builtin.resolve() or not path.is_file():
        return False
    look = _look(json.loads(path.read_text(encoding='utf-8-sig')))
    return all(_look(json.loads(p.read_text(encoding='utf-8-sig'))) != look for p in builtin.glob('*.json'))


def question(template_file, language='en'):
    """The question to put after a full render, or None. Counts as asked from then on."""
    state = cfg.load_user()
    share = state.setdefault('share', {})
    name = Path(template_file).stem
    if share.get('never') or name in share.get('asked', []) or not is_their_own(template_file):
        return None
    share.setdefault('asked', []).append(name)
    cfg.save_user(state)
    data = json.loads(Path(template_file).read_text(encoding='utf-8-sig'))
    if language.startswith('zh'):
        text = (f'「{data.get("name", name)}」是你自己做的模板。要不要把它分享到 coverbeat，让别人也能用？'
                '只会公开模板参数、一张用示例封面生成的图和你的 GitHub 用户名，不会带上你的歌、封面和歌词。')
        answers = ['好，分享', '这次不用', '不用，以后别再问']
    else:
        text = (f'"{data.get("name_en") or name}" is a template of your own. Would you like to share it with other coverbeat users? '
                'Only its settings, a picture made with a sample cover and your GitHub user name become public; not your song, cover or lyrics.')
        answers = ['Yes, share it', 'Not this one', "No, and don't ask again"]
    return {'when': 'once the person has the video, as the last thing in that message', 'question': text,
            'answers': {answers[0]: f'coverbeat share {name} --json', answers[1]: 'nothing to do',
                        answers[2]: 'coverbeat share --never'}}


def never(value=True):
    state = cfg.load_user()
    state.setdefault('share', {})['never'] = value
    cfg.save_user(state)
    return {'asks_about_sharing_templates': not value}


def _private(value, where=''):
    """Settings that look like somebody's files or address."""
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in _private(v, f'{where}.{k}' if where else k)]
    if isinstance(value, list):
        return [p for i, v in enumerate(value) for p in _private(v, f'{where}[{i}]')]
    if isinstance(value, str) and (re.search(r'\\|^[A-Za-z]:|^~|^file:|/(Users|home|mnt)/', value) or re.search(r'\S@\S+\.\w', value)):
        return [where]
    return []


def _check(path, workspace, settings):
    problems, data = [], json.loads(path.read_text(encoding='utf-8-sig'))
    if not re.fullmatch(r'[a-z][a-z0-9_]{2,39}', path.stem):
        problems.append(f'rename the file: "{path.stem}" must be lower-case English letters, digits and _, e.g. night_drive')
    if (registry.PACKAGE / 'templates' / path.name).exists():
        problems.append(f'coverbeat already has a template called {path.stem}: pick another file name')
    for key in TEXTS:
        if not str(data.get(key, '')).strip():
            problems.append(f'"{key}" is empty')
    if str(data.get('description', '')).startswith('Custom template based on'):
        problems.append('"description" is still the automatic one: write one or two English sentences saying how it looks and which songs it suits')
    if not str(data.get('name_en', '')).isascii():
        problems.append('"name_en" must be an English name')
    if not is_their_own(path):
        problems.append('it looks exactly like a built-in template')
    for where in _private(data):
        problems.append(f'"{where}" looks like a path or an address on this computer: remove it')
    if ':' in registry.renderer_name(data) or any((Path(workspace) / 'shaders').glob('*')) or settings.get('extra_shaders'):
        problems.append('this workspace adds shaders or Python code, which cannot be shared automatically: see CONTRIBUTING.md in the repository')
    return data, problems


def _picture(path, target, fonts):
    """The template on a made-up song and cover, never on the person's."""
    from .project import create
    from .render import render
    from .selftest import synth_cover, synth_song
    work = Path(tempfile.mkdtemp(prefix='coverbeat_share_'))
    try:
        synth_song(work / 'song.wav')
        synth_cover(work / 'cover.png')
        (work / 'lyrics.txt').write_text('Example lyric line\n', encoding='utf-8')
        (work / 'templates').mkdir()
        shutil.copy(path, work / 'templates' / path.name)
        settings = cfg.merged(cfg.DEFAULTS, {'fonts': fonts})
        registry.configure(work, settings)
        project, _ = create(work, settings, 'sample', work / 'song.wav', work / 'cover.png', work / 'lyrics.txt', path.stem)
        (project.parent / 'timeline.json').write_text(json.dumps({'segments': [
            {'start': 9.5, 'end': 16.0, 'text': 'Example lyric line'}]}), encoding='utf-8')
        still = render(project, work, settings, start=12.4, still=True, output=work / 'still.png', log=lambda *_: None)
        from PIL import Image
        with Image.open(still) as image:
            image.convert('RGB').resize((960, 540)).save(target, quality=85)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _gh(*args, data=None, check=True):
    done = subprocess.run(['gh', *args], input=None if data is None else json.dumps(data), capture_output=True, text=True, encoding='utf-8', timeout=60)
    if check and done.returncode:
        raise RuntimeError(f'GitHub said: {(done.stderr or done.stdout).strip()[:400]}')
    return done.stdout.strip() if not done.returncode else None


def _login():
    try:
        return _gh('api', 'user', '-q', '.login', check=False) if shutil.which('gh') else None
    except (OSError, subprocess.SubprocessError):
        return None


def prepare(name, workspace, settings):
    """Check the template and lay out, in <workspace>/share/<id>/, exactly what would be published."""
    path = registry.template_path(name)
    data, problems = _check(path, workspace, settings)
    if problems:
        return {'ready': False, 'problems': problems, 'do_next': f'fix these, then: coverbeat share {name} --json'}, None
    folder = Path(workspace) / 'share' / path.stem
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    (folder / path.name).write_bytes(text.encode('utf-8'))
    _picture(path, folder / (path.stem + '.jpg'), settings.get('fonts', {}))
    files = {f'coverbeat/templates/{path.name}': folder / path.name, f'docs/templates/{path.stem}.jpg': folder / (path.stem + '.jpg')}
    login = _login()
    result = {'ready': True, 'template': str(folder / path.name), 'picture': str(folder / (path.stem + '.jpg')),
              'becomes_public': list(files), 'github_account': login}
    if login:
        result['do_next'] = (f'Show the person the picture and say that it goes to github.com/{REPO} under the GitHub name {login}, '
                             f'under the Apache 2.0 licence. Only after a clear yes: coverbeat share {name} --submit --json')
    else:
        value = quote(json.dumps(data, ensure_ascii=False, indent=1))
        link = f'https://github.com/{REPO}/new/main/coverbeat/templates?filename={path.name}&value={value}'
        if len(link) > 7500:
            link = f'https://github.com/{REPO}/upload/main/coverbeat/templates'
        (folder / 'link.txt').write_text(link + '\n', encoding='utf-8')
        result['link'] = link
        result['do_next'] = ('Show the person the picture and give them the link (also in link.txt): it opens GitHub in their browser, where they sign in (a free account is needed) '
                             'and press "Propose new file", then "Create pull request"'
                             + ('' if 'value=' in link else f'; the file to drop there is {folder / path.name}')
                             + '. Do not sign in for them.')
    return result, (path.stem, data, files, login)


def submit(name, workspace, settings):
    result, ready = prepare(name, workspace, settings)
    if not ready:
        return result
    stem, data, files, login = ready
    if not login:
        return result
    main = _gh('api', f'repos/{REPO}/git/ref/heads/main', '-q', '.object.sha')
    fork = REPO
    if login.lower() != REPO.split('/')[0].lower():
        fork = json.loads(_gh('api', '-X', 'POST', f'repos/{REPO}/forks'))['full_name']
        for _ in range(30):                      # GitHub copies it in the background
            if _gh('api', f'repos/{fork}/git/ref/heads/main', check=False):
                break
            time.sleep(2)
    branch = f'template-{stem}-{int(time.time())}'
    _gh('api', '-X', 'POST', f'repos/{fork}/git/refs', '--input', '-', data={'ref': f'refs/heads/{branch}', 'sha': main})
    for where, file in files.items():
        _gh('api', '-X', 'PUT', f'repos/{fork}/contents/{where}', '--input', '-',
            data={'message': f'Add template {stem}', 'branch': branch, 'content': base64.b64encode(file.read_bytes()).decode()})
    body = (f'**{data["name"]}** / {data["name_en"]}\n\n{data["description"]}\n\n'
            f'![{stem}](https://raw.githubusercontent.com/{fork}/{branch}/docs/templates/{stem}.jpg)\n\n'
            f'Sent with `coverbeat share`. The author agreed to publish it under the Apache License 2.0.')
    made = json.loads(_gh('api', '-X', 'POST', f'repos/{REPO}/pulls', '--input', '-', data={
        'title': f'Template: {data["name_en"]}', 'head': f'{fork.split("/")[0]}:{branch}', 'base': 'main', 'body': body}))
    return {'pull_request': made['html_url'], 'do_next': 'give the person this address; somebody will look at it there'}
