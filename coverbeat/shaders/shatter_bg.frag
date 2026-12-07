#version 330
// Backdrop for the shattering artwork: the light that lives behind the mosaic shows through its seams,
// floods out when it blows apart, and the tiles (rendered separately with depth) are composited on top.
in vec2 uv;
out vec4 frag;
uniform sampler2D tile_tex;
uniform sampler2D cover_tex;
uniform sampler2D spectrum_tex;
uniform vec2 resolution;
uniform vec2 cc;
uniform float cover_size;
uniform vec3 primary;
uniform vec3 secondary;
uniform vec3 background;
uniform float time;
uniform float bass;
uniform float energy;
uniform float kick_env;
uniform float build_k;
uniform float drop_age;
uniform float drop_seed;
uniform float backdrop;
uniform float seed;
uniform sampler2D backdrop_tex;      // the user's own background image, already fitted to the frame
uniform float backdrop_on;
uniform float backdrop_brightness;
uniform vec4 lyric_rect;             // x, y (from the top), width, height
uniform float lyric_shade;
uniform float kick_ages[8];
uniform float kick_strs[8];
uniform float wall;

float hash(float x) { return fract(sin(x*127.1+seed*13.7)*43758.5453); }
float boxSDF(vec2 p,vec2 b,float r) { vec2 q=abs(p)-b+r; return length(max(q,0.0))+min(max(q.x,q.y),0.0)-r; }
vec3 linearRGB(vec3 c) { return pow(max(c,vec3(0)),vec3(2.2)); }

vec3 userBackdrop(vec2 at) {
    vec3 c=linearRGB(texture(backdrop_tex,vec2(at.x,1.0-at.y)).rgb)*backdrop_brightness;
    vec2 d=abs(vec2(at.x,1.0-at.y)-lyric_rect.xy-lyric_rect.zw*.5)-lyric_rect.zw*.5;
    return c*(1.0-lyric_shade*smoothstep(.10,-.06,max(d.x,d.y)));   // darker under the lyrics
}
void main() {
    float aspect=resolution.x/resolution.y;
    vec2 p=(uv-.5)*vec2(aspect,1);
    vec3 col=background;
    vec2 bgUV=vec2(uv.x,(uv.y-.5)/aspect+.5);
    col+=backdrop_on>.5?userBackdrop(uv):linearRGB(textureLod(cover_tex,vec2(bgUV.x,1.0-bgUV.y),5.0).rgb)*backdrop;
    col+=primary*.05*exp(-length(p-vec2(-.25,.1))*2.5);

    float dropEnv=drop_age<6.0?exp(-drop_age*1.6):0.0;
    vec2 q=p-cc;
    float sd=boxSDF(q,vec2(cover_size*.5),.01);

    // Glass-brick wall: kick ripples leave the artwork and light the bricks they pass.
    float cell=1.0/13.0;
    vec2 gid=floor(p/cell);
    vec2 local=fract(p/cell)-.5;
    vec2 centre=(gid+.5)*cell;
    float cd=max(boxSDF(centre-cc,vec2(cover_size*.5),.01),0.0);
    float rnd=fract(sin(dot(gid,vec2(12.9898,78.233)))*43758.5453);
    float lit=0.0;
    for (int i=0;i<8;i++) {
        float a=kick_ages[i];
        if (a<1.0&&kick_strs[i]>.55) lit+=exp(-pow((cd-a*1.4)/.05,2.0))*kick_strs[i]*exp(-a*2.4)*exp(-cd*1.3)*.75;
    }
    lit+=step(1.0-.28*build_k*build_k,fract(rnd*7.13+floor(time*14.0)*.618))*build_k*build_k*.9;
    lit+=exp(-pow((cd-drop_age*1.9)/.16,2.0))*(drop_age<3.0?exp(-drop_age*.9):0.0)*2.2;
    float bevel=smoothstep(.40,.47,max(abs(local.x),abs(local.y)));
    float lyricZone=smoothstep(.56,.48,uv.x)*smoothstep(.20,.30,uv.y)*smoothstep(.92,.82,uv.y);
    float wallGain=wall*(1.0-.85*lyricZone)*smoothstep(0.0,.03,sd);
    vec3 brick=mix(primary,secondary,rnd);
    col+=brick*lit*(1.0-bevel*.6)*(.3+.4*rnd)*wallGain;
    col+=mix(primary,secondary,.5)*bevel*(.018+.25*lit)*wallGain;
    // The core light behind the mosaic.
    float core=sd<0.0?.32:.32*exp(-sd*14.0);
    vec3 light=mix(primary,secondary,.5+.5*sin(time*.7+q.x*4.0));
    col+=light*core*(.35+1.4*kick_env+2.0*build_k*build_k+1.3*dropEnv+.3*bass);
    // Rays burst out when the mosaic opens.
    float th=atan(q.y,q.x);
    float rays=pow(.5+.5*sin(th*22.0+drop_seed*2.0),12.0);
    col+=mix(primary,secondary,.3)*rays*exp(-max(sd,0.0)*2.2)*(dropEnv*.7+build_k*build_k*.3);
    // Spectrum line, as in the neon templates.
    float band=texture(spectrum_tex,vec2(uv.x,.5)).r;
    col+=mix(primary,secondary,uv.x)*exp(-abs(uv.y-.105-band*.047)*700.0)*.35;
    // Embers.
    for (int i=0;i<44;i++) {
        float fi=float(i);
        float life=fract(time*(.06+.03*hash(fi+9.0))+hash(fi+3.0));
        vec2 e=vec2((hash(fi)-.5)*1.85,(hash(fi+1.0)-.5)+life*.3);
        float d=length(p-e);
        col+=mix(primary,secondary,hash(fi+2.0))*exp(-d*d/(.00001+.00003*hash(fi+5.0)))*sin(life*3.14159)*(.5+energy+dropEnv);
    }
    float vignette=1.0-.26*pow(length(p/vec2(aspect*.68,.8)),2.0);
    col*=max(.42,vignette);
    vec4 tiles=texture(tile_tex,uv);
    col=mix(col,tiles.rgb,tiles.a);
    frag=vec4(max(col,vec3(0)),1);
}
