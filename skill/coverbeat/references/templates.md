# Choosing and tuning templates

`coverbeat templates --json` lists what is installed (built-ins plus anything in `<workspace>/templates/`).
Every template takes the project's `palette` automatically, so any project can try any template:
`coverbeat sample <project> --template <id>`.

## Which one

| id | Look | Suggest it when |
|---|---|---|
| `neon_pulse` | Artwork right, lyrics left. Event-driven neon fluid: kicks shock it outward from the artwork, build-ups wind a vortex, drops explode and switch colour, quiet parts settle. | Default for songs with a beat. |
| `neon_marble` | Same layout. The whole background is liquid paint in the artwork's own colours, physically stirred by the music: kicks fold it and send a wave of light through glowing veins, build-ups wind it up, drops burst it. | Songs with a beat and a colourful cover; when Neon Pulse leaves too much black. |
| `neon_impact` | Same layout, classic looping fluid jets, punchy camera on beats. | Safe all-rounder; songs without clear drops. |
| `cover_shatter` | Artwork is a 3D tile mosaic: cracks and leaks light on kicks, shakes apart on build-ups, blows apart at drops and flies back; glass-brick wall and shards around it. | Songs with strong drops and an artwork that survives being broken up for ~2 s. |
| `flow_gradient` | Calm and polished: a slowly flowing colour field grown from the artwork itself, artwork left with a soft shadow, big lyrics right with the sung line bright and its neighbours dimmed and softly blurred. Beats breathe, drops lift the light; no flashing or shaking. | Ballads, pop, anything that should feel premium; the safest choice when unsure. |
| `vinyl_spin` | The artwork is a record sleeve; a vinyl record slides half out of it, spinning, the artwork again on its label. The grooves glow as a spectrum under a moving sheen; each drop gives the record a DJ backspin and sends a ring of light out. Big lyrics right. | Pop, ballads, R&B, hip-hop, retro, remakes of old songs; warm and classic, a little livelier than Flow Gradient. |
| `popart` | Flat comic colours, halftone dots, sunburst rays; kicks throw speed lines, vocal accents pop comic bursts; each drop turns the artwork into a Warhol grid (2×2, then 3×3) of recoloured copies that change colour on every kick. Lyrics in comic caption boxes. | Funny, bouncy, absurd songs; covers of any kind (every copy is the whole artwork). |
| `festival_drop` | Main stage: lasers, mirror floor, light threads, bokeh, sparks; drops bring flash, shockwave, confetti, CO2. | EDM, dance, anything that wants maximum energy. |
| `halo_pulse` | Near-black, hairline spectrum halo, gold dust; drops are one crisp ring and a glint. | Elegant but still reactive; slower or emotional songs with a beat. |
| `gold_vortex` | Artwork centred, lyrics below, swirling orbit fluid. | Ballads, warm and calm songs. |
| `camera_rush` | Giant lyric lines fly from far away past the camera; artwork only as a faint backdrop. Render at 60 fps. | Lyric-driven songs, rap, slogans; when words matter more than the art. |
| `instrumental_vortex` | Artwork centred, orbiting fluid, no text. | Instrumentals (no lyric sheet). |

Ask, or infer from the person's words: energetic vs calm, does the song have drops (`coverbeat new` prints the
detected drops; none means drop-driven templates will feel quieter), is the artwork a face (Cover Shatter breaks it up).

## What can be changed

People take the picture they are shown as fixed, so say this when you introduce the templates.

| | Colours | Two to eight colours | Own background picture | Waveform | 9:16 |
|---|---|---|---|---|---|
| `neon_pulse`, `neon_marble`, `neon_impact` | yes | yes | yes | yes | yes |
| `gold_vortex`, `instrumental_vortex` | yes | yes | yes | – | – |
| `cover_shatter`, `camera_rush` | yes | – | yes | – | – |
| `flow_gradient`, `popart`, `festival_drop`, `halo_pulse` | yes | – | – | – | – |
| `vinyl_spin` | yes | – | – | – | yes |

