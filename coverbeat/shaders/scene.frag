#version 330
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
uniform int mode;

float hash(float x) { return fract(sin(x*127.1+seed*13.7)*43758.5453); }
mat2 rotate(float a) { return mat2(cos(a),-sin(a),sin(a),cos(a)); }
float boxSDF(vec2 p,vec2 b,float r) { vec2 q=abs(p)-b+r; return length(max(q,0.0))+min(max(q.x,q.y),0.0)-r; }
vec3 linearRGB(vec3 c) { return pow(max(c,vec3(0)),vec3(2.2)); }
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
    vec3 col=background;
    // A separately configurable backdrop keeps artwork visible behind the lyrics.
    vec2 bgUV=aspect>1.0?vec2((uv.x-.5)*1.0+.5, (uv.y-.5)/aspect+.5):vec2((uv.x-.5)*aspect+.5,uv.y);
    // Offset uses screen coordinates: positive y moves the artwork down.
    bgUV+=vec2(-background_art_offset.x,background_art_offset.y/aspect);
    vec3 bg=linearRGB(background_art_blur_lod>=0.0?
                     textureLod(cover_tex,vec2(bgUV.x,1.0-bgUV.y),background_art_blur_lod).rgb:
                     texture(cover_tex,vec2(bgUV.x,1.0-bgUV.y)).rgb);
    col+=backdrop_on>.5?backdrop(uv):bg*background_art_opacity;
    col+=primary*0.045*exp(-length(p-vec2(-.25,.1))*2.5);
    vec2 flow=texture(velocity_tex,uv).xy/fluid_size;
    vec3 ink=texture(dye_tex,uv).rgb;
    // Density gradients produce luminous, thread-like edges on the simulated dye.
    vec2 e=1.0/fluid_size;
    float dx=length(texture(dye_tex,uv+vec2(e.x,0)).rgb-texture(dye_tex,uv-vec2(e.x,0)).rgb);
    float dy=length(texture(dye_tex,uv+vec2(0,e.y)).rgb-texture(dye_tex,uv-vec2(0,e.y)).rgb);
    col+=ink*0.72+(dx+dy)*mix(primary,secondary,0.35)*0.9;

    vec2 cc=vec2(cover_center.x,1.0-cover_center.y);
    vec2 cp=(uv-cc)*vec2(aspect,1);
    float scale=1.0+0.016*bass+0.014*hit;
    float tilt=mode==0?0.012*sin(time*.48):0.035*sin(time*.55);
    vec2 local=rotate(tilt)*cp/scale;
    float halfsize=cover_size*.5;
    float sd=boxSDF(local,vec2(halfsize),0.013);
    float glow=exp(-max(sd,0.0)*42.0);
    col+=primary*glow*(0.10+0.23*bass+0.18*hit);
    if (mode!=2 && sd<0.002) {
        vec2 cuv=local/cover_size+0.5;
        vec3 art=linearRGB(texture(cover_tex,vec2(cuv.x,1.0-cuv.y)).rgb);
        float mask=1.0-smoothstep(-0.0015,0.0015,sd);
        col=mix(col,art*(0.94+0.1*energy),mask);
        col+=primary*exp(-abs(sd)*850.0)*0.25;
    }

    if (mode==0) {
        // Elliptical orbit, with real frequency bands distributed around it.
        vec2 orbit=(uv-vec2(.5,.555))*vec2(aspect,.97);
        float r=length(orbit);
        float a=atan(orbit.y,orbit.x);
        // Bass at the bottom, treble at the top, the same on both sides: the bands meet without a seam.
        // (They used to run once round from the left, so the loud bass met the quiet treble there and the ring broke.)
        float band=abs(atan(orbit.x,-orbit.y))/3.14159;
        float frequency=texture(spectrum_tex,vec2(band,.5)).r;
        float rid=.48+.011*sin(a*3.0+time*.45)+frequency*.028;
        float ring=exp(-abs(r-rid)*260.0)*(.1+.32*frequency);
        col+=primary*ring;
        col+=secondary*exp(-abs(r-(rid+.065))*190.0)*.055;
    } else if (mode==1) {
        // Diagonal pulse wave passes through the background on each drum attack.
        float wave=abs(p.x+.27*p.y-(aspect>1.0?.47:.16)*sin(time*.29));
        col+=primary*exp(-wave*60.0)*hit*.3;
        col=spectrumOver(col);
    } else {
        float radial=length(p);
        float angle=atan(p.y,p.x);
        float rays=pow(.5+.5*sin(angle*28.0+seed),48.0);
        float travel=fract(radial*.55-time*.17);
        float pulse=exp(-abs(travel-.45)*65.0);
        col+=mix(primary,secondary,.55)*rays*smoothstep(.16,.85,radial)*(.018+.024*hit);
        col+=secondary*pulse*.025*smoothstep(.22,.55,radial);
    }
    // Deterministic particles, advected locally by the simulated velocity.
    for (int i=0;i<56;i++) {
        float fi=float(i);
        float life=fract(time*(.055+.025*hash(fi+9.0))+hash(fi+3.0));
        vec2 q;
        if (mode==0) {
            float a=hash(fi)*6.28318+time*(.035+.065*hash(fi+6.0));
            float r=.39+life*.43;
            q=vec2(cos(a)*r,sin(a)*r*.74)+vec2(0,.08);
        } else if (mode==1) {
            q=vec2((hash(fi)-.5)*(aspect>1.0?1.85:aspect*1.1),(hash(fi+1.0)-.5)+life*.25);
        } else {
            float depth=mix(6.5,.6,life);
            q=vec2((hash(fi)-.5)*1.9,(hash(fi+1.0)-.5)*1.25)/depth*2.0;
        }
        q+=flow*.035;
        float dist=length(p-q);
        float spark=exp(-dist*dist/((.000008+.00003*hash(fi+5.0))*(aspect>1.0?1.0:.35)));
        if (mode==2) {
            vec2 direction=normalize(q+vec2(.00001));
            vec2 offset=p-q;
            float along=dot(offset,direction), across=dot(offset,vec2(-direction.y,direction.x));
            spark=exp(-across*across/.000006-along*along/(.00001+.0025*pow(life,6.0)));
        }
        float fade=sin(life*3.14159);
        col+=mix(primary,secondary,hash(fi+2.0))*spark*fade*particles*(.5+energy);
    }
    float vignette=1.0-.24*pow(length(p/vec2(aspect*.68,.8)),2.0);
    col*=max(.42,vignette);
    frag=vec4(max(col,vec3(0)),1);
}
