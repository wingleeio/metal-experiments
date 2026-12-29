#include <metal_stdlib>
using namespace metal;

struct ColumnVertex { float4 position [[position]]; uint4 params [[flat]]; };

vertex ColumnVertex dmTableVertex(uint id [[vertex_id]], constant uint4 &v [[buffer(0)]]) {
    float2 p(id==1 ? 3.f : -1.f, id==2 ? 3.f : -1.f);
    return {float4(p,0,1),v};
}

vertex ColumnVertex dmStripVertex(uint id [[vertex_id]], uint i [[instance_id]],
                                  constant uint4 &v [[buffer(0)]],
                                  device const ushort4 *runs [[buffer(1)]]) {
    uint4 span=uint4(runs[i]);
    float x=(id & 1u) ? span.y : span.x;
    float2 p(2.f*x/float(v.x & 65535u)-1.f,(id & 2u) ? 1.f : -1.f);
    uint key=span.w ? (0x80000000u | span.z) : (span.x-span.z);
    return {float4(p,0,1),uint4(v.xyz,key)};
}

inline half4 dmColumnSample(ColumnVertex in, uint x, texture2d<half> page) {
    uint y=uint(in.position.y);
    if (in.params.x>>31) y=(in.params.y&65535u)-1u-y;
    y+=in.params.z>>16;
    uint period=in.params.y>>16;
    if(y>=period)y-=period;
    float f=float(in.params.z&65535u)*(1.f/65536.f);
    constexpr sampler s(coord::pixel,filter::linear,address::clamp_to_edge);
    return page.sample(s,float2(x,y)+float2(.5f,.5f+f),level(0));
}

fragment half4 dmStripSample(ColumnVertex in [[stage_in]],texture2d<half> page [[texture(0)]]) {
    uint key=in.params.w;
    uint x=(key>>31) ? (key&65535u) : uint(in.position.x)-key;
    return dmColumnSample(in,x,page);
}

fragment half4 dmTableSample(ColumnVertex in [[stage_in]],device const ushort *column [[buffer(0)]],
                             texture2d<half> page [[texture(0)]]) {
    return dmColumnSample(in,column[uint(in.position.x)],page);
}