On every template: how strong its effects are (`coverbeat tune <id>` lists what it has: shake, zoom, glow, fluid...),
and lyric size and position where it shows lyrics.

## Vertical video (9:16)

`--aspect 9:16` on any command renders 1080×1920; on `new` the project keeps it. Currently `neon_pulse`, `neon_marble`, `neon_impact` and `vinyl_spin`
(`coverbeat templates` lists the shapes of each). The artwork sits above, lyrics below, and the parts the apps cover
(top bar, right-hand buttons, caption) are left free of text. Output names get `_9x16`, so both shapes can live side by side.
Layout tweaks made with `coverbeat tune <id> layout...=... --aspect 9:16` apply to the vertical version only.

## Colours

`coverbeat new` picks colours from the artwork into `project.json`:

```json
"palette": {"primary": [1.0, 0.68, 0.15], "secondary": [0.2, 0.5, 1.0], "background": [0.03, 0.01, 0.03],
            "accents": [[0.3, 0.56, 1.0], [0.25, 1.0, 0.81]]}
```

Values are RGB 0–1. `primary`/`secondary` are the main light colours, `background` should stay near black, `accents`
are extra colours (Festival lasers cycle through primary, secondary and accents; Neon Pulse switches dye colours at
each drop). Change them when the person asks for a mood ("cold night", "gold and red") or when the auto palette is dull.

More than two ink colours (Neon Pulse, Neon Marble, Neon Impact, the vortex templates):
`coverbeat colors <id> --colors "#ff2a6d,#05d9e8,#ffd319,#9d4edd"` (two to eight), or a preset made for it: `rainbow`,
`candy`, `vaporwave`, `cover_multi` (several hues really found in the cover). `--mix` decides how they appear: `drop` two
at a time, changing at each drop; `kick` changing with every beat; `all` everything at once (default from three colours).

## Background image

`coverbeat background <id> <image>` puts any picture behind Neon Pulse, Neon Marble, Neon Impact, Cover Shatter, Camera Rush and the
vortex templates instead of the enlarged cover (in Neon Marble the picture becomes the paint); the command warns if the current template cannot show it.

- `--fit crop` (default) fills the frame and cuts off the rest; the result's `cropped` says how much. `--fit whole` shows all of the
  picture in its own proportions, surrounded by a blurred, dimmed enlargement of itself (`--edge` 0–1, 0.45: how bright).
  When `cropped` appears, or the picture has people or text near its edges, tell the person and offer `whole`.
- `--position X Y`: which part survives the crop, or where the whole picture sits (`0.5 0.5` middle, `0 0.5` left).

`--brightness` (0–1, 0.35), `--blur` (0–1, 0), `--shade` (0–1, 0.5: darker under the lyrics), `--clear`. Busy picture or hard-to-read lyrics: more blur and shade.

## Stronger or weaker: `coverbeat tune`

The first thing to reach for when someone says "less shaking", "more fluid", "bigger lyrics".
1 = as designed, 0 = off, up to 3. `coverbeat tune <id>` lists the knobs that work on the current template:

`shake` `punch` (zoom) `lyric_shake` `motion_blur` `glow` `color_split` `particles` `flash` `lyric_size`;
fluid as a whole: `fluid_force` `fluid_amount` `fluid_swirl` `fluid_trail`, and `fluid_wall`
(the neon fluids bounce off the edges of the picture; 0 lets them flow out); Neon Pulse in detail: `fluid_kick` `fluid_drop`
`fluid_vocal` `fluid_idle`; Neon Marble: `marble_stir` `marble_veins` `marble_light` as well.

```bash
coverbeat tune <id> shake=0.4 fluid_amount=1.5        # set
coverbeat tune <id> --preview fluid_amount            # one picture at 0, 0.5, 1 and 2, to choose from
coverbeat tune <id> --all                             # every exact setting; change one with pulse.kick_burst=40
coverbeat tune <id> --reset
```

