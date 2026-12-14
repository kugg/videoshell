#version 330 core
uniform vec2 u_resolution;
uniform sampler2D u_tex0;
uniform sampler2D u_distance;
uniform float u_phase;
out vec4 outColor;

vec2 uv(vec3 p) { return p.xy*u_resolution.y/u_resolution+0.5; }
float solid(vec3 p) {
    vec2 bounds = abs(p.xy)-0.5*u_resolution/u_resolution.y;
    float d = texture(u_distance,uv(p)).r;
    return max(max(bounds.x,bounds.y),max(d,abs(p.z)-0.045));
}

void main() {
    const float tau = 6.28318530718;
    float t = tau*u_phase;
    vec2 view = 1.3*(gl_FragCoord.xy-0.5*u_resolution)/u_resolution.y;
    float reach = 1.+u_resolution.x/u_resolution.y;
    vec3 p = vec3(view,-reach);
    vec3 ray = vec3(0.,0.,1.);
    mat2 spin = mat2(cos(t),sin(t),-sin(t),cos(t));
    p.xz = spin*p.xz;
    ray.xz = spin*ray.xz;
    float eps = 0.55/u_resolution.y;
    float travel = 0.;
    for (int i=0; i<128; ++i) {
        float d = solid(p);
        if (d < eps) {
            vec3 c = texture(u_tex0, uv(p)).rgb;
            vec3 edge = vec3(0.11,0.28,0.4);
            float face = smoothstep(0.04-eps,0.045-eps,abs(p.z));
            outColor = vec4(mix(edge,c,face)*(0.6+0.4*abs(cos(t))),1.);
            return;
        }
        float stepSize = max(eps,0.75*d);
        travel += stepSize;
        if (travel > 2.*reach) break;
        p += ray*stepSize;
    }
    discard;
}
