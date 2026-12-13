#version 330
// Vinyl: the artwork is the record sleeve, and the record slides half out of it, spinning. The label in the middle of
// the record is the artwork again, turning with it. The grooves are a spectrum: bass near the label, treble at the rim,
// each ring glowing with its loudness. A fixed light makes the classic bow-tie sheen across the grooves; kicks brighten
// it. Each drop gives the record a DJ backspin, pushes it a little further out of the sleeve and sends a ring of light
// across the room. Behind it, the artwork's own colours, blurred, under a soft studio light with floating dust.
// Everything is a function of time and the detected events, so a preview matches the full video.
in vec2 uv;
out vec4 frag;
uniform sampler2D cover_tex;
uniform sampler2D spectrum_tex;
uniform vec2 resolution;
uniform vec2 cover_center;
uniform float cover_size;
uniform vec3 c0;
uniform vec3 c1;
uniform vec3 c2;
uniform vec3 background;
uniform float time;
uniform float bass;
uniform float energy;
uniform float build;
uniform float countdown;
uniform float drop_age;
uniform float drop_index;
uniform float bass_env;
uniform float kick_age[8];
uniform float kick_str[8];
// settings from the template's "vinyl" block
uniform float rpm;            // turns per minute (33.3 is a real LP)
uniform float disc_out;       // how far the record's centre sits from the sleeve's centre, in sleeve widths
uniform float drop_slide;     // extra slide on a drop, in sleeve widths
uniform float backspin;       // turns taken back on each drop
uniform float sheen;          // strength of the light across the grooves
uniform float groove_glow;    // how brightly the spectrum lights the grooves
uniform float label_size;     // label radius, as a part of the record's radius
uniform float halo;           // coloured light behind the record, with the bass
uniform float ring;           // the ring of light a drop sends out
uniform float dust;           // floating dust in the light
uniform float brightness;     // background
uniform float blur_lod;       // how blurred the background artwork is
uniform float corner;         // sleeve corner radius
uniform float shadow;
uniform float grain;

const float TAU = 6.28318530718;
float aspect;
vec3 lin(vec3 c) { return pow(max(c, vec3(0)), vec3(2.2)); }
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float boxSDF(vec2 p, vec2 b, float r) { vec2 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; }
float band(float x) { return texture(spectrum_tex, vec2(clamp(x, 0.0, 1.0), .5)).r; }
mat2 rot(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }

// The record's turn so far. Stateless: a backspin is a smooth step back that ends where the next one starts.
float turn() {
    float a = time * rpm / 60.0;
    if (drop_index >= 0.0) {
        float s = 1.0 - exp(-drop_age * 5.0);                        // 0 at the drop, 1 soon after
        float wiggle = .06 * sin(drop_age * 38.0) * exp(-drop_age * 7.0) * (1.0 - exp(-drop_age * 40.0));
        a -= backspin * (drop_index + s) - wiggle;
    }
    return a * TAU;
}

