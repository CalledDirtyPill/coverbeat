"""A deterministic GPU fluid solver and shared scene/post-processing passes."""
import math
import re
from collections import OrderedDict
import numpy as np
import moderngl
from PIL import Image, ImageFilter, ImageOps
from .lyrics import Lyrics
from .rush import RushLyrics
from ..platform import create_context
from ..registry import find_shader
from ..tuning import WAVEFORMS


class Target:
    def __init__(self, ctx, size, components=4, dtype='f2'):
        self.texture = ctx.texture(tuple(size), components, dtype=dtype)
        self.texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.texture.repeat_x = self.texture.repeat_y = False
        self.fbo = ctx.framebuffer([self.texture])
        self.fbo.clear()

class Pair:
    def __init__(self, ctx, size):
        self.read, self.write = Target(ctx, size), Target(ctx, size)
    def swap(self):
        self.read, self.write = self.write, self.read

BACKDROP_FITS = ['crop', 'whole']       # project "background": {"fit": ...}


def fit_backdrop(image, size, cfg):
    """A picture of the user's own, fitted to the frame: cropped to fill it, or whole with its own dimmed enlargement around."""
    x, y = cfg.get('position', [.5, .5])
    fit = cfg.get('fit', 'crop')
    if fit not in BACKDROP_FITS:
        raise ValueError(f'background.fit must be one of {", ".join(BACKDROP_FITS)}, not {fit!r}')
    ratio = image.width / image.height / (size[0] / size[1])
    if fit == 'crop' or .97 < ratio < 1.03:
        return ImageOps.fit(image, size, Image.LANCZOS, centering=(x, y))
    unit = min(size) / 1080
    fill = ImageOps.fit(image, size, Image.LANCZOS, centering=(.5, .5)).filter(ImageFilter.GaussianBlur(36 * unit))
    fill = fill.point(lambda v: round(v * float(cfg.get('edge', .45))))
    # The camera never shows the outer few per cent of the frame, so "whole" means within what it does show.
    room = [round(n * .92) for n in size]
    whole = ImageOps.contain(image, room, Image.LANCZOS)
    at = [round((n - r) / 2 + (r - w) * k) for n, r, w, k in zip(size, room, whole.size, (x, y))]
    box = (at[0], at[1], at[0] + whole.width, at[1] + whole.height)
    shadow = Image.new('L', size, 0)
    shadow.paste(150, box)
    fill = Image.composite(Image.new('RGB', size), fill, shadow.filter(ImageFilter.GaussianBlur(22 * unit)))
    fill.paste(whole, box)
    return fill


def shader_source(name):
    """A shader's text, with each  #include "other.glsl"  line replaced by that file."""
    return re.sub(r'^#include "([^"]+)"[ \t]*$', lambda m: shader_source(m.group(1)),
                  find_shader(name).read_text(encoding='utf-8'), flags=re.M)


def set_uniform(uniform, value):
    """Write a uniform, trimming arrays to what the driver kept.

    Mesa (llvmpipe, and AMD/Intel on Linux) drops the trailing elements of a uniform array that the shader never reads,
    so "float kick_age[8]" can come back as 1 or 3 long; NVIDIA keeps all 8. Only the leading elements are live."""
    keep = uniform.array_length
    if isinstance(value, (list, tuple, np.ndarray)) and len(value) > keep:
        if uniform.dimension == 1:                         # float[n]: a flat list of numbers
            value = float(value[0]) if keep == 1 else [float(v) for v in value[:keep]]
        elif len(value) and isinstance(value[0], (list, tuple, np.ndarray)):   # vecN[n]: a list of vectors
            value = tuple(value[0]) if keep == 1 else [tuple(v) for v in value[:keep]]
    uniform.value = value


class Pass:
    def __init__(self, ctx, fragment):
        self.ctx = ctx
        self.program = ctx.program(vertex_shader=find_shader('fullscreen.vert').read_text(encoding='utf-8'),
                                   fragment_shader=shader_source(fragment))
        self.vao = ctx.vertex_array(self.program, [])

    def draw(self, target, textures=None, **uniforms):
        target.fbo.use()
        self.ctx.viewport = (0, 0, *target.texture.size)
        for unit, (name, texture) in enumerate((textures or {}).items()):
            if name in self.program:
                texture.use(unit)
                self.program[name].value = unit
        for key, value in uniforms.items():
            if key in self.program:
                set_uniform(self.program[key], value)
        self.vao.render(mode=moderngl.TRIANGLES, vertices=3)

