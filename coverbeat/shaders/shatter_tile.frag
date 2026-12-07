#version 330
in vec2 v_uv;
in vec2 v_local;
in vec3 v_normal;
in float v_heat;
out vec4 frag;
uniform sampler2D cover_tex;
uniform vec3 primary;
uniform vec3 secondary;
uniform float seam;

void main() {
    vec3 n=normalize(v_normal);
    bool front=gl_FrontFacing;
    if (!front) n=-n;
    vec3 L=normalize(vec3(-.4,.5,.8));
    // Normalised so a tile lying flat shows the artwork exactly as it is.
    float diff=(.55+.45*max(dot(n,L),0.0))/.91;
    float spec=pow(max(dot(reflect(-L,n),vec3(0,0,1)),0.0),40.0);
    vec3 art=pow(texture(cover_tex,vec2(v_uv.x,1.0-v_uv.y)).rgb,vec3(2.2));
    vec3 glass=mix(primary,secondary,v_uv.x);
    vec3 col=front?art*diff:glass*.30+art*.12;
    float edge=smoothstep(.80,.99,max(abs(v_local.x),abs(v_local.y)));
    col+=glass*edge*(seam+.55)*v_heat;
    col+=vec3(1.0)*spec*min(v_heat,1.0)*.35;
    frag=vec4(col,1.0);
}
