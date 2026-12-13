"""Plain-language knobs over the many template settings.

A knob is a multiplier: 1 = as the template was designed, 0 = off, 2 = twice as strong. Knobs are stored in
project.json under "tuning" and applied after everything else, so they survive a change of template; a knob that
means nothing to the current template is simply ignored. Exact values ("pulse.kick_burst=40") go to template_overrides.
"""
import copy
import json
from .registry import renderer_name

BLOCKS = ('pulse', 'marble', 'shatter', 'festival', 'popart', 'flow', 'vinyl')

# layout.spectrum_style, in the order spectrum.glsl numbers them
WAVEFORMS = {'line': '折线', 'silk': '丝线光带', 'bars': '音柱', 'liquid': '液面', 'none': '不显示'}


def _every(*names):
    return [f'{block}.{name}' for block in BLOCKS for name in names]


# name: (Chinese label, what it does, settings multiplied, settings divided)
KNOBS = {
    'shake':        ('画面震动', 'camera shake and tilt on beats and drops',
                     ['effects.shake_pixels', 'effects.rotation_degrees'] + _every('drop_shake', 'trill_shake'), []),
    'punch':        ('镜头推拉', 'zoom punch on beats and drops', ['effects.zoom'] + _every('drop_zoom'), []),
    'lyric_shake':  ('歌词抖动', 'how much the lyrics move with the camera', ['effects.lyrics_shake'], []),
    'motion_blur':  ('运动模糊', 'smear while the camera moves', ['effects.motion_blur'], []),
    'glow':         ('辉光', 'bloom around bright areas', ['effects.bloom'], []),
    'color_split':  ('色差', 'red/blue fringes on hits', ['effects.chromatic_pixels'], []),
    'particles':    ('粒子', 'sparks, dust, confetti, shards',
                     ['effects.particles', 'festival.spark_gain', 'festival.confetti_gain', 'festival.bokeh_gain', 'shatter.shards', 'vinyl.dust'], []),
    'flash':        ('闪光', 'flashes on drops', ['festival.flash_gain', 'festival.strobe_gain', 'flow.drop_glow', 'vinyl.ring'], []),
    'fluid_force':  ('流体力度', 'how hard the fluid is pushed, everywhere',
                     ['fluid.force', 'pulse.kick_burst', 'pulse.jet', 'pulse.drop_burst', 'pulse.chop_jet'], []),
    'fluid_amount': ('流体浓度', 'how much ink is released', ['fluid.dye', 'pulse.kick_dye', 'pulse.drop_dye'], []),
    'fluid_swirl':  ('流体漩涡', 'small curls, and the build-up vortex', ['fluid.vorticity', 'pulse.swirl'], []),
    'fluid_trail':  ('流体停留', 'how long the ink stays before it fades', [], ['fluid.dye_decay']),
    'fluid_wall':   ('边缘碰撞', 'how strongly the fluid bounces off the edges of the picture', ['fluid.wall'], []),
    'fluid_kick':   ('底鼓喷发', 'ink and push on each kick only', ['pulse.kick_burst', 'pulse.jet'], []),
    'fluid_drop':   ('drop 爆发', 'the explosion on a drop only', ['pulse.drop_burst', 'pulse.drop_dye'], []),
    'fluid_vocal':  ('人声喷流', 'jets on vocal accents only', ['pulse.chop_jet'], []),
    'fluid_idle':   ('日常流动', 'gentle movement between beats', ['pulse.ambient'], []),
    'marble_stir':  ('搅动幅度', 'how far the music carries the marbled paint', ['marble.stir'], []),
    'marble_veins': ('霓虹纹路', 'glowing veins, and the wave of light on each kick', ['marble.veins', 'marble.wave'], []),
    'marble_light': ('画面亮度', 'brightness of the marbled background', ['marble.brightness'], []),
    'lyric_size':   ('歌词大小', 'lyric font size', ['layout.lyrics.font_size', 'layout.lyrics.max_font_size'], []),
}
LIMIT = 3.0
_FLUID_IN_PULSE = {'fluid.vorticity', 'fluid.dye_decay', 'fluid.velocity_decay', 'fluid.wall'}


