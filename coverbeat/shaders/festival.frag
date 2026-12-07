#version 330
// Festival main-stage scene: lasers, LED spectrum, crowd, shockwaves, drop bursts, confetti, CO2 jets,
// comic star bursts (shape only, no lettering) and tongue-roll wobble. Pure function of time and events.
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
uniform float scheme;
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
uniform float floor_gain;
uniform float ribbon_gain;
uniform float spark_gain;
uniform float bokeh_gain;
uniform float confetti_gain;
uniform float flash_gain;
uniform float strobe_gain;
uniform float star_gain;

float aspect;
float h11(float x) { return fract(sin(x*127.1+13.7)*43758.5453); }
float h21(vec2 p) { return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
mat2 rot(float a) { return mat2(cos(a),-sin(a),sin(a),cos(a)); }
float vnoise(vec2 p) {
    vec2 i=floor(p), f=fract(p); f=f*f*(3.0-2.0*f);
    return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);
}
float fbm(vec2 p) { return .5*vnoise(p)+.25*vnoise(p*2.03+7.1)+.125*vnoise(p*4.1+3.3); }
vec3 linearRGB(vec3 c) { return pow(max(c,vec3(0)),vec3(2.2)); }
float boxSDF(vec2 p,vec2 b,float r) { vec2 q=abs(p)-b+r; return length(max(q,0.0))+min(max(q.x,q.y),0.0)-r; }
vec3 pal(float i) {
    int k=int(mod(floor(i)+scheme,4.0));
    return k==0?c0:(k==1?c1:(k==2?c2:c3));
}

vec3 lasers(vec2 p,float dropEnv) {
    vec3 acc=vec3(0);
    float sweep=1.0+build*2.4+dropEnv*1.6;
    float open=.55+.65*dropEnv+.35*build;
    float level=.30+.80*bass_env+.9*dropEnv+.35*build;
    for (int e=0;e<5;e++) {
        float fe=float(e);
        vec2 em=vec2((fe-2.0)*.42,.53);
        vec2 q=p-em;
        float r=length(q);
        float a=atan(q.x,-q.y);
        for (int k=0;k<4;k++) {
            float fk=float(k);
            float ab=(fk-1.5)*.36*open+sin(time*(.5+.13*fe)*sweep+fe*1.9+fk*.8)*.62;
            float s=a-ab;
            float d=cos(s)>0.0?abs(sin(s))*r:r;
            float w=.0016+r*.0017;
            float beam=w*w/(d*d+w*w);
            float haze=exp(-d*14.0)*.075;
            float fade=smoothstep(.02,.14,r)*exp(-r*.55);
            float gate=.72+.28*sin(time*(2.6+fe*.7)+fk*2.3);
            acc+=pal(fe+fk)*(beam*1.15+haze)*fade*gate;
        }
    }
    return acc*level*laser_gain;
}

float band(float x) { return texture(spectrum_tex,vec2(clamp(x,0.0,1.0),.5)).r; }
float yFloor;

// Spectrum as flowing light threads along the stage edge.
vec3 ribbons(vec2 p,float dropEnv) {
    vec3 acc=vec3(0);
    float x01=p.x/aspect+.5;
    for (int i=0;i<4;i++) {
        float fi=float(i);
        float b=band(x01*.9+fi*.02);
        float wave=sin(p.x*(9.0+fi*4.0)+time*(2.2+fi*.8)+fi*1.7)*(.012+.05*b)*(.6+.8*bass_env+dropEnv);
        float y=yFloor+.05+fi*.02+wave;
        float d=abs(p.y-y);
        float core=exp(-d*d/(.0000065));
        float haze=exp(-d*55.0)*.12;
        acc+=pal(fi+x01*2.0)*(core*1.3+haze)*(.35+b*1.3);
    }
    return acc*ribbon_gain;
}

// Spectrum rays leaving the artwork edge.
vec3 sunRays(vec2 q,float rr) {
    float th=atan(q.y,q.x);
    float v=band(abs(th)/3.14159*.85);
    float rays=pow(.5+.5*cos(th*30.0),22.0)*v;
    float edge=smoothstep(cover_size*.35,cover_size*.5,rr);
    return pal(th*1.2+time*.3)*rays*exp(-max(rr-cover_size*.5,0.0)*(3.2-1.3*v))*edge*(.4+.7*bass_env)*ribbon_gain*.5;
}

