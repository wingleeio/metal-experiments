# Same positions, smaller Metal index

**Sharing repeated groups cut Smooth's card table by 71% and the process by about 1 MiB.** Both new compute kernels produced exactly the same images as Smooth for all 2,176 submissions on the M5 Max. Neither reduced all costs against Smooth. The most useful card result was against the previous linear renderer. Direct operations reduced total CPU and GPU time, energy and memory at identical positions, but GPU duration at the 99th percentile grew. The live launcher stays unchanged.

Use the [window comparison](../baseline/REPORT.md) for movement and presentation. The results here isolate the cost of drawing the same positions. They cannot establish what a user would see under a new shader.

## What changed

The original Smooth shader keeps a 32-bit entry for each 32-pixel group on every document line. Most groups hold one color. For a mixed group it reads a second table containing the owner of each pixel. Many of these 32-owner sequences repeat, including along glyphs and vertical edges.

The [builder](Dictionary.h) shares identical vectors. It compares all the owner IDs before sharing and refuses to overflow a 15-bit dictionary index. For each owner it converts the two source colors, edge direction or glyph offsets into a 32-bit operation. The [Metal kernels](kernels.metal) recover the exact coverage including the blank row before a glyph. A temporary arena goes away when the Metal buffer is ready. The only original code modified by the [experiment patch](renderer.patch) is the copy of the renderer in the build directory. The main app and launchers remain unchanged.

* **M** is Smooth's map. Solid groups contain RGB directly.
* **S** uses 16-bit indices for the group grid and for its mixed entries. It reads a separate operation per owner.
* **D** stores the operations directly, using 32 bits for both grids.
* **L** is the previous linear renderer using the same fractional positions. It has no map and uses a render pass. The three other paths use a compute dispatch.

This optimization currently requires immutable groups that pass the same span checks as Smooth. Changing palettes still use the [color slot approach](../paint/REPORT.md).

## Exact workload

The [input decoder](inputs.py) takes all submissions from the first [list replay](../stop/data/contact0/extended-01.json) and the [card comparison](../baseline/data/cards/extended-01.json). The 1,083 and 1,093 offsets include every submission without a presentation timestamp. We rendered full-size BGRA8 images for all four paths, then verified three independent outputs against M. The comparison covers every byte. We retained the SHA-256 of every reference image and the per-channel mismatch counts. At the 311 submissions with positions shared with earlier stop tests, all archived hashes matched. Another 56 cases cover the last partial group at width 801, glyph boundaries and offsets immediately before wrap.

[Saved images as hashes](data/list.images.csv) · [Cards](data/cards.images.csv) · [Extra limits](data/edge.images.csv) · [Consecutive duplicates](data/identical.csv)

Skipping draws at an identical offset alone offers little. There were only 9 adjacent duplicate images on the list and 11 on cards. The preceding drawable had a zero presentation time in 6 and 7 of these respectively. Three retries produced a positive time after a zero. Only six of the 2,176 submissions repeated an image whose immediately preceding presentation time was positive and no later than the next sample. Even those timestamps do not prove the application had received the callback yet.

## Per-frame measurement

