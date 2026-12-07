#version 330
// Restrained halo: hairline spectrum ring, warm dust, light shafts; drops are crisp rings and a glint across the art.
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
uniform vec3 c3;
uniform vec3 background;
uniform float time;
uniform float bass;
uniform float energy;
uniform float hit;
uniform float build;
uniform float countdown;
uniform float drop_age;
uniform float drop_seed;
uniform float trill;
uniform float bass_env;
uniform float kick_age[8];
uniform float kick_str[8];
uniform float chop_age[5];
uniform float chop_str[5];
uniform float chop_seed[5];
uniform float laser_gain;
uniform float ribbon_gain;
uniform float spark_gain;
uniform float bokeh_gain;
uniform float flash_gain;
uniform float star_gain;

float aspect;
float h11(float x) { return fract(sin(x*127.1+13.7)*43758.5453); }
float h21(vec2 p) { return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
mat2 rot(float a) { return mat2(cos(a),-sin(a),sin(a),cos(a)); }
float boxSDF(vec2 p,vec2 b,float r) { vec2 q=abs(p)-b+r; return length(max(q,0.0))+min(max(q.x,q.y),0.0)-r; }
vec3 linearRGB(vec3 c) { return pow(max(c,vec3(0)),vec3(2.2)); }
float band(float x) { return texture(spectrum_tex,vec2(clamp(x,0.0,1.0),.5)).r; }

const float PI=3.14159265;
const float TAU=6.2831853;

// Fine tick ring: spectrum drawn as hairlines radiating from a circle around the artwork.
vec3 ring(vec2 q,float r,float th,float radius,float dropEnv) {
    float N=120.0;
    float a=th+time*.04;
    float idx=a/TAU*N;
    float across=(fract(idx)-.5)*(TAU*max(r,.05)/N);
    float cellId=floor(idx);
    float v=band(abs(mod(a/TAU+.5,1.0)*2.0-1.0)*.88);
    float len=.010+v*(.085+.06*bass_env)+dropEnv*.05;
    float outer=smoothstep(.0007,.0,r-radius-len)*smoothstep(-.0007,.0,r-radius);
    float inner=smoothstep(.0007,.0,radius-r-len*.28)*smoothstep(-.0007,.0,radius-r);
    float tick=exp(-across*across/.0000011)*(outer+inner*.7);
    float base=exp(-pow((r-radius)/.0011,2.0))*.45;
    vec3 tint=mix(c2,c0,clamp(v*1.4,0.0,1.0));
    // The ring yields to the lyrics on the left.
    float side=smoothstep(.50,.60,uv.x);
    return (tint*tick*(.55+.9*v)+c2*base)*side*ribbon_gain;
}

vec3 dust(vec2 p,vec2 cc,float dropEnv) {
    vec3 acc=vec3(0);
    float pull=build*build;
    for (int i=0;i<72;i++) {
        float fi=float(i);
        float h1=h11(fi+11.0),h2=h11(fi+57.0),h3=h11(fi+93.0);
        vec2 pos=vec2((h1-.5)*aspect*1.15,(fract(h2+time*(.006+.014*h3))-.5)*1.1);
        pos.x+=sin(time*.25+h3*8.0)*.03;
        vec2 away=pos-cc;
        float dist=max(length(away),.001);
        pos+=normalize(away)*(.16*exp(-drop_age*2.2)*(1.0-exp(-drop_age*18.0))*(.5+h3)-.10*pull*(.4+h1));
        float size=.0012+.0030*h3;
        float tw=.55+.45*sin(time*(.8+h2*2.5)+fi);
        float d=length(p-pos);
        float glow=exp(-d*d/(size*size*2.0))+exp(-d*d/(size*size*18.0))*.18;
        acc+=mix(c0,c2,h1)*glow*tw*(.32+.5*bass_env+.5*dropEnv)*(.5+h3);
    }
    return acc*spark_gain;
}

// Two soft, slow light shafts for depth behind the art.
vec3 shafts(vec2 p,float dropEnv) {
    vec3 acc=vec3(0);
    for (int i=0;i<3;i++) {
        float fi=float(i);
        float x0=(fi-1.0)*.55+sin(time*.12+fi*2.0)*.12;
        float slope=(fi-1.0)*.28;
        float d=p.x-x0-(p.y-.5)*slope;
        float w=.05+.03*fi;
        float shaft=exp(-d*d/(w*w))*smoothstep(-.55,.5,p.y);
        acc+=mix(c0,c2,.4)*shaft*(.016+.05*bass_env+.10*dropEnv);
    }
    return acc*laser_gain;
}

vec3 sparkles(vec2 p,vec2 cc) {
    vec3 acc=vec3(0);
    for (int i=0;i<5;i++) {
        float a=chop_age[i];
        if (a>.34) continue;
        float s=chop_seed[i];
        float ang=-1.25+h11(s)*2.5;
        vec2 center=cc+vec2(cos(ang),sin(ang))*(.455+.06*h11(s+3.0));
        float u=a/.34;
        float size=(.022+.02*h11(s+5.0))*(.7+.5*chop_str[i])*(u<.2?u/.2:1.0-(u-.2)/.8);
        vec2 d=p-center;
        float core=exp(-length(d)/size*3.2);
        float cross_=exp(-abs(d.y)/(size*.05))*exp(-abs(d.x)/(size*1.4))+exp(-abs(d.x)/(size*.05))*exp(-abs(d.y)/(size*1.4));
        acc+=mix(c2,c1,.25)*(core*.8+cross_*1.1);
    }
    return acc*star_gain;
}

void main() {
    aspect=resolution.x/resolution.y;
    vec2 p=(uv-.5)*vec2(aspect,1);
    p.x+=sin(p.y*70.0+time*55.0)*.0012*trill;
    vec2 cc=vec2((cover_center.x-.5)*aspect,.5-cover_center.y);
    float halfSize=cover_size*.5;
    float kick0=kick_age[0]<1.0?exp(-kick_age[0]*9.0)*kick_str[0]:0.0;
    float dropEnv=exp(-drop_age*1.6);
    float since=drop_age;
    vec2 q=p-cc;
    float r=length(q);
    float th=atan(q.y,q.x);

    // Near-black field with a faint warm pool behind the art.
    vec3 col=background;
    col+=c0*.030*exp(-r*2.2)*(.5+bass_env);
    col+=c1*.010*exp(-length(p-vec2(-.4,.3))*1.6);
    col+=shafts(p,dropEnv);
    col+=dust(p,cc,dropEnv);

    // Ring contracts while a build-up tightens.
    float k=build>0.0&&countdown<8.0?1.0-countdown/8.0:0.0;
    float radius=.40-.05*k*k;
    col+=ring(q,r,th,radius,dropEnv)*(1.0+.5*k);

    // Hairline kick rings.
    for (int i=0;i<8;i++) {
        float a=kick_age[i];
        if (a<.8&&kick_str[i]>.6) {
            float rad=radius+.02+a*.75;
            col+=mix(c2,c0,.4)*exp(-pow((r-rad)/.0013,2.0))*(1.0-a/.8)*kick_str[i]*.32;
        }
    }
    // Drop: one crisp ring, a cool echo, and an anamorphic streak.
    if (since<1.8) {
        float rad=radius+since*1.7;
        float fade=1.0-since/1.8;
        col+=c2*exp(-pow((r-rad)/(.0035+since*.004),2.0))*fade*1.2*flash_gain;
        col+=c1*exp(-pow((r-(rad-.07-since*.12))/.004,2.0))*fade*.55*flash_gain;
        col+=mix(c1,c2,.6)*exp(-abs(q.y)*190.0)*exp(-abs(q.x)*1.5)*dropEnv*1.1*flash_gain;
    }
    col+=sparkles(p,cc);

    // Artwork, complete and un-cropped, with a glint sweeping across at each drop.
    float scale=1.0+.012*bass+.010*kick0+.022*dropEnv;
    float tilt=.008*sin(time*.7);
    vec2 local=rot(tilt)*q/scale;
    float sd=boxSDF(local,vec2(halfSize),.012);
    col+=mix(c0,c2,.3)*exp(max(sd,0.0)*-34.0)*(.05+.18*bass_env+.35*kick0+.7*dropEnv);
    if (sd<.002) {
        vec2 cuv=local/cover_size+.5;
        vec3 art=linearRGB(texture(cover_tex,vec2(cuv.x,1.0-cuv.y)).rgb);
        float mask=1.0-smoothstep(-.0015,.0015,sd);
        float sweepPos=since*1.4-.25;
        float s=dot(local/cover_size,normalize(vec2(1.0,.55)))+.5;
        float glint=exp(-pow((s-sweepPos)/.055,2.0))*exp(-since*1.2)*step(0.0,since)*.6*flash_gain;
        art=art*(.95+.1*energy)+c2*glint;
        col=mix(col,art,mask);
    }
    col+=mix(c0,c2,.5)*exp(-abs(sd)*600.0)*(.25+.45*kick0)*.9;

    // Gentle drop flash and the silent snap just before it.
    col+=c2*exp(-since*10.0)*.10*flash_gain;
    if (countdown>0.0&&countdown<.4) col*=.45+.55*smoothstep(0.0,.4,countdown);
    // Fine film grain keeps the dark areas from banding.
    col+=(h21(uv*resolution+fract(time)*91.0)-.5)*.012;
    float vignette=1.0-.38*pow(length(p/vec2(aspect*.6,.74)),2.0);
    col*=max(.35,vignette);
    frag=vec4(max(col,vec3(0)),1);
}
