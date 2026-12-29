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

// Compact scene variant. Start at the first visible row, wrap once and
// let Metal clip partial rows. Prefix traversal stays off the pixel path.
struct PackedScene {
    uint colors[64];
    ushort prefix[36];
    uint2 quads[32 * 80];
};
static_assert(sizeof(PackedScene) == 20808, "incompatible scene header");

vertex Varyings packedVertex(constant Viewport &v [[buffer(0)]],
                             device const PackedScene &s [[buffer(1)]],
                             uint corner [[vertex_id]], uint id [[instance_id]]) {
    uint index = uint(s.prefix[v.offset / 96u]) + id;
    uint end = s.prefix[32];
    bool wrap = index >= end;
    uint2 q = s.quads[wrap ? index - end : index];
    uint x = q.x & 0x3fffu;
    uint y = ((q.x >> 14u) & 4095u) + (wrap ? 3072u : 0u);
    bool mask = (q.y & 0x80000000u) != 0;
    uint2 size = mask ? uint2((q.y >> 16) & 255u, (q.y >> 24) & 127u)
                      : uint2(q.y & 65535u, q.y >> 16);
    uint2 uv = mask ? uint2(q.y & 255u, (q.y >> 8) & 255u) : uint2(0);
    uint2 delta = uint2(corner & 1, corner >> 1) * size;
    float2 p = float2(uint2(x, y) + delta) - float2(0, v.offset);
    float2 xy = fma(p, float2(2.0f, -2.0f) / float2(v.width, v.height), float2(-1, 1));
    half3 rgb = half3(as_type<uchar4>(s.colors[q.x >> 26]).zyx) / 255.0h;
    return {float4(xy, 0, 1), float2(uv + delta), rgb, mask ? 0u : 1u};
}

fragment half4 packedFragment(Varyings in [[stage_in]], texture2d<half,access::read> atlas [[texture(0)]]) {
    if (in.solid) return half4(in.color, 1);
    half a = atlas.read(uint2(in.uv)).r;
    return half4(in.color * a, a);
}

// A vertical subpixel translation in a single render pass. Expanded glyph
// quads read two rows within their own cell. Opaque full-width row endings
// stay filled until the next row blends its incoming top edge over them.
struct GlideVaryings {
    float4 position [[position]];
    float2 local;
    half3 color [[flat]];
    half fraction [[flat]];
    uint2 origin [[flat]];
    uint height [[flat]];
    uint kind [[flat]];
};

vertex GlideVaryings glideVertex(constant Viewport &v [[buffer(0)]],
                                 device const Quad *quads [[buffer(1)]],
                                 uint corner [[vertex_id]], uint id [[instance_id]]) {
    constexpr uint per = 80, step = 96;
    uint offset = v.offset & 65535u;
    uint f = v.offset >> 16;
    Quad q = quads[(id + (offset / step) * per) % (v.rows * per)];
    uint extra = f && q.h ? 1u : 0u;
    float2 local = float2(uint2(corner & 1, corner >> 1) * uint2(q.w, q.h + extra));
    local.y -= float(extra);
    float2 p = local + float2(q.x, q.y + id / per * step);
    p.y -= float(offset % step);
    float2 xy = fma(p, float2(2.0f, -2.0f) / float2(v.width, v.height), float2(-1, 1));
    half3 rgb = half3(as_type<uchar4>(q.color).zyx) / 255.0h;
    bool rowEnd = q.x == 0 && q.w == v.width && q.y + q.h == step;
    return {float4(xy, 0, 1), local, rgb, half(float(f) / 65536.0f), uint2(q.u, q.v),
            q.h, q.u == 65535u ? (rowEnd ? 2u : 1u) : 0u};
}
fragment half4 glideFragment(GlideVaryings in [[stage_in]], texture2d<half,access::read> atlas [[texture(0)]]) {
    int y = int(floor(in.local.y));
    half f = in.fraction;
    half a;
    if (in.kind != 0u) {
        a = y < 0 ? f : ((in.kind == 1u && y + 1 == int(in.height)) ? 1.0h - f : 1.0h);
    } else {
        uint x = in.origin.x + uint(in.local.x);
        a = y < 0 ? 0.0h : atlas.read(uint2(x, in.origin.y + uint(y))).r;
        if (f > 0) {
            half b = y + 1 < int(in.height) ? atlas.read(uint2(x, in.origin.y + uint(y + 1))).r : 0.0h;
            a = mix(a, b, f);
        }
    }
    return half4(in.color * a, a);
}

