#include <metal_stdlib>
using namespace metal;

struct Viewport {
    uint width, height, offset, rows;
};
struct Quad {
    ushort x, y, w, h, u, v;
    uint color;
};
static_assert(sizeof(Quad) == 16, "incompatible geometry");
struct Varyings {
    float4 position [[position]];
    float2 uv;
    half3 color [[flat]];
    uint solid [[flat]];
};

vertex Varyings glyphVertex(constant Viewport &v [[buffer(0)]],
                            device const Quad *quads [[buffer(1)]],
                            uint corner [[vertex_id]], uint id [[instance_id]]) {
    constexpr uint per = 80, step = 96;
    uint index = (id + (v.offset / step) * per) % (v.rows * per);
    Quad q = quads[index];
    uint2 delta = uint2(corner & 1, corner >> 1) * uint2(q.w, q.h);
    float2 p = float2(uint2(q.x, q.y + (id / per) * step) + delta);
    p.y -= float(v.offset % step);
    float2 xy = fma(p, float2(2.0f, -2.0f) / float2(v.width, v.height), float2(-1, 1));
    half3 rgb = half3(as_type<uchar4>(q.color).zyx) / 255.0h;
    return {float4(xy, 0, 1), float2(uint2(q.u, q.v) + delta), rgb, q.u == 65535u ? 1u : 0u};
}

fragment half4 glyphFragment(Varyings in [[stage_in]], texture2d<half, access::read> atlas [[texture(0)]]) {
    half a = in.solid ? 1.0h : atlas.read(uint2(in.uv)).r;
    return half4(in.color * a, a);
}

struct BlitVaryings {
    float4 position [[position]];
    uint offset [[flat]];
};

vertex BlitVaryings stripVertex(constant Viewport &v [[buffer(0)]], uint i [[vertex_id]]) {
    return {float4(i == 2 ? 3 : -1, i == 1 ? 3 : -1, 0, 1), v.offset};
}

fragment half4 stripFragment(BlitVaryings in [[stage_in]], texture2d<half, access::read> strip [[texture(0)]]) {
    uint2 p = uint2(in.position.xy);
    p.y = (p.y + in.offset) % strip.get_height();
    return strip.read(p);
}