void main() {
    aspect = resolution.x / resolution.y;
    vec2 p = (uv - .5) * vec2(aspect, 1);
    float kick0 = kick_age[0] < 1.0 ? exp(-kick_age[0] * 7.0) * kick_str[0] : 0.0;
    float b2 = build * build * step(countdown, 8.0);
    float pop = drop_age < 8.0 ? exp(-drop_age * .9) * (1.0 - exp(-drop_age * 14.0)) : 0.0;

    // --- room: the artwork's colours, blurred and slowly drifting, under a soft light from the upper left
    vec2 drift = vec2(.04 * sin(time * .07), .03 * cos(time * .05));
    vec3 room = lin(textureLod(cover_tex, vec2(.5 + p.x * .35 + drift.x, .5 - p.y * .45 + drift.y), blur_lod).rgb);
    room = mix(room, lin(textureLod(cover_tex, vec2(.5 - p.y * .3 - drift.y, .5 + p.x * .3 + drift.x), blur_lod + .8).rgb), .4);
    float light = exp(-pow(length((p - vec2(-.35 * aspect, .55)) / vec2(1.1, .9)), 2.0));
    vec3 col = room * brightness * (.45 + .9 * light) + lin(background);
    col *= 1.0 + .25 * pop;

    // sleeve and record placement
    vec2 cc = vec2((cover_center.x - .5) * aspect, .5 - cover_center.y);
    float halfSize = cover_size * .5 * (1.0 + .005 * kick0);
    float R = halfSize * .96;
    vec2 dc = cc + vec2(2.0 * halfSize * (disc_out + drop_slide * pop), 0.0);

    // coloured halo behind the record, with the bass; a drop sends a ring of light out from it
    float dr = length(p - dc);
    vec3 tint = lin(mix(c0, c1, .5 + .5 * sin(time * .2)));
    col += tint * halo * (.35 + .9 * bass_env + .6 * kick0) * exp(-pow(max(dr - R, 0.0) / (R * .55), 1.5)) * .35;
    if (drop_age < 4.0) {
        float front = R + drop_age * 1.1;
        col += lin(c1) * ring * exp(-pow((dr - front) / .02, 2.0)) * exp(-drop_age * 1.6);
        col += lin(c0) * ring * .25 * exp(-pow((dr - front * .85) / .035, 2.0)) * exp(-drop_age * 2.6);
    }

    // shadows of the record and the sleeve
    col *= 1.0 - shadow * .8 * exp(-max(dr - R, 0.0) * 18.0) * smoothstep(R * 1.4, R, dr) * step(R, dr);
    vec2 local = p - cc;
    float sd = boxSDF(local, vec2(halfSize), corner);
    float sh = boxSDF(local - vec2(.01, -.02), vec2(halfSize), corner + .03);

    // --- the record
    if (dr < R + .003) {
        float rho = dr / R;
        vec2 q = rot(turn()) * (p - dc);
        float ang = atan(q.y, q.x);
        float still = atan((p - dc).y, (p - dc).x);
        float edge = 1.0 - smoothstep(R - .0015, R + .0015, dr);
        vec3 disc = vec3(.012, .012, .016);
        float lab = label_size;
        if (rho > lab + .015) {
            // grooves: fine rings, a few smooth gaps between tracks, a raised rim
            float grooves = .5 + .5 * sin(rho * 900.0);
            float gaps = 0.0;
            for (int i = 1; i < 5; i++) gaps += exp(-pow((rho - mix(lab + .07, .93, float(i) / 5.0)) / .004, 2.0));
            float rim = smoothstep(.955, .975, rho);
            // bow-tie sheen from a fixed light: brightest across the line to the light, sparkling with the grooves
            float bow = pow(abs(cos(still - .8)), 16.0) + .35 * pow(abs(cos(still - .8)), 3.0);
            float glint = bow * sheen * (.35 + .65 * grooves) * (1.0 - .7 * gaps) * (1.0 + 1.2 * kick0 + .8 * b2 + 1.5 * pop);
            vec3 sheenColour = mix(vec3(1.0), lin(mix(c0, c2, smoothstep(lab, 1.0, rho))), .45);
            disc += sheenColour * glint * .22 * (1.0 - rim);
            // dust and hairlines that turn with the record, so the turning can be seen
            disc += vec3(.05) * smoothstep(.985, 1.0, hash(floor(vec2(ang * 140.0, rho * 260.0)))) * (1.0 - rim);
            disc += vec3(.018) * smoothstep(.7, 1.0, noise(vec2(ang * 3.0, rho * 40.0))) * (1.0 - rim);
            // the spectrum in the grooves: bass inside, treble at the rim
            float u = clamp((rho - lab - .02) / (.94 - lab - .02), 0.0, 1.0);
            float level = pow(band(u * .85), 1.6);
            vec3 glow = lin(mix(c0, c1, u));
            disc += glow * groove_glow * level * (.55 + .45 * grooves) * (1.0 - gaps) * (1.0 - rim) * (.8 + .6 * pop);
            disc += vec3(.06) * rim * (.4 + .6 * bow);
        } else if (rho > .028) {
            // the label: the artwork, turning; a thin ring where it meets the vinyl
            vec2 luv = q / (R * lab) * .5 + .5;
            vec3 art = lin(texture(cover_tex, vec2(luv.x, 1.0 - luv.y)).rgb);
            disc = art * (.9 + .1 * energy);
            disc *= 1.0 - .35 * smoothstep(lab - .03, lab, rho);
            disc += vec3(.05) * exp(-pow((rho - lab - .008) / .004, 2.0));
        } else {
            disc = vec3(.005);                                    // spindle hole
        }
        col = mix(col, disc, edge);
    }

    // --- the sleeve: the artwork itself, never cropped
    col *= 1.0 - shadow * exp(-max(sh, 0.0) * 26.0) * step(0.0, sd);
    if (sd < .002) {
        vec2 cuv = local / (halfSize * 2.0) + .5;
        vec3 art = lin(texture(cover_tex, vec2(cuv.x, 1.0 - cuv.y)).rgb);
        // card edge catching the light, and the opening on the record's side a touch darker
        float rim = exp(-pow((-sd) / .003, 2.0));
        art += vec3(.05) * rim * (.5 + .5 * light);
        art *= 1.0 - .12 * smoothstep(.97, 1.0, cuv.x);
        float sweep = drop_age < 3.0 ? exp(-pow((dot(cuv, vec2(.7, .5)) - drop_age * .9 + .2) / .07, 2.0)) * exp(-drop_age * 1.2) * .14 : 0.0;
        col = mix(col, art + sweep, 1.0 - smoothstep(-.0015, .0015, sd));
    }

    // dust drifting through the light, brighter on kicks
    if (dust > 0.0) {
        for (int i = 0; i < 3; i++) {
            float s = 14.0 + float(i) * 9.0;
            vec2 g = p * s + vec2(time * (.15 + .05 * float(i)), -time * (.1 + .04 * float(i)));
            vec2 id = floor(g), f = fract(g) - .5;
            float h = hash(id + float(i) * 7.1);
            vec2 o = vec2(hash(id + 3.3), hash(id + 5.9)) - .5;
            float d = length(f - o * .7);
            col += vec3(1.0, .95, .85) * dust * step(.95, h) * exp(-d * d * 1400.0) * light * light * (.6 + .8 * kick0);
        }
    }
    float v = 1.0 - .3 * pow(length(p / vec2(aspect * .65, .8)), 2.0);
    col *= max(.45, v);
    col += (hash(uv * resolution + fract(time * 7.3)) - .5) * grain;
    frag = vec4(max(col, vec3(0)), 1);
}
