"""Extend the one-paint worker with CPU decoding and a separate GPU consumer."""

from pathlib import Path
import runpy

here = Path(__file__).resolve().parent
change = runpy.run_path(str(here.parent / "peak/prepare.py"))["changed"]
base = Path("build/peak")
out = Path("build/shared")
out.mkdir(exist_ok=True)
ring = Path("ring")

# Reuse exactly the same immutable index and compressor. Only row lookup
# changes. The second physical row in a pair is reused on the next pass.
s = (ring / "DMRows.h").read_text()
s = change(s, "#pragma once", '#pragma once\n#include "DMDictionary.h"')
s = change(
    s,
    "const uint32_t *pixels, size_t length",
    "uint32_t *pixels, const DMSourceRows *stream, size_t length",
)
s = change(
    s,
    "pitch > length / p",
    "(stream && (p != PackRows * PackHeight || w != stream->width)) || pitch > length / (stream ? 2 : p)",
)
s = change(
    s,
    "const uint32_t *a = pixels + y * pitch, *b = pixels + (y + 1 == p ? 0 : y + 1) * pitch;",
    """unsigned next=y+1==p?0:y+1;
            uint32_t *a=pixels+(stream?(y&1):y)*pitch;
            uint32_t *b=pixels+(stream?((y+1)&1):next)*pitch;
            if(stream && ((!y && !dmDecodeRow(stream,0,a,w)) || !dmDecodeRow(stream,next,b,w))) {
                dmRowsDispose(&v);
                return false;
            }""",
)
(out / "DMRows.h").write_text(s)
(out / "DMRing.h").write_bytes((ring / "DMRing.h").read_bytes())
for name in ("DMRingPage.h", "DMRingPage.m"):
    s = (ring / name).read_text()
    if name.endswith(".h"):
        s = change(s, "#pragma once", '#pragma once\n#include "DMDictionary.h"')
    else:
        s = change(s, "src.height < period", "src.height < (stream ? 2 : period)")
        s = change(
            s, "_index, input.contents, input.length", "_index, input.contents, stream, input.length"
        )
    s = change(
        s,
        "initWithPaint:(id<MTLTexture>)src",
        "initWithPaint:(id<MTLTexture>)src stream:(const DMSourceRows *_Nullable)stream",
    )
    (out / name).write_text(s)

s = (base / "Adapter.h").read_text()
s = change(s, "id<MTLTexture> painted)", "id<MTLTexture> painted,const DMSourceRows *stream)")
s = change(s, "initWithPaint:painted", "initWithPaint:painted stream:stream")
(out / "Adapter.h").write_text(s)
s = (base / "Worker.m").read_text()
s = change(
    s,
    "    queue = [device newCommandQueueWithMaxCommandBufferCount:workerLimit];",
    """    extern BOOL skipPipelines;
    if(!skipPipelines){
    queue = [device newCommandQueueWithMaxCommandBufferCount:workerLimit];""",
)
s = change(s, "    if (m == Clear) return self;", "    if (m == Clear) return self;\n    }")
s = change(s, "        NSError *err = nil;", "")
s = change(s, "        id<MTLLibrary> lib = [device", "        lib = [device")
s = change(
    s,
    "        NSURL *url =",
    "        NSError *err=nil;id<MTLLibrary> lib=nil;\n        if(!skipPipelines) {\n        NSURL *url =",
)
s = change(s, "        bool used[PackCells]", "        }\n        bool used[PackCells]")
(out / "Worker.m").write_text(s)

s = (base / "Viewport.h").read_text()
s = change(s, '#import "Adapter.h"', '#import "Adapter.h"\n#import "Worker.h"')
s = change(
    s,
    "    pageWidth = W;",
    """    if(skipPipelines) {
        @autoreleasepool {
            dmTraceStage("library");
            Renderer *r=[[Renderer alloc] initWithWidth:W height:H mode:GlideMap scenes:1 verify:NO cards:cards];
            assert(r && !r->queue && !r->compute && r->scenes[0] && r->atlas && device==r->device);
            dmTraceStage("renderer");
            dmTraceStage("pipeline");
            cpuRows(r);
            dmTraceStage("mapped");
        }
        return;
    }
    pageWidth = W;""",
)
s = change(
    s, "    if(skipPipelines) {", "    pageWidth=W;\n    pageHeight=PERIOD+2;\n    if(skipPipelines) {"
)
s = change(s, "    pageWidth = W;\n    pageHeight = PERIOD + 2;\n", "")
s = change(
    s,
    "            if(version=='C'||version=='D') {",
    """            if(version=='L'){
                Renderer *r=make(GlideMap);
                dmTraceStage("renderer");
                id<MTLComputePipelineState> pipeline=[device newComputePipelineStateWithFunction:[lib newFunctionWithName:@"dmDirectRows"] error:NULL];
                assert(pipeline && r->device==device && r->atlas && r->scenes[0]);
                dmTraceStage("pipeline");
                cpuRows(r);
                r->queue=nil;
                dmTraceStage("mapped");
                return;
            }
            if(version=='D') {""",
)
s = change(s, "setupPatches(nil, stamp);", "setupPatches(nil, stamp,NULL);")
s = change(
    s,
    "setupPatches(prepared,prepared.filteredPage.texture);",
    "setupPatches(prepared,prepared.filteredPage.texture,NULL);",
)
(out / "Viewport.h").write_text(s)
s = (base / "client.m").read_text()
s = change(s, '#import "UsageTrace.h"', '#import "UsageTrace.h"\nBOOL skipPipelines;')
s = change(s, 'strchr("ABCD",value[0])', 'strchr("DLST",value[0])')
s = change(
    s,
    "    workerLimit=version=='B'||version=='D'?1:8;",
    """    skipPipelines=version=='S'||version=='T';
    workerLimit=1;
    totalPaint=0;""",
)
s = change(s, "        unsigned n=0;", "        unsigned n=0;uint32_t lastQ=0;")
s = change(
    s, "                Tick r={.q=ops[i].q};", "                Tick r={.q=ops[i].q};lastQ=r.q;"
)
s = change(
    s,
    '        dmTraceStage("done");',
    """        dmTraceStage("done");
        @autoreleasepool {
            totalPaint+=firstGPURead(lastQ);
            dmTraceStage("consumed");
        }""",
)
s = change(s, "        setupViewport();", "        setupViewport();\n        skipPipelines=NO;")
(out / "client.m").write_text(s)

# Sample GPU time with each stage rather than copying the final cumulative
# counter backwards. Byte counts and lifetime peak are sampled identically.
s = (here.parent / "peak/UsageTrace.h").read_text()
s = change(s, "double wall, cpu;", "double wall, cpu, gpu;")
s = change(
    s,
    "states[i].cpu = cpu() - cpuZero;",
    "states[i].cpu = cpu() - cpuZero;\n    states[i].gpu=totalPaint;",
)
s = change(s, "totalPaint * 1e3", "states[i].gpu * 1e3")
(out / "UsageTrace.h").write_text(s)