// The R8 mask has an empty row between successive shelves. X is snapped
// to the texel center. Only the vertical pair contributes to this sample.
fragment half4 linearFragment(GlideVaryings in [[stage_in]], texture2d<half> atlas [[texture(0)]]) {
    int y = int(floor(in.local.y));
    half f = in.fraction;
    half a;
    if (in.kind != 0u) {
        a = y < 0 ? f : ((in.kind == 1u && y + 1 == int(in.height)) ? 1.0h - f : 1.0h);
    } else {
        constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_zero);
        float2 at = float2(in.origin) + floor(in.local) + float2(0.5f, 0.5f + float(f));
        a = atlas.sample(s, at).r;
    }
    return half4(in.color * a, a);
}

// Same blending and texel addresses as linearFragment. The compact
// variant visits live instances only, in their original paint order.
vertex GlideVaryings compactVertex(constant Viewport &v [[buffer(0)]],
                                    device const PackedScene &s [[buffer(1)]],
                                    uint corner [[vertex_id]], uint id [[instance_id]]) {
    uint offset = v.offset & 65535u;
    uint f = v.offset >> 16;
    uint index = uint(s.prefix[offset / 96u]) + id;
    uint end = s.prefix[32];
    bool wrap = index >= end;
    uint2 q = s.quads[wrap ? index - end : index];
    uint x = q.x & 16383u;
    uint y = ((q.x >> 14u) & 4095u) + (wrap ? 3072u : 0u);
    bool mask = (q.y & 0x80000000u) != 0;
    uint2 size = mask ? uint2((q.y >> 16) & 255u, (q.y >> 24) & 127u)
                      : uint2(q.y & 65535u, q.y >> 16);
    uint2 uv = uint2(q.y & 255u, (q.y >> 8) & 255u);
    uint extra = f ? 1u : 0u;
    float2 local = float2(uint2(corner & 1, corner >> 1) * (size + uint2(0, extra)));
    local.y -= float(extra);
    float2 p = local + float2(x, int(y) - int(offset));
    float2 xy = fma(p, float2(2.0f, -2.0f) / float2(v.width, v.height), float2(-1, 1));
    half3 rgb = half3(as_type<uchar4>(s.colors[q.x >> 26]).zyx) / 255.0h;
    bool rowEnd = !x && size.x == v.width && (y + size.y) % 96u == 0;
    return {float4(xy, 0, 1), local, rgb, half(float(f) / 65536.0f), uv, size.y,
            mask ? 0u : rowEnd ? 2u : 1u};
}

struct SpanScene {
    uint colors[64];
    ushort prefix[36];
    uint2 quads[4000];
};
static_assert(sizeof(SpanScene) == 32328, "incompatible span layout");

struct SpanVaryings {
    float4 position [[position]];
    float2 uv;
    half3 front [[flat]];
    half3 back [[flat]];
    half fraction [[flat]];
    uint mask [[flat]];
};

