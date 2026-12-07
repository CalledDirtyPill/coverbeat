#version 330
// One instanced quad per tile of the artwork. Pure function of time and detected events:
// kicks ripple the tiles, a build-up shakes them apart, a drop blows them into 3D and they fly back home.
in vec2 corner;
in vec2 cell;
uniform float aspect;
uniform vec2 cc;
uniform float cover_size;
uniform float grid;
uniform float time;
uniform float bass;
uniform float kick_env;
uniform float kick_age;
uniform float kick_str;
uniform float build_k;
uniform float drop_age;
uniform float drop_seed;
uniform float out_seconds;
uniform float back_seconds;
uniform float explode;
uniform float chop_age[5];
uniform float chop_seed[5];
out vec2 v_uv;
out vec2 v_local;
out vec3 v_normal;
out float v_heat;

float h(float x) { return fract(sin(x*127.1+13.7)*43758.5453); }
mat3 rotAxis(vec3 a,float t) {
    a=normalize(a); float c=cos(t),s=sin(t),C=1.0-c;
    return mat3(c+a.x*a.x*C, a.y*a.x*C+a.z*s, a.z*a.x*C-a.y*s,
                a.x*a.y*C-a.z*s, c+a.y*a.y*C, a.z*a.y*C+a.x*s,
                a.x*a.z*C+a.y*s, a.y*a.z*C-a.x*s, c+a.z*a.z*C);
}
float easeInOut(float e) { return e<.5?4.0*e*e*e:1.0-pow(-2.0*e+2.0,3.0)/2.0; }

void main() {
    float id=cell.x+cell.y*grid;
    float h1=h(id),h2=h(id+17.0),h3=h(id+41.0),h4=h(id+73.0);
    float tile=cover_size/grid;
    vec2 rest=cc+((cell+.5)/grid-.5)*cover_size;
    vec2 rel=rest-cc;
    float dist=length(rel)/(cover_size*.5);
    vec3 pos=vec3(rest,0.0);
    float scale=1.003;   // tiles overlap slightly at rest: the artwork reads as one piece
    vec3 axis=vec3(h1-.5,h2-.5,(h3-.5)*.4);
    float angle=0.0;
    float heat=0.0;

    // Kick: a ripple runs outward from the centre; tiles shrink a touch so light leaks through the seams.
    float ripple=exp(-pow((dist-kick_age*2.4)/.28,2.0))*kick_str*exp(-kick_age*3.0);
    pos.z+=ripple*.045;
    scale-=.03*kick_env;
    heat+=ripple*.6;

    // Build-up: the mosaic starts to vibrate and separate.
    float b=build_k*build_k;
    pos.xy+=(vec2(h(id+floor(time*30.0)),h(id+floor(time*30.0)+3.0))-.5)*.008*b;
    pos.z+=(h(id+floor(time*20.0)+7.0)-.5)*.05*b;
    scale-=.12*b;
    angle+=(h(id+floor(time*12.0)+11.0)-.5)*.35*b;
    heat+=b*.5;

    // Drop: blow apart into depth, spin, then fly back along an eased arc.
    float span=out_seconds+back_seconds;
    if (drop_age<span) {
        float f=drop_age<out_seconds?1.0-pow(1.0-drop_age/out_seconds,3.0)
                                    :1.0-easeInOut((drop_age-out_seconds)/back_seconds);
        float s=h(id+drop_seed*13.0);
        // Exploded view: the mosaic expands radially so the picture stays readable, with a little scatter.
        vec2 spread=rel*(.32+.28*h2)+(vec2(h3,h4)-.5)*.04;
        pos+=vec3(spread,.03+.22*h1)*f*explode;
        angle+=f*(.12+.38*s)*3.14159*(h3>.5?1.0:-1.0);
        heat+=f;
    }

    // Vocal accents: a patch of tiles flips over once and settles.
    mat3 flip=mat3(1.0);
    for (int i=0;i<5;i++) {
        float a=chop_age[i];
        if (a<.5) {
            vec2 c=cc+(vec2(h(chop_seed[i]),h(chop_seed[i]+5.0))-.5)*cover_size*.85;
            float r=length(rest-c)/(cover_size*.16);
            if (r<1.0) {
                float u=clamp(a/.5-r*.25,0.0,1.0);
                flip=rotAxis(vec3(1.0,h(chop_seed[i]+9.0)-.5,0.0),6.28318*easeInOut(u))*flip;
                pos.z+=.06*sin(u*3.14159)*(1.0-r);
                heat+=.5*sin(u*3.14159);
            }
        }
    }

    mat3 R=rotAxis(axis,angle)*flip;
    vec3 world=pos+R*vec3(corner*tile*.5*scale,0.0);
    float focal=2.4;
    vec2 screen=world.xy*focal/(focal-world.z);
    gl_Position=vec4(screen.x/(aspect*.5),screen.y/.5,clamp(-world.z*.3,-1.0,1.0),1.0);
    v_uv=(cell+(corner*.5+.5))/grid;
    v_local=corner;
    v_normal=R*vec3(0,0,1);
    v_heat=clamp(heat,0.0,1.5);
}
