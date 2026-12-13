"""coverbeat command line. Every command accepts --workspace (default: current folder) and most accept --json."""
import argparse
import glob
import json
import sys
from pathlib import Path
from . import config as cfg
from . import pip_command, registry
from .platform import QUALITIES, ensure_ffmpeg


OUT = {'path': None}


def _print(data, as_json):
    if OUT['path']:   # UTF-8 file: readable even where the console mangles non-ASCII text
        Path(OUT['path']).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif isinstance(data, dict):
        for key, value in data.items():
            print(f'{key}: {value}')
    else:
        print(data)


def _hoist_globals(argv):
    """Accept --workspace, --out and --aspect anywhere on the line (agents often put them last)."""
    front, rest, i = [], [], 0
    while i < len(argv):
        token = argv[i]
        name = token.split('=', 1)[0]
        if name in ('--workspace', '--out', '--aspect'):
            if '=' in token:
                front.append(token)
            elif i + 1 < len(argv):
                front += [token, argv[i + 1]]
                i += 1
        else:
            rest.append(token)
        i += 1
    if rest[:1] == ['tune']:      # argparse wants all the name=value words together, right after the project
        changes = [t for t in rest if '=' in t and not t.startswith('-')]
        others = [t for t in rest if t not in changes]
        rest = others[:2] + changes + others[2:]
    return front + rest


