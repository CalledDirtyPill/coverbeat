#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D title_tex;
uniform sampler2D card0;
uniform sampler2D card1;
uniform sampler2D card2;
uniform sampler2D card3;
uniform vec4 rect0;
uniform vec4 rect1;
uniform vec4 rect2;
uniform vec4 rect3;
uniform vec2 style0;
uniform vec2 style1;
uniform vec2 style2;
uniform vec2 style3;
uniform vec4 viewport;
uniform float edge_fade;
uniform float neighbor_blur;   // mip bias for lines that are not being sung
vec4 placed(sampler2D image, vec4 rect, vec2 style) {
    if (style.x<=0.0 || rect.z<=0.0 || rect.w<=0.0) return vec4(0);
    vec2 p=(uv-rect.xy)/rect.zw;
    if (p.x<0.0 || p.y<0.0 || p.x>1.0 || p.y>1.0) return vec4(0);
    if (uv.x<viewport.x || uv.x>viewport.x+viewport.z || uv.y<viewport.y || uv.y>viewport.y+viewport.w) return vec4(0);
    float fade=smoothstep(0.0,edge_fade,uv.y-viewport.y)*smoothstep(0.0,edge_fade,viewport.y+viewport.w-uv.y);
    vec4 c=texture(image,p,neighbor_blur*(1.0-style.y));
    c.rgb*=mix(.79,1.0,style.y);
    c.a*=style.x*fade;
    return c;
}
vec4 over(vec4 back,vec4 front) {
    return vec4(front.rgb*front.a+back.rgb*(1.0-front.a), front.a+back.a*(1.0-front.a));
}
void main() {
    // Row zero represents the top of the text texture, matching Pillow assets.
    vec4 title=texture(title_tex,uv);
    vec4 result=vec4(title.rgb*title.a,title.a);
    result=over(result,placed(card0,rect0,style0));
    result=over(result,placed(card1,rect1,style1));
    result=over(result,placed(card2,rect2,style2));
    result=over(result,placed(card3,rect3,style3));
    frag=vec4(result.rgb/max(result.a,0.00001),result.a);
}