// Out-of-focus light discs for depth.
vec3 bokeh(vec2 p,float dropEnv) {
    vec3 acc=vec3(0);
    for (int i=0;i<26;i++) {
        float fi=float(i);
        float h1=h11(fi+101.0),h2=h11(fi+203.0),h3=h11(fi+307.0);
        vec2 c=vec2((h1-.5)*aspect*1.1+sin(time*.3+h3*6.0)*.04,-.5+fract(h2+time*(.012+.02*h3))*1.2-.05);
        float r=.025+.05*h3;
        float d=length(p-c);
        float disc=smoothstep(r,r*.8,d)*.35+smoothstep(r*1.06,r,d)*smoothstep(r*.86,r,d)*.5;
        float tw=.5+.5*sin(time*(1.0+h1*3.0)+fi);
        acc+=pal(fi*.7)*disc*(.25+.75*tw)*(.12+.55*bass_env+.45*dropEnv);
    }
    return acc*bokeh_gain*.6;
}

// Cold-spark fountains on both sides of the stage.
vec3 sparks(vec2 p,float dropEnv) {
    float power=smoothstep(.25,.5,bass_env)*.55+dropEnv;
    if (power<.02) return vec3(0);
    vec3 acc=vec3(0);
    for (int s=0;s<2;s++) {
        float side=s==0?-1.0:1.0;
        vec2 base=vec2(side*(aspect*.5-.10),yFloor);
        for (int i=0;i<36;i++) {
            float fi=float(i)+float(s)*50.0;
            float h1=h11(fi+1.0),h2=h11(fi+2.0),h3=h11(fi+3.0);
            float life=1.1+.6*h3;
            float t=fract(time*(.55+.3*h1)+h2)*life;
            vec2 v=vec2(-side*(.05+.55*h1*h1)+(h3-.5)*.1,1.0+1.1*h2);
            vec2 pos=base+v*t+vec2(0.0,-.5*1.9*t*t);
            vec2 dir=normalize(v+vec2(0.0,-1.9*t)+1e-4);
            vec2 d=p-pos;
            float al=dot(d,dir), ac=dot(d,vec2(-dir.y,dir.x));
            float streak=exp(-ac*ac/.0000034-al*al/.00016);
            acc+=mix(vec3(1.0,.72,.22),vec3(1.0,.95,.8),h3)*streak*(1.0-t/life)*1.7;
        }
    }
    return acc*power*spark_gain;
}

vec3 co2(vec2 p,float age) {
    if (age>3.0) return vec3(0);
    vec3 acc=vec3(0);
    for (int s=0;s<2;s++) {
        float side=s==0?-1.0:1.0;
        float x0=side*(aspect*.5-.07);
        float reach=age*1.9;
        float width=.045+.12*age;
        float dx=(p.x-x0)/width;
        float y=p.y+.5;
        if (y<0.0||y>reach) continue;
        float body=exp(-dx*dx*1.6)*smoothstep(reach,reach*.55,y);
        float n=fbm(vec2(dx*2.0+side*3.0,y*3.2-time*1.4));
        acc+=vec3(.75,.88,1.0)*body*n*1.7*(1.0-smoothstep(1.4,3.0,age));
    }
    return acc;
}

vec3 confetti(vec2 p,float age) {
    if (age>7.5) return vec3(0);
    vec3 acc=vec3(0);
    for (int i=0;i<64;i++) {
        float fi=float(i)+drop_seed*97.0;
        float side=(i%2==0)?-1.0:1.0;
        float h1=h11(fi),h2=h11(fi+11.0),h3=h11(fi+23.0),h4=h11(fi+37.0);
        float t=age-h4*.3;
        if (t<0.0) continue;
        vec2 pos=vec2(side*(aspect*.5-.03),-.5);
        float vy=1.2+h1*.95, vx=-side*(.12+h2*.62);
        float g=1.35;
        float ty=min(t,vy/g*1.0);
        float y=vy*t-.5*g*t*t;
        if (t>vy/g) y=vy*vy/(2.0*g)-(t-vy/g)*(.22+.18*h3);   // flutters down slowly after the apex
        pos+=vec2(vx*t+sin(t*(3.0+h3*4.0)+h2*6.0)*.035*min(t,1.0),y);
        vec2 d=p-pos;
        float ang=t*(6.0+h3*10.0)+h1*6.0;
        d=rot(ang)*d;
        float quad=step(abs(d.x),.0075)*step(abs(d.y),.0045+.0045*abs(sin(ang*1.7)));
        acc+=pal(h2*4.0)*quad*(1.0-smoothstep(5.5,7.5,age))*1.5;
    }
    return acc*confetti_gain;
}

