#version 330
// Pop art: flat comic colours, Ben-Day halftone dots and sunburst rays; kicks throw speed lines, vocal accents pop
// comic bursts (shapes only, no lettering), a drop splits the artwork into a Warhol grid of recoloured copies that
// change colour on every kick and then fold back into one. Every copy is the whole artwork, never a crop.
in vec2 uv;
out vec4 frag;
uniform sampler2D cover_tex;
uniform vec2 resolution;
uniform vec2 cover_center;
uniform float cover_size;
uniform vec3 c0;
uniform vec3 c1;
uniform vec3 c2;
uniform vec3 c3;
uniform float time;
uniform float bass;
uniform float energy;
uniform float hit;
uniform float scheme;
uniform float build;
uniform float countdown;
uniform float drop_age;
uniform float drop_index;
uniform float bass_env;
uniform float kick_count;
uniform float kick_age[8];
uniform float kick_str[8];
uniform float chop_age[5];
uniform float chop_str[5];
uniform float chop_seed[5];
// settings from the template's "popart" block
uniform float dots;
uniform float rays;
uniform float speedlines;
uniform float bursts;
uniform float grid_seconds;
uniform float ink;
uniform float panel;
uniform float panel_r;
uniform float panel_g;
uniform float panel_b;

const vec3 INK = vec3(.018, .014, .02);
float aspect;
float h11(float x) { return fract(sin(x * 127.1 + 13.7) * 43758.5453); }
mat2 rot(float a) { return mat2(cos(a), -sin(a), sin(a), cos(a)); }
float boxSDF(vec2 p, vec2 b, float r) { vec2 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; }
vec3 lin(vec3 c) { return pow(max(c, vec3(0)), vec3(2.2)); }
vec3 pal(float i) {
    int k = int(mod(floor(i), 4.0));
    return lin(k == 0 ? c0 : (k == 1 ? c1 : (k == 2 ? c2 : c3)));
}
float aa(float d) { return clamp(.5 - d / max(fwidth(d), 1e-5), 0.0, 1.0); }   // 1 inside (d < 0)

// Ben-Day dots on a rotated grid; radius is a 0..1 fraction of the cell.
float halftone(vec2 p, float cell, float radius) {
    vec2 q = rot(.42) * p / cell;
    vec2 f = fract(q) - .5;
    return aa(length(f) - radius * .5);
}

vec3 comicBurst(vec2 p, vec2 cc, float halfSize, vec3 col) {
    for (int i = 0; i < 5; i++) {
        float a = chop_age[i];
        if (a > .42 || bursts < .5) continue;
        float s = chop_seed[i];
        float ang = -1.25 + h11(s) * 2.5;
        vec2 centre = cc + vec2(cos(ang), sin(ang)) * halfSize * (1.32 + .3 * h11(s + 3.0));
        centre = clamp(centre, vec2(-aspect * .5 + .12, -.36), vec2(aspect * .5 - .12, .36));   // keep the whole burst on screen
        float u = a / .42;
        float pop = u < .18 ? (u / .18) * 1.18 : mix(1.18, 1.0, (u - .18) / .3);
        pop *= 1.0 - smoothstep(.75, 1.0, u);
        float size = (.07 + .05 * h11(s + 7.0)) * (.7 + .5 * chop_str[i]) * pop;
        if (size <= 0.0) continue;
        vec2 d = rot(h11(s + 9.0) * 6.28) * (p - centre);
        float th = atan(d.y, d.x), r = length(d);
        float spikes = 9.0 + floor(h11(s + 5.0) * 4.0);
        float jag = .62 + .38 * pow(abs(cos(th * spikes * .5)), .6) + .06 * sin(th * 23.0 + s);
        float R = size * jag;
        float outer = aa(r - R - ink);          // black outline
        float fill = aa(r - R);
        float core = aa(r - R * .45);
        vec3 tone = mix(pal(scheme + 2.0 + h11(s + 11.0) * 2.0), lin(vec3(1.0, .96, .82)), core * .85);
        col = mix(col, INK, outer);
        col = mix(col, tone, fill);
    }
    return col;
}

