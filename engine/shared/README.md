# Stream the first paint from the Dream dictionary

**A producer with no GPU commands reached ready in 17.16 ms of CPU with a 20.05 MiB lifetime peak.** The same producer, including a real GPU read, reached 155.19 MiB. Use the small figure only when the entire producer can avoid a GPU submission. Plan for the second peak if the process needs its own GPU reader.

Each method compiled the same card layout and the same glyph coverage, produced a [single ring](../ring/README.md), visited every requested position once, leased the final image, copied it to a private texture on the GPU, then released it. Each row gives the median of eight fresh M5 Max processes. No deadline, user interaction, power or window was measured here.

| Preparation | Ready CPU ms | Ready wall ms | Ready MiB | Peak at ready MiB | CPU through read ms | Peak through read MiB |
|---|---:|---:|---:|---:|---:|---:|
| D, [one GPU paint](../peak/README.md) | 23.38 | 44.92 | 39.66 | 153.89 | 37.71 | 155.56 |
| L, CPU paint with pipelines | 20.67 | 42.33 | 20.49 | 39.27 | 34.91 | 155.31 |
| S, CPU paint without pipelines | 18.18 | 40.40 | 19.25 | 38.02 | 33.48 | 155.18 |
| T, two rows at a time | 17.16 | 37.68 | 19.24 | 20.05 | 31.77 | 155.19 |

In eight matched comparisons of T against D, the median reductions through ready were 28.4% CPU, 15.7% wall time and 87.0% peak memory. After the GPU copy, the remaining reductions were 15.2% CPU, 10.4% wall and **0.24% peak**. The median cumulative GPU time fell from 161 to 52 µs. That difference includes the avoided initial paint. It is not a per-frame saving. The consumer's queue and output were created before its command. T still measured only 20.75 MiB immediately before commit. The graphics ledger increased from 11.53 to 145.86 MiB by completion. The test isolates when the spike occurs without identifying a specific driver allocation.

## How to apply the result

* An existing GPU producer can prepare one unguarded period. There is no need to allocate views for every document origin to feed a ring.
* If the app already has CPU raster data, build a row index while that data is accessible. [DMDictionary.h](DMDictionary.h) is one implementation for the immutable [compiler format](../../surface/compact/Dictionary.h). It matches the half-precision mask blend and converts to opaque BGRA8. Its inputs are internal compiled data and a shared R8 coverage buffer.
* [T](prepare.py) supplies two alternating scratch rows to the unchanged two-pass compression logic. Decode row zero again to close the seam. The first pass counts actual spans and enforces the memory budget. The second fills the exact allocation. Keep the compiler data immutable through both passes. Never start either pass inside an input handler.
* The bank still uses real Metal buffer textures, including every fractional translation. A view is read-only until its lease ends. Avoid the first GPU command only if the downstream contract allows it. The [paid destination comparison](../consume/README.md) covers a different workload with a new write on every position.

Every arm passed all 3,072 whole origins and exactly reproduced all 1,215 reference measurements after Metal readback. The audits use separate processes so validation's own GPU commands cannot hide the cold peak. The 32 startup observations include the accelerated traversal, one additional real read, and its wait on a worker. The timing starts after loading the input tape. It excludes build and launch. Absolute setup costs can vary, including relative to the prior study.

Use `./Metal.command shared audit` for a fresh image check, `./Metal.command shared time` for the worker measurement, or `./Metal.command shared kit` to build a stand-alone Mac folder. Run `python3 -B engine/shared/report.py` to verify the saved evidence.

[Plan](PLAN.md) · [Worker and GPU reader](Worker.h) · [Raw observations](m5/observations.csv) · [Medians](m5/summary.csv) · [Paired results](m5/paired.csv) · [Hashes and image counts](m5/environment.json)