vec3 stars(vec2 p,vec2 cc,float halfSize) {
    vec3 acc=vec3(0);
    for (int i=0;i<5;i++) {
        float a=chop_age[i];
        if (a>.38) continue;
        float s=chop_seed[i];
        float ang=-1.3+h11(s)*2.6;
        float rad=halfSize*(.98+.32*h11(s+3.0));
        vec2 center=cc+vec2(cos(ang),sin(ang))*rad;
        center.y=clamp(center.y,-.30,.34);
        float u=a/.38;
        float pop=u<.22?(u/.22)*1.25:mix(1.25,.0,pow((u-.22)/.78,1.5));
        float size=(.085+.06*h11(s+7.0))*(.65+.55*chop_str[i])*pop;
        vec2 d=rot(h11(s+9.0)*6.283+a*2.0)*(p-center);
        float th=atan(d.y,d.x), r=length(d);
        float spikes=7.0+floor(h11(s+5.0)*4.0);
        float R=size*mix(.22,1.0,pow(abs(cos(th*spikes*.5)),7.0));
        float body=smoothstep(R,R-.005,r);
        float rim=smoothstep(R+.016,R,r)-body;
        float core=smoothstep(R*.6,0.0,r);
        float streak=pow(abs(cos(th*14.0)),18.0)*smoothstep(size*2.1,size*.9,r)*step(R,r);
        vec3 tint=mix(vec3(1.0,.8,.08),pal(h11(s+19.0)*4.0),.35);
        acc+=(tint*body*1.5+vec3(1.0)*core*.9+pal(h11(s+21.0)*4.0)*rim*1.6+tint*streak*.9);
    }
    return acc*star_gain;
}

