# Combine scheduling and Metal encoding in one test

The [first scheduling comparison](../lane/README.md) paid for an early write on every direct packet. The [compact destination](../copy/PLAN.md) lowered several costs in a single-target replay but missed some changes before the stop. Check whether early contact and lower-cost output work **together**. Use the [adaptive rule](../merge/PLAN.md) unchanged, before viewing its timed results. Do not pool measurements across studies.

Use the [independent producer](../lane/PLAN.md) with the same deadline and retention policy throughout. All four arms have the same number of destinations (three) and available command slots (two). Include both threads, the last write and superseded work. Use a full 1,531 × 961 BGRA8 output at the original 120 Hz dates. No on-screen layer or callback. The four possible combinations are

| ID | Source and encoder | Direct input |
|---|---|---|
| F | Prepared full page and sampler | At scheduled date |
| M | Prepared full page and sampler | Adaptive |
| K | Compact dictionary and Dream compute | At scheduled date |
| D | Compact dictionary and Dream compute | Adaptive |

Repeat the same eight ordinary blocks and four blocks with delayed observers. Validate every final pose against the matching [standalone Metal reader](../copy/README.md), including both integer and fractional images. Verify every scheduling decision against the packets received so far. Match the actual final frame digest. Count a missing opportunity even when a later write recovers. Evaluate missed contact and momentum dates separately, and check every transition and exact endpoint in all six sections. Report the four card endings separately from the first short gesture and include every completed ending in the last 250 ms check. A late write loses its lease and leaves the prior accepted image unchanged until a valid replacement arrives.

Use F → D as the primary comparison. Report M → D to isolate the rendering change, K → D for the timing policy, and the other pairs as controls. For ordinary input require no increase in misses, held momentum changes, largest change of speed or late endings, a lower median contact age, lower paired CPU, GPU time, process energy and end and peak footprints. Show all differences and the interrupted cases, regardless of this decision. Use the [two meter checks](../edges/PLAN.md) before claiming lower whole-GPU power. Preserve the original targets of 300 µs CPU, 500 µs GPU and less than 0.1% misses as separate checks. Repeat on the second chip if available.

These are application-owned textures. The ultimate observation is a completed image and valid lease. An input thread blocked before delivery, a stalled presentation clock and a scanout that never occurs remain different failures.
