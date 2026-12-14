#version 330 core
uniform vec2 u_resolution;
uniform sampler2D u_tex0;
out vec4 outColor;

// Recursively generate an ordered 8x8 threshold instead of loading an atlas.
void main() {
    ivec2 tile = ivec2(gl_FragCoord.xy) / 4;
    int rank = 0;
    for (int bit=0; bit<3; ++bit) {
        ivec2 p = (tile >> bit) & 1;
        rank = 4*rank + 2*(p.x ^ p.y) + p.y;
    }
    vec4 c = texture(u_tex0, gl_FragCoord.xy/u_resolution);
    float brightness = dot(c.rgb, vec3(1./3.));
    outColor = vec4(c.rgb*step((float(rank)+0.5)/64., brightness), c.a);
}