def _used(path, renderer):
    """Templates carry a few settings their renderer never reads; do not offer those as if they worked."""
    root = path.split('.')[0]
    if ':' in renderer:                      # somebody's own renderer: assume it may read anything
        return True
    if root == 'fluid':
        return renderer == 'classic' or (renderer in ('pulse', 'marble') and path in _FLUID_IN_PULSE)
    if path == 'effects.particles':
        return renderer in ('classic', 'pulse', 'marble')
    return True


def get(template, path):
    node = template
    for key in path.split('.'):
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def put(node, path, value):
    keys = path.split('.')
    for key in keys[:-1]:
        node = node.setdefault(key, {})
    node[keys[-1]] = value


def _targets(template, paths):
    renderer = renderer_name(template)
    return [p for p in paths if _used(p, renderer) and isinstance(get(template, p), (int, float))
            and not isinstance(get(template, p), bool)]


def applies(template, knob):
    _, _, times, over = KNOBS[knob]
    return _targets(template, times) + _targets(template, over)


def waveform(template):
    """The style of the waveform along the bottom, or None for templates that have no such thing."""
    renderer = renderer_name(template)
    if renderer in ('pulse', 'marble') or (renderer == 'classic' and template.get('mode') == 1):
        return template['layout'].get('spectrum_style', 'line')


def apply(template, tuning):
    out = copy.deepcopy(template)
    for knob, amount in (tuning or {}).items():
        if knob not in KNOBS:
            raise ValueError(f'unknown tuning knob "{knob}"; one of: {", ".join(KNOBS)}')
        check(knob, amount)
        _, _, times, over = KNOBS[knob]
        for path in _targets(template, times):
            value = get(out, path) * amount
            put(out, path, round(value) if isinstance(get(template, path), int) and path.endswith(('font_size', 'shards')) else value)
        for path in _targets(template, over):
            put(out, path, get(out, path) / max(amount, .1))
    return out


def check(knob, amount):
    low = .4 if knob == 'lyric_size' else 0.0
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not low <= amount <= LIMIT:
        raise ValueError(f'{knob} must be a number from {low:g} to {LIMIT:g} (1 = the template as designed)')


def parse(text, template):
    """'shake=0.5' -> ('knob', 'shake', 0.5);  'pulse.kick_burst=40' -> ('setting', path, value)."""
    name, sep, raw = text.partition('=')
    name, raw = name.strip(), raw.strip()
    if not sep or not raw:
        raise ValueError(f'write it as name=value, e.g. shake=0.5 (got "{text}")')
    try:
        value = json.loads(raw)
    except ValueError:
        value = raw
    if name in KNOBS:
        check(name, value)
        return 'knob', name, value
    if name in ('waveform', 'layout.spectrum_style'):
        if value not in WAVEFORMS:
            raise ValueError(f'waveform is one of: {", ".join(WAVEFORMS)}')
        return 'setting', 'layout.spectrum_style', value
    current = get(template, name)
    if '.' not in name or current is None:
        raise ValueError(f'"{name}" is neither a knob nor a setting of this template; run: coverbeat tune <project> --all')
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    if number(current) != number(value) or (not number(current) and type(current) is not type(value)):
        raise ValueError(f'{name} should look like {json.dumps(current)}, got {raw}')
    return 'setting', name, value


def settings(template):
    """Every adjustable number of this template as {path: value}."""
    renderer, out = renderer_name(template), {}

    def walk(node, prefix):
        for key, value in node.items():
            path = f'{prefix}.{key}' if prefix else key
            if isinstance(value, dict):
                walk(value, path)
            elif isinstance(value, (int, float)) and not isinstance(value, bool) and _used(path, renderer):
                out[path] = value
    for root in ('effects', 'fluid', 'layout') + BLOCKS:
        if isinstance(template.get(root), dict):
            walk(template[root], root)
    return out
