#include "../surface/arrival/direct/page.metal"
#include "DMScroll.metal"
#include "DMViews.metal"
#include "DMFilter.metal"

// Use the same Dream dictionary and atlas as the prepared full-width
// control. The first row is the last document row. Restart at the seam.
kernel void dmDirectRows(constant Viewport &v [[buffer(0)]],
                         device const LookupColors &colors [[buffer(1)]],
                         texture2d<half> atlas [[texture(0)]],
                         texture2d<half,access::write> pixels [[texture(1)]],
                         uint2 p [[thread_position_in_grid]]) {
    uint row = p.y >= 3072u ? p.y - 3072u : p.y;
    pixels.write(sheetColor(colors,atlas,uint2(p.x,3071u-row),v.width,0),p);
}
