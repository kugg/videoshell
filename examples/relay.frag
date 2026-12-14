#version 330 core
// A rotating stack of open arcs for testing the alpha channel and loop seam.
uniform vec2 u_resolution;
uniform float u_phase;
out vec4 outColor;
void main() {
    vec2 p = (2.*gl_FragCoord.xy-u_resolution)/u_resolution.y;
    float r = length(p);
    float ring = floor(r*10.0);
    float phase = 6.28318530718*u_phase;
    float a = atan(p.y,p.x) + phase*(1.+mod(ring,2.)) + ring*.8;
    float gap = smoothstep(-.4,-.31,cos(a));
    float ink = smoothstep(.16,.25,fract(10.*r))*(1.-smoothstep(.76,.85,fract(10.*r)));
    vec3 paint = mix(vec3(1.,.32,.08),vec3(.18,.9,.95),.5+.5*cos(ring*.64+phase));
    outColor = vec4(paint, ink*gap*step(.18,r)*step(r,.89));
}
