#version 330
// Neon marble: colours taken from the artwork, marbled, and physically stirred by the fluid. dye_tex holds where each
// point's paint came from (rg) and how hot it is (b); glowing veins light up as each kick's wave passes through them.
in vec2 uv;
out vec4 frag;
uniform sampler2D dye_tex;
uniform sampler2D velocity_tex;
uniform sampler2D cover_tex;
uniform sampler2D backdrop_tex;
uniform sampler2D spectrum_tex;
uniform vec2 resolution;
uniform vec2 fluid_size;
uniform vec2 cover_center;
uniform float cover_size;
uniform vec3 primary;
uniform vec3 secondary;
uniform vec3 background;
uniform float time;
uniform float bass;
uniform float energy;
uniform float hit;
uniform float particles;
uniform float seed;
uniform float backdrop_on;
uniform vec4 lyric_rect;             // x, y (from the top), width, height
uniform float lyric_shade;
uniform float spectrum_y;
// the state of the music
uniform float clock;
uniform float kick_age[6];
uniform float kick_str[6];
uniform float drop_age;
uniform float bass_env;
uniform float build;
uniform float countdown;
// the template's "marble" block
uniform float scale;                 // size of the pattern: higher = smaller folds
uniform float fold;                  // how strongly it is marbled before the music touches it
uniform float sharpness;             // 0 soft clouds .. 1 the artwork's own detail
uniform float saturation;
uniform float brightness;
uniform float veins;
uniform float gloss;
uniform float wave;                  // how brightly a kick lights the veins
uniform float tint;                  // 0 the artwork's colours .. 1 the chosen colours
uniform float depth;                 // dark valleys between the colours
uniform float accent;                // the second colour glowing in the valleys
uniform float stir;                  // how far the fluid carries the paint
uniform vec3 inks[8];
uniform float ink_count;

float aspect;
vec3 lin(vec3 c) { return pow(max(c,vec3(0)),vec3(2.2)); }
float rnd(float x) { return fract(sin(x*127.1+seed*13.7)*43758.5453); }
float hash(vec2 p) { return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
float noise(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*f*(f*(f*6.0-15.0)+10.0);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);
}
float fbm(vec2 p) {
    float v=0.0, a=.5;
    for (int i=0;i<4;i++) { v+=a*noise(p); p=mat2(1.6,1.2,-1.2,1.6)*p+vec2(1.7,9.2); a*=.5; }
    return v/.9375;
}
mat2 rotate(float a) { return mat2(cos(a),-sin(a),sin(a),cos(a)); }
float boxSDF(vec2 p,vec2 b,float r) { vec2 q=abs(p)-b+r; return length(max(q,0.0))+min(max(q.x,q.y),0.0)-r; }
vec3 source(vec2 at,float lod) {
    at=abs(fract(at*.5+.5)*2.0-1.0);               // mirrored, so no edge ever shows
    vec2 t=vec2(at.x,1.0-at.y);
    return backdrop_on>.5?textureLod(backdrop_tex,t,lod).rgb:textureLod(cover_tex,t,lod).rgb;
}
vec3 inkAt(float x) {
    float n=max(ink_count,1.0), f=mod(x,n);
    int i=int(f), j=int(mod(float(i)+1.0,n));
    return mix(inks[i],inks[j],smoothstep(.25,.75,fract(f)));
}

#include "spectrum.glsl"