The [Metal 4 runner](main.m) used independent processes, two private output textures, the same [Dream encoders](../../src/scroll.dream), and the [original queue implementation](../../src/Metal4.m) without a layer. Each run used a fresh renderer. It pinned the immutable scene, warmed both slots, replayed the original commit times relative to the start, and drained the queue before final accounting. Each slot became reusable only after Metal reported completion. This follows the [Metal 4 allocator lifetime](https://developer.apple.com/documentation/metal/understanding-the-metal-4-core-api). Four orders cover every ordered pair of renderers once within a block sequence. The end-to-end runs requested about 13.4 seconds of work per process.

The runner uses a timed wait for each recorded submission and waits for outstanding work at the end. These waits are benchmark instrumentation. The real presentation thread never runs this helper. Launch lateness measures the difference between a scheduled start and actual entry to the encoder. Neither a late start nor a slow GPU command in this experiment counts a missed display interval.

Measured CPU time includes the process and completion handlers after warmup. GPU duration sums the durations from Metal feedback. Process energy is the macOS process estimate. Whole-GPU energy uses the [device meter](../../lab/energy.m) over complete intervals, multiplying average power by elapsed time. Other GPU clients contribute to the latter. The two estimates overlap. Do not add them.

### Totals for the recorded sequences

Medians over four processes on the local M5 Max with macOS 26.4. Each row covers all 1,083 list or 1,093 card submissions per run. P99 columns are medians of per-run percentiles. Submit measures elapsed time between entering the encoder and returning from commit. CPU and GPU ms are totals over the entire replay. Table bytes exclude the atlas and the two writable textures.

| Scene | Path | Table KiB | End MiB | Peak MiB | CPU ms | GPU ms | Submit P99 µs | GPU P99 µs | Process mJ | Whole GPU mW |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| List | L | 40 | 204.8 | 204.8 | 118.0 | 203.4 | 85 | 1,224 | 214 | 539 |
| | M | 1,609 | 148.9 | 148.9 | 71.3 | 126.4 | 58 | 1,162 | 154 | 549 |
| | S | 485 | 147.8 | 147.8 | 89.1 | 112.5 | 62 | 821 | 149 | 541 |
| | D | 937 | 148.2 | 148.2 | 90.1 | 168.2 | 62 | 1,372 | 155 | 531 |
| Cards | L | 40 | 206.1 | 206.1 | 197.9 | 212.6 | 116 | 545 | 211 | 611 |
| | M | 1,466 | 150.0 | 150.0 | 133.7 | 243.2 | 73 | 1,290 | 157 | 556 |
| | S | 428 | 149.0 | 153.0 | 142.9 | 139.3 | 78 | 640 | 175 | 571 |
| | D | 824 | 149.4 | 149.4 | 119.9 | 224.4 | 71 | 1,845 | 124 | 557 |

[Individual runs](data/trials.csv) · [Summary](data/summary.csv) · [All paired changes](data/paired.csv) · [Meter samples](data/energy.csv). Setup CPU before warming was 10.4–13.8 ms at the group medians. Two S card processes peaked at 162.4 and 156.9 MiB before finishing below 149.0 MiB. Peak process memory needs its own accounting.

### Paired changes

Pair within the same workload and order block, compute the percentage against each reference, then take the median. This differs from comparing the two columns of medians above and can even reverse a sign. Each parenthesis counts how many of four pairs were lower.

| Comparison | CPU time | GPU time | Process energy | End MiB | Gross GPU mW |
|---|---:|---:|---:|---:|---:|
| List M vs L | −42.6% (4) | −52.0% (3) | −30.6% (4) | −27.3% (4) | −1.0% (3) |
| List S vs M | +20.4% (0) | +10.5% (2) | −2.0% (2) | −0.8% (4) | −1.2% (2) |
| List D vs M | +29.1% (0) | +2.9% (2) | +4.0% (1) | −0.5% (4) | −4.6% (3) |
| Cards D vs L | −40.0% (4) | −32.7% (3) | −31.5% (4) | −27.5% (4) | −7.1% (4) |
| Cards S vs M | +6.9% (1) | −20.8% (3) | +20.3% (2) | −0.7% (4) | +0.3% (2) |
| Cards D vs M | +2.0% (2) | −30.6% (3) | −8.3% (3) | −0.5% (4) | +0.9% (1) |

**Check the slowest work before choosing a renderer.** Relative to L on cards, D used 22 to 139 mW less in four of four pairs. Its GPU duration P99 rose in three of four, by 139% at the paired median. D cut total GPU time in three blocks but spent another 158 ms in the second. The four paired GPU differences were −197, +158, −48 and −188 ms. S cut table bytes by 69.9% on the list and 70.8% on cards against Smooth, yet its CPU time rose on the list in every pair. The data supports retaining these implementations as experiments.

Every launch completed. None of 34,816 submissions had to wait for a slot. The timed waits in the benchmark often woke late. Entry was more than 1 ms late 28,510 times and never a whole 8.33 ms late. One GPU command finished more than 8.33 ms after the scheduled start in the second L card run. The runner never measured a physical deadline. Gross energy intervals covered at least 96.6% of each run. Thermal state at the end was nominal for 17 processes and fair for 15.

## Cost at equal throughput

The [second comparison](LOAD.md) reduces the idle gaps between commands. Classic Metal rendered all 2,232 checks, including the 56 extra offsets. Its images matched the Metal 4 hashes exactly. Then each active block sent the same measured sequence through the same classic queue 16 times, packing 16 consecutive positions per command buffer. Every renderer started with prepared resources. Separate private textures used render-target or shader-write access as appropriate. The 32 active blocks completed 557,056 rendering passes. Each reached 3,998–4,000 passes per second. Of 34,816 batches, 2,588 overran their 4 ms slot. All work stayed in the totals. There was no display timer.

| Scene | Path | CPU µs / pass | GPU µs / pass | Gross GPU µJ / pass | Gross GPU mW | Late batches |
|---|---|---:|---:|---:|---:|---:|
| List | L | 19.24 | 63.31 | 355 | 1,419 | 326 |
| | M | 5.50 | 61.92 | 303 | 1,212 | 325 |
| | S | 5.57 | 61.09 | 317 | 1,269 | 315 |
| | D | 4.85 | 60.51 | 288 | 1,152 | 351 |
| Cards | L | 20.04 | 84.59 | 760 | 3,038 | 299 |
| | M | 5.15 | 64.10 | 320 | 1,278 | 370 |
| | S | 4.37 | 65.17 | 330 | 1,320 | 331 |
| | D | 5.16 | 58.15 | 322 | 1,286 | 271 |

[Four-block medians](throughput/summary.csv) · [Within-block changes](throughput/paired.csv) · [Individual blocks](throughput/blocks.csv) · [Energy intervals](throughput/energy.csv). Late batches sum across blocks. Quiet intervals between blocks measured a median 528 mW on list runs and 518 mW on card runs. Gross rates include that background. No subtraction was applied. At least 89% of every block was covered by complete meter intervals.

* **D vs L**. On both scenes, every matched block used less CPU time, GPU duration and gross GPU energy per pass. On the list the median reductions were 74.8%, 4.5% and 17.1%. On cards they were 73.8%, 32.5% and 56.3%.
* **D vs M**. On the list the median changes were −12.4% CPU, −2.8% GPU duration and −6.0% GPU energy per pass. On cards the corresponding changes were +7.9%, −8.6% and +1.7%. Card GPU duration fell in every pair, while power fell in two. The smaller dictionary did not deliver a consistent energy win over the existing map.
* **Decision**. For an immutable card group currently drawn linearly, the compute alternatives warrant attention. D reduced gross energy relative to L in all four throughput pairs and all four individual-frame pairs. The slower individual GPU P99s remain a reason to withhold a default change. Treat this high-throughput workload as a rendering diagnostic. It cannot tell how much battery a scroll at 120 Hz will use.

## Reproduce offline

With Python 3.9 or later in the repository root, check the [single-frame data](data) and the [throughput control](throughput) from disk.

```sh
python3 -B surface/compact/report.py
python3 -B surface/compact/load.py
```

## Hardware reproduction without a display link

The full study used an M5 Max and macOS 26.4. Other font rasters can give different absolute pixel hashes. The archived audit requires the original hashes. All native tools below work with standalone textures. They never present a drawable. They need Apple silicon, the Metal 4 SDK, the pinned Dream compiler and working local energy counters. Use fresh output folders. The [WindowServer interruption](../INCIDENT.md) is why no new live tests were run.

```sh
./build.sh
./surface/compact/build.sh
./surface/compact/check.sh
./surface/compact/load.sh
python3 -B surface/compact/run.py build/recorded-positions
python3 -B surface/compact/report.py build/recorded-positions --write
python3 -B surface/compact/load.py build/recorded-throughput --frames build/recorded-positions --collect
```

The [input plan](PLAN.md) was committed before writing the kernels. The [second protocol](LOAD.md) was added after the first single-frame measurements showed wide GPU duration swings. Both use the same full recorded sequences.
