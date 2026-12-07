#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D scene_tex;
uniform sampler2D bloom_tex;
uniform sampler2D velocity_tex;
uniform sampler2D text_tex;
uniform vec2 resolution;
uniform vec2 fluid_size;
uniform vec4 camera_now;
uniform vec4 camera_before;
uniform float blur_strength;
uniform float shutter;
uniform float bloom_strength;
uniform float chromatic;
uniform float lyrics_shake;
uniform float hit;
uniform float frame_dt;

mat2 rotate(float a) { return mat2(cos(a),-sin(a),sin(a),cos(a)); }
vec2 cameraUV(vec2 p,vec4 c) {
    float aspect=resolution.x/resolution.y;
    vec2 q=(p-.5)*vec2(aspect,1);
    q=rotate(c.z)*(q/(1.0+c.w));
    return q/vec2(aspect,1)+.5+c.xy;
}
vec3 aces(vec3 x) { return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.0,1.0); }
void main() {
    // Flip the final target so framebuffer readback is already top-to-bottom RGB.
    vec2 p=vec2(uv.x,1.0-uv.y);
    vec3 col=vec3(0);
    vec2 flow=texture(velocity_tex,p).xy/fluid_size*frame_dt;
    vec4 delta=camera_now-camera_before;
    for (int i=0;i<8;i++) {
        float k=(float(i)+.5)/8.0-.5;
        vec4 c=camera_now+delta*k*shutter*blur_strength;
        vec2 q=cameraUV(p,c)-flow*k*shutter*blur_strength*.3;
        vec2 shift=vec2(chromatic/resolution.x,0)*hit;
        vec3 rgb;
        rgb.r=texture(scene_tex,q+shift).r;
        rgb.g=texture(scene_tex,q).g;
        rgb.b=texture(scene_tex,q-shift).b;
        col+=rgb+texture(bloom_tex,q).rgb*bloom_strength;
    }
    col=pow(aces(col/8.0),vec3(1.0/2.2));
    vec2 textUV=cameraUV(p,vec4(camera_now.xy*lyrics_shake,0,0));
    vec4 words=texture(text_tex,vec2(textUV.x,1.0-textUV.y));
    col=mix(col,words.rgb,words.a);
    frag=vec4(col,1);
}