void main() {
    aspect = resolution.x / resolution.y;
    vec2 p = (uv - .5) * vec2(aspect, 1);
    vec2 cc = vec2((cover_center.x - .5) * aspect, .5 - cover_center.y);
    float halfSize = cover_size * .5;
    float kick0 = kick_age[0] < 1.0 ? exp(-kick_age[0] * 10.0) * kick_str[0] : 0.0;
    float b2 = build * build * step(countdown, 8.0);

    // --- background: flat colour, sunburst rays and halftone dots
    vec2 q = p - cc;
    float dist = length(q);
    float th = atan(q.y, q.x);
    vec3 base = pal(scheme);
    vec3 alt = mix(base, lin(vec3(1.0, .97, .88)), .28);
    float spin = time * (.04 + .5 * b2);
    float rayMask = step(.5, fract(th / 6.28318 * 18.0 + spin));
    vec3 col = mix(base, alt, rayMask * rays);
    float cell = .021;
    float radius = (.18 + .55 * smoothstep(.25, 1.1, dist) + .22 * bass_env + .25 * kick0 + .35 * b2) * dots;
    col = mix(col, mix(base, INK, .55), halftone(p, cell, clamp(radius, 0.0, .98)) * .9);

    // --- speed lines on strong kicks
    for (int i = 0; i < 3; i++) {
        float a = kick_age[i];
        if (a < .32 && kick_str[i] > .5) {
            float bin = floor(th / 6.28318 * 110.0);
            float on = step(h11(bin + float(i) * 31.0 + floor(kick_age[i] * 0.0)), .32);
            float across = abs(fract(th / 6.28318 * 110.0) - .5);
            float reach = halfSize * (1.35 + .3 * h11(bin + 4.0));
            float line = on * smoothstep(.22, .05, across) * smoothstep(reach, reach + .05, dist);
            col = mix(col, INK, line * (1.0 - a / .32) * speedlines);
        }
    }

    // --- the drop: a white "POW" frame with black rays
    if (drop_age < .14) {
        col = mix(lin(vec3(1.0, .98, .92)), INK, rayMask * .85);
    }

    col = comicBurst(p, cc, halfSize, col);

    // --- caption panel for the lyrics (narration box)
    if (panel > .5) {
        vec2 pc = vec2((.295 - .5) * aspect, .5 - .575);   // around the lyric viewport of the template
        vec2 pp = rot(-.025) * (p - pc);
        vec2 half_ = vec2(.24 * aspect, .3);
        float shadow = boxSDF(pp - vec2(.014, -.014), half_, .004);
        col = mix(col, INK, aa(shadow));
        float border = boxSDF(pp, half_, .004);
        col = mix(col, INK, aa(border));
        col = mix(col, lin(vec3(panel_r, panel_g, panel_b)), aa(border + ink));
    }

    // --- artwork: hard offset shadow, black frame; a Warhol grid after each drop
    float scale = 1.0 + .03 * kick0 + .015 * bass;
    float tilt = -.03 + .012 * sin(time * .6);
    vec2 local = rot(tilt) * q / scale;
    float sd = boxSDF(local, vec2(halfSize), .004);
    col = mix(col, INK, aa(boxSDF(local - vec2(.022, -.022), vec2(halfSize), .004)));
    col = mix(col, INK, aa(sd - ink * 1.4));
    if (sd < 0.0) {
        vec2 cuv = local / cover_size + .5;                        // 0..1 over the artwork
        vec3 art = texture(cover_tex, vec2(cuv.x, 1.0 - cuv.y)).rgb;
        vec3 photo = lin(art);
        float gridOn = drop_age < grid_seconds ? 1.0 - smoothstep(grid_seconds - .3, grid_seconds, drop_age) : 0.0;
        if (gridOn > 0.0) {
            float n = 2.0 + mod(max(drop_index, 0.0), 2.0);       // 2x2, then 3x3 on the next drop
            vec2 g = cuv * n;
            vec2 id = floor(g);
            float index = id.x + id.y * n;
            float appear = clamp((drop_age - index * .03) / .12, 0.0, 1.0);
            appear = 1.0 + 2.2 * pow(appear - 1.0, 3.0) + 1.2 * pow(appear - 1.0, 2.0);   // ease-out with overshoot
            vec2 f = (fract(g) - .5) / max(appear, .001) + .5;
            float inTile = step(0.0, f.x) * step(f.x, 1.0) * step(0.0, f.y) * step(f.y, 1.0);
            float gutter = .035;
            float edge = min(min(f.x, 1.0 - f.x), min(f.y, 1.0 - f.y));
            vec3 small = texture(cover_tex, vec2(f.x, 1.0 - f.y)).rgb;
            float lum = dot(small, vec3(.3, .59, .11));
            float level = floor(lum * 3.0 + .5) / 3.0;               // three-step posterise
            vec3 tone = pal(scheme + index + kick_count);
            vec3 duo = mix(INK, tone, smoothstep(.05, .5, level));
            duo = mix(duo, lin(vec3(1.0, .97, .88)), smoothstep(.7, 1.0, level) * .8);
            duo = mix(duo, INK * 2.0, halftone(p, .012, (1.0 - lum) * .7) * .35);
            vec3 tile = edge < gutter ? INK : duo;
            vec3 gridCol = inTile > .5 ? tile : photo;   // tiles flip over the artwork one by one
            photo = mix(photo, gridCol, gridOn);
        }
        col = mix(col, photo * (.97 + .06 * energy), aa(sd));
    }

    // --- the silent snap before a drop, light paper grain
    if (countdown > 0.0 && countdown < .35) col *= .55 + .45 * smoothstep(0.0, .35, countdown);
    col += (fract(sin(dot(floor(uv * resolution), vec2(12.9898, 78.233))) * 43758.5453) - .5) * .012;
    frag = vec4(max(col, vec3(0)), 1);
}
