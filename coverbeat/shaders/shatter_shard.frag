#version 330
in vec3 v_normal;
in vec2 v_local;
in float v_tint;
in float v_heat;
out vec4 frag;
uniform vec3 primary;
uniform vec3 secondary;

void main() {
    vec3 n=normalize(v_normal);
    if (!gl_FrontFacing) n=-n;
    vec3 L=normalize(vec3(-.4,.5,.8));
    float facing=abs(n.z);
    float spec=pow(max(dot(reflect(-L,n),vec3(0,0,1)),0.0),24.0);
    vec3 glass=mix(primary,secondary,v_tint);
    // Thin glass: mostly its tinted edge glow and the glints it throws as it turns.
    float fres=pow(1.0-facing,2.0);
    vec3 col=glass*(.18+.9*fres)*(.6+v_heat)+vec3(1.0)*spec*1.6+glass*v_heat*.5;
    frag=vec4(col,1.0);
}
