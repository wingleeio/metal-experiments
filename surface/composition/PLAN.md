# How much work remains after moving the viewport?

The [more precise replay](../original/PRECISE.md) found lower CPU and memory for the tapered 1,091-draw path than for the old 830-draw path. Total measured GPU time and gross GPU power both increased. A cheaper median shader invocation did not solve that. Test the alternative for an opaque, fixed, repeatedly viewed group. Paint the document once with Metal, retain one IOSurface and update its layer transform. Keep the compositor active in the test.

## Four arms on 1531 × 961 cards

| Arm | Recorded positions and times | Layer input |
|---|---|---|
| A | 830 original | Retained classic Metal render pass for each position |
| B | Same 830 | One cached Metal image, shifted in Core Animation |
| C | 1,091 tapered | Direct 32 × 8 Metal 4 compute per position |
| D | Same 1,091 | One cached Metal image, shifted in Core Animation |

A and C produce viewport-sized BGRA8 textures backed by IOSurfaces. Alternate two surfaces and set the output layer to the current one. B and D use the existing two guarded layers sharing a single cached IOSurface. Do not use the new endpoint handoff in this study. All arms must submit a full-size layer tree to a local CARenderer at every recorded time, including retries. No app creation, drawable, display connection or window. This is a texture composition test. Calling CARenderer and mutating a local layer tree has a different cost from communicating with WindowServer.

The test process serializes the stages explicitly. In A and C wait for the rendered foreground before giving its surface to Core Animation. In all four arms use an identical offscreen queue fence after each CARenderer frame, to prevent reuse of a surface while the compositor reads it. Count all waits and CPU time. Keep producer, layer update, compositor call and fence time separate. These barriers belong only in the test. Serial costs may favor caching more than an asynchronous window would. No work is removed from a late interval. Measure command timestamps on producer commands. Do not call the fence duration GPU execution time. Use gross GPU energy and process CPU and energy to check the combined cost.

## Hard gates

Before timing, compare every full-size output in both stages with a separate retained integer raster and its adjacent row interpolation. Require exact integer output and geometry at every position. For fractional coverage retain actual differences and projected displacement. Reject a stale image, channel error over two code values or absolute position error over 0.004 physical pixels. Keep comparisons to original Q16 compute and integer hashes. The [layer test](../coast/NOMINAL.md) motivates checking both the reference pixels and their projection. A hash-only fractional comparison may reflect a one-code rounding difference. Report those differences. Recheck the terminal images after each timed run. Stop on validation, meter, thermal or completion failure.

## Timing

Use the same measured schedules, common duration, eight order-balanced blocks, one-shot absolute timer and QoS as the [four-arm comparison](../original/PLAN.md). Give all four processes in a block the same absolute timer phase modulo 1/120 second. Sweep eight evenly spaced phases in bit-reversed order across the eight blocks. This balances a possible periodic interference source. It does not synchronize to an actual display. Include all outcomes, even when the system is busy.

For each paired comparison report median within-block differences, the number favoring the change and the matched raw values. A vs B and C vs D isolate caching at fixed work. B vs D charges the extra 261 layer updates on the same cache. A vs D is the entire change. Report first-paint costs separately. Include memory when the source is ready, during composition and at peak. Queue release can hide high startup memory. Device power includes other clients. An observed improvement here is a candidate for isolated presentation tests. No desktop presentation claims.
