"""Neon pulse: the neon_impact layout with a fluid driven by musical events instead of a time loop.

Kicks shock the fluid outward from the artwork and fire alternating side jets; build-ups wind a vortex
around the artwork; drops release it and switch dye colours; vocal attacks fire short edge jets; quiet
passages stop emitting and let the ink settle. The artwork is a solid obstacle. Everything is a function of
the song clock plus the deterministic simulation history, so previews pre-roll from 0 like the other fluids.
"""
import bisect
import math
from pathlib import Path
import numpy as np
from ..engine.audio import file_hash
from ..engine.events import Timeline, detect
from ..engine.gpu import Fluid, Pass, Renderer



def _hash(x):
    return (math.sin(x * 127.1 + 13.7) * 43758.5453) % 1.0


class PulseFluid(Fluid):
    def __init__(self, ctx, template, fps, quality, events, line_starts):
        super().__init__(ctx, template, fps, quality)
        self.pass_ = Pass(ctx, 'pulse_fluid.frag')
        self.events, self.line_starts = events, line_starts
        self.p = template['pulse']
        layout = template['layout']
        self.box_center = (layout['cover_center'][0], 1.0 - layout['cover_center'][1])
        self.box_half = (layout['cover_size'] * .5, layout['cover_size'] * .5)
        self.aspect_ratio = self.size[0] / self.size[1]
        # Velocities are in grid cells per second; scale impulses so motion looks the same at any grid size.
        self.unit = max(self.size) / 512
        centre = layout['lyrics']['center']
        self.lyric_point = (.30, .42) if self.size[0] > self.size[1] else (centre[0], 1 - centre[1])
        base = [np.asarray(template['palette']['primary'], float), np.asarray(template['palette']['secondary'], float)]
        base += [np.asarray(c, float) for c in self.p.get('accents', [])]
        self.palette = [c ** 2.2 for c in base]
        self.mix = self.p.get('color_mode', 'drop')
        if self.mix not in ('drop', 'kick', 'all'):
            raise ValueError('pulse.color_mode must be "drop", "kick" or "all"')

    def colour(self, drop_index, beat, slot):
        """Ink for one emitter. drop: two colours, changing at each drop. kick: two, moving on with every beat.
        all: every emitter its own colour, so the whole palette is on screen at once."""
        n = len(self.palette)
        if self.mix == 'all':
            return self.palette[(beat + slot) % n]
        step = beat if self.mix == 'kick' else max(drop_index, -1) + 1
        return self.palette[(step + slot % 2) % n]

    def run(self, target, operation, field=None, auxiliary=None, **values):
        values.setdefault('box_center', self.box_center)
        values.setdefault('box_half', self.box_half)
        super().run(target, operation, field, auxiliary, **values)

    def field_op(self, operation, **values):
        self.run(self.vel.write, operation, self.vel.read.texture, **values)
        self.vel.swap()

    def edge_point(self, angle, extra=.02):
        """A point just outside the artwork, in fluid uv."""
        d = np.array([math.cos(angle), math.sin(angle)])
        r = self.box_half[0] / max(abs(d[0]), abs(d[1])) + extra
        return (self.box_center[0] + d[0] * r / self.aspect_ratio, self.box_center[1] + d[1] * r), d

    def step(self, time, features, intensity):
        dt, p, u = 1 / self.fps, self.p, self.unit
        ev = self.events.at(time)
        env = min(ev['bass_env'], 1.0)
        di = ev['drop_index']
        beat = bisect.bisect_right(self.events.kick_t, time)
        colour = lambda slot, at=None: self.colour(di, beat if at is None else at, slot)
        drive = intensity * (.35 + .65 * min(1.0, env / .45))

        # Ambient breathing only while the groove plays; silence lets the ink settle.
        ambient = p['ambient'] * max(0.0, env - .12) * intensity
        if ambient > 0:
            for side in (-1, 1):
                point = (.5 + side * .44, .5 + .08 * side * math.sin(time * .21))
                self.splat(point, (-side * ambient * 6 * u, 0), colour(0 if side < 0 else 1) * ambient * dt * 3, .03)

        for age, strength, idx in ev['kicks']:
            if not 0 <= age < dt:
                continue
            s = min(strength, 1.2) * drive
            self.field_op(10, strength=p['kick_burst'] * s * u, reach=.06, phase=idx * 2.39, lobes=3.0)
            for j in range(4):
                angle = idx * 1.37 + j * math.pi / 2
                point, d = self.edge_point(angle)
                self.splat(point, tuple(d * p['kick_burst'] * .5 * s * u), colour(j + 1, idx) * p['kick_dye'] * s, .022)
            side = -1 if idx % 2 == 0 else 1
            y = .2 + .6 * _hash(idx * 3.1)
            x = .03 if side < 0 else .97
            if self.cfg.get('wall', 0.0) > 0:      # inside the wall, not behind it
                x = .065 if side < 0 else .935
            self.splat((x, y), (-side * p['jet'] * s * u, (_hash(idx) - .5) * p['jet'] * .3 * s * u), colour(0, idx) * p['kick_dye'] * s * .8, .035)

        if 0 <= ev['drop_age'] < dt:
            self.field_op(10, strength=p['drop_burst'] * intensity * u, reach=.22, phase=ev['drop_index'] * 1.7, lobes=5.0)
            for j in range(12):
                point, d = self.edge_point(j * math.pi / 6 + ev['drop_index'], .03)
                self.splat(point, tuple(d * p['drop_burst'] * .6 * u), colour(j + 1) * p['drop_dye'], .04)

        if ev['build'] > 0 and ev['countdown'] < 8:
            k = 1 - ev['countdown'] / 8
            self.field_op(9, strength=p['swirl'] * k * k * u, inward=p['swirl'] * .25 * k * k * u, reach=.18)
            for j in range(2):
                angle = time * (1.2 + 3.5 * k) + j * math.pi
                point, d = self.edge_point(angle, .05)
                self.splat(point, (0, 0), colour(j) * p['kick_dye'] * .12 * (.3 + k), .02)

        for age, strength, idx in ev['chops']:
            if not 0 <= age < dt:
                continue
            h = _hash(idx * 7.7)
            if h < .5:
                point, direction = (.15 + .8 * _hash(idx), .935 if self.cfg.get('wall', 0.0) > 0 else .97), (0, -1)
            else:
                point, direction = (.15 + .8 * _hash(idx + 1), .065 if self.cfg.get('wall', 0.0) > 0 else .03), (0, 1)
            speed = p['chop_jet'] * min(strength, 1.2) * intensity * u
            self.splat(point, (direction[0] * speed, direction[1] * speed), colour(1, idx) * p['kick_dye'] * .7, .028)

        # With walls: the shock of a kick or drop reaches the edge of the picture a moment later and comes back.
        wall = self.cfg.get('wall', 0.0)
        if wall > 0:
            push, seed = 0.0, 0.0
            if .5 <= ev['drop_age'] < .7:
                push, seed = p['drop_burst'] * intensity * 1.3 * dt / .2, di * 2.1
            for age, strength, idx in ev['kicks']:
                if .24 <= age < .24 + dt and strength > .5:
                    push, seed = push + p['kick_burst'] * min(strength, 1.2) * drive * 1.4, idx * 1.3
            if push:
                self.field_op(11, auxiliary=self.rebound_mask(), strength=push * wall * u, reach=.07, phase=seed, lobes=17.0)

        i = bisect.bisect_right(self.line_starts, time) - 1
        if i >= 0 and 0 <= time - self.line_starts[i] < dt:
            self.splat(self.lyric_point, (0, p['lyric_lift'] * u), colour(1) * .06, .09)

        # Standard solve, with the artwork enforced as an obstacle before and after projection.
        self.run(self.vel.write, 0, self.vel.read.texture, decay=self.cfg['velocity_decay'])
        self.vel.swap()
        self.field_op(8)
        self.run(self.curl, 3)
        self.run(self.vel.write, 4, auxiliary=self.curl.texture, curl_strength=self.cfg['vorticity'])
        self.vel.swap()
        self.field_op(8)
        self.run(self.divergence, 5)
        self.pressure.read.fbo.clear()
        for _ in range(self.iterations):
            self.run(self.pressure.write, 6, self.pressure.read.texture, self.divergence.texture)
            self.pressure.swap()
        self.run(self.vel.write, 7, auxiliary=self.pressure.read.texture)
        self.vel.swap()
        self.field_op(8)
        quiet = 1.0 + p['quiet_fade'] * (1.0 - min(1.0, env / .4))
        self.advect_dye(quiet)

    def rebound_mask(self):
        return self.dye.read.texture

    def advect_dye(self, quiet):
        self.run(self.dye.write, 0, self.dye.read.texture, decay=self.cfg['dye_decay'] * quiet)
        self.dye.swap()


class PulseRenderer(Renderer):
    FLUID, SCENE = PulseFluid, 'pulse_scene.frag'

    def __init__(self, project, template, segments, size, fps, quality):
        super().__init__(project, template, segments, size, fps, quality)
        events = Timeline(detect(project['audio_path'], fps, Path(project['cache_dir']), file_hash(project['audio_path'])))
        if quality != 'draft':
            template = dict(template)
            template['fluid'] = dict(template['fluid'], resolution=template['pulse'].get('final_resolution', template['fluid']['resolution']))
        self.fluid = self.FLUID(self.ctx, template, fps, quality, events, sorted(s['start'] for s in segments))
        self.scene = Pass(self.ctx, self.SCENE)
        self.scene_extra['multicolor'] = 0.0 if self.fluid.mix == 'drop' else 1.0

    def frame(self, time, *args):
        kicks = self.fluid.events.at(time)['kicks'][:4]
        blank = [0.0] * (4 - len(kicks))
        self.scene_extra.update(swell_age=[float(k[0]) for k in kicks] + [99.0] * len(blank),
                                swell_str=[float(min(k[1], 1.2)) for k in kicks] + blank)
        return super().frame(time, *args)
