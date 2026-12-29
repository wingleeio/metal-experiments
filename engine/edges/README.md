# One painted page with exact fractional updates

**One bank avoided every interactive GPU command on both chips.** It cut CPU time 63.8% on M4 Pro and 76.1% on M5 Max relative to redrawing every position. It returned a read-only texture. If an application also has to populate a final destination, include [that last GPU write](../consume/README.md). The [next test](../ring/README.md) keeps only two viewport heights and batches neighboring pixels.

| One bank S compared with F | M4 Pro | M5 Max |
|---|---:|---:|
| Ordinary misses per 9,720, F → S | 1 → 1 | 0 → 0 |
| Image changes lost in momentum, F → S | 1 → 0 | 0 → 0 |
| First fractions missed after long whole-position stretches, A → S | 7 → 0 | 0 → 0 |
| Worst ordinary CPU P99 for S | 414 µs | 198 µs |
| Paired process energy | −53.9% | −68.0% |
| Paired end footprint | −75.7% | −83.2% |
| Paired peak footprint | −21.8% | −24.2% |
| Paired whole-device GPU power | −8.6% | −18.0% |
| Lower GPU energy | 6 of 8 | 8 of 8 |

Percentages are medians of matched changes in the eight ordinary blocks. M4 Pro failed the power and CPU-tail requirements. The missed S update entered 12.83 ms late during direct contact. A is a stronger baseline than F when an immutable view is acceptable. Against A, S **increased** process energy 27.9% on M4 Pro and 8.5% on M5 Max. Under pressure the immutable method also delivered more positions while writable slots were held. Restrict the use of S to clients with an appropriate lease contract.

### Two complete M4 Pro series

Retain [the first run](m4-load/summary.csv) as a separate observation. It produced 0 ordinary misses for S and D, 3 for F and 26 for A. S cut CPU time 67.0% versus F. The meter included sustained high load, with sampled whole-GPU power around 30 W in some blocks and approximately 26 W even in a subsequent check without a test client. The [first comparison](m4-load/paired.csv) shows S increased pooled power by 3.11 W while the median paired difference favored S. Repeat the **entire** 48-process experiment after observing a lower background reading. The tables below use that repeat, including the missed S request. The result does not establish lower GPU power on M4 Pro.

The separate GPU residency channel had six missing samples in the original run and eight in the repeat. Keep all measured energy intervals. Affected trial and aggregate residency cells stay empty. To verify both, run `python3 -B engine/edges/report.py` and `python3 -B engine/edges/report.py engine/edges/m4-load --reference engine/entry/m4`.

### Work that changed the backing

Counts cover admitted attempts including retries. A changed attempt issued stores. Restores are whole-position attempts with stores. Share is the number of stored pixels divided by the viewport area times all admissions, summarized as the median run. The time columns cover only attempts that wrote pixels. Show the median of the medians, worst run P99 and single maximum.

| Client | Load | Admitted | Wrote | Restores | Share | Median µs | P99 µs | Max µs |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | normal | 9,719 | 3,816 | 544 | 2.95% | 172.4 | 710.4 | 1998.9 |
| M4 Pro · S | stress | 4,751 | 1,903 | 268 | 3.01% | 178.3 | 595.0 | 2087.4 |
| M4 Pro · D | normal | 9,720 | 3,952 | 680 | 3.03% | 193.7 | 1041.0 | 1735.6 |
| M4 Pro · D | stress | 4,751 | 1,967 | 332 | 3.10% | 165.6 | 677.2 | 1277.6 |
| M5 Max · S | normal | 9,720 | 3,816 | 544 | 2.95% | 80.0 | 209.5 | 496.6 |
| M5 Max · S | stress | 4,752 | 1,904 | 268 | 3.01% | 79.7 | 205.9 | 506.0 |
| M5 Max · D | normal | 9,720 | 3,952 | 680 | 3.03% | 73.9 | 360.2 | 1044.8 |
| M5 Max · D | stress | 4,750 | 1,968 | 332 | 3.10% | 81.1 | 382.9 | 1352.0 |