void main() {
    aspect=resolution.x/resolution.y;
    vec2 p=(uv-.5)*vec2(aspect,1);
    p.x+=sin(p.y*95.0+time*80.0)*.0030*trill;
    vec2 cc=vec2((cover_center.x-.5)*aspect,.5-cover_center.y);
    float halfSize=cover_size*.5;

    float kick0=kick_age[0]<1.0?exp(-kick_age[0]*9.0)*kick_str[0]:0.0;
    float dropEnv=exp(-drop_age*1.4);
    float since=drop_age;
    yFloor=cc.y-halfSize;

    vec3 col=background;
    float swirl=.5+.5*sin(p.x*2.7+time*.35+sin(p.y*3.1-time*.22)*1.4);
    col+=c1*.050*swirl*(.45+energy)+c0*.040*exp(-length(p-vec2(0,.45))*1.6)*(.5+bass_env);
    col+=lasers(p,dropEnv);
    vec2 q0=p-cc;
    col+=sunRays(q0,length(q0));
    col+=mix(pal(1.0),vec3(.8,.95,1.0),.5)*exp(-abs(q0.y)*70.0)*exp(-abs(q0.x)*1.3)*dropEnv*.6*flash_gain;

    // Shockwaves ride on strong kicks; the drop's single large wave is white-hot.
    vec2 q=p-cc;
    float rr=length(q);
    for (int i=0;i<8;i++) {
        float a=kick_age[i];
        if (a<.6&&kick_str[i]>.5) {
            float radius=halfSize*.9+a*1.5;
            float w=.012+a*.035;
            float ring=exp(-pow((rr-radius)/w,2.0))*(1.0-a/.6)*kick_str[i]*.34;
            col+=pal(float(i))*ring*(.4+bass_env);
        }
    }
    if (since<1.6) {
        float radius=halfSize+since*2.6;
        float w=.03+since*.05;
        col+=vec3(1.0,.95,.85)*exp(-pow((rr-radius)/w,2.0))*(1.0-since/1.6)*1.5;
        float th=atan(q.y,q.x);
        float rays=pow(.5+.5*sin(th*26.0+drop_seed*3.0),10.0);
        col+=pal(2.0)*rays*exp(-since*2.4)*smoothstep(halfSize*.9,halfSize*2.0,rr)*.9;
    }
    // Build-up: rings collapse toward the cover, faster as the drop approaches.
    if (build>0.0&&countdown<7.0) {
        float k=1.0-countdown/7.0;
        float travel=fract(-time*(.8+k*2.6));
        float radius=halfSize*.9+travel*.9;
        col+=pal(1.0)*exp(-pow((rr-radius)/(.012+travel*.03),2.0))*(1.0-travel)*k*.55;
    }

    // Glossy stage floor: the artwork and lasers reflect on it, fading with distance.
    if (p.y<yFloor) {
        float depth=yFloor-p.y;
        vec2 m=vec2(p.x+sin(depth*90.0-time*2.5)*.0016,yFloor+depth);
        vec3 floorCol=background*.55+c1*.012;
        float pool=exp(-pow((p.x-cc.x)/.48,2.0)-depth*7.0);
        floorCol+=pal(time*.4)*pool*(.16+.5*bass_env+.8*dropEnv);
        vec3 refl=lasers(m,dropEnv)*.55;
        vec2 lcl=(m-cc)/(1.0+.02*bass);
        if (boxSDF(lcl,vec2(halfSize),.013)<0.0) {
            vec2 cuv=lcl/cover_size+.5;
            refl+=linearRGB(textureLod(cover_tex,vec2(cuv.x,1.0-cuv.y),depth*16.0).rgb)*.9;
        }
        floorCol+=refl*exp(-depth*6.5)*floor_gain;
        col=floorCol;
    }
    col+=mix(pal(0.0),vec3(1.0),.4)*exp(-abs(p.y-yFloor)*220.0)*(.25+.5*bass_env)*floor_gain;
    col+=ribbons(p,dropEnv);
    col+=co2(p,since);
    col+=confetti(p,since);
    col+=sparks(p,dropEnv);
    col+=bokeh(p,dropEnv);


    // Comic bursts sit behind the artwork and peek out around its edges, so the face is never covered.
    col+=stars(p,cc,halfSize);

    // Artwork: always complete and un-cropped; only a gentle bounce.
    float scale=1.0+.022*bass+.018*kick0+.04*dropEnv;
    float tilt=.018*sin(time*.9)+.01*hit;
    vec2 local=rot(tilt)*(uv-vec2(cover_center.x,1.0-cover_center.y))*vec2(aspect,1)/scale;
    float sd=boxSDF(local,vec2(halfSize),.013);
    float glow=exp(-max(sd,0.0)*30.0);
    vec3 rim=pal(time*.6);
    col+=rim*glow*(.14+.34*bass_env+.5*kick0+.9*dropEnv);
    if (sd<.002) {
        vec2 cuv=local/cover_size+.5;
        vec3 art=linearRGB(texture(cover_tex,vec2(cuv.x,1.0-cuv.y)).rgb);
        float mask=1.0-smoothstep(-.0015,.0015,sd);
        col=mix(col,art*(.95+.12*energy+.25*dropEnv),mask);
    }
    col+=rim*exp(-abs(sd)*520.0)*(.45+.5*kick0)*1.1;

    // Photosensitivity-conscious strobe: low amplitude, capped near 8 Hz, only in the last seconds of a build.
    if (countdown<5.0&&build>0.0) {
        float k=1.0-countdown/5.0;
        float rate=2.0+k*6.0;
        col+=vec3(.9,.9,1.0)*step(.5,fract(time*rate))*k*k*.09*strobe_gain;
    }
    // Drop flash decays within about 0.25 s.
    col+=vec3(1.0,.94,.86)*exp(-since*9.0)*.45*flash_gain;
    // Tongue-roll: scanline shimmer.
    col*=1.0+trill*.22*step(.5,fract(uv.y*140.0+time*38.0));
    // The silent snap right before the drop.
    if (countdown>0.0&&countdown<.4) col*=.40+.60*smoothstep(0.0,.4,countdown);
    float vignette=1.0-.30*pow(length(p/vec2(aspect*.62,.78)),2.0);
    col*=max(.40,vignette);
    frag=vec4(max(col,vec3(0)),1);
}