def _project_file(workspace, value):
    path = Path(value)
    if path.is_file():
        return path.resolve()
    candidate = Path(workspace) / 'projects' / value / 'project.json'
    if candidate.is_file():
        return candidate.resolve()
    raise FileNotFoundError(f'No project "{value}" (looked for {candidate})')


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(prog='coverbeat', description='Music videos from one cover image, a song and its lyrics.')
    parser.add_argument('--workspace', default='.', help='folder holding coverbeat.json, projects/, cache/, output/')
    parser.add_argument('--out', help='also write the result as UTF-8 JSON to this file')
    parser.add_argument('--aspect', choices=['16:9', '9:16'], help='landscape or vertical, for this command; with "new" the project keeps it')
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('doctor', help='check dependencies, GPU, encoder, fonts and ASR; finds speech models already on disk')
    p.add_argument('--search', action='append', default=[], help='extra folder to look for speech models (repeatable)')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('skill', help='install or update the agent skill, for the agents on this machine')
    p.add_argument('--to', help='a skills folder, e.g. .claude/skills, instead of the usual ones in the home folder')
    p.add_argument('--overwrite', action='store_true', help='also replace a copy somebody changed')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('share', help='offer a template you made to other people, as a pull request')
    p.add_argument('template', nargs='?')
    p.add_argument('--submit', action='store_true', help='publish it now (after the person said yes); without this it is only checked and prepared')
    p.add_argument('--never', action='store_true', help='do not ask about sharing templates again')
    p.add_argument('--ask-again', action='store_true', help='undo --never')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('init', help='write coverbeat.json with the answers to the first-run questions')
    p.add_argument('--language', help='default lyric language, e.g. zh or en')
    p.add_argument('--width', type=int)
    p.add_argument('--height', type=int)
    p.add_argument('--fps', type=int, choices=[24, 25, 30, 50, 60])
    p.add_argument('--quality', choices=QUALITIES, help='file size of the videos: high (about 150 MB a minute), medium or small')
    p.add_argument('--encoder', help='auto | h264_nvenc | h264_videotoolbox | h264_qsv | h264_amf | libx264')
    p.add_argument('--font', help='regular CJK font file')
    p.add_argument('--font-bold', help='bold CJK font file')
    p.add_argument('--asr', choices=['on', 'off'])
    p.add_argument('--asr-model', help='large-v3 | medium | small | ...')
    p.add_argument('--asr-device', choices=['auto', 'cuda', 'cpu'])
    p.add_argument('--asr-model-path', help='use a faster-whisper model folder already on disk (from doctor found_models)')
    p.add_argument('--mismatch-policy', choices=['ask', 'keep_user_text'])
    p.add_argument('--badge', choices=['on', 'off'], help='a small coverbeat badge in the bottom right corner of the videos')
    p.add_argument('--gap-labels', choices=['on', 'off'], help='show a ♪ during the intro, instrumental breaks and outro')
    p.add_argument('--default-template')
    p.add_argument('--sample-first', choices=['on', 'off'])
    p.add_argument('--mirror', choices=['none', 'cn'], help='cn: download models through hf-mirror.com (mainland China)')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('templates', help='list templates')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('cover', help='how a cover that is not square becomes square: whole, crop or squash')
    p.add_argument('project')
    p.add_argument('--fit', choices=['whole', 'crop', 'squash'], help='whole: all of it, gaps filled with a blurred copy; crop: cut to a square; squash: pressed into a square')
    p.add_argument('--position', type=float, nargs=2, metavar=('X', 'Y'), help='crop: which part stays (0 0 = top left, 0.5 0.5 = middle)')
    p.add_argument('--preview', action='store_true', help='one picture of the three ways, in the project template')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('template', help='show or change the template of a project: coverbeat template my_song neon_marble')
    p.add_argument('project')
    p.add_argument('template', nargs='?', help='an id from "coverbeat templates"; leave out to see the current one')
    p.add_argument('--set', dest='chosen', metavar='ID', help='the same')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('new', help='create a song project')
    p.add_argument('name')
    p.add_argument('--audio', required=True)
    p.add_argument('--cover', required=True)
    p.add_argument('--lyrics', help='lyric sheet, one line per line, or lyrics that already have times (.lrc, .srt...); omit for an instrumental')
    p.add_argument('--timeline', help='lyrics with times (.lrc / .srt / .vtt / .ass / .json); the same as giving such a file to --lyrics')
    p.add_argument('--shift', type=float, default=0.0, help='move timed lyrics: 0.5 = half a second later, -0.5 = earlier')
    p.add_argument('--translation', choices=['hide', 'show'], default='hide', help='the second language of a bilingual lyric file')
    p.add_argument('--template')
    p.add_argument('--language')
    p.add_argument('--title')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('tap', help='time the lyrics by hand: opens a page that plays the song, press space at each line (no speech model)')
    p.add_argument('project')
    p.add_argument('--fresh', action='store_true', help='start over, ignoring times and drafts from before')
    p.add_argument('--no-open', action='store_true', help='only print the address, do not open a browser')
    p.add_argument('--status', action='store_true', help='has the page been saved? (does not start anything)')
    p.add_argument('--foreground', action='store_true', help='serve the page from this command instead of a process of its own')
    p.add_argument('--port', type=int, default=0)
    p.add_argument('--timeout', type=float, default=180, help='the page stops after this many minutes without use (the draft is kept)')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('shift', help='move all lyric lines of a project: coverbeat shift my_song -0.3')
    p.add_argument('project')
    p.add_argument('seconds', type=float, help='0.3 = later, -0.3 = earlier')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('lyrics', help='time the lyric sheet with speech recognition and write a review sheet')
    p.add_argument('project')
    p.add_argument('--reference', help='a timed lyric file (.lrc, .srt) of another recording, e.g. the released original: corrects the lines recognition got wrong')
    p.add_argument('--redo-asr', action='store_true')
    p.add_argument('--allow-download', action='store_true', help='the user agreed to download the speech model')
    p.add_argument('--allow-reorder', action='store_true',
                   help='place lines the sheet lists out of order where the audio sings them (after the user agreed)')
    p.add_argument('--replace-hand-timing', action='store_true', help='the person agreed to give up the times they tapped by hand')
    p.add_argument('--json', action='store_true')

    for name, text in [('sample', 'render the preview clip and a contact sheet'), ('render', 'render the full song and verify it'),
                       ('still', 'render one frame')]:
        p = sub.add_parser(name, help=text)
        p.add_argument('project')
        p.add_argument('--template', help='try another template without editing the project')
        p.add_argument('--output')
        p.add_argument('--overwrite', action='store_true')
        p.add_argument('--fps', type=int)
        p.add_argument('--draft', action='store_true', help='720p, faster')
        p.add_argument('--badge', choices=['on', 'off'], help='the coverbeat badge, for this run only (default: as in coverbeat.json)')
        if name != 'still':
            p.add_argument('--quality', choices=QUALITIES, help='file size: high (about 150 MB a minute), medium or small')
        p.add_argument('--json', action='store_true')
        if name == 'render':
            p.add_argument('--timing-confirmed-by-person', action='store_true',
                           help='the person watched a preview and says the lyrics are right, although the timing check failed')
        if name == 'sample':
            p.add_argument('--start', type=float)
            p.add_argument('--duration', type=float)
        if name == 'still':
            p.add_argument('--at', type=float, required=True)

    p = sub.add_parser('gallery', help='one labelled picture of every template on the cover and song of this project')
    p.add_argument('project')
    p.add_argument('--output')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('colors', help='show or change the project colours (presets or #hex), or picture every preset')
    p.add_argument('project')
    p.add_argument('--list', action='store_true', help='list the presets')
    p.add_argument('--preset', help='a name from --list, e.g. ice, sunset, rainbow, cover_multi')
    p.add_argument('--colors', help='two to eight colours at once: "#ff2a6d,#05d9e8,#ffd319,#9d4edd"')
    p.add_argument('--mix', choices=['drop', 'kick', 'all'],
                   help='neon fluids: drop = two colours, changing at each drop; kick = changing with every beat; all = every colour at once')
    p.add_argument('--primary', help='#rrggbb')
    p.add_argument('--secondary', help='#rrggbb')
    p.add_argument('--background', help='#rrggbb (keep it very dark)')
    p.add_argument('--preview', action='store_true', help='render one labelled picture of every preset with the project template')
    p.add_argument('--template', help='template for --preview (default: the project template)')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('tune', help='make shake, fluid, glow, lyric size... stronger or weaker for one project')
    p.add_argument('project')
    p.add_argument('changes', nargs='*', help='shake=0.5 fluid_force=1.5 (1 = as designed, 0 = off), or an exact setting: pulse.kick_burst=40')
    p.add_argument('--all', action='store_true', help='also list every exact setting of the template')
    p.add_argument('--reset', action='store_true', help='put every knob back to 1 (exact settings stay)')
    p.add_argument('--preview', metavar='KNOB', help='one picture with this knob at 0, 0.5, 1 and 2')
    p.add_argument('--template', help='look at another template than the project uses')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('background', help='put an image behind the neon, vortex, camera-rush and shatter templates')
    p.add_argument('project')
    p.add_argument('image', nargs='?', help='any picture; leave out to adjust the current one (or the cover)')
    p.add_argument('--brightness', type=float, help='0-1, default 0.35')
    p.add_argument('--blur', type=float, help='0-1, default 0')
    p.add_argument('--shade', type=float, help='0-1, how much to darken it under the lyrics, default 0.5')
    p.add_argument('--fit', choices=['crop', 'whole'],
                   help='crop (default) fills the frame and cuts off what does not fit; whole shows all of the picture, with a dimmed enlargement of it around')
    p.add_argument('--edge', type=float, help='0-1, brightness of that surround next to the picture, default 0.45')
    p.add_argument('--position', type=float, nargs=2, metavar=('X', 'Y'),
                   help='crop: which part stays; whole: where the picture sits. 0 0 = top left, 0.5 0.5 = middle')
    p.add_argument('--clear', action='store_true', help="back to the template's own background")
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('template-copy', help='copy a template into <workspace>/templates/ under a new id to customise it')
    p.add_argument('source')
    p.add_argument('new_id')
    p.add_argument('--name', help='display name')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('import-timeline', help='use lyrics that already have times (.lrc / .srt / .vtt / .ass / .json) for a project')
    p.add_argument('project')
    p.add_argument('file')
    p.add_argument('--shift', type=float, default=0.0, help='0.5 = half a second later, -0.5 = earlier')
    p.add_argument('--translation', choices=['hide', 'show'], default='hide', help='the second language of a bilingual file')
    p.add_argument('--status', help='e.g. human_verified if the person already checked this timing')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('selftest', help='prove this machine can render: synthetic song, every template, encode, verify')
    p.add_argument('--keep', action='store_true', help='keep the temporary workspace to look at the output')
    p.add_argument('--json', action='store_true')

    p = sub.add_parser('verify', help='check a rendered video against the project audio')
    p.add_argument('what', nargs='+', metavar='project [video]', help='the project, and the video if it is not the newest full one')
    p.add_argument('--project', help=argparse.SUPPRESS)          # 0.3.0: verify <video> --project <project>
    p.add_argument('--sheet', help='write a contact sheet PNG here')
    p.add_argument('--offset', type=float, default=0.0, help='clip start in the song, for previews')
    p.add_argument('--json', action='store_true')

    args = parser.parse_args(_hoist_globals(sys.argv[1:] if argv is None else list(argv)))
    OUT['path'] = args.out
    ensure_ffmpeg()
    workspace = Path(args.workspace).resolve()
    settings, _ = cfg.load(workspace)
    registry.configure(workspace, settings)
    if args.aspect and args.command not in ('init', 'doctor'):
        settings['aspect'] = args.aspect      # this run only; never saved to coverbeat.json

    if args.command == 'doctor':
        from .doctor import run
        _print(run(workspace, args.search), args.json)
    elif args.command == 'skill':
        from .skillkit import install
        _print(install(args.to, args.overwrite), args.json)
    elif args.command == 'share':
        from . import share
        if args.never or args.ask_again:
            _print(share.never(args.never), args.json)
        elif not args.template:
            raise ValueError('which template? e.g. coverbeat share my_look')
        elif args.submit:
            _print(share.submit(args.template, workspace, settings), args.json)
        else:
            _print(share.prepare(args.template, workspace, settings)[0], args.json)
    elif args.command == 'init':
        s = settings
        set_ = lambda path, value: value is not None and _set(s, path, value)
        set_('language', args.language)
        set_('video.width', args.width)
        set_('video.height', args.height)
        set_('video.fps', args.fps)
        set_('video.quality', args.quality)
        set_('video.encoder', args.encoder)
        set_('fonts.regular', args.font)
        set_('fonts.bold', args.font_bold)
        set_('asr.enabled', None if args.asr is None else args.asr == 'on')
        set_('asr.model', args.asr_model)
        set_('asr.device', args.asr_device)
        if args.asr_model_path:
            folder = Path(args.asr_model_path).expanduser().resolve()
            if not (folder / 'model.bin').is_file():
                raise SystemExit(f'{folder} does not hold a faster-whisper model (model.bin missing)')
            set_('asr.model', str(folder))
        set_('badge', None if args.badge is None else args.badge == 'on')
        set_('lyrics.mismatch_policy', args.mismatch_policy)
        set_('lyrics.show_gap_labels', None if args.gap_labels is None else args.gap_labels == 'on')
        set_('workflow.default_template', args.default_template)
        set_('workflow.sample_first', None if args.sample_first is None else args.sample_first == 'on')
        if args.mirror:
            set_('mirror', args.mirror)
            set_('asr.hf_endpoint', 'https://hf-mirror.com' if args.mirror == 'cn' else '')
        workspace.mkdir(parents=True, exist_ok=True)
        path = cfg.save(workspace, s)
        for folder in ('projects', 'output', 'cache', 'fonts', 'templates', 'shaders'):
            (workspace / folder).mkdir(exist_ok=True)
        _print({'config': str(path), 'settings': s}, args.json)
    elif args.command == 'templates':
        rows = registry.list_templates()
        if args.json:
            _print(rows, True)
        else:
            for r in rows:
                print(f"{r['id']:<20} {r['name_en'] or r['name']:<20} [{', '.join(r['aspects'])}]  {r['description']}")
    elif args.command == 'cover':
        project_file = _project_file(workspace, args.project)
        if args.preview:
            from .gallery import cover_sheet
            _print({'picture': str(cover_sheet(project_file, workspace, settings)), 'next': 'show it and ask; then coverbeat cover <project> --fit ...'}, args.json)
            return
        if args.position and not all(0 <= v <= 1 for v in args.position):
            raise ValueError('position must be two numbers between 0 and 1')

        def change(p):
            choice = dict(p.get('cover_fit') or {})
            if args.fit:
                choice['fit'] = args.fit
            if args.position:
                choice['position'] = args.position
            p['cover_fit'] = choice
        project = cfg.edit_project(project_file, change) if args.fit or args.position else json.loads(project_file.read_text(encoding='utf-8-sig'))
        _print({'cover_fit': project.get('cover_fit') or {'fit': 'whole'}, 'next': 'coverbeat sample to see it'}, args.json)
    elif args.command == 'template':
        _template(args, workspace, settings)
    elif args.command == 'new':
        from .project import create
        if args.aspect == '9:16':
            ready = [t['id'] for t in registry.list_templates() if '9:16' in t['aspects']]
            chosen = args.template or settings['workflow'].get('default_template', 'neon_pulse')
            if chosen not in ready:
                raise ValueError(f'{chosen} has no 9:16 layout yet. Templates that do: ' + ', '.join(ready))
        if args.lyrics and not args.timeline:
            from .lyrics.pipeline import read_text_any
            from .timeline_io import is_timed
            if is_timed(read_text_any(args.lyrics)[0]):
                args.timeline, args.lyrics = args.lyrics, None
        path, inputs = create(workspace, settings, args.name, args.audio, args.cover, args.lyrics, args.template, args.language, args.title,
                              args.timeline)
        if args.aspect:
            cfg.edit_project(path, lambda p: p.update(aspect=args.aspect))
        result = {'project': str(path), 'id': path.parent.name, 'inputs': inputs}
        if not inputs['cover'].get('square', True):
            from .cover import question
            result['ask_person'] = question(path.parent.name, inputs['cover']['width'], inputs['cover']['height'],
                                            args.language or settings.get('language', 'en'))
        if args.timeline:
            from .timeline_io import import_into
            result['imported'] = import_into(path, args.timeline, shift=args.shift, translation=args.translation)
        result['next'] = ('coverbeat gallery' if args.timeline or not args.lyrics else
                          'coverbeat gallery; then time the lyrics: coverbeat tap (by hand, nothing to download) or coverbeat lyrics (speech recognition)')
        _print(result, args.json)
    elif args.command == 'lyrics':
        from .lyrics.asr import available
        if not settings['asr'].get('enabled', True) or not available():
            why = 'is not installed' if settings['asr'].get('enabled', True) else 'is switched off in coverbeat.json'
            raise ValueError(f'Speech recognition {why}. It is not needed: "coverbeat tap {args.project}" times the lyrics by hand '
                             f'(press space at each line), "coverbeat import-timeline {args.project} <file>" uses an .lrc or .srt. '
                             f'To install it instead: {pip_command("asr")} (1-3 GB plus a model).')
        from .lyrics.pipeline import run
        project_file = _project_file(workspace, args.project)
        timeline, issues = run(project_file, workspace, settings, redo_asr=args.redo_asr, allow_download=args.allow_download,
                               allow_reorder=args.allow_reorder, reference=args.reference, replace_hand_timing=args.replace_hand_timing)
        review = project_file.parent / 'lyrics_review.md'
        from .lyrics import quality
        check = timeline['timing_check']
        project = json.loads(project_file.read_text(encoding='utf-8-sig'))
        _print({'verdict': check['verdict'],
                **quality.explain(check, cfg.project_id(project_file, project), project.get('language') or settings.get('language', 'en'), timeline.get('reference')),
                **({'reference': timeline['reference']} if timeline.get('reference') else {}),
                'doubtful': [{k: d[k] for k in ('line', 'start', 'text', 'why')} for d in check['doubtful']],
                'segments': len(timeline['segments']), 'issues': len(issues),
                'omitted': timeline['omitted_source_lines'], 'unmatched_audio': timeline['unmatched_audio'],
                'reorder_suggestions': timeline['reorder_suggestions'], 'asr_device': timeline['asr_device'],
                'review': str(review)}, args.json)
    elif args.command in ('sample', 'render', 'still'):
        from .render import render
        from .verify import main_check
        project_file = _project_file(workspace, args.project)
        look = 'draft' if args.draft else 'final'
        if args.command == 'still':
            out = render(project_file, workspace, settings, start=args.at, still=True, quality=look, fps=args.fps,
                         output=args.output, overwrite=args.overwrite, template_override=args.template,
                         badge=None if args.badge is None else args.badge == 'on')
            _print({'still': str(out)}, args.json)
            return
        full = args.command == 'render'
        from .lyrics import quality
        from .render import load_json
        timeline_file = project_file.parent / json.loads(project_file.read_text(encoding='utf-8-sig')).get('timeline', 'timeline.json')
        timeline = load_json(timeline_file) if timeline_file.is_file() else {}
        check = quality.of_timeline(timeline) if timeline else None
        out = render(project_file, workspace, settings, start=getattr(args, 'start', None), duration=getattr(args, 'duration', None),
                     full=full, quality=look, fps=args.fps, output=args.output, overwrite=args.overwrite,
                     template_override=args.template, timing_confirmed=getattr(args, 'timing_confirmed_by_person', False),
                     file_size=args.quality, badge=None if args.badge is None else args.badge == 'on')
        manifest = json.loads(out.with_name(out.stem + '_manifest.json').read_text(encoding='utf-8'))
        sheet = out.with_name(out.stem + '_sheet.jpg')
        report = main_check(out, project_file, sheet) if full else _sample_check(out, project_file, sheet, manifest)
        report['output'] = str(out)
        report['size_mb'] = round(out.stat().st_size / 1e6, 1)
        if full and report['size_mb'] > 300 and manifest['render']['file_size'] == 'high':
            report['smaller_file'] = 'if this is too big to upload or send: render again with --quality medium (or small) and another --output'
        if full and report['ok']:
            from .share import question
            ask = question(manifest['template_config'], settings.get('language', 'en'))
            if ask:
                report['ask_person'] = ask
        if not full and settings.get('badge') is None and args.badge is None and manifest['render']['badge']:
            report['badge'] = _badge_note(settings.get('language', 'en'))
        if not full and check and check['verdict'] != 'good':
            project = json.loads(project_file.read_text(encoding='utf-8-sig'))
            report['lyric_timing'] = {'verdict': check['verdict'],
                                      **quality.explain(check, cfg.project_id(project_file, project), project.get('language') or settings.get('language', 'en'),
                                                        timeline.get('reference'))}
        _print(report, args.json)
    elif args.command == 'gallery':
        from .gallery import templates_sheet
        out = templates_sheet(_project_file(workspace, args.project), workspace, settings, args.output)
        _print({'gallery': str(out)}, args.json)
    elif args.command == 'colors':
        from .gallery import PRESETS, PRESET_NAMES, palettes_sheet, parse_hex, preset_palette
        from .project import palette_from_cover
        project_file = _project_file(workspace, args.project)
        project = json.loads(project_file.read_text(encoding='utf-8-sig'))
        if args.list:
            _print({name: {'label': PRESET_NAMES[name], 'palette': value or 'taken from the cover'} for name, value in PRESETS.items()}, True)
            return
        if args.preview:
            out = palettes_sheet(project_file, workspace, settings, args.template)
            _print({'colours_sheet': str(out)}, args.json)
            return
        palette = dict(project.get('palette') or palette_from_cover((project_file.parent / project['cover']).resolve()))
        if args.preset:
            palette = preset_palette(args.preset, (project_file.parent / project['cover']).resolve())
        if args.colors:
            colours = [parse_hex(c) for c in args.colors.replace(' ', ',').split(',') if c]
            if not 2 <= len(colours) <= 8:
                raise ValueError('--colors takes two to eight colours')
            palette.update(primary=colours[0], secondary=colours[1], accents=colours[2:], mix='all' if len(colours) > 2 else 'drop')
        if args.mix:
            palette['mix'] = args.mix
        for key in ('primary', 'secondary', 'background'):
            value = getattr(args, key)
            if value:
                palette[key] = parse_hex(value)
        if args.preset:
            palette['chosen'] = args.preset not in ('from_cover', 'cover_multi')
        if args.colors or args.primary or args.secondary:
            palette['chosen'] = True
        cfg.edit_project(project_file, lambda p: p.update(palette=palette))
        _print({'palette': palette, 'next': 'coverbeat sample to see it'}, args.json)
    elif args.command == 'tune':
        _tune(args, workspace, settings)
    elif args.command == 'background':
        _background(args, workspace, settings)
    elif args.command == 'template-copy':
        source = registry.template_path(args.source)
        data = json.loads(source.read_text(encoding='utf-8-sig'))
        target = workspace / 'templates' / (args.new_id + '.json')
        if target.exists():
            raise SystemExit(f'{target} exists')
        target.parent.mkdir(parents=True, exist_ok=True)
        data['name'] = args.name or args.new_id
        data['name_en'] = args.name or args.new_id
        data['description'] = f"Custom template based on {source.stem}. " + data.get('description', '')
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
        _print({'template': str(target), 'based_on': source.stem,
                'next': 'edit the JSON (see references/templates.md for every setting), then coverbeat sample <project> --template ' + args.new_id}, args.json)
    elif args.command == 'import-timeline':
        from .timeline_io import import_into
        _print(import_into(_project_file(workspace, args.project), args.file, args.status, args.shift, args.translation), args.json)
    elif args.command == 'shift':
        from .timeline_io import shift_project
        _print(shift_project(_project_file(workspace, args.project), args.seconds), args.json)
    elif args.command == 'tap':
        from . import tap
        project_file = _project_file(workspace, args.project)
        if args.status:
            _print(tap.status(project_file), args.json)
        else:
            run = tap.serve if args.foreground else tap.start
            _print(run(project_file, workspace, fresh=args.fresh, open_browser=not args.no_open,
                       port=args.port, minutes=args.timeout), args.json)
    elif args.command == 'selftest':
        from .selftest import run
        out = OUT['path']
        report = run(keep=args.keep)
        OUT['path'] = out          # the self-test drives the CLI itself; restore this call's --out
        _print(report, args.json)
        if not report['passed']:
            raise SystemExit(1)
    elif args.command == 'verify':
        from .verify import check
        videos = [w for w in args.what if Path(w).suffix.lower() in ('.mp4', '.mov', '.mkv', '.webm')]
        names = ([args.project] if args.project else []) + [w for w in args.what if w not in videos]
        if len(names) != 1 or len(videos) > 1:
            raise ValueError('which project? coverbeat verify <project> [video]')
        project_file = _project_file(workspace, names[0])
        project = json.loads(project_file.read_text(encoding='utf-8-sig'))
        if not videos:
            folder = workspace / settings.get('output_dir', 'output')
            made = sorted(folder.glob(glob.escape(cfg.project_id(project_file, project)) + '_*_full.mp4'), key=lambda f: f.stat().st_mtime)
            if not made:
                raise ValueError(f'no full video of {names[0]} in {folder}; say which: coverbeat verify {names[0]} <video>')
            videos = [str(made[-1])]
        if not Path(videos[0]).is_file():
            raise ValueError(f'no such video: {videos[0]}')
        audio = (project_file.parent / project['audio']).resolve()
        _print(check(videos[0], audio, args.sheet, offset=args.offset), args.json)