vertex SpanVaryings spanVertex(constant Viewport &v [[buffer(0)]],
                               device const SpanScene &s [[buffer(1)]],
                               uint corner [[vertex_id]], uint id [[instance_id]]) {
    uint offset = v.offset & 65535u;
    half f = half(float(v.offset >> 16) / 65536.0f);
    uint index = uint(s.prefix[offset / 96u]) + id;
    uint end = s.prefix[32];
    bool wrap = index >= end;
    uint2 q = s.quads[wrap ? index - end : index];
    uint mask = q.y >> 31;
    int y = int((q.x >> 14) & 4095u) + (wrap ? 3072 : 0) - int(offset);
    uint2 size = mask ? uint2(((q.y >> 15) & 15u) + 1, ((q.y >> 19) & 31u) + 2)
                      : uint2(q.y & 65535u, (q.y >> 16) & 127u);
    float2 local = float2(uint2(corner & 1, corner >> 1) * size);
    local.y -= float(mask);
    float2 p = local + float2(q.x & 16383u, y);
    float2 xy = fma(p, float2(2.0f, -2.0f) / float2(v.width, v.height), float2(-1, 1));
    half3 a = half3(as_type<uchar4>(s.colors[q.x >> 26]).zyx) / 255.0h;
    // The baseline premultiplies with half precision. Its destination
    // is a normalized byte from tile memory. Convert that through float
    // so it rounds the same way before the final half-precision FMA.
    half3 b = half3(float3(as_type<uchar4>(s.colors[(q.y >> 24) & 63]).zyx) / 255.0f);
    half coverage = (q.y & (1u << 30)) ? 1.0h - f : f;
    half3 edge = fma(b, 1.0h - coverage, a * coverage);
    bool transition = !mask && (q.y & (1u << 23));
    float2 uv = local + float2(q.y & 127u, (q.y >> 7) & 255u);
    return {float4(xy, 0, 1), uv, transition ? edge : a, b, f, mask};
}

fragment half4 spanFragment(SpanVaryings in [[stage_in]], texture2d<half> atlas [[texture(0)]]) {
    if (!in.mask) return half4(in.front, 1.0h);
    constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_zero);
    half coverage = atlas.sample(s, floor(in.uv) + float2(0.5f, 0.5f + float(in.fraction))).r;
    return half4(fma(in.back, 1.0h - coverage, in.front * coverage), 1.0h);
}

// Cached color controls use a single native-size image. Repeat only in
// the vertical direction. Both kernels sample the same two adjacent rows.
static inline half4 cachedSample(texture2d<half> strip, uint2 p, uint offset) {
    constexpr sampler s(coord::normalized, filter::linear, s_address::clamp_to_edge, t_address::repeat);
    uint y = p.y + (offset & 65535u);
    float f = float(offset >> 16) / 65536.0f;
    float2 uv = float2(float(p.x) + 0.5f, float(y) + 0.5f + f);
    return strip.sample(s, uv / float2(strip.get_width(), strip.get_height()), level(0));
}
fragment half4 cacheFragment(BlitVaryings in [[stage_in]], texture2d<half> strip [[texture(0)]]) {
    return cachedSample(strip, uint2(in.position.xy), in.offset);
}
kernel void cacheCompute(constant Viewport &v [[buffer(0)]], texture2d<half> strip [[texture(0)]],
                         texture2d<half, access::write> output [[texture(1)]],
                         uint2 p [[thread_position_in_grid]]) {
    output.write(cachedSample(strip, p, v.offset), p);
}

// Material separation. The fill fragment has a single flat input and no
// sampler. Both materials are opaque and target the same color attachment.
struct BatchScene {
    uint colors[64];
    ushort fill[36], mask[36];
    uint2 quads[4000];
};
static_assert(sizeof(BatchScene) == 32400, "incompatible material ranges");

struct FillVaryings {
    float4 position [[position]];
    half3 rgb [[flat]];
};

vertex FillVaryings fillVertex(constant Viewport &v [[buffer(0)]],
                              device const BatchScene &s [[buffer(1)]],
                              uint corner [[vertex_id]], uint id [[instance_id]]) {
    uint offset = v.offset & 65535u;
    uint index = uint(s.fill[offset / 96u]) + id;
    uint end = s.fill[32];
    bool wrap = index >= end;
    uint2 q = s.quads[wrap ? index - end : index];
    int y = int((q.x >> 14) & 4095u) + (wrap ? 3072 : 0) - int(offset);
    uint2 size = uint2(q.y & 65535u, (q.y >> 16) & 127u);
    float2 p = float2(uint2(corner & 1, corner >> 1) * size) + float2(q.x & 16383u, y);
    float2 xy = fma(p, float2(2.0f, -2.0f) / float2(v.width, v.height), float2(-1, 1));
    half3 a = half3(as_type<uchar4>(s.colors[q.x >> 26]).zyx) / 255.0h;
    half3 b = half3(float3(as_type<uchar4>(s.colors[(q.y >> 24) & 63]).zyx) / 255.0f);
    half f = half(float(v.offset >> 16) / 65536.0f);
    half coverage = (q.y & (1u << 30)) ? 1.0h - f : f;
    half3 edge = fma(b, 1.0h - coverage, a * coverage);
    return {float4(xy, 0, 1), (q.y & (1u << 23)) ? edge : a};
}

