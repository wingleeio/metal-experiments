#include <metal_stdlib>
using namespace metal;

// Includes the first repeated row for filtering at the wrap. No texture
// format conversions or normalized-coordinate scaling at the seam.
kernel void dmWrite(constant uint4 &v [[buffer(0)]],
                    texture2d<half> page [[texture(0)]],
                    texture2d<half,access::write> dst [[texture(1)]],
                    uint2 p [[thread_position_in_grid]]) {
    uint period=v.w&65535u;
    uint y=p.y+(v.z>>16);
    if(y>=period)y-=period;
    float f=float(v.z&65535u)*(1.f/65536.f);
    constexpr sampler s(coord::pixel,filter::linear,address::clamp_to_edge);
    half4 color=page.sample(s,float2(p.x,y)+float2(.5f,.5f+f),level(0));
    if(v.w>>31)p.y=v.y-1u-p.y;
    dst.write(color,p);
}
