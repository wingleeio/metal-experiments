"""Build only the new source path, preserving older measured host sources."""

from pathlib import Path

out = Path("build/page")
base = Path("build/admit/C")
s = Path("surface/relay/demo.m").read_text()
i = s.index("        // Finish the one-time paint")
j = s.index("        if (!owner) exit(2);", i)
s = (
    s[:i]
    + """        // One startup paint. The ordinary layer callback never rasterizes.
        SurfaceData data={0};
        BandPlan plan={0};
        owner=nil;
        if(narrow && useCards && Width==1531 && Height==961) {
            IOSurfaceRef compact=dmPagePaint(Width,true,4,32u<<20,&data,&plan);
            if(compact){
                if(verifiedLayout(&plan))owner=narrowPages(compact,&plan,Height,scale,1,true);
                CFRelease(compact);
            }
        }
        if(!owner) {
            IOSurfaceRef full=dmPagePaint(Width,useCards,0,32u<<20,&data,&plan);
            if(!full)exit(2);
            owner=relayPages(full,Width,Height,scale);
            CFRelease(full);
        }
"""
    + s[j:]
)
(out / "demo.m").write_text('#import "DMPagePaint.h"\n' + s)
s = (base / "bench.m").read_text()
i = s.index("static void prepareSource(void) {")
s = s[:i] + s[i:].replace("static void prepareSource(void)", "static void regularSource(void)", 1)
i = s.index("static void prepareCompositor")
s = (
    s[:i]
    + """static void prepareSource(void){
    const char *v=getenv("PAINT");
    assert(v && strlen(v)==1 && strchr("GCND",v[0]));
    limit=(v[0]=='D'||v[0]=='N')?4:0;
    center=limit>0;
    if(v[0]=='G'||v[0]=='N') {
        regularSource();
        return;
    }
    image[0]=dmPagePaint(W,true,limit,32u<<20,&page,&bands);
    assert(image[0] && page.bytes && !page.gpuSeconds && bands.count==limit);
    storageBytes=page.bytes;
    // Local Metal consumer and independent oracle start only after the
    // surface is complete. The application does not create these objects.
    device=MTLCreateSystemDefaultDevice();
    assert(device);
}
"""
    + s[i:]
)
(out / "bench.m").write_text('#import "DMPagePaint.h"\n' + s)
(out / "gpu.m").write_bytes((base / "gpu.m").read_bytes())
