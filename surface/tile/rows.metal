#include "../compact/kernels.metal"
struct RowHeaders {
    LookupColors colors;
    uint start[3072];
};
static_assert(sizeof(RowHeaders)==13312,"row table ABI");
kernel void rowCompute(constant Viewport &v [[buffer(0)]], device const RowHeaders &s [[buffer(1)]],
                       texture2d<half> atlas [[texture(0)]], texture2d<half, access::write> dest [[texture(1)]],
                       uint2 p [[thread_position_in_grid]]) {
    uint y = p.y + (v.offset & 65535u);
    if (y >= 3072u) y -= 3072u;
    device const uint *data = reinterpret_cast<device const uint *>(&s + 1);
    uint op = data[s.start[y] + (p.x >> 5)];
    if (op & (1u << 31)) op = data[(op & 0x7fffffffu) + (p.x & 31u)];
    dest.write(material(op, s.colors, atlas, v, p.x, y), p);
}
