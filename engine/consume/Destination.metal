// Included after the existing full-page render and worker programs.
kernel void dmForwardRows(constant Viewport &v [[buffer(0)]],
                          device const LookupColors &colors [[buffer(1)]],
                          texture2d<half> atlas [[texture(0)]],
                          texture2d<half, access::write> pixels [[texture(1)]],
                          uint2 p [[thread_position_in_grid]]) {
    uint y = p.y == 3072u ? 0 : p.y;
    pixels.write(sheetColor(colors, atlas, uint2(p.x, y), v.width, 0), p);
}

fragment half4 dmCopyView(DMVertex v [[stage_in]], texture2d<half, access::read> viewport [[texture(0)]]) {
    return viewport.read(uint2(v.position.xy));
}