The waveform along the bottom of Neon Pulse, Neon Marble and Neon Impact: `coverbeat tune <id> waveform=silk` (threads of light
that weave apart when it gets loud; the default), `bars` (rounded bars, bass in the middle), `liquid` (a surface that
mirrors the picture above), `line` (a plain spectrum line) or `none`. `--preview waveform` shows them side by side.

Knobs survive a template change. Fluid smearing into stripes: lower `fluid_force`. Motion-sensitive viewers: `shake=0 flash=0`.

## Exact settings: `template_overrides`

Only settings the template knows are accepted; nested objects merge. Never edit the installed package for a tweak. Blocks that belong to a different renderer
are ignored, so overrides survive a template switch.

Common to all:

- `effects`: `shake_pixels` (camera shake on hits), `zoom`, `rotation_degrees`, `motion_blur`, `bloom`,
  `chromatic_pixels`, `particles`, `lyrics_shake`, `shutter`. Lower them for calm songs.
- `layout.lyrics`: `font_size`, `width`, `center`, `viewport`, `align`, `next_line`/`previous_line` (show neighbours),
  `scroll_duration`, `balanced_lines`, `enabled`. `layout.title.enabled: false` hides the song title.
- `layout.cover_center`, `layout.cover_size` (fraction of frame height).

Per renderer:

- **Neon Pulse** `pulse`: `kick_burst`, `jet` (side jets per kick), `drop_burst`, `drop_dye`, `swirl` (build-up
  vortex), `chop_jet` (vocal accents), `ambient`, `quiet_fade` (how fast quiet parts clear). Raise for harder songs,
  lower if the fluid smears into stripes.
- **Neon Marble** `marble` (plus everything in `pulse`, which drives the stirring): rhythm: `kick_step` (how far the paint moves
  on each kick), `drift` and `groove` (movement between kicks; keep both small or the beat stops standing out), `wave` (light per
  kick), `drop_surge`, `stir`. Look: `scale` (higher = finer pattern), `fold`, `sharpness`, `saturation`, `brightness`, `veins`, `gloss`,
  `depth` (dark valleys), `accent`. `tint` 0 uses the artwork's colours, 1 the chosen ones (set by `coverbeat colors`).
- **Cover Shatter** `shatter`: `explode` (0 keeps the artwork whole: only cracks and flips), `out_seconds`,
  `back_seconds`, `grid` (tiles per side), `wall` (glass-brick backdrop, 0 off), `shards` (count, 0 off), `drop_zoom`.
- **Festival Stage / Halo Pulse** `festival`: `colors` (four RGB), gains for `laser`, `floor`, `ribbon`, `spark`,
  `bokeh`, `confetti`, `flash`, `strobe`, `star`, plus `drop_zoom`, `drop_shake`. Strobe stays below ~8 Hz on purpose
  (photosensitivity); do not raise `strobe_gain` far.
- **Flow Gradient** `flow`: `speed` (how fast the colour field drifts), `saturation`, `brightness` (keep it low enough
  for white lyrics), `breath` (beat response), `drop_glow`, `blur_lod` (higher = softer field), `corner`, `shadow`,
  `grain` (prevents banding). `layout.lyrics.neighbor_blur` softens the lines around the sung one.
- **Pop Art** `popart`: `colors` (four RGB; background and grid tones cycle through them), `dots` (halftone strength),
  `rays` (sunburst), `speedlines`, `bursts` (0 off), `grid_seconds` (how long the Warhol grid stays after a drop; 0 off),
  `ink` (outline width), `drop_zoom`, `drop_shake`. Lyric caption boxes: `layout.lyrics.style.box` (`fill`, `border`,
  `border_width`, `radius`, `pad`, `shadow_offset`); text colour `layout.lyrics.style.fill`.
- **Classic** (`neon_impact`, `gold_vortex`, `camera_rush`, `instrumental_vortex`) `fluid`: `force`, `vorticity`, `dye`,
  `dye_decay`, `velocity_decay`.

## Song sections

`project.json` `sections` (start, end, intensity 0–2) scale how hard the visuals hit. They are generated from detected
drops (drops 1.25, the rest 0.75). Edit them when a part should be calmer or louder than the detector judged.
