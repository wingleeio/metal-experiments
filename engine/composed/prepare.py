"""Add the four source choices to the existing two-slot compositor harness."""

from pathlib import Path


def change(s, a, b):
    assert s.count(a) == 1, a
    return s.replace(a, b)


out = Path("build/composed")
out.mkdir(exist_ok=True, parents=True)
s = Path("build/page/bench.m").read_text()
s = change(
    s,
    "static void prepareSource(void){",
    """static void prepareSource(void){
    if(!cached){regularSource();return;}""",
)
(out / "bench.m").write_text(s)
s = Path("surface/arrival/admission/test.m").read_text()
s = change(
    s,
    "static void install(bool cancel) {",
    "static void install(bool cancel) {\n    if(!cached)return;",
)
s = change(
    s,
    "    assert(c && !drawing[slot] && c.commandQueue == caQueue);",
    """    assert(c && cached==(drawing[slot]==nil) && c.commandQueue==caQueue);""",
)
s = change(
    s,
    "    prior->caStart = c.GPUStartTime;",
    """    if(!cached){
        id<MTLCommandBuffer> a=drawing[slot];
        assert(a.commandQueue==caQueue && a.status!=MTLCommandBufferStatusError);
        if(a.status!=MTLCommandBufferStatusCompleted)return false;
        prior->start=a.GPUStartTime;
        prior->end=a.GPUEndTime;
        assert(prior->start>0 && prior->end>prior->start);
        drawing[slot]=nil;
    }
    prior->caStart = c.GPUStartTime;""",
)
s = change(
    s,
    "    submitFrame(r, slot, epoch + when, &noUpdate);",
    "    submitFrame(r, slot, epoch + when, cached ? &noUpdate : NULL);",
)
s = change(s, "returned,start,end,lease", "returned,start,end,lease,app_start,app_end,layer")
s = change(s, r'%.9f\n", i,', r'%.9f,%.9f,%.9f,%.9f\n", i,')
s = change(s, "r.caStart, r.caEnd, t.lease);", "r.caStart, r.caEnd, t.lease,r.start,r.end,r.layer);")
s = change(
    s,
    """    cached = YES;
    eventInit(&owner, true);
    prepareSource();""",
    """    cached=arm!='S';
    eventInit(&owner, true);
    double setupCPU=cpu(), setupWall=CACurrentMediaTime();
    @autoreleasepool { prepareSource(); }
    setupCPU=cpu()-setupCPU;
    setupWall=CACurrentMediaTime()-setupWall;
    uint64_t ready=memoryUsage().footprint;
    unsigned width=cached?bands.storage:W;
    unsigned height=cached?PERIOD+2:H;
    if(validation)fprintf(stderr,"SOURCE %c %u %u %zu\\n",arm,width,height,storageBytes);""",
)
s = change(
    s,
    "    if (!validation) {\n        printf(",
    r"""    if (!validation) {
        printf("{\"sheet_width\":%u,\"sheet_height\":%u,\"storage\":%zu,\"paint_ms\":%.6f,"
               "\"setup_ms\":%.6f,\"setup_cpu_ms\":%.6f,\"ready\":%llu,",
                width,height,storageBytes,totalPaint*1000.,setupWall*1000.,setupCPU*1000.,ready);
        printf(""",
)
s = change(s, r'"{\"arm\":\"%c', r'"\"arm\":\"%c')
s = change(
    s, "    CFRelease(image[0]);", "    CFRelease(image[0]);\n    if(!cached)CFRelease(image[1]);"
)
s = change(s, 'strchr("RGNA", argv[1][0])', 'strchr("SGCD", argv[1][0])')
s = change(
    s,
    "    protect = arm == 'N' || arm == 'A';",
    '    assert(getenv("PAINT") && arm==getenv("PAINT")[0]);',
)
a = s.index("#ifdef ORIGINAL_OWNER")
b = s.index("    loadTape();", a)
s = s[:a] + "    protect=!validation;\n" + s[b:]
(out / "client.m").write_text(s)