def _save_project(path, project):
    cfg.edit_project(path, lambda p: (p.clear(), p.update(project)))


def _badge_note(language):
    """The badge is on until the person turns it off: say so once, with the preview, so it is never a surprise."""
    if language.startswith('zh'):
        text = '视频角落有一个小小的 coverbeat 角标，竖条会跟着音乐跳。不想要的话说一声，就能去掉。'
    else:
        text = 'There is a small coverbeat badge in a corner of the video, its bars moving with the music. If you would rather not have it, just say so.'
    return {'say_to_person': text, 'when': 'with the preview, in one line', 'if_they_want_it_off': 'coverbeat init --badge off',
            'if_they_want_to_keep_it': 'coverbeat init --badge on (then it is not mentioned again)'}


def _template(args, workspace, settings):
    from .render import load_project
    path = _project_file(workspace, args.project)
    chosen = args.chosen or args.template
    if not chosen:
        _print({'template': json.loads(path.read_text(encoding='utf-8-sig'))['template'],
                'choices': [t['id'] for t in registry.list_templates()]}, args.json)
        return
    if not any(t['id'] == chosen for t in registry.list_templates()):
        raise ValueError(f'no template "{chosen}"; one of: ' + ', '.join(t['id'] for t in registry.list_templates()))
    _, project, _, template = load_project(path, chosen, settings)      # refuses one this project cannot use, before anything is written
    if project.get('lyrics_source') and not template['layout']['lyrics'].get('enabled', True):
        raise ValueError(f'{chosen} shows no lyrics, and this song has some')
    before = {}
    cfg.edit_project(path, lambda p: before.update(was=p['template']) or p.update(template=chosen))
    _print({'template': chosen, **before, 'next': 'coverbeat sample to see it'}, args.json)


