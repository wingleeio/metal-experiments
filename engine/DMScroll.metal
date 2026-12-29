#include <metal_stdlib>
using namespace metal;

struct DMViewport { uint width, height, q16, flags; };
struct DMVertex { float4 position [[position]]; uint4 bounds [[flat]]; };

vertex DMVertex dmVertex(uint i [[vertex_id]], constant DMViewport &v [[buffer(0)]]) {
    float2 p = float2(i == 1 ? 3.f : -1.f, i == 2 ? 3.f : -1.f);
    return {float4(p, 0, 1), uint4(v.width, v.height, v.q16, v.flags)};
}

inline uint2 dmSource(DMVertex v) {
    uint period = v.bounds.w & 0xffffu;
    uint y = uint(v.position.y);
    if (v.bounds.w >> 31) y = v.bounds.y - 1u - y;
    y += v.bounds.z >> 16;
    if (y >= period) y -= period;
    return uint2(v.position.x, y);
}

fragment half4 dmFull(DMVertex v [[stage_in]], texture2d<half> sheet [[texture(0)]]) {
    constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_edge);
    float f = float(v.bounds.z & 65535u) * (1.f / 65536.f);
    return sheet.sample(s, float2(dmSource(v)) + float2(.5f, .5f + f), level(0));
}

fragment half4 dmPacked(DMVertex v [[stage_in]], device const ushort *map [[buffer(0)]],
                        texture2d<half> sheet [[texture(0)]]) {
    constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_edge);
    uint2 p = dmSource(v);
    uint row = map[v.bounds.x + p.y];
    float f = (row & 32768u) ? 0.f : float(v.bounds.z & 65535u) * (1.f / 65536.f);
    return sheet.sample(s, float2(float(map[p.x]) + .5f, float(row & 32767u) + .5f + f), level(0));
}
