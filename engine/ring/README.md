# Fit the writable cache to the viewport

**The single ring was the lowest-cost producer in this M5 Max comparison. Two rings met every ordinary deadline.** Both made the original pixels available at every ordinary momentum change. The single missed update on R came during finger contact. The table ends when a read-only texture is ready. Use [the consumer measurement](../consume/README.md) if the application has to write a destination.

| M5 Max, paired vs full redraw F | One ring R | Two rings D |
|---|---:|---:|
| CPU time | −82.1% | −81.5% |
| CPU time with setup | −72.1% | −72.1% |
| Process energy | −73.5% | −71.1% |
| End memory | −87.8% | −81.7% |
| Peak memory | −24.0% | −24.0% |
| Lower whole-GPU energy | 5 of 8 | 6 of 8 |
| Median end footprint | 26.21 MiB | 39.73 MiB |
| Worst ordinary CPU P99 | 90 µs | 165 µs |
| Misses in 9,720 ordinary requests | 1 | 0 |
| Misses under pressure in 4,860 requests | 108 | 108 |

Relative results are medians of eight paired changes. No interactive command on R or D was sent to the GPU before handoff. Both paths use a real Metal paint and real texture storage. Against the existing single backing S, R cut median paired CPU time 17.0%, retired instructions 43.6%, process energy 19.6% and end memory 27.8%. Including the worker, the paired CPU saving over S shrank to 3.6%. The median peak remained about 164 MiB. [Preparation](../peak/README.md) is a separate cost.

The power result is weaker. The average rate pooled over the timed regions fell from 537 mW for F to 516 mW for R and 439 mW for D. Neither met the requirement of lower energy in seven pairs. Whole-device power includes other work. R's median paired whole-GPU power increased 1.8% against S.

## Replication on M4 Pro

The single ring reduced paired CPU by 77.9%, process energy by 69.5% and end memory by 82.4%. Including the worker, process peak fell 21.8%. In this series both GPU meter channels favored R in all eight pairs. Pooled device power fell from 239 to 125 mW. The later [final destination test](../consume/README.md) charges the reader too.

Both rings missed two requests out of 9,720 each. [The R misses](m4/late.csv) were consecutive momentum changes at ticks 1,093 and 1,094. Entry was already 17.13 and 8.80 ms late. The next available step reached 6 px against a 3 px intended maximum. D missed two direct-contact requests in another launch and kept all the momentum changes. This is why a deadline pass alone does not settle the choice. See [individual motion results](m4/paths.csv). The remaining cache and seam examples refer to M5 Max.

## Check the lag and the seams

Of 49,352 newly exposed logical rows on R and 98,664 on D, every new row required two physical copies. The [per-run counts](m5/patches.csv) include all 64 bank wraps for R and 104 for D on ordinary input. No wrap missed its deadline. The slowest wrap took 169 µs for R and 31 µs for D after entry. The copies usually write more pixels than the full-page S method. The [four-pixel kernel](DMRows.h) avoids work per individual glyph pixel. A stored pixel can have the same value as before and is still charged.

The R miss at [tick 1,534](m5/late.csv) was a 14 px direct change. Packet 923 reached the handler 1.166 ms before the scheduled update. The callback ran 9.400 ms late. This yielded **14, 0, 28 px** at the local deadlines. See the [input-time follow-up](../contact/README.md) for an attempt to deliver the intermediate position earlier. The remaining movement and the near-rest samples for that run stayed on their original schedule.

The whole-page GPU draw F missed 12 requests, including eight changes during momentum. S, R and D preserved all six momentum sections on all eight ordinary replays. Their largest measured speed change was 3 px per tick compared with 8 on F. See [measured paths](m5/paths.csv), [individual sections](m5/sections.csv) and [the stop window](../../lab/playout/README.md). The two GPUs share no timing results. Only complete captures are scored.

