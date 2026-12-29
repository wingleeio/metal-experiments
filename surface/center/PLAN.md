# Measure the compositor on its own queue

The first compression run used up to 18 layers sharing one IOSurface. Four compressed regions saved 7.125 MiB of backing storage but retired 61% more instructions than the original two-layer cache. Try restoring the same runs with [contentsCenter](https://developer.apple.com/documentation/quartzcore/calayer/contentscenter) inside each [contentsRect](https://developer.apple.com/documentation/quartzcore/calayer/contentsrect). Each layer can display an unchanged left part, a stretched center and an unchanged right part. The new four-region version has eight layers plus the scrolling parent. Both layouts still update only the parent. A five-image feasibility check passed on both new layouts.

## Test boundaries

Test CARenderer locally without a display, window or app. Supply our own implementation of the public MTLCommandQueue protocol through kCARendererMetalCommandQueue. Forward each buffer request to the real Metal queue and retain the result until completion. The first probe produced **one command per composition**. Reject the benchmark on any other count, failed command, invalid [GPU timestamp](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpuendtime), missing readback, invalid geometry, insufficient meter coverage or serious thermal state. This measures the CARenderer commands for this device and configuration. It cannot timestamp WindowServer.

Drop the empty post-composition fence from the previous harness. The classic pass and local compositor use one ordered queue. Encode a [Metal event](https://developer.apple.com/documentation/metal/mtlevent) to synchronize the producer write and subsequent sampling of the same IOSurface. Charge that dependency to the original two-stage path. No per-frame CPU handoff wait. Keep up to two sets of in-flight commands. The timing harness can wait for a previous slot to preserve all work and must log every such wait. Warmup, validation and final drain synchronize explicitly. Measure producer and compositor GPU intervals and their time union to avoid double-counting overlaps. Include queue delays separately. Keep the tighter absolute replay clock. No spinning.

## Controls

| Arm | Updates | Source | Layers holding pixels |
|---|---:|---|---:|
| A | 830 | Original retained Metal pass at integer offsets | 1 |
| B | 1,091 | Taper and the original cache | 2 |
| C | 1,091 | Same motion, up to two collapsed regions | 10 |
| D | 1,091 | Same motion, up to four collapsed regions | 18 |
| E | 1,091 | Same two-region Metal paint as C, restored using contentsCenter | 4 |
| F | 1,091 | Same four-region Metal paint as D, restored using contentsCenter | 8 |

Validate before timing. Check every full frame of all six schedules against the independent reference and the corresponding archived cache. Require every integer image to match exactly. Bound fractional channel error by two and projected position error by 0.004 px. Reject new stuck offsets and measurable reversals. Check all integer offsets on the new layouts at 1× and 2× on cards, the list and the narrow edge case. Check the tapered list and the narrow fractional samples too. A changed layout that fails validation receives no timing result.

Run two six-block balanced orders with the second in reverse. Each arm appears at each ordinal twice. Every pair is in each order six times. Rotate absolute clock phase over 12 evenly spaced offsets at nominal 120 Hz, shared by all arms in a block. Include all complete blocks. Report CPU, instruction count, GPU interval union, GPU and submission tails, whole-GPU power, process energy, footprint and setup for all six. Report the number of pairs lower in each metric. The key comparisons are E vs C and F vs D to price the layer change alone, E and F vs B to price compression, and each vs A for the user's whole-workload question.
