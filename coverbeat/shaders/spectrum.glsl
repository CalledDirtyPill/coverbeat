// The waveform along the bottom of the picture, in several styles (layout.spectrum_style). Included by the neon scenes
// after their own uniforms: spectrum_tex, spectrum_y, primary, secondary, time, energy, resolution and the input uv.
// A scene calls spectrumBegin() first and  col=spectrumOver(col)  last. In between, "uv" means spectrum_seen: the point of
// the picture this pixel shows. The two differ only under the surface of the liquid style, which mirrors what is above.
uniform float spectrum_style;        // 0 line, 1 silk, 2 bars, 3 liquid, 4 none
uniform float swell_age[4];          // the latest kicks: each sends a swell outward from the middle
uniform float swell_str[4];

// Loudness at u (0 bass, 1 treble), smoothed over s bands: 72 raw bands joined by straight lines look like a chart.
float spectrumLevel(float u,float s) {
    float x=abs(u)*71.0, sum=0.0, total=0.0;
    int c=int(floor(x));
    for (int i=c-11;i<=c+12;i++) {
        float d=(float(i)-x)/s, w=exp(-d*d);
        sum+=texelFetch(spectrum_tex,ivec2(min(abs(i),71),0),0).r*w; total+=w;
    }
    return pow(sum/total,1.25);
}
float spectrumSwell(float u) {
    float sum=0.0;
    for (int i=0;i<4;i++) sum+=swell_str[i]*exp(-pow((abs(u)-swell_age[i]*1.5)/.15,2.0)-swell_age[i]*2.4);
    return sum;
}
// Everything below works in a unit that is the short side of the picture, so both shapes look alike.
float spectrumUnit() { return min(resolution.x/resolution.y,1.0); }
float spectrumHalf() { return resolution.x/resolution.y*.5/spectrumUnit(); }

// --- silk: seven threads that lie together when it is quiet and weave apart when it is loud
float silkThread(float u,float i,float swell) {
    float k=(i-3.0)/3.0;
    float spread=.046*tanh((spectrumLevel(u*.8+.012*i,5.5)*1.05+.06)*swell)*smoothstep(1.0,.35,abs(u));
    return spread*(k*.75+.45*sin(u*(5.0+1.3*k)+time*(1.1+.35*k)+i*1.7));
}
vec3 silkLight(vec2 at,float u,vec3 from,vec3 to,float px) {
    float lit=spectrumSwell(u), swell=1.0+.9*lit, reach=0.0;
    vec3 tone=mix(from,to,.5+.5*sin(u*2.2+time*.25)), sum=vec3(0);
    for (int n=0;n<7;n++) {
        float i=float(n), y=silkThread(u,i,swell), slope=(silkThread(u+.004,i,swell)-y)/(.004*spectrumHalf());
        float d=abs(at.y-y)/sqrt(1.0+slope*slope), w=n==3?px*1.1:px*.75;
        sum+=tone*(exp(-d*d/(w*w))*(n==3?1.5:.65)+exp(-d/(px*7.0))*.07);
        reach=max(reach,abs(y));
    }
    sum+=tone*.10*smoothstep(reach+.004,0.0,abs(at.y))*smoothstep(1.0,.35,abs(u));
    return sum*smoothstep(1.0,.6,abs(u))*smoothstep(.12,.09,abs(at.y))*(.75+.35*energy+.9*lit);
}
// --- bars: rounded, mirrored up and down, bass in the middle
vec3 barLight(vec2 at,vec3 from,vec3 to,float px) {
    float gap=.0135, n=floor(at.x/gap+.5), u=n*gap/spectrumHalf(), lit=spectrumSwell(u), v=spectrumLevel(u,2.0);
    if (abs(u)>.93) return vec3(0);
    float tall=.0022+.050*tanh(v*1.15*(1.0+.5*lit))*smoothstep(1.0,.2,abs(u));
    float d=length(vec2(at.x-n*gap,max(abs(at.y)-tall,0.0)));
    return mix(from,to,abs(u))*(smoothstep(.0026+px*.5,.0026-px*.5,d)*(.7+.5*v+.5*lit)+exp(-d*130.0)*.10)*smoothstep(.95,.5,abs(u));
}
// --- liquid: a surface that rises with the music and mirrors the picture above it
float liquidSurface(float x) {
    float u=(x-.5)*2.0;
    return spectrum_y+spectrumUnit()*(-.016+.062*tanh(spectrumLevel(u,6.0)*1.1*(1.0+.5*spectrumSwell(u)))*smoothstep(1.15,.2,abs(u))
                                      +.0035*sin(u*9.0+time*1.6)+.0025*sin(u*17.0-time*2.1));
}
vec2 spectrumLook(vec2 at) {
    if (abs(spectrum_style-3.0)>.5 || at.y>spectrum_y+.09) return at;
    float top=liquidSurface(at.x), under=(top-at.y)/spectrumUnit();
    if (under<=0.0) return at;
    return vec2(at.x+.006*sin(under*95.0-time*3.0)*min(under*30.0,1.0),top+(top-at.y)*.55+.004*sin(at.x*38.0+time*2.0)*min(under*30.0,1.0));
}
vec3 spectrumDraw(vec3 col,vec2 at) {
    if (spectrum_style>3.5) return col;
    if (spectrum_style<.5)
        return col+mix(primary,secondary,at.x)*exp(-abs(at.y-spectrum_y-texture(spectrum_tex,vec2(at.x,.5)).r*.047)*700.0)*.35;
    if (abs(at.y-spectrum_y)>.13) return col;
    vec3 from=pow(primary,vec3(2.2)), to=pow(secondary,vec3(2.2));
    float px=1.0/min(resolution.x,resolution.y);
    vec2 q=vec2((at.x-.5)*spectrumHalf()*2.0,(at.y-spectrum_y)/spectrumUnit());
    if (spectrum_style<1.5) return abs(q.y)>.12?col:col+silkLight(q,q.x/spectrumHalf(),from,to,px*1.5);
    if (spectrum_style<2.5) return col+barLight(q,from,to,px);
    float top=liquidSurface(at.x), under=(top-at.y)/spectrumUnit();
    float slope=(liquidSurface(at.x+.002)-top)/spectrumUnit()/(.004*spectrumHalf());
    float d=abs(under)/sqrt(1.0+slope*slope), lit=spectrumSwell((at.x-.5)*2.0);
    vec3 tone=mix(from,to,.5+.5*sin(at.x*5.0+time*.3));
    col=mix(col,col*.85+tone*(.03+.10*exp(-max(under,0.0)*24.0)),smoothstep(-px,px,under));
    return col+tone*(exp(-d*d/(px*px*2.2))*.9+exp(-d/(px*9.0))*.14)*(.8+.3*energy+.8*lit);
}
vec2 spectrum_seen;
void spectrumBegin() { spectrum_seen=spectrumLook(uv); }
vec3 spectrumOver(vec3 col) { return spectrumDraw(col,uv); }
#define uv spectrum_seen