fragment half4 fillFragment(FillVaryings in [[stage_in]]) {
    return half4(in.rgb, 1.0h);
}

struct TextVaryings {
    float4 position [[position]];
    float2 uv;
    half3 front [[flat]];
    half3 back [[flat]];
    half fraction [[flat]];
};

vertex TextVaryings textVertex(constant Viewport &v [[buffer(0)]],
                              device const BatchScene &s [[buffer(1)]],
                              uint corner [[vertex_id]], uint id [[instance_id]]) {
    uint offset = v.offset & 65535u;
    uint index = uint(s.mask[offset / 96u]) + id;
    uint end = s.mask[32];
    bool wrap = index >= end;
    uint2 q = s.quads[s.fill[32] + (wrap ? index - end : index)];
    int y = int((q.x >> 14) & 4095u) + (wrap ? 3072 : 0) - int(offset);
    uint2 size = uint2(((q.y >> 15) & 15u) + 1, ((q.y >> 19) & 31u) + 2);
    float2 local = float2(uint2(corner & 1, corner >> 1) * size);
    local.y -= 1.0f;
    float2 p = local + float2(q.x & 16383u, y);
    float2 xy = fma(p, float2(2.0f, -2.0f) / float2(v.width, v.height), float2(-1, 1));
    half3 a = half3(as_type<uchar4>(s.colors[q.x >> 26]).zyx) / 255.0h;
    half3 b = half3(float3(as_type<uchar4>(s.colors[(q.y >> 24) & 63]).zyx) / 255.0f);
    float2 uv = local + float2(q.y & 127u, (q.y >> 7) & 255u);
    return {float4(xy, 0, 1), uv, a, b, half(float(v.offset >> 16) / 65536.0f)};
}

fragment half4 textFragment(TextVaryings in [[stage_in]], texture2d<half> atlas [[texture(0)]]) {
    constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_zero);
    half coverage = atlas.sample(s, floor(in.uv) + float2(0.5f, 0.5f + float(in.fraction))).r;
    return half4(fma(in.back, 1.0h - coverage, in.front * coverage), 1.0h);
}

// A compute-only alternative for a static group. No rendered backing strip.
// All data after the fixed header is a tightly sized array of 16-bit owners.
struct LookupScene {
    SpanScene source;
    uint lines[3072];
    half4 ink[64], paper[64];
};
static_assert(sizeof(LookupScene) == 45640, "compute table ABI");

template<typename Colors>
inline half4 shadeOwner(uint id, device const LookupScene &scene, device const Colors &colors,
                         constant Viewport &v, texture2d<half> atlas, uint2 p, uint y) {
    half3 rgb;
    if (id < 64u) {
        rgb = colors.ink[id].xyz;
    } else {
        uint2 q = scene.source.quads[id - 64u];
        half3 front = colors.ink[q.x >> 26].xyz;
        half3 back = colors.paper[(q.y >> 24) & 63].xyz;
        half fraction = half(float(v.offset >> 16) / 65536.0f);
        half coverage = q.y & (1u << 30) ? 1.0h - fraction : fraction;
        if (q.y & (1u << 31)) {
            int2 local = int2(p.x, y) - int2(q.x & 16383u, (q.x >> 14) & 4095u);
            float2 uv = float2(local) + float2(q.y & 127u, (q.y >> 7) & 255u);
            constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_zero);
            coverage = atlas.sample(s, uv + float2(0.5f, 0.5f + float(fraction)), level(0)).r;
        }
        rgb = fma(back, 1.0h - coverage, front * coverage);
    }
    return half4(rgb, 1.0h);
}