### What was ready

Count each first fractional request at least 120 ticks after the preceding fraction. Include skipped attempts in the missed count. Median and maximum time for these requests run from the due date through availability for admitted attempts. The last four columns describe all six momentum sections. Wrong counts stale positions and held counts missing changes. Variation is the sum of absolute changes of velocity in px per tick. Peak is the largest change in velocity over all runs of that type.

| Client | Load | All misses | First missed | First median µs | First max µs | Wrong | Held | Variation | Peak |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | normal | 1 | 0 / 40 | 764.5 | 4431.0 | 1 | 1 | 188.4 | 3.0 |
| M4 Pro · F | stress | 116 | 0 / 20 | 965.0 | 4212.9 | 0 | 0 | 188.4 | 3.0 |
| M4 Pro · A | normal | 17 | 7 / 40 | 5486.4 | 13500.4 | 14 | 14 | 194.9 | 4.3 |
| M4 Pro · A | stress | 66 | 2 / 20 | 4345.9 | 12063.0 | 6 | 6 | 192.1 | 3.5 |
| M4 Pro · S | normal | 1 | 0 / 40 | 459.8 | 1489.1 | 0 | 0 | 188.3 | 3.0 |
| M4 Pro · S | stress | 109 | 0 / 20 | 496.5 | 1539.9 | 1 | 1 | 188.3 | 3.0 |
| M4 Pro · D | normal | 0 | 0 / 40 | 552.3 | 1480.7 | 0 | 0 | 188.3 | 3.0 |
| M4 Pro · D | stress | 109 | 0 / 20 | 455.5 | 1128.0 | 1 | 1 | 188.3 | 3.0 |
| M5 Max · F | normal | 0 | 0 / 40 | 642.2 | 1658.1 | 0 | 0 | 188.4 | 3.0 |
| M5 Max · F | stress | 111 | 0 / 20 | 720.1 | 1548.3 | 0 | 0 | 188.4 | 3.0 |
| M5 Max · A | normal | 0 | 0 / 40 | 1969.1 | 3964.2 | 0 | 0 | 188.4 | 3.0 |
| M5 Max · A | stress | 68 | 0 / 20 | 2362.1 | 4876.1 | 6 | 6 | 188.4 | 8.7 |
| M5 Max · S | normal | 0 | 0 / 40 | 167.1 | 522.2 | 0 | 0 | 188.3 | 3.0 |
| M5 Max · S | stress | 108 | 0 / 20 | 208.1 | 1337.8 | 0 | 0 | 188.3 | 3.0 |
| M5 Max · D | normal | 0 | 0 / 40 | 178.3 | 377.7 | 0 | 0 | 188.3 | 3.0 |
| M5 Max · D | stress | 110 | 0 / 20 | 213.5 | 6760.7 | 0 | 0 | 188.3 | 3.0 |

## What makes this page cheap

The useful property of this scene is that **a vertical translation cannot change a pixel if it has exactly the same color as the pixel below it**. There is no threshold on color differences. A one-code change in alpha counts. At a fractional coordinate the four bytes are interpolated independently in premultiplied BGRA code space. The reference rounds once. With a fractional weight `f` from 0 through 65,535 and input bytes `a` and `b`, each result is `(a × (65,536 − f) + b × f + 32,768) >> 16`.

1. On a worker, paint the [Dream display list](../../src/scroll.dream) with the [direct Metal kernel](../lean/All.metal) into a private shared buffer. Its guard repeats enough rows for a continuous viewport across the seam. Wait for that paint **on the worker**. The previous generation can remain visible during setup.
2. [Scan every row](DMEdges.h), including the seam. For each pair of unequal vertical neighbors record a horizontal start, length, upper BGRA and lower BGRA. Only coalesce pixels where both colors agree exactly. Save the original colors before modifying anything. The implementation scans twice to allocate the precise number of runs. It aborts if they would overflow the byte budget. Choose a full draw or a different renderer for such a page.
3. On an admitted update take an exclusive backing. Resolve the position in the order the consumer reads it. For each row in the viewport, skip weights already installed on that backing. Patch only the runs for that row, once per constant span. The two 32-bit lanes of each unsigned multiply accumulate two channels. The span always starts from the original colors, so there is no drift. A whole origin can require **restoring** a filtered row. A guard row has its own weight.
4. Hand off an existing Metal view with the correct integer start. A second bank can be updated while the first has an unfinished reader. Treat any further write to a busy bank as unavailable. Drop a superseded generation only when all consumers have finished.

