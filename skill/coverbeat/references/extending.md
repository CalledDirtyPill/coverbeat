# Extending coverbeat

Everything a template needs is found through search folders, so new looks live in the person's workspace and never
require editing the installed package:

```
<workspace>/templates/<id>.json     overrides or adds templates (same id wins over the built-in)
<workspace>/shaders/<name>.frag     overrides or adds shaders; a line `#include "other.glsl"` pulls in another file
coverbeat.json: "extra_templates": [...], "extra_shaders": [...]   more folders, searched first
```

## A new template from an existing renderer

Copy a built-in JSON (find it with `coverbeat templates --json` → `path`) into `<workspace>/templates/`, give it a new
file name and `name`/`name_en`/`description`, and change the settings. That is enough for a new colour scheme, layout
or energy level. Keep `schema_version: 1`, and keep `mode`: 0 centre vortex, 1 side impact, 2 camera rush (classic
renderer only; others use 1).

To offer a template in 9:16, add a `"portrait"` block holding the settings that differ, usually `layout` (see
`neon_pulse.json`). Positions are fractions of the frame; `cover_size` is a fraction of its height, so about 0.4; font sizes
follow the short side. Without the block the template refuses vertical output. Full-screen shaders must cope with
`resolution.x < resolution.y`.

## A new renderer

Set `"renderer": "my_package.my_module:MyRenderer"` in the template (any importable module; put it next to the
workspace and add that folder to `PYTHONPATH`, or install it). Subclass the classic renderer:

```python
from coverbeat.engine.gpu import Pass, Renderer
from coverbeat.engine.events import Timeline, detect
from coverbeat.engine.audio import file_hash
from pathlib import Path

class MyRenderer(Renderer):
    def __init__(self, project, template, segments, size, fps, quality):
        super().__init__(project, template, segments, size, fps, quality)
        self.events = Timeline(detect(project['audio_path'], fps, Path(project['cache_dir']), file_hash(project['audio_path'])))
        self.scene = Pass(self.ctx, 'my_scene.frag')     # found in the shader search folders
```

The contract:

- `frame(time, features, intensity, previous_features, previous_intensity)` returns `width*height*3` RGB bytes,
  top row first. The base class draws scene → bloom → lyrics → post; overriding only `self.scene` with a shader that
  takes the same uniforms as `shaders/scene.frag` is the easiest path.
- `self.fluid` must offer `step(time, features, intensity)` (called for every frame from 0, also before a preview
  starts, so stateful effects match the full render) and `metrics()` returning `{'finite': True, ...}`. Stateless
  renderers replace it with a stub, as `renderers/festival.py` does.
- Everything visible must be a function of song time and deterministic inputs: no wall clock, no unseeded randomness.
- `features` per frame: `spectrum` (72 bands), `rms`, `bass`, `mid`, `high`, `attack`, `hit` (0–1).
- `Timeline.at(t)` gives musical events: `kicks` and `chops` (lists of `(age_seconds, strength, index)`, newest first),
  `drop_age` (seconds since the last drop, 99 before the first), `drop_index`, `build` (0–1 progress through a
  build-up), `countdown` (seconds to the next drop), `trill` (tongue-roll / tremolo density 0–1), `bass_env`.

Shaders are GLSL 330 core. Full-screen passes use `fullscreen.vert` (gives `uv`, origin bottom-left). Keep strobing
below ~8 Hz and avoid full-frame white flashes longer than a few frames.

The quickest route to a new full-screen look is the festival-family renderer: subclass `FestivalRenderer` from
`coverbeat.renderers.festival`, set `BLOCK = "mylook"` and `SHADER = "mylook.frag"`, and every number in the template's
`"mylook"` block arrives in the shader as a uniform of the same name (`"colors"` becomes `c0`..`c3`); events arrive as
`kick_age[8]`, `kick_str[8]`, `kick_count` (kicks since the last drop), `chop_age[5]`, `drop_age`, `drop_index`, `build`,
`countdown`, `bass_env`, `trill`. `renderers/festival.py:PopArtRenderer` is a three-line example.

Template-specific settings go in a block named after your renderer (e.g. `"mylook": {...}`) so projects can tune them
through `template_overrides`.

## Checking a new template

```bash
coverbeat still <project> --template <id> --at <seconds> --draft
coverbeat sample <project> --template <id> --draft
coverbeat selftest              # every installed template renders one frame
```

## Sharing a template

`coverbeat share <id> --json` checks it, writes exactly what would become public to `<workspace>/share/<id>/` (the JSON and a picture on a made-up
song and cover) and says in `do_next` how to go on; `--submit` opens the pull request with the person's own `gh` login. It covers templates that are
a JSON file only. Templates with shaders or Python go by hand: see CONTRIBUTING.md in the repository.

After a full render with a template of their own, `coverbeat render` asks once (`ask_person`). "Don't ask again" is
`coverbeat share --never`; it is kept in `~/.coverbeat/settings.json`, so it outlives updates of this skill. Never edit the skill for it.
