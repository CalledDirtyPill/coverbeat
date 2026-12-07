#version 330
// Glass shards thrown out across the whole frame at each drop; they slow down, tumble and shrink away.
in vec2 corner;
in float shard;
uniform float aspect;
uniform vec2 cc;
uniform float cover_size;
uniform float drop_age;
uniform float drop_seed;
uniform float time;
out vec3 v_normal;
out vec2 v_local;
out float v_tint;
out float v_heat;

float h(float x) { return fract(sin(x*127.1+13.7)*43758.5453); }
mat3 rotAxis(vec3 a,float t) {
    a=normalize(a); float c=cos(t),s=sin(t),C=1.0-c;
    return mat3(c+a.x*a.x*C, a.y*a.x*C+a.z*s, a.z*a.x*C-a.y*s,
                a.x*a.y*C-a.z*s, c+a.y*a.y*C, a.z*a.y*C+a.x*s,
                a.x*a.z*C+a.y*s, a.y*a.z*C-a.x*s, c+a.z*a.z*C);
}

void main() {
    float id=shard+drop_seed*211.0;
    float h1=h(id),h2=h(id+17.0),h3=h(id+41.0),h4=h(id+73.0),h5=h(id+91.0);
    float age=drop_age;
    float life=1.0-smoothstep(1.8,4.2+1.5*h5,age);
    if (age>6.5||life<=0.0) { gl_Position=vec4(2.0,2.0,2.0,1.0); return; }
    // Start on the artwork's rim, leave radially with drag.
    float a=h1*6.28318;
    vec2 d=vec2(cos(a),sin(a));
    float r=cover_size*.5/max(abs(d.x),abs(d.y));
    vec2 start=cc+d*r*(.85+.15*h2);
    float speed=1.1+1.9*h3;
    float drag=2.4;
    float travel=speed*(1.0-exp(-age*drag))/drag;
    vec3 pos=vec3(start+d*travel+vec2(0.0,-.05*age*age*h4),(h4-.35)*.5*(1.0-exp(-age*3.0)));
    float size=(.016+.034*h2)*life;
    // An irregular triangle per shard.
    vec2 shape=corner+vec2(h(id+corner.x*3.1+corner.y*5.7)-.5,h(id+corner.y*2.3+9.0)-.5)*.6;
    mat3 R=rotAxis(vec3(h3-.5,h4-.5,h5-.5),age*(3.0+8.0*h5)*exp(-age*.6)+h1*6.0);
    vec3 world=pos+R*vec3(shape*size,0.0);
    float focal=2.4;
    vec2 screen=world.xy*focal/(focal-world.z);
    gl_Position=vec4(screen.x/(aspect*.5),screen.y/.5,clamp(-world.z*.3,-1.0,1.0),1.0);
    v_normal=R*vec3(0,0,1);
    v_local=shape;
    v_tint=h5;
    v_heat=exp(-age*1.2);
}