| Method | Load | Admissions | With stores | Whole with stores | Share written | Typical µs | Worst P99 µs | Max µs |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | normal | 9,718 | 3,814 | 544 | 2.95% | 234.3 | 582.8 | 1172.8 |
| M4 Pro · S | stress | 4,752 | 1,904 | 268 | 3.01% | 256.5 | 536.9 | 1131.0 |
| M4 Pro · R | normal | 9,718 | 9,678 | 6366 | 4.29% | 23.4 | 188.9 | 484.7 |
| M4 Pro · R | stress | 4,752 | 4,732 | 3076 | 4.39% | 25.0 | 195.5 | 634.1 |
| M4 Pro · D | normal | 9,718 | 9,702 | 6390 | 5.44% | 41.0 | 261.3 | 769.5 |
| M4 Pro · D | stress | 4,752 | 4,744 | 3088 | 5.56% | 39.0 | 196.9 | 751.8 |
| M5 Max · S | normal | 9,719 | 3,816 | 544 | 2.95% | 80.4 | 653.5 | 2744.8 |
| M5 Max · S | stress | 4,751 | 1,903 | 268 | 3.01% | 74.9 | 294.2 | 1353.7 |
| M5 Max · R | normal | 9,719 | 9,679 | 6367 | 4.29% | 10.5 | 90.1 | 1467.0 |
| M5 Max · R | stress | 4,752 | 4,732 | 3076 | 4.39% | 10.0 | 93.1 | 323.5 |
| M5 Max · D | normal | 9,720 | 9,704 | 6392 | 5.44% | 15.3 | 165.0 | 1016.6 |
| M5 Max · D | stress | 4,752 | 4,744 | 3088 | 5.56% | 13.9 | 97.9 | 762.6 |

Share counts pixel stores relative to one full viewport per admitted update. Time includes entry through handoff for attempts with stores, summarized by the median of run medians, worst run P99 and worst single attempt. Whole-position writes include both restores and exposed rows.

## How to use the smaller backing

1. Paint one immutable generation on a worker. Wait there for the Metal paint to complete. The factory accepts BGRA8 unorm, a shared buffer on a unified-memory device, a distinct period of up to 16,384 rows and a viewport up to 8,192 rows. See [DMRingPage.h](DMRingPage.h) for the additional bounds. Use two independent banks only if a reader can outlast an update.
2. [Encode each source row](DMRows.h) as horizontal runs of identical BGRA colors. Index the original vertical neighbor pairs once. A long identical pair becomes one constant span. Four neighboring pixels become a batch where a span would be short. Patches use the original colors and a Q16 weight. The NEON path rounds once in 32-bit lanes. A single-channel difference of one code counts. If this exact encoding or the required view count is over budget, use [the direct draw](../README.md).
3. [Keep two copies](DMRing.h) of each logical row in the physical buffer. A viewport of height H now starts at any one of H offsets and reads continuously across the wrap. Both copies get original pixels when an entering row replaces an old row. Each copy tracks its own filter weight. Apply the current weight only to visible rows whose weight changed. For a jump big enough to replace the whole window, repopulate those rows. A reverse scroll uses the same code.
4. Publish the new bank with its generation. Retire the old generation after all readers complete. The supplied object has **one serialized owner**. The source can be released after construction. The host still owns invalidation, scheduling and any cross-thread publication. A physical-pixel offset is an unsigned Q16 value below the period. Clamp nonperiodic content before converting to Q16.

```objc
// Preparation worker. painted is a completed MTLTexture in consumer order.
DMRingPage *page = [[DMRingPage alloc]
    initWithPaint:painted period:3072 height:961 inverted:YES
    count:2 maxViews:2048 maxBytes:32 * 1024 * 1024];
if (!page) return;  // The caller selects its ordinary full draw.

// Update on the single owner, with a reserved consumer command buffer.
unsigned mask = page.available;
if (!mask) return;  // Preserve the previous image and count the missed update.
unsigned slot = __builtin_ctz(mask);
id<MTLTexture> view = [page acquire:offsetQ16 slot:slot];
if (!view) return;
[encoder setFragmentTexture:view atIndex:0];
// Encode the last use of view, then end the encoder.
[encoder endEncoding];
BOOL released = [page releaseSlot:slot reader:commandBuffer];
if (!released) return;  // A contract violation. Do not reuse this slot.
[commandBuffer commit];
```

