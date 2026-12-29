// Use the same library for the two controls. The new kernels are only
// linked into the standalone offscreen executable in build/compact.
#include "../../src/scroll.metal"

struct Operations {
    LookupColors colors;
    uint op[4064];
};
static_assert(sizeof(Operations) == 17280, "dictionary ABI");

inline half4 material(uint op, device const LookupColors &colors, texture2d<half> atlas, constant Viewport &v,
                      uint x, uint y) {
    if (!(op & (1u << 30))) return half4(half3(as_type<uchar4>(op).zyx) / 255.h, 1.h);
    half3 a = colors.ink[(op >> 22) & 63].xyz;
    half3 b = colors.paper[(op >> 16) & 63].xyz;
    half f = half(float(v.offset >> 16) / 65536.f);
    half coverage = (op & (1u << 28)) ? 1.h - f : f;
    if (op & (1u << 29)) {
        constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_zero);
        uint u = (x + op) & 127u;
        int t = int((y + (op >> 7)) & 511u) - 1;
        coverage = atlas.sample(s, float2(float(u) + .5f, float(t) + (.5f + float(f))), level(0)).r;
    }
    return half4(fma(b, 1.h - coverage, a * coverage), 1.h);
}

kernel void shortCompute(constant Viewport &v [[buffer(0)]], device const Operations &s [[buffer(1)]],
                         texture2d<half> atlas [[texture(0)]],
                         texture2d<half, access::write> dest [[texture(1)]],
                         uint2 p [[thread_position_in_grid]]) {
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    uint groups = (v.width + 31) >> 5;
    device const ushort *base = reinterpret_cast<device const ushort *>(&s + 1);
    uint code = base[y * groups + (p.x >> 5)];
    if (code & 32768u) code = base[groups * 3072u + ((code - 32768u) << 5) + (p.x & 31u)];
    dest.write(material(s.op[code], s.colors, atlas, v, p.x, y), p);
}

kernel void directCompute(constant Viewport &v [[buffer(0)]], device const LookupColors &colors [[buffer(1)]],
                          texture2d<half> atlas [[texture(0)]],
                          texture2d<half, access::write> dest [[texture(1)]],
                          uint2 p [[thread_position_in_grid]]) {
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    uint groups = (v.width + 31) >> 5;
    device const uint *base = reinterpret_cast<device const uint *>(&colors + 1);
    uint op = base[y * groups + (p.x >> 5)];
    if (op & (1u << 31)) op = base[groups * 3072u + (op & 0x7fffffffu) + (p.x & 31u)];
    dest.write(material(op, colors, atlas, v, p.x, y), p);
}
