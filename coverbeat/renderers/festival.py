"""Event-driven full-screen shader templates (festival stage, halo, pop art...).

A template names a settings block (BLOCK); every number in that block reaches the shader as a uniform of the same
name, and "colors" becomes c0..c3. New looks therefore need only a shader and a JSON file.
"""
import bisect
import math
from pathlib import Path
import numpy as np
from ..engine.audio import file_hash
from ..engine.events import Timeline, detect
from ..engine.gpu import Pass, Renderer



class _StatelessFluid:
    """The stage is a pure function of time and detected events, so there is nothing to pre-roll."""
    def step(self, *args, **kwargs):
        return None

    def metrics(self):
        return {'finite': True, 'maximum_velocity': 0.0, 'mean_dye': 0.0}


class FestivalRenderer(Renderer):
    BLOCK = 'festival'
    SHADER = 'festival.frag'

    def __init__(self, project, template, segments, size, fps, quality):
        super().__init__(project, template, segments, size, fps, quality)
        self.zero_flow = self.fluid.zero.texture  # post-processing expects a velocity field; the stage has none
        self.fluid = _StatelessFluid()
        self.stage = template[self.BLOCK]
        self.events = Timeline(detect(project['audio_path'], fps, Path(project['cache_dir']), file_hash(project['audio_path'])))
        self.stage_pass = Pass(self.ctx, self.stage.get('shader', self.SHADER))
        self._cache = (None, None)

    def state(self, time):
        if self._cache[0] != time:
            self._cache = (time, self.events.at(time))
        return self._cache[1]

    def camera(self, time, features, intensity):
        x, y, rotation, zoom = super().camera(time, features, intensity)
        ev = self.state(time)
        cfg = self.stage
        punch = math.exp(-ev['drop_age'] * 7.0) if ev['drop_age'] < 3 else 0.0
        zoom += cfg.get('drop_zoom', 0) * punch
        shake = (cfg.get('drop_shake', 0) * punch + cfg.get('trill_shake', 0) * ev['trill']) / self.size[1]
        x += shake * math.sin(time * 211.0)
        y += shake * math.cos(time * 173.0)
        return (x, y, rotation, zoom)

    def frame(self, time, features, intensity, previous_features, previous_intensity):
        template, cfg, stage = self.template, self.template['effects'], self.stage
        self.spectrum.write(np.asarray(features['spectrum'], dtype='f4').tobytes())
        ev = self.state(time)
        kick_age = [99.0] * 8
        kick_str = [0.0] * 8
        for slot, (age, strength, _) in enumerate(ev['kicks'][:8]):
            kick_age[slot], kick_str[slot] = age, strength
        chop_age = [99.0] * 5
        chop_str = [0.0] * 5
        chop_seed = [0.0] * 5
        for slot, (age, strength, index) in enumerate(ev['chops'][:5]):
            chop_age[slot], chop_str[slot], chop_seed[slot] = age, min(strength, 1.2), (index * 7.31) % 97.0
        colors = (list(stage['colors']) * 4)[:4]
        layout = template['layout']
        hit = float(features['hit']) * intensity
        # Kicks since the last drop: lets a shader step through colours beat by beat.
        drop_time = time - ev['drop_age'] if ev['drop_age'] < 90 else 0.0
        kick_count = bisect.bisect_right(self.events.kick_t, time) - bisect.bisect_right(self.events.kick_t, drop_time)
        numbers = {k: float(v) for k, v in stage.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        self.stage_pass.draw(self.scene_target, {'cover_tex': self.cover, 'spectrum_tex': self.spectrum},
                             resolution=self.size, cover_center=tuple(layout['cover_center']), cover_size=layout['cover_size'],
                             c0=tuple(colors[0]), c1=tuple(colors[1]), c2=tuple(colors[2]), c3=tuple(colors[3]),
                             background=tuple(template['palette']['background']), time=time,
                             bass=float(features['bass']), energy=float(features['rms']), hit=hit,
                             scheme=float(max(ev['drop_index'], 0) % 4), build=ev['build'], countdown=ev['countdown'],
                             drop_age=ev['drop_age'], drop_seed=float(max(ev['drop_index'], 0)), trill=ev['trill'],
                             bass_env=min(ev['bass_env'], 1.0), kick_age=kick_age, kick_str=kick_str,
                             chop_age=chop_age, chop_str=chop_str, chop_seed=chop_seed,
                             kick_count=float(kick_count), drop_index=float(ev['drop_index']), **numbers)
        bw, bh = self.bloom_a.texture.size
        self.bloom.draw(self.bloom_a, {'source': self.scene_target.texture}, direction=(2 / bw, 0), extract=1)
        self.bloom.draw(self.bloom_b, {'source': self.bloom_a.texture}, direction=(0, 2 / bh), extract=0)
        self.draw_lyrics(time, features, previous_features)
        # Chromatic aberration breathes with kicks, the drop and tongue-roll passages.
        aberration = min(1.0, hit + .8 * math.exp(-ev['drop_age'] * 5.0) + .6 * ev['trill'])
        self.post.draw(self.final,
                       {'scene_tex': self.scene_target.texture, 'bloom_tex': self.bloom_b.texture,
                        'velocity_tex': self.zero_flow, 'text_tex': self.lyric_overlay.texture},
                       resolution=self.size, fluid_size=(1, 1),
                       camera_now=self.camera(time, features, intensity),
                       camera_before=self.camera(time - 1 / self.fps, previous_features, previous_intensity),
                       blur_strength=cfg['motion_blur'], shutter=cfg['shutter'],
                       bloom_strength=cfg['bloom'], chromatic=cfg['chromatic_pixels'] * self.size[1] / 1080,
                       lyrics_shake=cfg['lyrics_shake'], hit=aberration, frame_dt=1 / self.fps)
        return self.final.fbo.read(components=3, alignment=1)


class FlowRenderer(FestivalRenderer):
    BLOCK = 'flow'
    SHADER = 'flow.frag'


class VinylRenderer(FestivalRenderer):
    BLOCK = 'vinyl'
    SHADER = 'vinyl.frag'


class PopArtRenderer(FestivalRenderer):
    BLOCK = 'popart'
    SHADER = 'popart.frag'
