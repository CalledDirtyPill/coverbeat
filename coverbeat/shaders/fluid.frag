#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D field;
uniform sampler2D velocity;
uniform sampler2D auxiliary;
uniform vec2 texel;
uniform float dt;
uniform float decay;
uniform float curl_strength;
uniform int operation;
uniform vec2 point;
uniform vec2 impulse;
uniform vec3 ink;
uniform float radius;
uniform float aspect;

uniform float wall;                  // 0: the fluid may leave the picture; above: it hits the visible edge and bounces
// The camera always zooms in a little, so the visible picture ends about this far inside the grid. With walls on, the
// whole simulation is closed there: pressure then turns a jet along the edge and rolls it back by itself.
vec2 lo() { return wall>0.0?ceil(.031/texel)*texel:vec2(0); }
vec2 hitWalls(vec2 v,vec2 at) {
    if (wall<=0.0) return v;
    vec2 room=(.5-lo()-abs(at-.5))/texel;        // cells left before the wall
    if (min(room.x,room.y)<0.0) return vec2(0);
    vec2 side=sign(at-.5);
    vec2 into=max(v*side,vec2(0))*step(room,vec2(2.0));
    return v-side*into*(1.0+.9*min(wall,2.0));
}
vec2 edgeUV(vec2 p) { return clamp(p, lo()+texel*0.5, 1.0-lo()-texel*0.5); }
void main() {
    vec2 L = edgeUV(uv-vec2(texel.x,0));
    vec2 R = edgeUV(uv+vec2(texel.x,0));
    vec2 B = edgeUV(uv-vec2(0,texel.y));
    vec2 T = edgeUV(uv+vec2(0,texel.y));
    if (operation == 0) { // Semi-Lagrangian advection in grid cells / second.
        vec2 v = texture(velocity,uv).xy;
        vec2 from=uv-dt*v*texel;
        frag = texture(field,edgeUV(from))*exp(-decay*dt);
    } else if (operation == 1) { // Local momentum or dye injection.
        vec2 d=(uv-point)*vec2(aspect,1);
        float splat=exp(-dot(d,d)/max(radius*radius,0.000001));
        frag=texture(field,uv)+vec4(impulse,0,0)*splat;
    } else if (operation == 2) {
        vec2 d=(uv-point)*vec2(aspect,1);
        float splat=exp(-dot(d,d)/max(radius*radius,0.000001));
        frag=texture(field,uv)+vec4(ink,1)*splat;
    } else if (operation == 3) { // Curl of the velocity field.
        float c=0.5*(texture(velocity,R).y-texture(velocity,L).y-
                     texture(velocity,T).x+texture(velocity,B).x);
        frag=vec4(c,0,0,1);
    } else if (operation == 4) { // Vorticity confinement restores small vortices.
        float c=texture(auxiliary,uv).x;
        vec2 g=0.5*vec2(abs(texture(auxiliary,R).x)-abs(texture(auxiliary,L).x),
                        abs(texture(auxiliary,T).x)-abs(texture(auxiliary,B).x));
        g/=length(g)+0.0001;
        vec2 force=curl_strength*c*vec2(g.y,-g.x);
        vec2 v=texture(velocity,uv).xy+force*dt;
        if (uv.x<lo().x+texel.x || uv.x>1.0-lo().x-texel.x) v.x=0;
        if (uv.y<lo().y+texel.y || uv.y>1.0-lo().y-texel.y) v.y=0;
        frag=vec4(clamp(v,vec2(-350),vec2(350)),0,1);
    } else if (operation == 5) { // Divergence, including closed box boundaries.
        vec2 v=texture(velocity,uv).xy;
        float l=texture(velocity,L).x, r=texture(velocity,R).x;
        float b=texture(velocity,B).y, t=texture(velocity,T).y;
        if (uv.x<lo().x+texel.x) l=-v.x;
        if (uv.x>1.0-lo().x-texel.x) r=-v.x;
        if (uv.y<lo().y+texel.y) b=-v.y;
        if (uv.y>1.0-lo().y-texel.y) t=-v.y;
        frag=vec4(0.5*(r-l+t-b),0,0,1);
    } else if (operation == 6) { // Jacobi pressure solve.
        float p=(texture(field,L).x+texture(field,R).x+
                 texture(field,B).x+texture(field,T).x-texture(auxiliary,uv).x)*0.25;
        frag=vec4(p,0,0,1);
    } else if (operation == 8) { // The edge of the picture.
        frag=vec4(hitWalls(texture(velocity,uv).xy,uv),0,1);
    } else { // Pressure projection.
        vec2 grad=0.5*vec2(texture(auxiliary,R).x-texture(auxiliary,L).x,
                          texture(auxiliary,T).x-texture(auxiliary,B).x);
        frag=vec4(texture(velocity,uv).xy-grad,0,1);
    }
}
