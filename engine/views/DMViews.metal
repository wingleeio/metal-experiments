#include <metal_stdlib>
using namespace metal;

struct DMLinearPage { uint width, height, period, reverse; };

// One-time conversion into the order the consumer reads. The duplicate
// rows after the period let even a wrapping viewport use one texture.
kernel void dmPrepareViews(constant DMLinearPage &p [[buffer(0)]],
                           texture2d<half, access::read> src [[texture(0)]],
                           texture2d<half, access::write> linearPage [[texture(1)]],
                           uint2 gid [[thread_position_in_grid]]) {
    if (gid.x >= p.width || gid.y >= p.height) return;
    uint row = gid.y >= p.period ? gid.y - p.period : gid.y;
    if (p.reverse) row = p.period - row - 1;
    linearPage.write(src.read(uint2(gid.x, row)), gid);
}
