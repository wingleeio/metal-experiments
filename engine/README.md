# A two-slot Dream scroll pass

This directory contains a reusable renderer for an **app-owned BGRA8 destination**. It moves an already prepared, opaque vertical page by an unsigned Q16 pixel offset. The app supplies the offset and schedules work. A single triangle samples either a full-width texture or a texture with constant rows and columns removed. This is the final sampling pass. The code neither creates a window nor includes a browser layout engine.

### Choose the output contract first

For a static page with known paint, the [latest shared-memory comparison](mapped/README.md) keeps three Metal outputs leased through the next refresh. M requires a render target, D submits a compute pass, R lends a read-only view and C replaces the contents of an independent shared texture on the CPU. Each has the same input policy. The choice of which texture a downstream consumer can accept matters to both memory and energy.

When the last consumer can read the source at a vertical offset, the direct page draw below avoids a separate viewport texture. The [column table or strips](columns/README.md) are alternatives for trusted constant spans. When an API instead asks for a viewport-sized texture and can accept a read-only one, [prebuilt views](views/README.md) avoid work on whole pixels. [The compute fallback](candidate/README.md) handles fractional offsets.

A producer that controls the paint can [write the source rows directly into the consumer buffer](lean/README.md). This skips the intermediate page. If new input may arrive, include the cost of preparing and discarding [unneeded positions](batch/README.md). Preparing two extra images raised GPU time on both chips. The [deadline audit](../lab/playout/README.md) tracks visible position at the local handoff, including missed changes before an exact endpoint.

The [terminal rule](finish/README.md) is independent of the encoder and only changes short, isolated endings at 120 Hz. The [idle study](early/README.md) examines a separate decision about when to give up the warm queue.

When the consumer can release a viewport before its next update, [private backing with exact CPU patches](edges/README.md) can eliminate interactive GPU submissions for the producer. Generate the index on a worker. Lease the entire backing until the final GPU reader completes. Dense pages that exceed the index budget take the existing full path. A [compressed page and mirrored ring](ring/README.md) limits each writable bank to two viewport heights. Both interfaces forbid writing through an active GPU reader. The [cadence filter](entry/README.md) applies independently of the output mechanism.

A [streamed startup](shared/README.md) avoids both a page-sized temporary and a GPU paint, using the [Dream dictionary](shared/DMDictionary.h). Peak footprint rises again on the first actual GPU read. If the final consumer writes its own surface, include that operation when comparing [the ring with the last draw](consume/README.md) or [compute with hardware copies](copy/README.md). The standard draw above requires a render attachment. Direct compute requires shader write access.

The [input path](contact/README.md) lets an immediate consumer use the last received contact before a delayed callback. A [separate input clock](lane/README.md) tests the final GPU writes, including the cost of superseded packets. The [retained layer host](page/README.md) only needs the original static surface. Its producer writes an immutable IOSurface once. This applies to the bounded opaque content in the test. Dynamic content needs new publication and safe lifetime tracking.

The [adaptive cutoff](merge/README.md) uses two past source intervals to choose between an immediate write and a single timer. The [combined test](delivery/README.md) charges this decision and the final GPU reader together. If the window can retain a static surface, compare the [complete offscreen layer render](composed/README.md) instead. The local render includes compositor resources. Mixing the two boundaries would give an incorrect cost estimate.

### Source needed by an application