class Fluid:
    def __init__(self, ctx, template, fps, quality):
        self.ctx, self.cfg, self.mode, self.fps = ctx, template['fluid'], template['mode'], fps
        self.size = tuple(self.cfg['resolution'])
        self.iterations = self.cfg['pressure_iterations']
        if quality == 'draft':
            self.size = (180, 320) if self.size[1] > self.size[0] else (320, 180)
            self.iterations = min(self.iterations, 14)
        self.primary = np.asarray(template['palette']['primary'], dtype=float) ** 2.2
        self.secondary = np.asarray(template['palette']['secondary'], dtype=float) ** 2.2
        self.inks = [np.asarray(c, dtype=float) ** 2.2 for c in self.cfg.get('colors', [])]
        self.vel, self.dye, self.pressure = Pair(ctx, self.size), Pair(ctx, self.size), Pair(ctx, self.size)
        self.curl, self.divergence, self.zero = Target(ctx, self.size), Target(ctx, self.size), Target(ctx, (1, 1))
        self.pass_ = Pass(ctx, 'fluid.frag')

    def run(self, target, operation, field=None, auxiliary=None, **values):
        textures = {'field': field or self.zero.texture, 'velocity': self.vel.read.texture,
                    'auxiliary': auxiliary or self.zero.texture}
        self.pass_.draw(target, textures, operation=operation,
                        texel=(1 / self.size[0], 1 / self.size[1]), dt=1 / self.fps,
                        aspect=self.size[0] / self.size[1], wall=float(self.cfg.get('wall', 0.0)), **values)

    def splat(self, point, impulse, color, radius):
        radius *= min(1.0, self.size[0] / self.size[1])   # radii are fractions of the height: same size in a vertical frame
        self.run(self.vel.write, 1, self.vel.read.texture,
                 point=tuple(point), impulse=tuple(impulse), radius=radius)
        self.vel.swap()
        self.run(self.dye.write, 2, self.dye.read.texture,
                 point=tuple(point), ink=tuple(color), radius=radius)
        self.dye.swap()

    def hit_walls(self):
        if self.cfg.get('wall', 0.0) > 0:
            self.run(self.vel.write, 8, self.vel.read.texture)
            self.vel.swap()

    def ink(self, time, jet):
        """Colour of one of the two jets. With several inks each jet drifts through all of them, half a round apart."""
        n = len(self.inks)
        if n < 3:
            return None
        place = (time / 2.5 + jet * n / 2) % n
        k = place - int(place)
        k = k * k * (3 - 2 * k)
        return self.inks[int(place)] * (1 - k) + self.inks[(int(place) + 1) % n] * k

    def step(self, time, features, intensity):
        dt = 1 / self.fps
        bass, mid, high, attack = [float(features[k]) for k in ['bass', 'mid', 'high', 'attack']]
        force = self.cfg['force'] * intensity
        amount = self.cfg['dye'] * dt * (.3 + bass * 1.2 + attack * 2.5) * intensity
        if self.mode == 0:
            # Two orbiting jets feed a continuous, opposing spiral.
            for i in range(2):
                angle = time * .29 + i * math.pi
                point = (.5 + .285 * math.cos(angle), .555 + .33 * math.sin(angle))
                tangent = np.array([-math.sin(angle), math.cos(angle)])
                impulse = tangent * force * (dt * (1.0 + bass * 2.0) + attack * .07)
                color = (self.primary * (1 - .16 * i) + self.secondary * .16 * i) * amount
                if len(self.inks) > 2:
                    color = self.ink(time, i) * amount
                self.splat(point, impulse, color, .026 + high * .01)
        else:
            # Colliding jets bend in opposite directions; the field keeps their history.
            for i in range(2):
                side = 1 if i == 0 else -1
                point = (.055 if i == 0 else .945, .48 + .23 * math.sin(time * .72 + i * 2.1))
                impulse = np.array([side * 1.4, math.sin(time * .9 + i) * .6]) * force * (dt * (1.2 + mid) + attack * .09)
                color = (self.primary if i == 0 else self.secondary) * amount
                if len(self.inks) > 2:
                    color = self.ink(time, i) * amount
                self.splat(point, impulse, color, .036 + high * .012)
        self.run(self.vel.write, 0, self.vel.read.texture, decay=self.cfg['velocity_decay'])
        self.vel.swap()
        self.hit_walls()
        self.run(self.curl, 3)
        self.run(self.vel.write, 4, auxiliary=self.curl.texture, curl_strength=self.cfg['vorticity'])
        self.vel.swap()
        self.run(self.divergence, 5)
        # Fresh pressure prevents numerical drift during long offline renders.
        self.pressure.read.fbo.clear()
        for _ in range(self.iterations):
            self.run(self.pressure.write, 6, self.pressure.read.texture, self.divergence.texture)
            self.pressure.swap()
        self.run(self.vel.write, 7, auxiliary=self.pressure.read.texture)
        self.vel.swap()
        self.hit_walls()
        self.run(self.dye.write, 0, self.dye.read.texture, decay=self.cfg['dye_decay'])
        self.dye.swap()

    def metrics(self):
        # Read only a tiny diagnostic set at completion, never every frame.
        vel = np.frombuffer(self.vel.read.texture.read(), dtype=np.float16)
        dye = np.frombuffer(self.dye.read.texture.read(), dtype=np.float16)
        return {'finite': bool(np.isfinite(vel).all() and np.isfinite(dye).all()),
                'maximum_velocity': float(np.max(np.abs(vel))),
                'mean_dye': float(np.mean(dye.reshape(-1, 4)[:, :3]))}

