#include "../../../src/scroll.metal"

// Dream sets the same 16-byte viewport as the other render passes.
// Draw one full-screen triangle. Keep y inverted to match CARenderer.
struct SheetVertex {
    float4 position [[position]];
    uint4 bounds [[flat]];
};

vertex SheetVertex sheetVertex(uint id [[vertex_id]], constant Viewport &v [[buffer(0)]]) {
    float2 p=float2(id==1 ? 3.f : -1.f,id==2 ? 3.f : -1.f);
    return SheetVertex{float4(p,0,1),uint4(v.width,v.height,v.offset,0)};
}
inline uint2 sheetPixel(SheetVertex in) {
    uint y=in.bounds.y-1u-uint(in.position.y)+(in.bounds.z>>16);
    if (y>=3072u) y-=3072u;
    return uint2(in.position.x,y);
}
inline half4 sheetColor(device const LookupColors &colors,texture2d<half> atlas, uint2 p, uint width, uint fraction) {
    uint groups=(width+31u)>>5;
    device const uint *base=reinterpret_cast<device const uint *>(&colors+1);
    uint op=base[p.y*groups+(p.x>>5)];
    if (op&0x80000000u) op=base[groups*3072u+(op&0x7fffffffu)+(p.x&31u)];
    // The compact dictionary material in fragment scope.
    if (!(op & (1u << 30))) return half4(half3(as_type<uchar4>(op).zyx) / 255.h, 1.h);
    half3 a = colors.ink[(op >> 22) & 63].xyz;
    half3 b = colors.paper[(op >> 16) & 63].xyz;
    half f = half(float(fraction) / 65536.f);
    half coverage = (op & (1u << 28)) ? 1.h - f : f;
    if (op & (1u << 29)) {
        constexpr sampler s(coord::pixel, filter::linear, address::clamp_to_zero);
        uint u = (p.x + op) & 127u;
        int t = int((p.y + (op >> 7)) & 511u) - 1;
        coverage = atlas.sample(s, float2(float(u) + .5f, float(t) + (.5f + float(f))), level(0)).r;
    }
    return half4(fma(b, 1.h - coverage, a * coverage), 1.h);
}

fragment half4 sheetDictionary(SheetVertex in [[stage_in]], device const LookupColors &colors [[buffer(0)]],
                                texture2d<half> atlas [[texture(0)]]) {
    return sheetColor(colors,atlas,sheetPixel(in),in.bounds.x,in.bounds.z&65535u);
}

fragment half4 sheetFull(SheetVertex in [[stage_in]], texture2d<half> image [[texture(0)]]) {
    constexpr sampler s(coord::pixel,filter::linear,address::clamp_to_edge);
    float f=float(in.bounds.z&65535u)*(1.f/65536.f);
    return image.sample(s,float2(sheetPixel(in))+float2(.5f,.5f+f),level(0));
}

fragment half4 sheetPacked(SheetVertex in [[stage_in]], device const ushort *map [[buffer(0)]],
                           texture2d<half> image [[texture(0)]]) {
    constexpr sampler s(coord::pixel,filter::linear,address::clamp_to_edge);
    uint2 p=sheetPixel(in);
    uint row=map[in.bounds.x+p.y];
    float f=(row&32768u) ? 0.f : float(in.bounds.z&65535u)*(1.f/65536.f);
    return image.sample(s,float2(float(map[p.x])+.5f,float(row&32767u)+.5f+f),level(0));
}

// Paint once into the smaller private texture. Do not allocate a full
// page for this pass, even during preparation.
kernel void sheetPrepare(device const LookupColors &colors [[buffer(0)]],device const ushort *original [[buffer(1)]],
                         constant uint &width [[buffer(2)]],texture2d<half> atlas [[texture(0)]],
                         texture2d<half, access::write> pixels [[texture(1)]],uint2 p [[thread_position_in_grid]]) {
    uint2 xy=uint2(original[p.x],original[pixels.get_width()+p.y]);
    pixels.write(sheetColor(colors,atlas,xy,width,0),p);
}