def _tune(args, workspace, settings):
    from . import tuning
    from .render import load_project
    path = _project_file(workspace, args.project)
    project = json.loads(path.read_text(encoding='utf-8-sig'))
    _, loaded, tp, shown = load_project(path, args.template, settings)
    vertical = loaded['frame'][1] > loaded['frame'][0]
    if args.preview:
        from .gallery import knob_sheet
        if args.preview not in tuning.KNOBS and args.preview != 'waveform':
            raise ValueError(f'unknown knob {args.preview}; one of: {", ".join(tuning.KNOBS)}, waveform')
        if args.preview == 'waveform' and not tuning.waveform(shown):
            raise ValueError(f'{tp.stem} has no waveform; the neon templates do')
        _print({'sheet': str(knob_sheet(path, workspace, settings, args.preview, args.template))}, args.json)
        return
    parsed = [tuning.parse(c, shown) for c in args.changes]      # check everything before writing anything
    knobs = {} if args.reset else dict(project.get('tuning', {}))
    for kind, name, value in parsed:
        if kind == 'knob':
            knobs[name] = value
        else:
            # A vertical frame has a layout of its own, so its tweaks are kept apart from the landscape ones.
            where = 'portrait.' + name if vertical and name.startswith('layout.') and name != 'layout.spectrum_style' else name
            tuning.put(project.setdefault('template_overrides', {}), where, value)
    project['tuning'] = {k: v for k, v in knobs.items() if v != 1}
    if parsed or args.reset:
        _save_project(path, project)
    _, _, tp, shown = load_project(path, args.template, settings)
    result = {'template': tp.stem, 'knobs': {}, 'ignored_by_this_template': []}
    for name, (label, text, _, _) in tuning.KNOBS.items():
        if tuning.applies(shown, name):
            result['knobs'][name] = {'value': project['tuning'].get(name, 1), 'label': label, 'does': text}
        elif name in project['tuning']:
            result['ignored_by_this_template'].append(name)
    if tuning.waveform(shown):
        result['waveform'] = {'value': tuning.waveform(shown), 'choices': tuning.WAVEFORMS}
    elif any(name == 'layout.spectrum_style' for _, name, _ in parsed):
        result['ignored_by_this_template'].append('waveform')
    if args.all:
        result['settings'] = tuning.settings(shown)
    if args.json:
        _print(result, True)
        return
    _print(result, True) if OUT['path'] else None
    print(f"{tp.stem}   (1 = as designed, 0 = off, up to {tuning.LIMIT:g})")
    for name, k in result['knobs'].items():
        print(f"  {name:<13} {k['value']:<5g} {k['label']}  {k['does']}")
    if 'waveform' in result:
        print(f"  {'waveform':<13} {result['waveform']['value']:<6}底部波形  " + ' / '.join(f'{k} {v}' for k, v in tuning.WAVEFORMS.items()))
    for name in result['ignored_by_this_template']:
        print(f'  {name}: kept, but {tp.stem} has nothing for it to change')
    for name, value in result.get('settings', {}).items():
        print(f'  {name} = {value}')