class Renderer:
    def __init__(self, project, template, segments, size, fps, quality, ctx=None):
        self.ctx = ctx if ctx is not None else create_context()
        self.ctx.disable(moderngl.BLEND | moderngl.DEPTH_TEST)
        self.project, self.template, self.size, self.fps = project, template, size, fps
        self.fluid = Fluid(self.ctx, template, fps, quality)
        self.scene, self.bloom, self.post = Pass(self.ctx, 'scene.frag'), Pass(self.ctx, 'bloom.frag'), Pass(self.ctx, 'post.frag')
        self.scene_target = Target(self.ctx, size)
        half = (size[0] // 2, size[1] // 2)
        self.bloom_a, self.bloom_b = Target(self.ctx, half), Target(self.ctx, half)
        self.final = Target(self.ctx, size, 3, 'f1')
        cover = Image.open(project['cover_path']).convert('RGB')
        self.cover = self.ctx.texture(cover.size, 3, cover.tobytes())
        self.cover.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        self.cover.repeat_x = self.cover.repeat_y = False
        self.cover.build_mipmaps()
        self.load_backdrop()
        self.spectrum = self.ctx.texture((72, 1), 1, dtype='f4')
        self.spectrum.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.spectrum.repeat_x = self.spectrum.repeat_y = False
        self.is_rush = template['mode'] == 2
        self.lyrics = (RushLyrics if self.is_rush else Lyrics)(project, template, segments, size)
        self.title = self.ctx.texture(size, 4, self.lyrics.title_layer().tobytes())
        self.title.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.title.repeat_x = self.title.repeat_y = False
        self.card_textures = OrderedDict()
        self.empty_card = self.ctx.texture((1, 1), 4, bytes(4))
        self.lyric_overlay = Target(self.ctx, size, 4, 'f1')
        self.lyric_pass = Pass(self.ctx, 'rush_lyrics.frag' if self.is_rush else 'lyrics.frag')
        self.gpu = self.ctx.info['GL_RENDERER']

    BACKDROP = {}               # background settings a renderer insists on

    def load_backdrop(self):
        """An image of the user's own behind everything, fitted to the frame. Without one, the template's own backdrop."""
        path, cfg = self.project.get('background_path'), self.project.get('background') or {}
        if path:
            with Image.open(path) as source:
                image = fit_backdrop(ImageOps.exif_transpose(source).convert('RGB'), self.size, dict(cfg, **self.BACKDROP))
            radius = cfg.get('blur', 0.0) * 60 * min(self.size) / 1080
            if radius > .3:
                image = image.filter(ImageFilter.GaussianBlur(radius))
        else:
            image = Image.new('RGB', (2, 2))
        self.backdrop = self.ctx.texture(image.size, 3, image.tobytes(), alignment=1)
        self.backdrop.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.backdrop.repeat_x = self.backdrop.repeat_y = False
        lyrics = self.template['layout']['lyrics']
        shade = cfg.get('lyric_shade', .5) if lyrics.get('enabled', True) and self.template['mode'] != 2 else 0.0
        # Extra uniforms for the scene shader; shaders that do not know them ignore them.
        style = self.template['layout'].get('spectrum_style', 'line')
        if style not in WAVEFORMS:
            raise ValueError(f'layout.spectrum_style must be one of {", ".join(WAVEFORMS)}, not {style!r}')
        if self.template['mode'] != 1:        # the centred and camera-rush layouts have no waveform along the bottom
            style = 'line'
        self.scene_extra = {'spectrum_style': float(list(WAVEFORMS).index(style)), 'backdrop_on': 1.0 if path else 0.0, 'backdrop_brightness': float(cfg.get('brightness', .35)),
                            'lyric_rect': tuple(lyrics.get('viewport', [0, 0, 1, 1])), 'lyric_shade': float(shade),
                            'spectrum_y': float(self.template['layout'].get('spectrum_y', .105 if style == 'line' else .12))}

    def draw_lyrics(self, time, features=None, previous_features=None):
        if self.is_rush:
            self.draw_rush(time, features, previous_features)
            return
        placements = self.lyrics.at(time)
        textures = {'title_tex': self.title}
        uniforms = {'viewport': self.lyrics.viewport,
                    'edge_fade': max(1, self.template['layout']['lyrics'].get('edge_fade', 18) * min(self.size) / 1080) / self.size[1],
                    'neighbor_blur': float(self.template['layout']['lyrics'].get('neighbor_blur', 0.0))}
        for index in range(4):
            if index >= len(placements):
                textures[f'card{index}'] = self.empty_card
                uniforms[f'rect{index}'] = (0, 0, 0, 0)
                uniforms[f'style{index}'] = (0, 0)
                continue
            item = placements[index]
            if item.key not in self.card_textures:
                image = self.lyrics.card(item.key).image
                texture = self.ctx.texture(image.size, 4, image.tobytes())
                texture.repeat_x = texture.repeat_y = False
                texture.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
                texture.build_mipmaps()
                self.card_textures[item.key] = texture
            self.card_textures.move_to_end(item.key)
            textures[f'card{index}'] = self.card_textures[item.key]
            x, y, w, h = item.rect
            uniforms[f'rect{index}'] = (x / self.size[0], y / self.size[1], w / self.size[0], h / self.size[1])
            uniforms[f'style{index}'] = (item.opacity, item.focus)
        self.lyric_pass.draw(self.lyric_overlay, textures, **uniforms)
        while len(self.card_textures) > 12:
            _, old = self.card_textures.popitem(last=False)
            old.release()

    def draw_rush(self, time, features, previous_features):
        cfg = self.template['layout']['lyrics']['flight']
        hit = float(features['hit'])
        old_hit = hit + (float(previous_features['hit']) - hit) * cfg['shutter']
        placements = self.lyrics.at(time, cfg['shutter'] / self.fps, hit, old_hit)
        textures = {}
        uniforms = {'resolution': self.size, 'accent': tuple(self.template['palette']['primary']), 'hit': hit,
                    'text_tint': tuple(cfg.get('text_tint', [1, 1, 1]))}
        for index in range(4):
            if index >= len(placements):
                textures[f'card{index}'] = self.empty_card
                uniforms[f'style{index}'] = (0, 0)
                for prefix in ['now', 'old']:
                    for row in 'abc':
                        uniforms[f'{prefix}{index}{row}'] = (0, 0, 0)
                continue
            item = placements[index]
            if item.key not in self.card_textures:
                image = self.lyrics.card(item.key).image
                texture = self.ctx.texture(image.size, 4, image.tobytes())
                texture.repeat_x = texture.repeat_y = False
                texture.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
                texture.build_mipmaps()
                self.card_textures[item.key] = texture
            self.card_textures.move_to_end(item.key)
            textures[f'card{index}'] = self.card_textures[item.key]
            uniforms[f'style{index}'] = (item.opacity, item.blur_pixels)
            for prefix, matrix in [('now', item.inverse), ('old', item.inverse_before)]:
                for row, name in enumerate('abc'):
                    uniforms[f'{prefix}{index}{name}'] = matrix[row*3:row*3+3]
        self.lyric_pass.draw(self.lyric_overlay, textures, **uniforms)
        while len(self.card_textures) > 12:
            _, old = self.card_textures.popitem(last=False)
            old.release()

    def camera(self, time, features, intensity):
        cfg = self.template['effects']
        hit = float(features['hit']) * intensity
        x = (math.sin(time * 73) + .35 * math.sin(time * 127)) / 1.35
        y = (math.cos(time * 89) + .25 * math.sin(time * 139)) / 1.25
        pixels = cfg['shake_pixels'] * hit * min(self.size) / 1080
        rotation = math.radians(cfg['rotation_degrees']) * hit * math.sin(time * 56)
        # Zoom guard is shared by the whole scene and covers translation/rotation at the edges.
        zoom = .075 + cfg['zoom'] * hit + .005 * float(features['bass'])
        # A strong shake zooms in further, by what its largest offset and tilt could uncover, so no edge ever shows.
        offset, tilt = pixels / self.size[1], abs(math.sin(math.radians(cfg['rotation_degrees']) * hit))
        half = self.size[0] / self.size[1] * .5
        zoom = max(zoom, (.5 + half * tilt) / max(.5 - offset, .1) - 1, (half + .5 * tilt) / max(half - offset, .1) - 1)
        return (x * pixels / self.size[0], y * pixels / self.size[1], rotation, zoom)

    def frame(self, time, features, intensity, previous_features, previous_intensity):
        template, cfg = self.template, self.template['effects']
        self.spectrum.write(np.asarray(features['spectrum'], dtype='f4').tobytes())
        palette = template['palette']
        layout = template['layout']
        artwork = layout.get('background_art', {})
        default_opacity = {0: .014, 1: .025, 2: .008}[template['mode']]
        self.scene.draw(self.scene_target,
                        {'dye_tex': self.fluid.dye.read.texture, 'velocity_tex': self.fluid.vel.read.texture,
                         'cover_tex': self.cover, 'spectrum_tex': self.spectrum, 'backdrop_tex': self.backdrop},
                        **self.scene_extra, resolution=self.size, fluid_size=self.fluid.size,
                        cover_center=tuple(layout['cover_center']), cover_size=layout['cover_size'],
                        background_art_opacity=artwork.get('opacity', default_opacity),
                        background_art_blur_lod=artwork.get('blur_lod', 4.0 if self.is_rush else -1.0),
                        background_art_offset=tuple(artwork.get('offset', [0.0, 0.0])),
                        primary=tuple(palette['primary']), secondary=tuple(palette['secondary']),
                        background=tuple(palette['background']), time=time,
                        bass=float(features['bass']), energy=float(features['rms']), hit=float(features['hit']),
                        intensity=intensity, particles=cfg['particles'], seed=float(template['seed']), mode=template['mode'])
        bw, bh = self.bloom_a.texture.size
        self.bloom.draw(self.bloom_a, {'source': self.scene_target.texture}, direction=(2 / bw, 0), extract=1)
        self.bloom.draw(self.bloom_b, {'source': self.bloom_a.texture}, direction=(0, 2 / bh), extract=0)
        self.draw_lyrics(time, features, previous_features)
        self.post.draw(self.final,
                       {'scene_tex': self.scene_target.texture, 'bloom_tex': self.bloom_b.texture,
                        'velocity_tex': self.fluid.vel.read.texture, 'text_tex': self.lyric_overlay.texture},
                       resolution=self.size, fluid_size=self.fluid.size,
                       camera_now=self.camera(time, features, intensity),
                       camera_before=self.camera(time - 1 / self.fps, previous_features, previous_intensity),
                       blur_strength=cfg['motion_blur'], shutter=cfg['shutter'],
                       bloom_strength=cfg['bloom'], chromatic=cfg['chromatic_pixels'] * min(self.size) / 1080,
                       lyrics_shake=cfg['lyrics_shake'], hit=float(features['hit']) * intensity,
                       frame_dt=1 / self.fps)
        return self.final.fbo.read(components=3, alignment=1)
