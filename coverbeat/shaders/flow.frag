#version 330
// Flow gradient: a slow, luminous colour field grown from the artwork itself (the cover, blurred to its colours and
// sampled through a drifting domain warp), the artwork resting on it with a soft shadow. Music moves it gently:
// kicks make it breathe, build-ups quicken and saturate the flow, drops lift the light and let it settle.
in vec2 uv;
out vec4 frag;
uniform sampler2D cover_tex;
uniform vec2 resolution;
uniform vec2 cover_center;
uniform float cover_size;
uniform vec3 c0;
uniform float time;
uniform float bass;
uniform float energy;
uniform float build;
uniform float countdown;
uniform float drop_age;
uniform float bass_env;
uniform float kick_age[8];
uniform float kick_str[8];
// settings from the template's "flow" block
uniform float speed;
uniform float saturation;
uniform float brightness;
uniform float breath;
uniform float drop_glow;
uniform float grain;
uniform float corner;
uniform float shadow;
uniform float blur_lod;

float aspect;
vec3 lin(vec3 c) { return pow(max(c, vec3(0)), vec3(2.2)); }
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) {
    float v = 0.0, a = .5;
    for (int i = 0; i < 3; i++) { v += a * noise(p); p = p * 2.03 + vec2(1.7, 9.2); a *= .5; }
    return v / .875;
}
float boxSDF(vec2 p, vec2 b, float r) { vec2 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; }

vec3 field(vec2 p, float t) {
    // Two-level domain warp: soft folds that never repeat.
    vec2 w = p * .5;
    vec2 q = vec2(fbm(w + vec2(0.0, t * .11)), fbm(w + vec2(5.2, 1.3) - vec2(t * .09, 0.0)));
    vec2 r = vec2(fbm(w + 1.3 * q + vec2(1.7, 9.2) + t * .05), fbm(w + 1.3 * q + vec2(8.3, 2.8) - t * .06));
    vec2 s1 = .5 + (r - .5) * 1.5;
    vec2 s2 = .5 + (q - .5) * 1.4 + vec2(.12 * sin(t * .13), .1 * cos(t * .17));
    vec3 a = textureLod(cover_tex, vec2(s1.x, 1.0 - s1.y), blur_lod).rgb;
    vec3 b = textureLod(cover_tex, vec2(s2.x, 1.0 - s2.y), blur_lod + .7).rgb;
    return mix(a, b, smoothstep(.3, .7, fbm(w * .6 + t * .03)));
}

void main() {
    aspect = resolution.x / resolution.y;
    vec2 p = (uv - .5) * vec2(aspect, 1);
    float kick0 = kick_age[0] < 1.0 ? exp(-kick_age[0] * 6.0) * kick_str[0] : 0.0;
    float b2 = build * build * step(countdown, 8.0);
    float lift = drop_age < 8.0 ? exp(-drop_age * .7) * (1.0 - exp(-drop_age * 12.0)) : 0.0;
    float t = time * speed * (1.0 + .8 * b2) + 3.0 * lift;

    vec3 c = field(p, t);
    float grey = dot(c, vec3(.299, .587, .114));
    c = mix(vec3(grey), c, saturation * (1.0 + .25 * b2));
    c = clamp(c, 0.0, 1.0);
    vec3 col = lin(c) * brightness * (1.0 + breath * (kick0 * .9 + bass_env * .3) + drop_glow * lift);
    // A whisper of the palette keeps very grey covers from going flat.
    col += lin(c0) * .02 * (1.0 - smoothstep(.15, .5, grey));
    // Soft, wide vignette so the lyric side stays readable.
    float v = 1.0 - .35 * pow(length(p / vec2(aspect * .62, .75)), 2.0);
    col *= max(.5, v);

    // Artwork with rounded corners and a soft drop shadow; it floats a little.
    vec2 cc = vec2((cover_center.x - .5) * aspect, .5 - cover_center.y) + vec2(0.0, .006 * sin(time * .5));
    float halfSize = cover_size * .5 * (1.0 + .006 * bass + .008 * kick0);
    vec2 local = p - cc;
    float sd = boxSDF(local, vec2(halfSize), corner);
    float sh = boxSDF(local - vec2(0.0, -.018), vec2(halfSize), corner + .04);
    col *= 1.0 - shadow * exp(-max(sh, 0.0) * 22.0) * step(0.0, sd);
    if (sd < .002) {
        vec2 cuv = local / (halfSize * 2.0) + .5;
        vec3 art = lin(texture(cover_tex, vec2(cuv.x, 1.0 - cuv.y)).rgb);
        float edge = 1.0 - smoothstep(-.0015, .0015, sd);
        // A faint sheen that drifts across the artwork on drops.
        float sweep = drop_age < 3.0 ? exp(-pow((dot(cuv, vec2(.7, .5)) - drop_age * .8 + .2) / .08, 2.0)) * exp(-drop_age) * .12 : 0.0;
        col = mix(col, art * (1.0 + .03 * energy) + sweep, edge);
    }
    // Fine grain: keeps wide gradients from banding in 8-bit video.
    col += (hash(uv * resolution + fract(time * 7.3)) - .5) * grain;
    frag = vec4(max(col, vec3(0)), 1);
}