* [DMScroll.h](DMScroll.h) and [DMScroll.m](DMScroll.m) provide an immutable page, a single-producer/single-consumer exchange and the two-slot submission owner. Compile with ARC.
* [DMScroll.metal](DMScroll.metal) provides both fragment functions and one vertex function. Compile once and pass the resulting library to the owner.
* The main [Dream source](../src/scroll.dream) supplies `scroll_encode`. Use the generated `scroll.h` and `libscroll.a` from [the build](../README.md#build-on-a-mac). The timed study uses the same entry point in the tile build. The [standalone test](test.sh) uses the main build and just the standalone shader.

The files [Trial.h](Trial.h), [All.metal](All.metal), [the client patch](client.patch) and [the header patch](header.patch) are for the measured card adapter. Applications do not need that test harness.

## Connect a prepared texture

The example assumes an already created Metal device and library. Allocate the source with shader-read usage, top row first. With period `p`, put a duplicate of row zero at index `p`. Complete any source writes **before** publishing it. The content is periodic. For a non-repeating page use an explicit clamped origin and keep the viewport inside the valid region. When using the cyclic source contract, clamp a non-repeating viewport to at most `p - viewportHeight` so the bottom valid pixel never interpolates with the first row. The destination must be a distinct renderable texture of exactly the original width and at most one period tall. Source and destination must have disjoint backing storage.

```objc
#import "DMScroll.h"

// Before interaction. Keep the queue exclusive to this renderer.
id<MTLCommandQueue> queue = [device newCommandQueueWithMaxCommandBufferCount:8];
NSError *error = nil;
DMScroll *renderer = [[DMScroll alloc] initWithQueue:queue library:library error:&error];
DMPage *initial = [DMPage pageWithTexture:source period:period];
if (!renderer || !initial) return;
DMPageFeed *pages = [[DMPageFeed alloc] initWithPage:initial];

// On a scheduled update, only from the renderer owner.
id<MTLCommandBuffer> submitted = nil;
DMSubmit status = [renderer tryPage:pages.latest target:output q16:yQ16
                           inverted:NO slot:slot command:&submitted];
```

Use slot 0 or 1. Keep the newest desired offset when a slot is busy. The caller can try the other slot on the same update, if appropriate. A rejected update should count as missed if no image meets that request. `DMInvalid` signals incompatible dimensions, offset, target usage or device. `DMFailed` signals an encoding failure or an error in the preceding command. Observe the submitted command for asynchronous errors. `retireCompleted` releases completed commands without waiting and returns false if a retired command failed. There is no periodic wakeup. Do not poll continuously.

The queue uses [retaining command buffers](https://developer.apple.com/documentation/metal/mtlcommandqueue/makecommandbuffer%28%29?language=objc). Metal keeps the resources encoded in them alive through completion and can block the caller if the queue has no spare command buffer. The caller must also coordinate use of its output with downstream readers and must retain any external storage for the required lifetime. The two slots bound command submissions. They do not create independent copies of the output texture. The caller supplies them if its application needs overlap. The app must also account for any subsequent composition and presentation work.

### New generations

Use `[pages publish:next]` on one producer after the page is complete. One consumer calls `pages.latest`. An atomic exchange swaps indices between producer, middle and consumer. Only the producer writes a page reference. It clears the superseded slot after acquiring ownership. A publication racing a read is either returned by that call or available to the next one. A newer publication may replace an unconsumed one. The old scene continues to be usable when no new one is available. The feed is for generations compatible with the current output. Change viewport configuration and page together at a safe boundary. Stop both threads before destroying the feed.

### Eligible compact pages

Call `prepareOn:width:period:x:columns:y:rows:paint:gpuSeconds:` on a preparation worker. Pass increasing arrays of run starts including zero on each axis. Geometry must prove that samples in each run are equal, including alpha and glyph coverage. Include every coordinate in nonconstant spans. The method validates the cuts and makes an index buffer with one 16-bit value per source column or row. It provides a private texture of `columns × (rows + 1)` to the paint block. Write the representative texels and repeat the first row at the end. The final sample interpolates between distinct rows only across their real boundary.

The block encodes and ends the preparation pass. Leave commit and completion to the worker. Do not keep the command or queue alive. On successful completion the implementation releases the temporary queue inside a dedicated autorelease pool. Only the finished texture and coordinate map go into the page. The [lifetime comparison](../surface/arrival/slots/README.md) explains why this matters. A failed preparation returns nil. Keep the previous page active.

### Limits

BGRA8Unorm, single-sample 2D textures, vertical scroll only. Physical width is 1–16,384 px and period is 1–16,383 px, subject to hardware support. Pixel phase is a 16-bit fraction and is ultimately limited by texture sampling precision. This pass has no scrolling physics, animation clock, display link or deadline estimator. The [guarded handler](../surface/arrival/phase/README.md) is an independently tested input policy. Submitting new output still requires the application to run.

Pipelines, descriptors and coordinate buffers are prepared before use. Metal still creates command buffer and encoder objects. The two-slot check avoids known queue exhaustion on a dedicated queue with spare capacity. An absence of application-side GPU waits does not establish zero internal waits or allocations in Apple's driver.

## The peak saving survived the reusable API

The new component released the completed paint queue before issuing any draws. With packed pixels it cut the median **paired peak by 77.94 MiB on M4 Pro and 127.80 MiB on M5 Max** against the original packed draw, in all eight pairs on both Macs. All 1,215 image hashes for a given source were identical to the corresponding [earlier draw](../surface/arrival/direct/README.md) on the same GPU. Every method passed every one of the 3,072 integer origins. The [independent queue experiment](../surface/arrival/slots/README.md) isolated the effect of keeping the queue.

| Source | Previous draw | Component | Preparation |
|---|---|---|---|
| Full width | F | A | A Metal pass into an IOSurface |
| Repeated spans removed | X | P | Compute into a private texture with a 16-bit index per original column and row |

**Use A for general content.** For proven constant regions P saved about 14.5 MiB of source and index storage. It also took 10.75% and 20.26% more GPU time than A in the paired medians. On M4 Pro, P used 42.87% more CPU time than X by that measure. Only two P runs used less CPU time. None of the four implementations passed the [full set of timing and power checks](../lab/METAL.md). The packed version is a memory option. [Wakeup measurements](idle/README.md) show a separate cost for discarding a live renderer between gestures.

### Initial cost

Preparation, first draw and ordinary frames incur different costs. Setup includes the one-time paint. Ready is physical footprint before the timed stream, end after it and peak the lifetime high water mark. Entries are medians across eight independent normal processes per method. The application never allocates a new paint queue per frame.

| Client | Page MiB | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | End MiB | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 18.016 | 45.50 | 15.65 | 0.228 | 98.00 | 148.88 | 149.95 |
| M4 Pro · X | 3.509 | 44.73 | 15.06 | 0.063 | 91.49 | 134.31 | 214.13 |
| M4 Pro · A | 18.016 | 45.83 | 16.06 | 0.253 | 97.64 | 148.88 | 150.31 |
| M4 Pro · P | 3.509 | 44.17 | 14.97 | 0.065 | 91.49 | 134.36 | 136.20 |
| M5 Max · F | 18.016 | 53.57 | 25.34 | 0.110 | 130.85 | 216.04 | 216.04 |
| M5 Max · X | 3.540 | 47.95 | 22.61 | 0.039 | 139.64 | 202.89 | 329.62 |
| M5 Max · A | 18.016 | 49.41 | 23.15 | 0.110 | 125.78 | 216.11 | 216.12 |
| M5 Max · P | 3.540 | 54.90 | 23.18 | 0.038 | 140.48 | 201.81 | 201.84 |

### Normal use

A process handles 1,129 deliveries and 1,215 requests over 14.4 s. The [guarded movement owner](../surface/arrival/phase/README.md) runs in the test adapter. Dream issues one triangle per accepted output. End and peak include everything charged to the process, including the test harness. The time and process energy columns are per-process medians. Whole-GPU power is pooled by dividing total device GPU energy by measured seconds, including the activity of other processes. Never add it to the process energy estimate.

| Client | CPU ms | GPU ms | Process mJ | Pooled GPU mW | End MiB | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 513.6 | 117.3 | 40.2 | 425.1 | 148.88 | 149.95 |
| M4 Pro · X | 399.7 | 121.8 | 118.3 | 1295.5 | 134.31 | 214.13 |
| M4 Pro · A | 533.7 | 116.3 | 35.7 | 24.6 | 148.88 | 150.31 |
| M4 Pro · P | 518.7 | 128.8 | 37.9 | 129.6 | 134.36 | 136.20 |
| M5 Max · F | 301.8 | 182.4 | 318.6 | 4188.8 | 216.04 | 216.04 |
| M5 Max · X | 296.4 | 216.1 | 315.3 | 3232.8 | 202.89 | 329.62 |
| M5 Max · A | 303.0 | 173.1 | 328.5 | 5632.8 | 216.11 | 216.12 |
| M5 Max · P | 298.5 | 190.5 | 318.2 | 2407.3 | 201.81 | 201.84 |

Each row has 9,720 requested images. P99s in µs are medians over the eight per-process P99s. Submit covers entry through submission. Due covers scheduled request to GPU completion. Contact measures scheduled input to the end of direct contact handling. A skip always counts as a miss, as does any GPU completion after one 120 Hz period. Worst is the largest duration from the request date through GPU completion among submitted requests. See [where each miss occurred](../lab/metal/README.md).

| Client | Submit P99 | GPU P99 | Due P99 | Contact P99 | Misses | Skips | Longest stale run | Worst ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 230 | 210 | 1632 | 654 | 22 | 11 | 9 | 35.99 |
| M4 Pro · X | 214 | 166 | 1819 | 376 | 33 | 13 | 3 | 30.16 |
| M4 Pro · A | 252 | 200 | 2230 | 530 | 19 | 9 | 2 | 11.55 |
| M4 Pro · P | 244 | 114 | 1644 | 668 | 17 | 7 | 3 | 12.38 |
| M5 Max · F | 140 | 1237 | 2674 | 950 | 1 | 1 | 1 | 7.34 |
| M5 Max · X | 130 | 1153 | 2654 | 695 | 4 | 0 | 1 | 9.74 |
| M5 Max · A | 130 | 1062 | 3203 | 275 | 8 | 1 | 1 | 14.36 |
| M5 Max · P | 137 | 651 | 2501 | 1185 | 3 | 0 | 1 | 10.93 |

On M4 Pro all four methods met both timing targets at the median. All four missed more than 0.1% of requests. On M5 Max all four had a GPU P99 above 500 µs at the median. All four had a miss rate below 0.1%. There were no explicit waits in the submission path. These are local deadlines for a Metal texture. They do not establish what would be shown on a display.

### Matched pairs

Each cell contains the median percentage change within blocks followed by the count of reductions out of eight. The last two columns count blocks where CPU time, GPU time, end footprint and GPU power all fell. The rightmost column also requires no increase in misses. A percentage rounded to zero can still have nonzero reductions.

| Candidate vs control | CPU time | GPU time | Process energy | End memory | GPU power | All four | All four and cadence |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · A vs F | +5.48% (3) | −0.95% (5) | −12.00% (5) | −0.00% (4) | +2.73% (3) | 0 | 0 |
| M4 Pro · P vs X | +42.87% (2) | +6.04% (2) | −54.67% (5) | +0.03% (4) | −72.38% (6) | 0 | 0 |
| M4 Pro · P vs F | −0.54% (5) | +11.34% (1) | +6.00% (4) | −9.78% (8) | +14.61% (3) | 0 | 0 |
| M4 Pro · P vs A | −0.99% (4) | +10.75% (0) | +8.64% (2) | −9.75% (8) | +8.06% (0) | 0 | 0 |
| M5 Max · A vs F | +4.20% (4) | −17.39% (5) | −0.50% (4) | +0.05% (2) | −19.37% (6) | 0 | 0 |
| M5 Max · P vs X | +1.01% (4) | −19.35% (6) | +0.49% (4) | −0.58% (6) | −8.81% (6) | 2 | 2 |
| M5 Max · P vs F | −2.31% (5) | +20.81% (3) | −2.20% (5) | −6.64% (8) | −18.93% (6) | 1 | 1 |
| M5 Max · P vs A | −5.20% (5) | +20.26% (1) | −3.17% (5) | −6.62% (8) | −3.30% (4) | 1 | 1 |

GPU energy must fall in at least seven matched pairs, both order medians must favor the candidate, and pooled power must fall. No comparison passed. The last three power differences are in mW. Even large differences can be dominated by other GPU clients. Thermal state was nominal in all 48 M4 Pro trials. On M5 Max 20 were nominal and 28 were fair. All trials count.

| Candidate vs control | Lower energy / 8 | Control first | Candidate first | Pooled change | Pass (1) |
|---|---:|---:|---:|---:|---:|
| M4 Pro · A vs F | 3 | -1.8 | +1.2 | -400.6 | 0 |
| M4 Pro · P vs X | 6 | -2251.0 | -21.2 | -1165.9 | 0 |
| M4 Pro · P vs F | 3 | -0.3 | +3.8 | -295.5 | 0 |
| M4 Pro · P vs A | 0 | +1.9 | +2.4 | +105.0 | 0 |
| M5 Max · A vs F | 6 | -71.6 | -1386.6 | +1444.0 | 0 |
| M5 Max · P vs X | 6 | +9.5 | -1579.1 | -825.5 | 0 |
| M5 Max · P vs F | 6 | -1232.0 | -145.7 | -1781.6 | 0 |
| M5 Max · P vs A | 4 | +22.8 | -676.9 | -3225.6 | 0 |

### Four stress blocks per method

The [stress schedule](../surface/arrival/admission/README.md) uses earlier measured entry delays and withholds two slots at a time for 5, 10, 20 and 50 ms. Each row covers 4,860 requests. Gate max is the longest interval from app entry to a decision on submission. The longest stale run counts consecutive requests whose desired position had yet to complete by the deadline. Late commands and skips are disjoint.

| Client | Skipped | Late commands | Misses | Longest stale run | Worst stale px | Gate max ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 110 | 9 | 119 | 13 | 104 | 0.203 |
| M4 Pro · X | 113 | 8 | 121 | 13 | 104 | 0.307 |
| M4 Pro · A | 115 | 8 | 123 | 13 | 104 | 0.661 |
| M4 Pro · P | 120 | 26 | 146 | 13 | 104 | 2.425 |
| M5 Max · F | 108 | 5 | 113 | 13 | 104 | 0.238 |
| M5 Max · X | 108 | 5 | 113 | 13 | 104 | 0.145 |
| M5 Max · A | 108 | 4 | 112 | 13 | 104 | 0.035 |
| M5 Max · P | 108 | 4 | 112 | 13 | 104 | 0.225 |

[Plan](PLAN.md) · [M4 Pro](m4) · [M5 Max](m5) · [Changes within M4 Pro blocks](m4/differences.csv) · [M5 Max blocks](m5/differences.csv)

## Reproduction

Use a full clone for the archived audit. The release checks read saved data only. For new GPU results follow the [Mac build requirements](../README.md#build-on-a-mac).

```sh
python3 -B engine/report.py
python3 -B lab/metal.py

./build.sh
./engine/test.sh --sanitize
./Metal.command component audit
./Metal.command component time
```

The small test uses an independent 37 × 17 source and a 37 × 9 viewport. Both orientations, opposite scroll directions, 17 origins, seven fractional values including zero, and both representations give **476 images**. Each channel is checked against the integer or ideal fractional interpolation. The two-slot test delays the status reported to the renderer while real Metal commands complete. It injects an error report separately and verifies recovery. It never holds the GPU. The exchange test publishes 50,000 generations concurrently, checks that observed numbers never decrease and requires the last generation. It also verifies same-thread replacement before sampling.

The full replay kit compiles the original [direct renderer](../surface/arrival/direct/README.md) and this component together. It runs the small test with Metal validation, checks all requested images and integer origins, then runs the chosen schedule in separate child processes. Observed timing and power exclude validation. For a second Mac see [the portable instructions](../lab/METAL.md). A new run can be checked against a previous direct run from the same machine with `python3 -B engine/report.py path/to/new --reference path/to/direct --write`. The default archive audit requires this comparison.