The [texture aliases its Metal buffer](https://developer.apple.com/documentation/metal/mtlbuffer/maketexture%28descriptor%3Aoffset%3Abytesperrow%3A%29). Passing a final reader keeps that entire bank unavailable until its command has completed or failed. The host must handle a failed command. For a synchronous read that is already finished use `reader:nil`. Never use that shortcut for an asynchronous GPU reader. The owner checks the current command status once on demand. It never spins. See [CPU and GPU synchronization](https://developer.apple.com/documentation/metal/synchronizing-cpu-and-gpu-work).

The byte budget covers row data, weights and charged Metal buffer allocations. GPU objects for the views, the initial worker paint and graphics runtime can still determine peak footprint. The test builds 961 bindings per ring, compared with 3,072 for the full-page bank. Include [DMRingPage.m](DMRingPage.m), its header, [DMRing.h](DMRing.h), [DMRows.h](DMRows.h) and [DMEdges.h](../edges/DMEdges.h) on the include path. The original full page does not need to stay alive after the factory returns.

### Reproduction

```sh
./engine/ring/test.sh --sanitize
./Metal.command ring audit
./Metal.command ring time
python3 -B engine/ring/report.py
```

The first check compares independent scalar and vector implementations with the exact reference for all 65,536 weights and 34,560 viewport cases per build. [The GPU checks](CheckRing.h) exercise both orientations, all 17 small-page origins, seven weights and three viewport heights. They refuse a second write before the reader commits. In [the full-size audit](Adapter.h) the GPU reads a leased texture while the CPU can change the other bank. The readback compares the **reader output**. In the timed measurement the synchronous consumer releases its lease immediately. For a destination which must be written again use the [separate final GPU measurement](../consume/README.md).

[Protocol](PLAN.md) · [Kernel selection](CHOICE.md) · [Source builder](package.py) · [Raw verification](report.py) · [Moving positions and terminal holds](../../lab/playout/README.md) · [Portable Mac kit](../../lab/METAL.md)

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on both M4 Pro and M5 Max. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. F writes a destination on an ordered GPU queue. The CPU paths release a read-only Metal view after synchronous handoff. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client on each Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. One instance denotes an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Storage MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M4 Pro · S | 1 | 24.169 | 801 | 377 | 0.003526 | 0.003934 |
| M4 Pro · R | 1 | 12.750 | 801 | 377 | 0.003526 | 0.003934 |
| M4 Pro · D | 1 | 23.990 | 801 | 377 | 0.003526 | 0.003934 |
| M5 Max · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M5 Max · S | 1 | 24.168 | 801 | 377 | 0.003523 | 0.003943 |
| M5 Max · R | 1 | 12.749 | 801 | 377 | 0.003523 | 0.003943 |
| M5 Max · D | 1 | 23.989 | 801 | 377 | 0.003523 | 0.003943 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 452.30 | 176.01 | 43.86 | 148.99 | 148.99 | 238.54 | 9719 |
| M4 Pro · S | 135.20 | 0.00 | 19.57 | 36.31 | 116.45 | 397.90 | 0 |
| M4 Pro · R | 100.51 | 0.00 | 13.15 | 26.26 | 116.45 | 124.89 | 0 |
| M4 Pro · D | 113.97 | 0.00 | 15.43 | 39.14 | 116.47 | 235.59 | 0 |
| M5 Max · F | 301.77 | 181.55 | 328.67 | 215.55 | 216.57 | 536.63 | 9719 |
| M5 Max · S | 61.87 | 0.00 | 102.75 | 36.27 | 164.38 | 571.97 | 0 |
| M5 Max · R | 51.45 | 0.00 | 83.69 | 26.21 | 164.50 | 515.84 | 0 |
| M5 Max · D | 56.27 | 0.00 | 93.03 | 39.73 | 164.41 | 439.16 | 0 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 46.542 | 15.932 | 0.263 | 98.063 | 468.234 | 177.186 |
| M4 Pro · S | 51.634 | 21.218 | 0.340 | 37.032 | 156.210 | 0.340 |
| M4 Pro · R | 55.760 | 25.452 | 0.354 | 50.548 | 125.522 | 0.354 |
| M4 Pro · D | 57.380 | 26.922 | 0.363 | 63.423 | 140.614 | 0.363 |
| M5 Max · F | 56.830 | 25.597 | 0.111 | 131.180 | 325.180 | 182.760 |
| M5 Max · S | 63.769 | 29.267 | 0.139 | 36.977 | 91.230 | 0.139 |
| M5 Max · R | 63.048 | 36.350 | 0.139 | 50.501 | 88.504 | 0.139 |
| M5 Max · D | 60.742 | 35.106 | 0.139 | 63.641 | 92.362 | 0.139 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F → S | −69.8% (8) | −100.0% (8) | −75.6% (8) | −21.8% (8) | −57.7% (8) | −45.4% (6) | 6 | 5 |
| M4 Pro · F → R | −77.9% (8) | −100.0% (8) | −82.4% (8) | −21.8% (8) | −69.5% (8) | −46.3% (8) | 8 | 7 |
| M4 Pro · F → D | −73.9% (8) | −100.0% (8) | −73.7% (8) | −21.8% (8) | −61.9% (8) | −44.0% (7) | 7 | 6 |
| M5 Max · F → S | −79.0% (8) | −100.0% (8) | −83.2% (8) | −24.1% (8) | −67.7% (8) | −3.7% (4) | 4 | 4 |
| M5 Max · F → R | −82.1% (8) | −100.0% (8) | −87.8% (8) | −24.0% (8) | −73.5% (8) | −5.4% (5) | 5 | 5 |
| M5 Max · F → D | −81.5% (8) | −100.0% (8) | −81.7% (8) | −24.0% (8) | −71.1% (8) | −22.6% (6) | 6 | 6 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F → S | 6 | 6 | -26.65 | +32.04 | +159.36 | +160.42 | Fail |
| M4 Pro · F → R | 8 | 8 | -67.67 | -73.01 | -113.65 | -114.31 | Pass |
| M4 Pro · F → D | 7 | 7 | -23.67 | -72.83 | -2.95 | -1.60 | Pass |
| M5 Max · F → S | 4 | 4 | -49.99 | +93.85 | +35.34 | +34.25 | Fail |
| M5 Max · F → R | 5 | 5 | -28.90 | -26.32 | -20.79 | -21.36 | Fail |
| M5 Max · F → D | 6 | 6 | -124.33 | -93.69 | -97.47 | -97.85 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 239 | 4161 | 2488 | 4 | 1 | 4 | 114 | 108 | 114 | Fail |
| M4 Pro · S | 385 | n/a | 420 | 2 | 2 | 2 | 108 | 108 | 108 | Fail |
| M4 Pro · R | 189 | n/a | 230 | 2 | 2 | 2 | 108 | 108 | 108 | Pass |
| M4 Pro · D | 261 | n/a | 261 | 2 | 2 | 2 | 108 | 108 | 108 | Pass |
| M5 Max · F | 227 | 1456 | 1689 | 12 | 1 | 12 | 114 | 109 | 114 | Fail |
| M5 Max · S | 197 | n/a | 1720 | 1 | 1 | 1 | 109 | 109 | 109 | Pass |
| M5 Max · R | 90 | n/a | 151 | 1 | 1 | 1 | 108 | 108 | 108 | Pass |
| M5 Max · D | 165 | n/a | 672 | 0 | 0 | 0 | 108 | 108 | 108 | Pass |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 1 / 0 / 0 / 2 / 1 | 60 / 48 / 0 / 5 / 1 |
| M4 Pro · S | 2 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |
| M4 Pro · R | 2 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |
| M4 Pro · D | 2 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |
| M5 Max · F | 1 / 0 / 1 / 9 / 1 | 61 / 48 / 0 / 5 / 0 |
| M5 Max · S | 1 / 0 / 0 / 0 / 0 | 61 / 48 / 0 / 0 / 0 |
| M5 Max · R | 1 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |
| M5 Max · D | 0 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |

### Read-only handoffs for all positions

CPU and due times are median per-run P99s for successful handoffs. Command CPU is the CPU submission P99 among requests with GPU work. The callback needs an exclusive bank for any position it might patch. The test models a busy bank by leasing the dynamic slots. Under lease counts those deliveries that still met the original deadline. Misses include expired requests in both classes.

| Method | Handoffs | CPU µs | Due µs | Command CPU µs | Miss whole | Miss fraction | Under lease | Stress whole | Stress fraction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | 9718 | 345.1 | 420.4 | n/a | 0 | 2 | 0 | 108 | 0 |
| M4 Pro · R | 9718 | 174.8 | 230.1 | n/a | 2 | 0 | 0 | 108 | 0 |
| M4 Pro · D | 9718 | 193.5 | 260.8 | n/a | 2 | 0 | 0 | 108 | 0 |
| M5 Max · S | 9719 | 133.1 | 1720.2 | n/a | 1 | 0 | 0 | 108 | 1 |
| M5 Max · R | 9719 | 78.3 | 151.1 | n/a | 1 | 0 | 0 | 108 | 0 |
| M5 Max · D | 9720 | 88.3 | 672.3 | n/a | 0 | 0 | 0 | 108 | 0 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.82 | 29.95 | 50.80 | 29.98 | 51.04 | 0 | 9029 | 10465 |
| M4 Pro · S | 50.15 | 29.32 | 50.15 | 29.32 | 50.28 | 0 | 8360 | 8456 |
| M4 Pro · R | 50.12 | 29.30 | 50.13 | 29.28 | 50.16 | 0 | 8371 | 8479 |
| M4 Pro · D | 50.14 | 29.31 | 50.11 | 29.31 | 50.15 | 0 | 8380 | 8499 |
| M5 Max · F | 50.62 | 29.90 | 50.71 | 29.91 | 52.14 | 0 | 8707 | 9838 |
| M5 Max · S | 50.09 | 29.24 | 50.08 | 29.25 | 50.37 | 0 | 8351 | 9013 |
| M5 Max · R | 50.07 | 29.23 | 50.07 | 29.23 | 50.16 | 0 | 8353 | 8480 |
| M5 Max · D | 50.07 | 29.23 | 50.07 | 29.24 | 50.15 | 0 | 8356 | 8712 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max per-run data](m5/trials.csv) · [M5 Max exact stops](m5/ends.csv) · [M5 Max late requests](m5/late.csv)
