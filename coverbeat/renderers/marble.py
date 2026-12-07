"""Neon marble: the picture itself is the liquid.

Neon Pulse's event-driven fluid, but instead of carrying ink it carries coordinates: every point remembers where its
paint came from. A kick folds the marbled colours outward from the artwork, a build-up winds them into a vortex, a drop
bursts them, the edges of the picture throw them back, and in quiet passages the paint flows level again.
"""
import math
from .pulse import PulseFluid, PulseRenderer


class MarbleFluid(PulseFluid):
    """self.dye holds: red/green = displacement (in frame units) to where this point's paint came from, blue = heat."""
    def __init__(self, ctx, template, *args):
        super().__init__(ctx, template, *args)
        self.white = ctx.texture((1, 1), 4, bytes([255] * 4))
        self.m = template['marble']
        self.clock = 0.0          # the pattern's own time: creeps when quiet, runs with the groove

    def splat(self, point, impulse, color, radius):
        super().splat(point, impulse, (0.0, 0.0, float(max(color))), radius)

    def rebound_mask(self):
        return self.white         # all of the picture is paint

    def advect_dye(self, quiet):
        self.run(self.dye.write, 12, self.dye.read.texture, decay=self.m['heat_decay'], relax=self.cfg['dye_decay'] * quiet)
        self.dye.swap()

    def step(self, time, features, intensity):
        super().step(time, features, intensity)
        ev = self.events.at(time)
        kick = 0.0
        if ev['kicks']:
            age, strength, _ = ev['kicks'][0]
            kick = min(strength, 1.2) * math.exp(-age * 9)
        surge = math.exp(-ev['drop_age'] * 1.5) if ev['drop_age'] < 5 else 0.0
        self.clock += (self.m['drift'] + self.m['groove'] * min(ev['bass_env'], 1.0) + self.m['kick_step'] * kick * intensity
                       + self.m['drop_surge'] * surge) / self.fps


class MarbleRenderer(PulseRenderer):
    FLUID, SCENE = MarbleFluid, 'marble_scene.frag'
    BACKDROP = {'fit': 'crop'}       # a picture here is paint: its dim borders would only make dark paint

    def __init__(self, project, template, segments, size, fps, quality):
        super().__init__(project, template, segments, size, fps, quality)
        import moderngl
        if self.project.get('background_path'):       # a picture of the user's own becomes the paint
            self.backdrop.build_mipmaps()
            self.backdrop.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        m = template['marble']
        colours = [tuple(c) for c in m['colors']][:8]
        self.scene_extra.update({k: float(v) for k, v in m.items() if isinstance(v, (int, float))})
        self.scene_extra.update(inks=colours + [colours[-1]] * (8 - len(colours)), ink_count=float(len(colours)))

    def frame(self, time, *args):
        ev = self.fluid.events.at(time)
        ages, strengths = [99.0] * 6, [0.0] * 6
        for slot, (age, strength, _) in enumerate(ev['kicks'][:6]):
            ages[slot], strengths[slot] = age, min(strength, 1.2)
        self.scene_extra.update(clock=self.fluid.clock, kick_age=ages, kick_str=strengths, drop_age=ev['drop_age'],
                                bass_env=min(ev['bass_env'], 1.0), build=ev['build'], countdown=ev['countdown'])
        return super().frame(time, *args)
