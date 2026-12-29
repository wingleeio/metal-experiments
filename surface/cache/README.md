# An equal-work Metal comparison on two Macs

The lowest-cost representation depends on the scene and the GPU. For dense cards the indexed shader spent less whole-GPU energy per pass than Glide in every pair on both chips. For the list **it went up on the M4 Pro**. The fastest version on that chip, a sampled private texture, needs about 18 MiB for a document that fits in a 1.4–1.6 MiB index.

## Equal throughput

The M5 Max ran macOS 26.4 and the M4 Pro ran macOS 27.0.1. Each table value is the median of four 3.2 s blocks. Each block replays the same 12,800 fractional offsets, 16 passes per command buffer, 800 batches. The destination has the actual viewport resolution. Each comparison shares the same queue. Separate private render and compute targets have the appropriate usage flags. All commands complete before the next batch. These waits occur **only in the offscreen test**.

This deliberately high rate makes differences in GPU work easier to see. **These figures cannot predict watts at 120 Hz.** The [window trials](../REPORT.md) include drawable scheduling, the compositor and idle time.

| M5 Max | List GPU µs | CPU µs | GPU µJ | Cards GPU µs | CPU µs | GPU µJ |
|---|---:|---:|---:|---:|---:|---:|
| Glide | 58.3 | 18.7 | 264 | 94.6 | 21.3 | 650 |
| Indexed | 56.0 | 6.0 | 224 | 59.8 | 6.2 | 238 |
| Packed colors | 65.5 | 5.7 | 278 | 71.6 | 5.9 | 301 |
| Paired tile rows | 57.2 | 5.8 | 228 | 63.8 | 5.6 | 238 |
| Shared texture | 53.5 | 5.3 | 228 | 59.5 | 5.6 | 240 |
| Private texture | 54.4 | 4.8 | 230 | 56.7 | 5.7 | 238 |

[M5 Max list](data/m5/list/summary.csv) · [M5 Max cards](data/m5/cards/summary.csv). The nominal 4,000 passes/s rate is the same for all implementations. Each summary includes the actual throughput and how many 4 ms batch slots overran. Those are offscreen batch overruns.

| M4 Pro | List GPU µs | CPU µs | GPU µJ | Cards GPU µs | CPU µs | GPU µJ |
|---|---:|---:|---:|---:|---:|---:|
| Glide | 96.9 | 69.2 | 257 | 147.3 | 57.3 | 635 |
| Indexed | 110.9 | 24.6 | 279 | 115.1 | 24.0 | 274 |
| Packed colors | 121.0 | 24.4 | 309 | 115.5 | 21.7 | 452 |
| Paired tile rows | 116.1 | 25.0 | 284 | 116.5 | 25.8 | 272 |
| Shared texture | 76.5 | 26.8 | 274 | 71.4 | 27.9 | 214 |
| Private texture | 69.3 | 26.0 | 258 | 68.6 | 26.5 | 214 |

[M4 Pro list](data/m4/list/summary.csv) · [M4 Pro cards](data/m4/cards/summary.csv). CPU is process CPU time including submission and waiting overhead. GPU duration comes from the command buffer timestamps. GPU energy per pass uses average **whole-GPU** mW over complete sample intervals times block duration divided by passes, in µJ. The other rail readings on this M4 Pro were unavailable. The tables leave them blank. No idle baseline was subtracted. The five [M4 list idle brackets](data/m4/list/per_block.csv) ranged from about 200 to 367 mW.

## Within each ordered block

The order is two different permutations and their reverses, with a quiet bracket between each. Use the median percentage change inside each pair. That can differ from the ratio of the table medians. Four comparisons give limited precision. The per-pair ranges and directions matter.

| Indexed relative to Glide | App CPU per pass | App GPU per pass | Whole-GPU energy per pass | Lower energy pairs |
|---|---:|---:|---:|---:|
| [M5 Max list](data/m5/list/paired.csv) | −69.4% | −3.9% | −14.4% | 4/4 |
| [M5 Max cards](data/m5/cards/paired.csv) | −69.5% | −36.8% | −62.0% | 4/4 |
| [M4 Pro list](data/m4/list/paired.csv) | −64.1% | +18.5% | +9.8% | 1/4 |
| [M4 Pro cards](data/m4/cards/paired.csv) | −64.3% | −19.7% | −46.7% | 4/4 |

On M4 Pro cards the private texture cut GPU time 40.3% and energy 21.9% versus indexed. On M5 Max cards the differences were just 2.6% and 0.9%. Adding the same large texture universally would commit memory for a very small measured advantage in the latter case.

## What changed

* Glide draws the Dream quads with a coverage atlas. Indexed compute looks up the owner of each output pixel and can fill large solid regions from a single table entry.
* The [four additional representations](Bake.h) start with one Metal rendering of the 3,072 px document and a guard row. Packed colors inline solid 32-pixel groups and keep the other pixels in a word buffer. Paired rows store nonuniform groups as 32 × 2 texels for a single hardware interpolation. The last two sample the full image. The private version copies into a read-only texture and asks Metal to optimize its storage. No assumption about the resulting compression ratio enters the accounting.
* The [kernels](kernels.metal) use the same Dream dispatch interface as the indexed shader. Setup, shader compilation, texture conversion and the initial paint are outside the timed pass. All alternatives remain resident during this comparison. The size column in the pixel CSV covers the individual content allocations, separate from app footprint.
* [M4 Pro readback](data/pixels-m4.csv) and [M5 Max readback](data/pixels-m5.csv) check 15 offsets, both scenes and both Metal APIs per alternative. Whole-pixel results matched Glide exactly. At fractional positions the indexed result still matched byte for byte. The four prepainted paths differed by at most one BGRA8 level. The high-rate benchmark uses classic command buffers to get one pair of GPU timestamps per batch. The windowed experiments use Metal 4.

## Reproduce

From the repository root after building the project and the power reader, run the following on an Apple silicon Mac with a Metal 4 SDK. Use a fresh directory on each run. The short offscreen workload uses the actual GPU without opening a window.

```sh
./surface/cache/build.sh
MTL_DEBUG_LAYER=1 build/cache --verify
python3 surface/cache/run.py list build/cache-list
python3 surface/cache/run.py cards build/cache-cards
python3 surface/cache/report.py build/cache-list build/cache-cards
```

The raw evidence contains [the schedule](run.py), per-block timing, meter intervals, source and library hashes and [the aggregation](report.py). Every active block must complete exactly the same number of passes. The run stops at serious thermal pressure.
