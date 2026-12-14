"""Cover shatter: the artwork is a mosaic of tiles driven by musical events.

Kicks ripple the tiles and leak light through the seams, a build-up shakes them apart, a drop blows them
into 3D and they fly back home, vocal accents flip a patch of tiles. The neon_impact layout is kept
(artwork right, scrolling lyrics left). The tiles are a pure function of the song clock and the events,
so there is nothing to pre-roll and every preview matches the full render.
"""
import math
from pathlib import Path
import numpy as np
import moderngl
from ..engine.audio import file_hash
from ..engine.events import Timeline, detect
from ..engine.gpu import Pass, Renderer, Target, set_uniform
from ..registry import find_shader



class _Stateless:
    def step(self, *args, **kwargs):
        return None

    def metrics(self):
        return {'finite': True, 'maximum_velocity': 0.0, 'mean_dye': 0.0}


class ShatterRenderer(Renderer):
    def __init__(self, project, template, segments, size, fps, quality):
        super().__init__(project, template, segments, size, fps, quality)
        self.zero_flow = self.fluid.zero.texture
        self.fluid = _Stateless()
        self.cfg = template['shatter']
        self.events = Timeline(detect(project['audio_path'], fps, Path(project['cache_dir']), file_hash(project['audio_path'])))
        ctx = self.ctx
        grid = int(self.cfg['grid'])
        self.grid = grid
        self.tile_program = ctx.program(vertex_shader=find_shader('shatter_tile.vert').read_text(encoding='utf-8'),
                                        fragment_shader=find_shader('shatter_tile.frag').read_text(encoding='utf-8'))
        corners = np.array([-1, -1, 1, -1, 1, 1, -1, -1, 1, 1, -1, 1], dtype='f4')
        cells = np.array([(x, y) for y in range(grid) for x in range(grid)], dtype='f4')
        self.tile_vao = ctx.vertex_array(self.tile_program, [(ctx.buffer(corners.tobytes()), '2f', 'corner'),
                                                             (ctx.buffer(cells.tobytes()), '2f/i', 'cell')])
        self.shard_count = int(self.cfg.get('shards', 0))
        if self.shard_count:
            self.shard_program = ctx.program(vertex_shader=find_shader('shatter_shard.vert').read_text(encoding='utf-8'),
                                             fragment_shader=find_shader('shatter_shard.frag').read_text(encoding='utf-8'))
            tri = np.array([-1, -1, 1, -.6, -.2, 1], dtype='f4')
            ids = np.arange(self.shard_count, dtype='f4')
            self.shard_vao = ctx.vertex_array(self.shard_program, [(ctx.buffer(tri.tobytes()), '2f', 'corner'),
                                                                   (ctx.buffer(ids.tobytes()), '1f/i', 'shard')])
        samples = 4 if quality != 'draft' else 0
        self.ms_fbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer(size, 4, samples=samples, dtype='f2')],
                                      depth_attachment=ctx.depth_renderbuffer(size, samples=samples))
        self.tile_target = Target(ctx, size)
        self.bg_pass = Pass(ctx, 'shatter_bg.frag')
        self.tile_program['cover_tex'].value = 0
        self._cache = (None, None)

    def state(self, time):
        if self._cache[0] != time:
            self._cache = (time, self.events.at(time))
        return self._cache[1]

    def stage_values(self, time):
        ev = self.state(time)
        kick_age, kick_str = 9.0, 0.0
        if ev['kicks']:
            kick_age, kick_str, _ = ev['kicks'][0]
        kick_env = math.exp(-kick_age * 9.0) * kick_str if kick_age < 1.0 else 0.0
        build_k = 1 - ev['countdown'] / 7.0 if ev['build'] > 0 and ev['countdown'] < 7.0 else 0.0
        return ev, kick_age, min(kick_str, 1.2), kick_env, max(0.0, build_k)

    def camera(self, time, features, intensity):
        x, y, rotation, zoom = super().camera(time, features, intensity)
        ev = self.state(time)
        punch = math.exp(-ev['drop_age'] * 6.0) if ev['drop_age'] < 3 else 0.0
        zoom += self.cfg['drop_zoom'] * punch
        shake = self.cfg['drop_shake'] * punch / self.size[1]
        return (x + shake * math.sin(time * 211.0), y + shake * math.cos(time * 173.0), rotation, zoom)

    def frame(self, time, features, intensity, previous_features, previous_intensity):
        template, eff, cfg = self.template, self.template['effects'], self.cfg
        self.spectrum.write(np.asarray(features['spectrum'], dtype='f4').tobytes())
        ev, kick_age, kick_str, kick_env, build_k = self.stage_values(time)
        layout, palette = template['layout'], template['palette']
        aspect = self.size[0] / self.size[1]
        cc = ((layout['cover_center'][0] - .5) * aspect, .5 - layout['cover_center'][1])
        chop_age, chop_seed = [9.0] * 5, [0.0] * 5
        for slot, (age, _, index) in enumerate(ev['chops'][:5]):
            chop_age[slot], chop_seed[slot] = age, (index * 7.31) % 97.0
        drop_seed = float(max(ev['drop_index'], 0))
        kick_ages, kick_strs = [9.0] * 8, [0.0] * 8
        for slot, (age, strength, _) in enumerate(ev['kicks'][:8]):
            kick_ages[slot], kick_strs[slot] = age, min(strength, 1.2)
        values = dict(aspect=aspect, cc=cc, cover_size=layout['cover_size'], grid=float(self.grid), time=time,
                      bass=float(features['bass']), kick_env=kick_env, kick_age=kick_age, kick_str=kick_str,
                      build_k=build_k, drop_age=ev['drop_age'], drop_seed=drop_seed,
                      out_seconds=cfg['out_seconds'], back_seconds=cfg['back_seconds'], explode=cfg['explode'],
                      chop_age=chop_age, chop_seed=chop_seed, primary=tuple(palette['primary']),
                      secondary=tuple(palette['secondary']), seam=cfg['seam'])
        for key, value in values.items():
            if key in self.tile_program:
                set_uniform(self.tile_program[key], value)
        ctx = self.ctx
        self.ms_fbo.use()
        ctx.viewport = (0, 0, *self.size)
        self.ms_fbo.clear(0, 0, 0, 0, depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        self.cover.use(0)
        self.tile_vao.render(moderngl.TRIANGLES, instances=self.grid * self.grid)
        if self.shard_count and ev['drop_age'] < 6.5:
            for key, value in values.items():
                if key in self.shard_program:
                    set_uniform(self.shard_program[key], value)
            self.shard_vao.render(moderngl.TRIANGLES, instances=self.shard_count)
        ctx.disable(moderngl.DEPTH_TEST)
        ctx.copy_framebuffer(self.tile_target.fbo, self.ms_fbo)

        self.bg_pass.draw(self.scene_target, {'tile_tex': self.tile_target.texture, 'cover_tex': self.cover,
                                              'spectrum_tex': self.spectrum, 'backdrop_tex': self.backdrop},
                          **self.scene_extra, resolution=self.size, cc=cc, cover_size=layout['cover_size'],
                          primary=tuple(palette['primary']), secondary=tuple(palette['secondary']),
                          background=tuple(palette['background']), time=time, bass=float(features['bass']),
                          energy=float(features['rms']), kick_env=kick_env, build_k=build_k,
                          drop_age=ev['drop_age'], drop_seed=drop_seed, backdrop=cfg['backdrop'],
                          seed=float(template['seed']), kick_ages=kick_ages, kick_strs=kick_strs, wall=cfg['wall'])
        bw, bh = self.bloom_a.texture.size
        self.bloom.draw(self.bloom_a, {'source': self.scene_target.texture}, direction=(2 / bw, 0), extract=1)
        self.bloom.draw(self.bloom_b, {'source': self.bloom_a.texture}, direction=(0, 2 / bh), extract=0)
        self.draw_lyrics(time, features, previous_features)
        hit = float(features['hit']) * intensity
        aberration = min(1.0, hit + .8 * (math.exp(-ev['drop_age'] * 5.0) if ev['drop_age'] < 3 else 0.0))
        self.post.draw(self.final,
                       {'scene_tex': self.scene_target.texture, 'bloom_tex': self.bloom_b.texture,
                        'velocity_tex': self.zero_flow, 'text_tex': self.lyric_overlay.texture},
                       resolution=self.size, fluid_size=(1, 1),
                       camera_now=self.camera(time, features, intensity),
                       camera_before=self.camera(time - 1 / self.fps, previous_features, previous_intensity),
                       blur_strength=eff['motion_blur'], shutter=eff['shutter'],
                       bloom_strength=eff['bloom'], chromatic=eff['chromatic_pixels'] * self.size[1] / 1080,
                       lyrics_shake=eff['lyrics_shake'], hit=aberration, frame_dt=1 / self.fps)
        return self.final.fbo.read(components=3, alignment=1)