kernel void lookupCompute(constant Viewport &v [[buffer(0)]],
                          device const ushort *data [[buffer(1)]],
                          texture2d<half> atlas [[texture(0)]],
                          texture2d<half, access::write> output [[texture(1)]],
                          uint2 p [[thread_position_in_grid]]) {
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    device const LookupScene &scene = *reinterpret_cast<device const LookupScene *>(data);
    device const ushort *line = data + sizeof(LookupScene) / sizeof(ushort) + scene.lines[y];
    uint id = line[p.x / 32u];
    if (id & 32768u) id = line[(id - 32768u) + (p.x & 31u)];
    output.write(shadeOwner(id, scene, scene, v, atlas, p, y), p);
}

// Most groups are a single opaque color. Encode it in the first read so
// those pixels avoid the chain of line, group and palette fetches.
inline half4 shadeMap(uint entry, device const uint *data, uint groups,
                       constant Viewport &v, texture2d<half> atlas, uint2 p, uint y) {
    if (!(entry & 0xc0000000u)) {
        return half4(half3(as_type<uchar4>(entry).zyx) / 255.0h, 1.0h);
    }
    device const uint *body = data + groups * 3072u;
    device const LookupScene &scene = *reinterpret_cast<device const LookupScene *>(body);
    uint id = entry & 0x3fffffffu;
    if (entry & 0x80000000u) {
        device const ushort *words = reinterpret_cast<device const ushort *>(body + sizeof(LookupScene) / 4u);
        id = words[id + (p.x & 31u)];
    }
    return shadeOwner(id, scene, scene, v, atlas, p, y);
}

kernel void mapCompute(constant Viewport &v [[buffer(0)]],
                       device const uint *data [[buffer(1)]],
                       texture2d<half> atlas [[texture(0)]],
                       texture2d<half, access::write> output [[texture(1)]],
                       uint2 p [[thread_position_in_grid]]) {
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    uint groups = (v.width + 31u) / 32u;
    uint entry = data[y * groups + p.x / 32u];
    output.write(shadeMap(entry, data, groups, v, atlas, p, y), p);
}

kernel void pairCompute(constant Viewport &v [[buffer(0)]],
                        device const uint *data [[buffer(1)]],
                        texture2d<half> atlas [[texture(0)]],
                        texture2d<half, access::write> output [[texture(1)]],
                        uint2 tid [[thread_position_in_grid]]) {
    uint2 p = uint2(tid.x * 2u, tid.y);
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    uint groups = (v.width + 31u) / 32u;
    uint entry = data[y * groups + p.x / 32u];
    half4 left = shadeMap(entry, data, groups, v, atlas, p, y);
    output.write(left, p);
    p.x += 1u;
    if (p.x < v.width) {
        // An aligned pair can never straddle a 32-column group.
        half4 right = (entry & 0xc0000000u) ? shadeMap(entry, data, groups, v, atlas, p, y) : left;
        output.write(right, p);
    }
}

// Same ownership index as mapCompute. In a group with immutable shape
// the solid cells carry palette IDs. A new generation is one small binding.
struct LookupColors {
    half4 ink[64], paper[64];
};
static_assert(sizeof(LookupColors) == 1024, "Metal colors ABI");
kernel void paintCompute(constant Viewport &v [[buffer(0)]],
                         device const LookupColors &colors [[buffer(1)]],
                         device const uint *data [[buffer(2)]],
                         texture2d<half> atlas [[texture(0)]],
                         texture2d<half, access::write> output [[texture(1)]],
                         uint2 p [[thread_position_in_grid]]) {
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    uint groups = (v.width + 31u) / 32u;
    uint entry = data[y * groups + p.x / 32u];
    device const uint *body = data + groups * 3072u;
    device const LookupScene &scene = *reinterpret_cast<device const LookupScene *>(body);
    uint id = entry & 0x3fffffffu;
    if (entry & 0x80000000u) {
        device const ushort *words = reinterpret_cast<device const ushort *>(body + sizeof(LookupScene) / 4u);
        id = words[id + (p.x & 31u)];
    }
    output.write(shadeOwner(id, scene, colors, v, atlas, p, y), p);
}