This can save the producer a queue wake after a long integer scroll. It still writes shared memory. Background work on the device, a reader, compositing, scanout and display power are outside the producer's GPU command count.

### Ownership

A [Metal texture made from a buffer](https://developer.apple.com/documentation/metal/mtlbuffer/maketexture%28descriptor%3Aoffset%3Abytesperrow%3A%29) shares its storage with that buffer. Multiple views do not give the writer independent pixels. This form can also limit GPU layout optimizations. Finish CPU writes before committing a reader, and [synchronize CPU and GPU access](https://developer.apple.com/documentation/metal/synchronizing-cpu-and-gpu-work) before reusing storage. These tests use shared storage on unified memory devices.

[DMEdgePage](DMEdgePage.h) is a single-owner wrapper. Pass it one or two **new, never published** [DMViews](../views/DMViews.h) filled with the same pixels. The initializer checks the spare and all guard rows before the first mutation. Both banks share the read-only index. Treat those views as transferred to the owner. Never hand out the underlying page, keep a view across its lease or mix it with the immutable-view pipeline. Keep the owner alive until all readers have completed. A texture's usage is shader-read for the consumer. The producer writes through the backing buffer on the CPU.

```objc
unsigned mask = page.available;
if (!mask) return; // Retain the last presented output. Count this miss.
unsigned slot = (mask & 1u) ? 0u : 1u;
id<MTLTexture> view = [page acquire:positionQ16 slot:slot];
if (!view) return;
// Encode the consumer's sampling pass using view on the reader queue.
// The final read on that queue must be the last use of this backing.
BOOL released = [page releaseSlot:slot reader:readerCommand];
if (!released) return; // Report the invalid handoff to the owner.
[readerCommand commit];
```

Reserve a valid consumer command before acquiring the lease. If no GPU read was encoded and the synchronous use ended, release with `reader:nil`. The real application needs to check command failures independently. The owner releases the bank on completion or error. No new command, polling loop or wait occurs in the patch function. The [timed adapter](Adapter.h) models an immediate handoff. During validation it instead encodes a Metal blit, tries to acquire the held bank before committing the command, changes the spare when available, and checks the **reader's output**. The validation-only wait is outside all timed paths.

### What was compared

F draws the viewport from a prepared page. A uses [the previous GPU filter](../entry/README.md) with a read-only view for whole pixels and one optional prepared result. S uses one backing. D alternates two and pays for GPU copying of the initial paint. All four receive the same cadence and bounded stop. In the pressure script, a lease takes away all dynamic slots. S and D conservatively request a write slot even for an unchanged weight. A can hand off an immutable alias while those slots are occupied. A single S bank is appropriate only when the downstream lifetime allows it. When the consumer always needs to draw the result again, also compare drawing directly from the original page.

The [offscreen kit](package.py) uses the same compiler path, page and tapes as the preceding trial. Each arm is checked against the independent source for all 3,072 whole starts and all 1,215 requests. S and D must match the independent Q16 reference exactly. GPU hardware filtering can round a fractional channel differently. The [small Metal tests](CheckEdges.h) cover both orientations, all 17 starts, three heights including one and the entire period, seven weights, and reuse before completion. The [C tests](test.c) exercise 40,320 more viewports, every Q16 weight, an image over budget, malformed bounds and repeated patching with sanitizers.

```sh
./engine/edges/test.sh --sanitize
./Metal.command edges audit
./Metal.command edges time
python3 -B engine/edges/report.py
```

See the [Mac setup and kit instructions](../../lab/METAL.md) for a second device. The first two Metal commands run new hardware checks. The Python verifier rebuilds the motion and checks saved observations. The [deadline reconstruction](../../lab/playout/README.md) counts late positions on the full script and measures the last 250 and 400 ms through exact rest.

## GPU production work

Counts below refer to viewport writes **by GPU commands**. CPU stores for S and D are reported separately. A writes at most one extra result for known movement. There are no such offers on F, S or D.

| Client | Load | Commands | Extra writes | Used next | Used second | Unused | Total writes |
|---|---|---:|---:|---:|---:|---:|---:|

### GPU preparation of possible next positions

The table counts GPU work during interaction. S and D have no commands in this interval. The CPU stores for those clients are counted above.

| Client | Load | Commands | Extra writes | Used next | Used second | Unused | Total writes |
|---|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · A | normal | 2393 | 986 | 919 | 0 | 67 | 3379 |
| M4 Pro · S | normal | 0 | 0 | 0 | 0 | 0 | 0 |
| M4 Pro · D | normal | 0 | 0 | 0 | 0 | 0 | 0 |
| M4 Pro · A | stress | 1197 | 495 | 459 | 0 | 36 | 1692 |
| M4 Pro · S | stress | 0 | 0 | 0 | 0 | 0 | 0 |
| M4 Pro · D | stress | 0 | 0 | 0 | 0 | 0 | 0 |
| M5 Max · A | normal | 2392 | 984 | 920 | 0 | 64 | 3376 |
| M5 Max · S | normal | 0 | 0 | 0 | 0 | 0 | 0 |
| M5 Max · D | normal | 0 | 0 | 0 | 0 | 0 | 0 |
| M5 Max · A | stress | 1196 | 492 | 460 | 0 | 32 | 1688 |
| M5 Max · S | stress | 0 | 0 | 0 | 0 | 0 | 0 |
| M5 Max · D | stress | 0 | 0 | 0 | 0 | 0 | 0 |

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on each Mac. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. The GPU writers use an ordered queue. S and D return a view of the exclusively owned backing. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client and per Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. One instance here means an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Storage MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M4 Pro · A | 1 | 29.578 | 801 | 9 | 0.002597 | 0.004234 |
| M4 Pro · S | 1 | 24.169 | 801 | 377 | 0.003526 | 0.003934 |
| M4 Pro · D | 1 | 47.755 | 801 | 377 | 0.003526 | 0.003934 |
| M5 Max · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M5 Max · A | 1 | 29.641 | 801 | 9 | 0.002597 | 0.004238 |
| M5 Max · S | 1 | 24.168 | 801 | 377 | 0.003523 | 0.003943 |
| M5 Max · D | 1 | 47.754 | 801 | 377 | 0.003523 | 0.003943 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 342.85 | 904.38 | 56.61 | 148.88 | 148.89 | 799.39 | 9720 |
| M4 Pro · A | 121.18 | 423.86 | 21.51 | 128.19 | 147.47 | 665.96 | 2393 |
| M4 Pro · S | 123.49 | 0.00 | 23.86 | 36.24 | 116.41 | 724.55 | 0 |
| M4 Pro · D | 134.69 | 0.00 | 25.10 | 64.92 | 157.63 | 770.34 | 0 |
| M5 Max · F | 241.63 | 75.93 | 356.06 | 215.37 | 217.06 | 467.57 | 9720 |
| M5 Max · A | 73.21 | 20.63 | 117.25 | 176.10 | 194.50 | 436.68 | 2392 |
| M5 Max · S | 61.74 | 0.00 | 99.50 | 36.27 | 164.43 | 367.29 | 0 |
| M5 Max · D | 62.27 | 0.00 | 113.95 | 64.98 | 192.43 | 420.87 | 0 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 49.942 | 16.474 | 2.333 | 94.032 | 360.003 | 904.972 |
| M4 Pro · A | 48.627 | 17.822 | 0.285 | 114.883 | 139.355 | 424.696 |
| M4 Pro · S | 54.562 | 21.836 | 2.744 | 36.969 | 144.886 | 2.744 |
| M4 Pro · D | 61.103 | 28.739 | 2.303 | 64.891 | 162.867 | 2.303 |
| M5 Max · F | 44.886 | 21.395 | 0.110 | 132.266 | 259.639 | 76.140 |
| M5 Max · A | 45.137 | 22.863 | 0.139 | 164.415 | 94.585 | 20.768 |
| M5 Max · S | 51.331 | 27.093 | 0.139 | 37.024 | 90.579 | 0.139 |
| M5 Max · D | 64.488 | 39.557 | 0.315 | 64.938 | 98.993 | 0.315 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F → A | −64.0% (8) | −56.7% (8) | −13.9% (8) | −1.3% (6) | −61.1% (8) | −5.1% (5) | 5 | 0 |
| M4 Pro · F → S | −63.8% (8) | −100.0% (8) | −75.7% (8) | −21.8% (8) | −53.9% (8) | −8.6% (6) | 6 | 6 |
| M4 Pro · A → S | +3.6% (3) | −100.0% (8) | −71.7% (8) | −21.1% (8) | +27.9% (3) | −6.3% (6) | 1 | 1 |
| M4 Pro · F → D | −61.4% (8) | −100.0% (8) | −56.4% (8) | +5.9% (3) | −49.1% (8) | −2.9% (5) | 5 | 5 |
| M4 Pro · A → D | +5.9% (3) | −100.0% (8) | −49.3% (8) | +7.7% (2) | +21.1% (1) | +0.1% (4) | 0 | 0 |
| M5 Max · F → A | −70.1% (8) | −73.6% (7) | −18.2% (8) | −12.8% (8) | −69.4% (8) | −17.1% (7) | 7 | 7 |
| M5 Max · F → S | −76.1% (8) | −100.0% (8) | −83.2% (8) | −24.2% (8) | −68.0% (8) | −18.0% (8) | 8 | 8 |
| M5 Max · A → S | −19.6% (8) | −100.0% (8) | −79.4% (8) | −15.5% (8) | +8.5% (3) | −1.5% (5) | 5 | 5 |
| M5 Max · F → D | −76.8% (8) | −100.0% (8) | −69.8% (8) | −11.3% (8) | −66.9% (8) | −12.3% (6) | 6 | 6 |
| M5 Max · A → D | −20.5% (7) | −100.0% (8) | −63.1% (8) | −1.0% (4) | +9.0% (3) | −0.8% (4) | 4 | 4 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F → A | 5 | 5 | -7.10 | -39.88 | -133.44 | -134.36 | Fail |
| M4 Pro · F → S | 6 | 6 | +2.20 | -124.62 | -74.84 | -74.75 | Fail |
| M4 Pro · A → S | 6 | 6 | -46.60 | -48.89 | +58.59 | +59.61 | Fail |
| M4 Pro · F → D | 5 | 5 | +43.53 | -24.88 | -29.05 | -29.55 | Fail |
| M4 Pro · A → D | 4 | 4 | -2.93 | +1.44 | +104.38 | +104.81 | Fail |
| M5 Max · F → A | 7 | 7 | -84.34 | -72.76 | -30.88 | -30.96 | Pass |
| M5 Max · F → S | 8 | 8 | -45.67 | -86.20 | -100.27 | -100.31 | Pass |
| M5 Max · A → S | 5 | 5 | +8.07 | -17.32 | -69.39 | -69.35 | Fail |
| M5 Max · F → D | 6 | 6 | -87.06 | -23.57 | -46.70 | -46.70 | Fail |
| M5 Max · A → D | 4 | 6 | -2.93 | +14.80 | -15.81 | -15.73 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 245 | 5342 | 4716 | 1 | 0 | 1 | 116 | 108 | 116 | Fail |
| M4 Pro · A | 202 | 8032 | 5249 | 17 | 3 | 17 | 66 | 60 | 66 | Fail |
| M4 Pro · S | 414 | n/a | 400 | 1 | 1 | 1 | 109 | 109 | 109 | Fail |
| M4 Pro · D | 467 | n/a | 451 | 0 | 0 | 0 | 109 | 109 | 109 | Fail |
| M5 Max · F | 164 | 1409 | 955 | 0 | 0 | 0 | 111 | 109 | 111 | Fail |
| M5 Max · A | 91 | 2067 | 730 | 0 | 0 | 0 | 68 | 63 | 68 | Fail |
| M5 Max · S | 198 | n/a | 226 | 0 | 0 | 0 | 108 | 108 | 108 | Pass |
| M5 Max · D | 200 | n/a | 198 | 0 | 0 | 0 | 110 | 110 | 110 | Pass |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 0 / 0 / 0 / 0 / 1 | 60 / 48 / 0 / 3 / 5 |
| M4 Pro · A | 3 / 0 / 1 / 4 / 9 | 60 / 0 / 0 / 0 / 6 |
| M4 Pro · S | 1 / 0 / 0 / 0 / 0 | 61 / 48 / 0 / 0 / 0 |
| M4 Pro · D | 0 / 0 / 0 / 0 / 0 | 61 / 48 / 0 / 0 / 0 |
| M5 Max · F | 0 / 0 / 0 / 0 / 0 | 61 / 48 / 0 / 1 / 1 |
| M5 Max · A | 0 / 0 / 0 / 0 / 0 | 63 / 0 / 0 / 4 / 1 |
| M5 Max · S | 0 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |
| M5 Max · D | 0 / 0 / 0 / 0 / 0 | 62 / 48 / 0 / 0 / 0 |

### Handoffs without new GPU work

Handoffs include ready whole origins, correctly precomputed fractions and synchronous CPU updates on S and D. CPU and due times are median per-run P99s for successful handoffs. Command CPU is the CPU submission P99 among requests with GPU work. During pressure the slot-free method may hand off a read-only view when both writable slots are reserved. Under lease counts those deliveries that still met the original deadline. Misses include expired requests in both classes.

| Method | Handoffs | CPU µs | Due µs | Command CPU µs | Miss whole | Miss fraction | Under lease | Stress whole | Stress fraction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · A | 7324 | 27.0 | 110.2 | 198.0 | 3 | 14 | 48 | 60 | 6 |
| M4 Pro · S | 9719 | 366.3 | 400.4 | n/a | 1 | 0 | 0 | 108 | 1 |
| M4 Pro · D | 9720 | 401.4 | 451.0 | n/a | 0 | 0 | 0 | 108 | 1 |
| M5 Max · A | 7328 | 15.2 | 45.3 | 93.2 | 0 | 0 | 48 | 63 | 5 |
| M5 Max · S | 9720 | 189.1 | 225.9 | n/a | 0 | 0 | 0 | 108 | 0 |
| M5 Max · D | 9720 | 169.0 | 198.1 | n/a | 0 | 0 | 0 | 110 | 0 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.79 | 30.39 | 50.67 | 30.76 | 53.44 | 0 | 8846 | 12947 |
| M4 Pro · A | 50.03 | 29.21 | 50.04 | 29.20 | 50.06 | 0 | 8358 | 8421 |
| M4 Pro · S | 50.15 | 29.33 | 50.16 | 29.35 | 50.23 | 0 | 8359 | 8406 |
| M4 Pro · D | 50.16 | 29.33 | 50.17 | 29.38 | 50.27 | 0 | 8359 | 8427 |
| M5 Max · F | 50.60 | 29.83 | 50.61 | 29.80 | 50.83 | 0 | 8654 | 9103 |
| M5 Max · A | 50.02 | 29.20 | 50.02 | 29.19 | 50.03 | 0 | 8350 | 8375 |
| M5 Max · S | 50.08 | 29.24 | 50.08 | 29.24 | 50.13 | 0 | 8349 | 8387 |
| M5 Max · D | 50.07 | 29.25 | 50.08 | 29.25 | 50.15 | 0 | 8349 | 8408 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M5 Max per-run data](m5/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M5 Max exact stops](m5/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max late requests](m5/late.csv)
