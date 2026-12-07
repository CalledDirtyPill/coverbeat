#version 330
// Neon pulse scene: the side-impact layout of neon_impact, with the dye rendered as glossy liquid neon
// (surface normals from dye density, specular highlights) and a flow-driven refraction of the backdrop.
in vec2 uv;
out vec4 frag;
uniform sampler2D dye_tex;
uniform sampler2D velocity_tex;
uniform sampler2D cover_tex;
uniform sampler2D spectrum_tex;
uniform vec2 resolution;
uniform vec2 fluid_size;
uniform vec2 cover_center;
uniform float cover_size;
uniform float background_art_opacity;
uniform float background_art_blur_lod;
uniform vec2 background_art_offset;
uniform float multicolor;           // 1: ink edges keep the ink's own colour
uniform float spectrum_y;            // height of the spectrum line
uniform sampler2D backdrop_tex;      // the user's own background image, already fitted to the frame
uniform float backdrop_on;
uniform float backdrop_brightness;
uniform vec4 lyric_rect;             // x, y (from the top), width, height
uniform float lyric_shade;
uniform vec3 primary;
uniform vec3 secondary;
uniform vec3 background;
uniform float time;
uniform float bass;
uniform float energy;
uniform float hit;
uniform float intensity;
uniform float particles;
uniform float seed;

float hash(float x) { return fract(sin(x*127.1+seed*13.7)*43758.5453); }
mat2 rotate(float a) { return mat2(cos(a),-sin(a),sin(a),cos(a)); }
float boxSDF(vec2 p,vec2 b,float r) { vec2 q=abs(p)-b+r; return length(max(q,0.0))+min(max(q.x,q.y),0.0)-r; }
vec3 linearRGB(vec3 c) { return pow(max(c,vec3(0)),vec3(2.2)); }
float density(vec2 p) { vec3 c=texture(dye_tex,p).rgb; return dot(c,vec3(.3,.5,.2)); }

vec3 backdrop(vec2 at) {
    vec3 c=linearRGB(texture(backdrop_tex,vec2(at.x,1.0-at.y)).rgb)*backdrop_brightness;
    vec2 d=abs(vec2(at.x,1.0-at.y)-lyric_rect.xy-lyric_rect.zw*.5)-lyric_rect.zw*.5;
    return c*(1.0-lyric_shade*smoothstep(.10,-.06,max(d.x,d.y)));   // darker under the lyrics
}
#include "spectrum.glsl"

void main() {
    spectrumBegin();
    float aspect=resolution.x/resolution.y;
    vec2 p=(uv-0.5)*vec2(aspect,1);
    vec2 vel=texture(velocity_tex,uv).xy;
    // Fast flow bends what lies behind it.
    vec2 bend=vel/fluid_size*.035;

    vec3 col=background;
    vec2 bgUV=(aspect>1.0?vec2(uv.x,(uv.y-.5)/aspect+.5):vec2((uv.x-.5)*aspect+.5,uv.y))+bend;
    bgUV+=vec2(-background_art_offset.x,background_art_offset.y/aspect);
    vec3 bg=linearRGB(background_art_blur_lod>=0.0?
                      textureLod(cover_tex,vec2(bgUV.x,1.0-bgUV.y),background_art_blur_lod).rgb:
                      texture(cover_tex,vec2(bgUV.x,1.0-bgUV.y)).rgb);
    col+=backdrop_on>.5?backdrop(uv+bend):bg*background_art_opacity;
    col+=primary*0.04*exp(-length(p-vec2(-.25,.1))*2.5);

    // Liquid neon: density as a height field; its gradient gives a normal for a specular sheen.
    vec2 duv=uv+bend*.4;
    vec3 ink=texture(dye_tex,duv).rgb;
    vec2 e=1.5/fluid_size;
    float h=density(duv);
    float hx=density(duv+vec2(e.x,0))-density(duv-vec2(e.x,0));
    float hy=density(duv+vec2(0,e.y))-density(duv-vec2(0,e.y));
    vec3 n=normalize(vec3(-hx*7.0,-hy*7.0,1.0));
    vec3 light=normalize(vec3(-.45,.6,.75));
    vec3 view=vec3(0,0,1);
    float spec=pow(max(dot(reflect(-light,n),view),0.0),28.0);
    float body=smoothstep(.015,.25,h);
    // Saturated cores burn brighter, thin wisps stay translucent.
    col+=ink*.62+ink*ink*.55;
    col+=mix(vec3(1.0),mix(primary,secondary,.5),.35)*spec*body*(.55+.6*energy);
    vec3 hue=ink/max(max(ink.r,max(ink.g,ink.b)),.001);
    col+=(abs(hx)+abs(hy))*mix(mix(primary,secondary,.35),hue,multicolor)*1.1;

    vec2 cc=vec2(cover_center.x,1.0-cover_center.y);
    vec2 cp=(uv-cc)*vec2(aspect,1);
    float scale=1.0+0.016*bass+0.014*hit;
    float tilt=0.03*sin(time*.55);
    vec2 local=rotate(tilt)*cp/scale;
    float halfsize=cover_size*.5;
    float sd=boxSDF(local,vec2(halfsize),0.013);
    float glow=exp(-max(sd,0.0)*42.0);
    col+=primary*glow*(0.10+0.23*bass+0.22*hit);
    if (sd<0.002) {
        vec2 cuv=local/cover_size+0.5;
        vec3 art=linearRGB(texture(cover_tex,vec2(cuv.x,1.0-cuv.y)).rgb);
        float mask=1.0-smoothstep(-0.0015,0.0015,sd);
        col=mix(col,art*(0.94+0.1*energy),mask);
        col+=primary*exp(-abs(sd)*850.0)*0.28;
    }
    // Liquid catching the artwork's rim light.
    col+=mix(primary,secondary,.5)*exp(-max(sd,0.0)*24.0)*body*.25*smoothstep(-.001,.001,sd);   // never over the artwork itself

    col=spectrumOver(col);

    vec2 flow=vel/fluid_size;
    for (int i=0;i<56;i++) {
        float fi=float(i);
        float life=fract(time*(.055+.025*hash(fi+9.0))+hash(fi+3.0));
        vec2 q=vec2((hash(fi)-.5)*(aspect>1.0?1.85:aspect*1.1),(hash(fi+1.0)-.5)+life*.25);
        q+=flow*.035;
        float dist=length(p-q);
        float spark=exp(-dist*dist/((.000008+.00003*hash(fi+5.0))*(aspect>1.0?1.0:.35)));
        col+=mix(primary,secondary,hash(fi+2.0))*spark*sin(life*3.14159)*particles*(.5+energy);
    }
    float vignette=1.0-.24*pow(length(p/vec2(aspect*.68,.8)),2.0);
    col*=max(.42,vignette);
    frag=vec4(max(col,vec3(0)),1);
}
