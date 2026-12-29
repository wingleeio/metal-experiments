"""Apply the four worker variants to a validated ring build."""

from pathlib import Path


def changed(s, needle, replacement):
    assert s.count(needle) == 1, needle
    return s.replace(needle, replacement)


p = Path("build/peak")
p.mkdir(exist_ok=True)
base = Path("build/ring")
s = (base / "client.m").read_text()
s = changed(s, '#import "Viewport.h"', '#import "UsageTrace.h"\n#import "Viewport.h"')
s = changed(
    s,
    "    arm = argv[1][0];",
    """    arm='R';
    const char *value=getenv("WORKER");
    assert(value && strlen(value)==1 && strchr("ABCD",value[0]));
    version=value[0];
    workerLimit=version=='B'||version=='D'?1:8;""",
)
s = changed(
    s,
    "    setupCPU = cpu();",
    """    cpuZero=cpu();
    wallZero=CACurrentMediaTime();
    dmTraceStage("start");
    setupCPU = cpu();""",
)
s = changed(
    s,
    "    afterSetup = memoryUsage().footprint;",
    """    afterSetup = memoryUsage().footprint;
    if(!validation) {
        dmTraceStage("ready");
        unsigned n=0;
        for(unsigned i=0;i<operations;i++){
            if(ops[i].op||!ops[i].index)continue;
            @autoreleasepool {
                Tick r={.q=ops[i].q};
                viewportFrame(&r,0,NULL);
                assert(target && target.width==W && target.height==H);
            }
            if(!n++)dmTraceStage("first");
        }
        assert(n==1215 && patches.available==1);
        dmTraceStage("done");
        target=nil;
        patches=nil;
        ring=nil;
        dmTraceStage("released");
        dumpSamples();
        return close(timer);
    }""",
)
(p / "client.m").write_text(s)

s = (base / "Viewport.h").read_text()
s = changed(
    s,
    "    Renderer *r = make(GlideMap);",
    '    Renderer *r = make(GlideMap);\n    dmTraceStage("renderer");',
)
s = changed(
    s,
    "    DMViews *result = ",
    """    dmTraceStage("pipeline");
    DMViews *result = """,
)
s = changed(
    s,
    "                    return YES;",
    '                    dmTraceStage("encoded");\n                    return YES;',
)
s = changed(s, "    r->queue = nil;", '    dmTraceStage("painted");\n    r->queue = nil;')
i = s.index("static DMViews *paintDirect")
a = s.index("    DMViews *result =", i)
b = s.index("^BOOL", a)
c = s.index("}];", b)
d = s.index('    dmTraceStage("painted");', c)
e = s.index("return result;", d)
f = s.index('#import "Adapter.h"', e)
lite = s[i:a].replace("DMViews *paintDirect", "id<MTLTexture> paintSingle")
lite += (
    "    id<MTLTexture> result=dmOnePaint(r->queue,W,PERIOD,32*1024*1024,&totalPaint,"
    + s[b:c]
    + "});\n"
    + s[d:f]
)
s = s[:f] + lite + s[f:]
s = changed(
    s,
    "            prepared = paintDirect(lib);",
    """            dmTraceStage("library");
            if(version=='C'||version=='D') {
                id<MTLTexture> stamp=paintSingle(lib);
                assert(stamp && totalPaint>0. && stamp.height==PERIOD);
                setupPatches(nil, stamp);
                dmTraceStage("mapped");
                return;
            }
            prepared = paintDirect(lib);""",
)
s = changed(
    s,
    "                setupPatches(prepared);",
    """                setupPatches(prepared,prepared.filteredPage.texture);
                dmTraceStage("mapped");""",
)
(p / "Viewport.h").write_text(s)
s = Path("ring/Adapter.h").read_text()
s = changed(s, "setupPatches(DMViews *first)", "setupPatches(DMViews *first,id<MTLTexture> painted)")
s = changed(s, "initWithPaint:first.filteredPage.texture", "initWithPaint:painted")
(p / "Adapter.h").write_text(s)

s = Path("build/tile/Renderer.m").read_text()
s = changed(
    s,
    "\n    queue = [device newCommandQueueWithMaxCommandBufferCount:8];",
    """\n    extern unsigned workerLimit;
    queue = [device newCommandQueueWithMaxCommandBufferCount:workerLimit];""",
)
(p / "Worker.m").write_text(s)
