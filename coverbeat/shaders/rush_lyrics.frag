#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D card0;
uniform sampler2D card1;
uniform sampler2D card2;
uniform sampler2D card3;
uniform vec3 now0a; uniform vec3 now0b; uniform vec3 now0c;
uniform vec3 now1a; uniform vec3 now1b; uniform vec3 now1c;
uniform vec3 now2a; uniform vec3 now2b; uniform vec3 now2c;
uniform vec3 now3a; uniform vec3 now3b; uniform vec3 now3c;
uniform vec3 old0a; uniform vec3 old0b; uniform vec3 old0c;
uniform vec3 old1a; uniform vec3 old1b; uniform vec3 old1c;
uniform vec3 old2a; uniform vec3 old2b; uniform vec3 old2c;
uniform vec3 old3a; uniform vec3 old3b; uniform vec3 old3c;
uniform vec2 style0; uniform vec2 style1; uniform vec2 style2; uniform vec2 style3;
uniform vec2 resolution;
uniform vec3 accent;
uniform vec3 text_tint;
uniform float hit;

vec4 glyph(sampler2D image, vec2 screen, vec3 a, vec3 b, vec3 c) {
    vec3 ray=vec3(screen,1.0);
    vec3 local=vec3(dot(a,ray),dot(b,ray),dot(c,ray));
    if (local.z<=0.000001) return vec4(0);
    vec2 p=local.xy/local.z;
    if (p.x<0.0 || p.y<0.0 || p.x>1.0 || p.y>1.0) return vec4(0);
    vec4 color=texture(image,p);
    color.rgb*=mix(vec3(1),mix(vec3(1),accent,.32),.24)*text_tint;
    return vec4(color.rgb*color.a,color.a);
}

vec4 plane(sampler2D image, vec3 a, vec3 b, vec3 c,
           vec3 oa, vec3 ob, vec3 oc, vec2 style) {
    if (style.x<=0.0001) return vec4(0);
    vec4 result=vec4(0);
    // Sample the actual changing projection over the shutter interval.
    for (int i=0;i<8;i++) {
        float k=(float(i)+.5)/8.0;
        vec3 ma=mix(a,oa,k), mb=mix(b,ob,k), mc=mix(c,oc,k);
        vec4 sampleColor=glyph(image,uv,ma,mb,mc);
        if (style.y>.15) {
            vec2 e=vec2(style.y)/resolution;
            sampleColor=(sampleColor*2.0
                +glyph(image,uv+vec2(e.x,e.y),ma,mb,mc)
                +glyph(image,uv+vec2(-e.x,e.y),ma,mb,mc)
                +glyph(image,uv+vec2(e.x,-e.y),ma,mb,mc)
                +glyph(image,uv-vec2(e.x,e.y),ma,mb,mc))/6.0;
        }
        result+=sampleColor;
    }
    return result/8.0*style.x;
}
vec4 over(vec4 back,vec4 front) {
    return front+back*(1.0-front.a);
}
void main() {
    vec4 result=plane(card0,now0a,now0b,now0c,old0a,old0b,old0c,style0);
    result=over(result,plane(card1,now1a,now1b,now1c,old1a,old1b,old1c,style1));
    result=over(result,plane(card2,now2a,now2b,now2c,old2a,old2b,old2c,style2));
    result=over(result,plane(card3,now3a,now3b,now3c,old3a,old3b,old3c,style3));
    vec3 straight=result.rgb/max(result.a,.00001);
    frag=vec4(mix(straight,min(straight*1.04,vec3(1)),hit*.2),result.a);
}
