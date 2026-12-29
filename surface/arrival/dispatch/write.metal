#include "../direct/page.metal"

// Positions are unsigned Q16. Reverse the destination row to match
// CARenderer and the render pass without needing a blit or another pass.
inline uint2 sourcePixel(constant Viewport &v, uint2 p) {
    uint y = p.y + (v.offset >> 16);
    return uint2(p.x, y >= 3072u ? y - 3072u : y);
}

kernel void pageSample(constant Viewport &v [[buffer(0)]],
                       texture2d<half> page [[texture(0)]],
                       texture2d<half, access::write> output [[texture(1)]],
                       uint2 p [[thread_position_in_grid]]) {
    constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_edge);
    float f = float(v.offset & 65535u) * (1.f / 65536.f);
    float2 position = float2(sourcePixel(v, p)) + float2(.5f, .5f + f);
    output.write(page.sample(s, position, level(0)), uint2(p.x, v.height - 1u - p.y));
}

kernel void pageDecode(constant Viewport &v [[buffer(0)]],
                       device const LookupColors &colors [[buffer(1)]],
                       texture2d<half> atlas [[texture(0)]],
                       texture2d<half, access::write> output [[texture(1)]],
                       uint2 p [[thread_position_in_grid]]) {
    half4 c = sheetColor(colors, atlas, sourcePixel(v, p), v.width, v.offset & 65535u);
    output.write(c, uint2(p.x, v.height - 1u - p.y));
}