void main() {
    spectrumBegin();
    aspect=resolution.x/resolution.y;
    vec2 p=(uv-.5)*vec2(aspect,1);
    // Smoothed a little: the simulation grid is coarser than the picture.
    vec3 state=texture(dye_tex,uv).rgb*.16;
    for (int i=0;i<12;i++) {
        float turn=float(i)*2.39996, far=sqrt((float(i)+.5)/12.0);
        state+=texture(dye_tex,uv+vec2(cos(turn),sin(turn))*far*4.0/fluid_size).rgb*.07;
    }
    vec2 carried=state.rg*vec2(aspect,1);
    vec2 q=p+carried*stir/(1.0+2.2*length(carried));      // gentle limit, or long pulls would smear into stripes

    // --- the paint, at the place the fluid brought it from
    vec2 w=q*scale;
    float t=clock;
    vec2 a=vec2(fbm(w+vec2(0,t*.11)),fbm(w+vec2(5.2,1.3)-vec2(t*.09,0)));
    vec2 b=vec2(fbm(w+fold*a+vec2(1.7,9.2)+t*.05),fbm(w+fold*a+vec2(8.3,2.8)-t*.06));
    float lod=mix(7.0,3.5,clamp(sharpness,0.0,1.0));
    vec3 c=source(.5+(b-.5)*1.9,lod);
    c=mix(c,source(.5+(a-.5)*1.7,lod+.5),smoothstep(.35,.65,fbm(w*.6+t*.03+3.0)));
    float lum=dot(c,vec3(.299,.587,.114));
    vec3 chosen=inkAt((b.x*1.3+a.y*.9)*(ink_count+1.0)+t*.04);
    c=mix(c,chosen*(.14+.95*lum),tint);
    c=clamp(mix(vec3(dot(c,vec3(.299,.587,.114))),c,saturation),0.0,1.4);
    // Neon lives on dark: white and grey parts of the artwork become shadow instead of glare.
    float top=max(c.r,max(c.g,c.b)), vivid=(top-min(c.r,min(c.g,c.b)))/max(top,.05);
    c*=mix(.20,1.0,smoothstep(.12,.50,vivid));
    // Valleys: a cover of one colour still gets light and dark, with the palette's second colour glowing below.
    float high=smoothstep(.40,.60,b.y*.6+a.x*.4+.06*sin(t*.4));
    vec3 below=mix(secondary,chosen,tint)*(.5+.5*noise(w*2.3+t*.2))*accent;
    c=mix(c*(1.0-depth)+below*(.35+.65*(1.0-high)),c,high);

    // --- music on the paint: lit by the groove, a wave of light from each kick, heat where jets hit
    vec2 cc=vec2((cover_center.x-.5)*aspect,cover_center.y*-1.0+.5);
    float away=max(boxSDF(p-cc,vec2(cover_size*.5),.013),0.0);
    float ring=0.0;
    for (int i=0;i<6;i++) {
        float age=kick_age[i];
        if (age<.9) ring+=exp(-pow((away-age*1.15)/.07,2.0))*kick_str[i]*exp(-age*2.6);
    }
    if (drop_age<1.5) ring+=exp(-pow((away-drop_age*1.4)/.13,2.0))*exp(-drop_age*1.3)*1.6;
    float tension=build*build*step(countdown,8.0);
    float lift=drop_age<4.0?exp(-drop_age*1.2):0.0;
    vec3 paint=lin(c);
    vec3 hue=c/max(max(c.r,max(c.g,c.b)),.08);
    vec3 neon=lin(mix(vec3(dot(hue,vec3(.333))),hue,1.6));
    vec3 col=background+paint*brightness*(.42+.55*bass_env+.35*hit+.5*lift);
    col+=paint*ring*.9*wave;
    float ridge=abs(b.x-b.y+.5*(a.x-.5));
    float vein=exp(-ridge*95.0)+.5*exp(-abs(a.x-.5+.35*(b.y-.5))*120.0);
    col+=neon*vein*veins*(.10+.30*bass_env+1.9*ring*wave+.5*tension+.35*lift);
    col+=neon*clamp(state.b,0.0,1.5)*.30;

    // --- wet gloss from the paint's own relief
    // From the pattern, not the picture: an 8-bit image has brightness steps that would sparkle as grain here.
    float relief=.75*b.x+.4*b.y;
    float torn=length(fwidth(q))*min(resolution.x,resolution.y);      // folds are too steep to carry a clean highlight
    vec2 slope=vec2(dFdx(relief),dFdy(relief))*min(resolution.x,resolution.y)*.05;
    vec3 n=normalize(vec3(-slope,1.0));
    vec3 light=normalize(vec3(-.45,.6,.75));
    col+=mix(vec3(1),hue,.4)*pow(max(dot(reflect(-light,n),vec3(0,0,1)),0.0),26.0)*gloss*(.25+.5*energy)*smoothstep(.02,.3,lum)*smoothstep(4.0,1.8,torn);

    // --- darker under the lyrics, and toward the corners
    vec2 d=abs(vec2(uv.x,1.0-uv.y)-lyric_rect.xy-lyric_rect.zw*.5)-lyric_rect.zw*.5;
    col*=1.0-lyric_shade*smoothstep(.14,-.10,max(d.x,d.y));
    col*=max(.35,1.0-.42*pow(length(p/vec2(aspect*.66,.78)),2.0));

    // --- artwork
    vec2 local=rotate(.03*sin(time*.55))*(p-cc)/(1.0+.016*bass+.016*hit);
    float sd=boxSDF(local,vec2(cover_size*.5),.013);
    col*=1.0-.72*exp(-max(sd,0.0)*9.0)*step(0.0,sd);          // a shadow lifts it off the paint
    col+=lin(primary)*exp(-max(sd,0.0)*46.0)*(.10+.3*bass+.4*hit);
    if (sd<.002) {
        vec2 cuv=local/cover_size+.5;
        vec3 art=lin(texture(cover_tex,vec2(cuv.x,1.0-cuv.y)).rgb);
        col=mix(col,art*(.94+.1*energy),1.0-smoothstep(-.0015,.0015,sd));
        col+=lin(primary)*exp(-abs(sd)*850.0)*.3;
    }

    col=spectrumOver(col);
    vec2 flow=texture(velocity_tex,uv).xy/fluid_size;
    for (int i=0;i<40;i++) {
        float fi=float(i), life=fract(time*(.055+.025*rnd(fi+9.0))+rnd(fi+3.0));
        vec2 s=vec2((rnd(fi)-.5)*aspect*1.05,(rnd(fi+1.0)-.5)+life*.25)+flow*.035;
        float r=length(p-s);
        col+=mix(vec3(1),primary,.4)*exp(-r*r/((.000008+.00003*rnd(fi+5.0))*(aspect>1.0?1.0:.35)))*sin(life*3.14159)*particles*(.4+energy);
    }
    col+=(hash(uv*resolution+fract(time*7.3))-.5)*.008;
    frag=vec4(max(col,vec3(0)),1);
}
