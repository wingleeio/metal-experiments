#include <metal_stdlib>
using namespace metal;
struct Viewport {
    uint width, height, offset, rows;
};
inline uint packedPixel(device const uint *data, uint x, uint y, uint width) {
    uint entry = data[y * ((width + 31u) / 32u) + (x >> 5)];
    return entry & 0x80000000u ? entry : data[entry + (x & 31u)];
}
kernel void bakedWords(constant Viewport &v [[buffer(0)]], device const uint *data [[buffer(1)]],
                       texture2d<half, access::write> output [[texture(1)]],
                       uint2 p [[thread_position_in_grid]]) {
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    uint c = packedPixel(data, p.x, y, v.width);
    half4 a = half4(as_type<uchar4>(c).zyxw);
    if (v.offset >> 16) {
        uint c2 = packedPixel(data, p.x, (y + 1) % 3072u, v.width);
        a = mix(a, half4(as_type<uchar4>(c2).zyxw), half(float(v.offset >> 16) * (1.f / 65536.0f)));
    }
    output.write(a * (1.h / 255.h), p);
}
kernel void bakedTiles(constant Viewport &v [[buffer(0)]], device const uint *data [[buffer(1)]],
                       texture2d<half> source [[texture(0)]],
                       texture2d<half, access::write> output [[texture(1)]],
                       uint2 p [[thread_position_in_grid]]) {
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    uint c = data[y * ((v.width + 31u) / 32u) + (p.x >> 5)];
    half4 result;
    if (c & 0x80000000u)
        result = half4(as_type<uchar4>(c).zyxw) * (1.h / 255.h);
    else {
        constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_edge);
        uint x = ((c & 63u) << 5) + (p.x & 31);
        result = source.sample(
            s, float2(x + .5f, float((c >> 6u) * 2u) + .5f + float(v.offset >> 16) * (1.f / 65536.f)),
            level(0));
    }
    output.write(result, p);
}
kernel void bakedStrip(constant Viewport &v [[buffer(0)]], texture2d<half> source [[texture(0)]],
                       texture2d<half, access::write> output [[texture(1)]],
                       uint2 p [[thread_position_in_grid]]) {
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_edge);
    half4 c = source.sample(s, float2(p.x + .5f, y + .5f + float(v.offset >> 16) * (1.f / 65536.f)), level(0));
    output.write(c, p);
}
