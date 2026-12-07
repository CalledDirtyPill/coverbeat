#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D source;
uniform vec2 direction;
uniform int extract;
vec3 sampleAt(vec2 p) {
    vec3 c=texture(source,p).rgb;
    return extract==1?max(c-vec3(.62),vec3(0)):c;
}
void main() {
    vec3 c=sampleAt(uv)*.227027;
    c+=(sampleAt(uv+direction*1.384615)+sampleAt(uv-direction*1.384615))*.316216;
    c+=(sampleAt(uv+direction*3.230769)+sampleAt(uv-direction*3.230769))*.070270;
    frag=vec4(c,1);
}
