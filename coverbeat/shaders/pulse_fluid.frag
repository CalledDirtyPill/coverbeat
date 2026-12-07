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
uniform vec2 box_center;
uniform vec2 box_half;
uniform float strength;
uniform float inward;
uniform float reach;
uniform float relax;
uniform float phase;
uniform float lobes;

float boxSDF(vec2 p,vec2 b,float r) { vec2 q=abs(p)-b+r; return length(max(q,0.0))+min(max(q.x,q.y),0.0)-r; }
float coverSDF(vec2 p) { return boxSDF((p-box_center)*vec2(aspect,1),box_half,.012); }
vec2 coverNormal(vec2 p) {
    float e=.002;
    vec2 g=vec2(coverSDF(p+vec2(e/aspect,0))-coverSDF(p-vec2(e/aspect,0)),coverSDF(p+vec2(0,e))-coverSDF(p-vec2(0,e)));
    return g/(length(g)+1e-6);
}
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
    } else if (operation == 8) { // The artwork is a solid: no flow inside, no flow into its faces.
        vec2 v=texture(velocity,uv).xy;
        float sd=coverSDF(uv);
        if (sd<0.0) v=vec2(0);
        else if (sd<.015) { vec2 n=coverNormal(uv); float vn=dot(v,n); if (vn<0.0) v-=vn*n*(1.0-sd/.015); }
        frag=vec4(hitWalls(v,uv),0,1);
    } else if (operation == 9) { // Build-up vortex around the artwork, tightening inward.
        vec2 v=texture(velocity,uv).xy;
        vec2 q=(uv-box_center)*vec2(aspect,1);
        float sd=coverSDF(uv);
        vec2 radial=q/(length(q)+1e-5);
        vec2 tangent=vec2(-radial.y,radial.x);
        float fall=step(0.0,sd)*exp(-max(sd,0.0)/reach);
        frag=vec4(v+(tangent*strength-radial*inward)*fall,0,1);
    } else if (operation == 10) { // Shock: push outward from the artwork's faces.
        vec2 v=texture(velocity,uv).xy;
        float sd=coverSDF(uv);
        float fall=step(0.0,sd)*exp(-max(sd,0.0)/reach)*smoothstep(0.0,.01,sd);
        // Uneven lobes create shear, so the shock curls into vortices instead of flat parallel sheets.
        vec2 q=(uv-box_center)*vec2(aspect,1);
        float a=atan(q.y,q.x);
        float lobe=.15+.85*pow(.5+.5*sin(a*lobes+phase),2.0);
        vec2 n=coverNormal(uv);
        vec2 swirl=vec2(-n.y,n.x)*cos(a*lobes+phase)*.45;
        frag=vec4(v+(n+swirl)*strength*fall*lobe,0,1);
    } else if (operation == 11) { // Rebound: a shock that reached the edge throws the ink there back in, in fingers.
        vec2 v=texture(velocity,uv).xy;
        vec2 room=(.5-lo()-abs(uv-.5))*vec2(aspect,1);
        vec2 side=sign(uv-.5);
        vec2 fall=step(vec2(0),room)*exp(-max(room,vec2(0))/reach);
        vec2 spot=uv*vec2(aspect,1);
        vec2 finger=vec2(.5)+.5*sin(spot.yx*lobes+phase+side*1.9+sin(spot.yx*lobes*.43+phase*1.7)*1.4);
        float ink_=smoothstep(.02,.18,dot(texture(auxiliary,uv).rgb,vec3(.4)));
        frag=vec4(v-side*fall*finger*finger*strength*ink_,0,1);
    } else if (operation == 12) { // Neon marble: carry coordinates (rg: where the paint here came from) and heat (b).
        vec2 from=edgeUV(uv-dt*texture(velocity,uv).xy*texel);
        vec4 f=texture(field,from);
        frag=vec4((f.rg+from-uv)*exp(-relax*dt),f.b*exp(-decay*dt),1);
    } else { // Pressure projection.
        vec2 grad=0.5*vec2(texture(auxiliary,R).x-texture(auxiliary,L).x,
                          texture(auxiliary,T).x-texture(auxiliary,B).x);
        frag=vec4(texture(velocity,uv).xy-grad,0,1);
    }
}
