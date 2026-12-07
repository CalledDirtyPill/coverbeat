"""Project lyric planes through a perspective camera using the original song clock."""
import math
from dataclasses import dataclass
import numpy as np
from .lyrics import Lyrics


@dataclass(frozen=True)
class RushPlacement:
    key: tuple
    inverse: tuple
    inverse_before: tuple
    opacity: float
    blur_pixels: float
    depth: float
    phase: str


class RushLyrics(Lyrics):
    def __init__(self, project, template, segments, size):
        super().__init__(project, template, segments, size)
        self.motion = self.cfg['flight']

    def bounds(self, index):
        seg = self.segments[index]
        span = seg['end'] - seg['start']
        enter = min(self.motion['entry_seconds'], span * .7)
        leave = min(self.motion['exit_seconds'], span * .5)
        begin = seg['start'] - enter * self.motion['entry_lead']
        arrived = begin + enter
        finish = seg['end'] + leave * .28
        if index + 1 < len(self.segments):
            finish = min(finish, self.segments[index + 1]['start'] + .15)
        leaving = max(arrived, finish - leave)
        return begin, arrived, leaving, finish

    def pose(self, index, time, hit=0):
        begin, arrived, leaving, finish = self.bounds(index)
        cfg = self.motion
        sign = -1 if index % 2 else 1
        focus = cfg['focus_depth']
        near = focus * (1 - cfg['read_push'])
        if time < arrived:
            p = np.clip((time - begin) / max(arrived - begin, 1e-6), 0, 1)
            ease = 1 - (1 - p) ** 3
            depth = cfg['far_depth'] + (focus - cfg['far_depth']) * ease
            opacity = min(1, p / .2)
            yaw = sign * cfg['yaw_degrees'] * (1 - .72 * ease)
            roll = sign * cfg['roll_degrees'] * (1 - .8 * ease)
            shift = (sign * .065 * (1-ease), .025 * (1-ease))
            phase = 'approach'
        elif time < leaving:
            p = np.clip((time-arrived) / max(leaving-arrived, 1e-6), 0, 1)
            depth = focus + (near-focus) * p
            opacity = 1.0
            yaw = sign * cfg['yaw_degrees'] * .28 * (1-p)
            roll = sign * cfg['roll_degrees'] * .2 * (1-p)
            shift = (0, 0)
            phase = 'read'
        else:
            p = np.clip((time-leaving) / max(finish-leaving, 1e-6), 0, 1)
            # Depth decreases linearly: perspective projection accelerates the zoom.
            depth = near + (cfg['exit_depth']-near) * p
            opacity = 1 - np.clip((p-.38) / .62, 0, 1) ** 1.5
            yaw = 0.0
            roll = sign * cfg['roll_degrees'] * .75 * p
            shift = (sign * .018 * p, -.014 * p)
            phase = 'pass_camera'
        depth /= 1 + cfg['beat_punch'] * max(0, hit)
        image = self.card(('line', index)).image
        focal = self.size[1] * cfg['focal_length']
        world_width, world_height = image.width * focus / focal, image.height * focus / focal
        y, r = math.radians(yaw), math.radians(roll)
        ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
        rz = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
        rotation = ry @ rz
        axis_x, axis_y = rotation[:, 0]*world_width, rotation[:, 1]*world_height
        pos = np.array([shift[0], shift[1], depth])
        origin = pos - .5*axis_x - .5*axis_y
        xyz = np.column_stack([axis_x, axis_y, origin])
        projection = np.array([[focal/self.size[0], 0, .5], [0, focal/self.size[1], .5], [0, 0, 1]])
        matrix = projection @ xyz
        inverse = np.linalg.inv(matrix)
        blur = cfg['defocus_pixels'] * np.clip((depth-focus) / (cfg['far_depth']-focus), 0, 1)
        return {'inverse': tuple(inverse.reshape(-1)), 'opacity': float(opacity),
                'blur_pixels': float(blur * self.scale), 'depth': float(depth), 'phase': phase,
                'homography': matrix}

    def at(self, time, shutter_seconds=0, hit=0, previous_hit=0):
        if not self.cfg.get('enabled', True):
            return []
        result = []
        for index in range(len(self.segments)):
            begin, _, _, finish = self.bounds(index)
            if begin <= time < finish:
                pose = self.pose(index, time, hit)
                before = self.pose(index, time-shutter_seconds, previous_hit)
                result.append(RushPlacement(('line', index), pose['inverse'], before['inverse'],
                                            pose['opacity'], pose['blur_pixels'], pose['depth'], pose['phase']))
        # Painter's order: draw the distant incoming plane before the near outgoing plane.
        result.sort(key=lambda item: -item.depth)
        if len(result) > 4:
            raise ValueError('More than four lyric lines on screen at once; shorten entry or exit seconds')
        return result