BACKDROP_RENDERERS = ('classic', 'pulse', 'shatter', 'marble')


def _background(args, workspace, settings):
    from PIL import Image, ImageOps
    from .project import _rel
    from .render import load_project
    path = _project_file(workspace, args.project)
    project = json.loads(path.read_text(encoding='utf-8-sig'))
    if args.clear:
        project.pop('background', None)
    else:
        background = dict(project.get('background') or {})
        if args.image:
            with Image.open(args.image) as image:
                image.verify()
            background['image'] = _rel(args.image, path.parent)
        for key, value in (('brightness', args.brightness), ('blur', args.blur), ('lyric_shade', args.shade), ('edge', args.edge)):
            if value is not None:
                if not 0 <= value <= 1:
                    raise ValueError(f'{key} must be between 0 and 1')
                background[key] = value
        if args.position:
            if not all(0 <= v <= 1 for v in args.position):
                raise ValueError('position must be two numbers between 0 and 1')
            background['position'] = args.position
        if args.fit:
            background['fit'] = args.fit
        project['background'] = background
    _save_project(path, project)
    _, loaded, tp, template = load_project(path, config=settings)
    result = {'background': project.get('background'), 'next': 'coverbeat sample to see it'}
    renderer, fit = registry.renderer_name(template), (project.get('background') or {}).get('fit', 'crop')
    if loaded.get('background_path') and renderer != 'marble' and fit == 'crop':
        with Image.open(loaded['background_path']) as image:
            width, height = ImageOps.exif_transpose(image).size
        ratio = width / height / (loaded['frame'][0] / loaded['frame'][1])
        lost = 1 - min(ratio, 1 / ratio)
        if lost > .1:
            result['cropped'] = f'{lost:.0%} of the picture is cut off to fill the frame; --fit whole shows all of it'
    elif fit == 'whole' and renderer == 'marble':
        result['note'] = 'in this template the picture becomes liquid paint, so --fit makes no difference here'
    if registry.renderer_name(template) not in BACKDROP_RENDERERS:
        result['warning'] = (f'{tp.stem} draws its whole background itself, so the image will not show there; it does in: '
                             + ', '.join(t['id'] for t in registry.list_templates() if t['renderer'] in BACKDROP_RENDERERS))
    _print(result, args.json)


def _sample_check(out, project_file, sheet, manifest):
    from .verify import check
    project = json.loads(Path(project_file).read_text(encoding='utf-8-sig'))
    audio = (Path(project_file).parent / project['audio']).resolve()
    return check(out, audio, sheet, offset=manifest['render']['start'])


def _set(data, dotted, value):
    keys = dotted.split('.')
    for key in keys[:-1]:
        data = data.setdefault(key, {})
    data[keys[-1]] = value
    return True


def run():
    """Entry point: expected problems become one readable line (COVERBEAT_DEBUG=1 shows the full traceback)."""
    import os
    try:
        main()
    except (ValueError, OSError, RuntimeError) as exc:
        if os.environ.get('COVERBEAT_DEBUG'):
            raise
        message = {'error': str(exc) or type(exc).__name__}
        if OUT['path']:
            Path(OUT['path']).write_text(json.dumps(message, ensure_ascii=False), encoding='utf-8')
        print('error: ' + message['error'], file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    run()
