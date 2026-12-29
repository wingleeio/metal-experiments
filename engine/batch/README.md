# Computing the next image in the current command

**Keep the ordinary path as the control.** On M4 Pro preparing one additional image reduced late or skipped requests from 39 to 13 of 9,720. On M5 Max the count stayed at six. Preparing two images raised those counts to 24 and nine. All four methods reached their first scheduled exact endpoints on time in all ordinary runs. [Replaying every request through rest](../../lab/playout/README.md) also checks for a held image before the endpoint.

Relative to Q, P cut paired median CPU time by 20.9% on M4 Pro and 19.0% on M5 Max, at the cost of 4.1% and 12.8% more GPU time. End footprint rose 5.0% and 3.5%. Pooled power for the whole GPU rose by 6,410 and 506 mW respectively. The M4 Pro difference varied from about 1 mW to 14 W by order. On M5 Max the sign changed with order. Shared device load prevents assigning these differences to the renderer. Neither Mac had a single ordinary pair where P reduced CPU, GPU, end footprint and device power together against Q.

P discarded 46% of its extra outputs on both Macs. B discarded 58%. B saved more CPU time than P against Q and also cost more GPU time and storage. On the same chip both methods reproduced every Q image byte for byte. Nine fractional images per method differed from the filtered draw F, all within the original error limits. [Study design](PLAN.md) · [Earlier combined method](../candidate/README.md)

## How a prepared fraction is used

* F draws a full-width page into the final texture. Q returns a prebuilt view for a whole origin and writes one output with compute for a fraction.
* P starts from Q. If the current request needs compute and there is known momentum left, [copy the owner](DMPreview.h) and advance that copy a single period with no new input. Stop on a whole origin. Write the upcoming fraction into another texture with the same command. B allows one further step.
* [At the actual request](Viewport.h), sample input first. A hit requires the same immutable page, the exact intended tick, the same packet number, the same Q16 position and a **completed** producer. Expiry still causes a miss. Otherwise use the ordinary path with the latest input. An ineligible preview cannot delay direct contact.
* A camera or browser would need to invalidate outstanding plans on source, scale, extent or display-clock changes. The fixture keeps those fixed. The extra destinations are separate. This implementation assumes one GPU queue and no reader still using a destination by the next write. Keep a reader lease for any consumer with a longer lifetime.

The [verifier](report.py) runs an [independent replay of each prefix](forecast.c) with both depths. It checks every offered offset even if unused, position and packet identity on each hit, completion before handoff, slot retirement, time coverage and image checksums. It also requires every readback record for P and B to equal Q. All timed submissions are charged their whole GPU interval even when an extra image is never read.

Run `./Metal.command batch audit` or `./Metal.command batch time` on a [configured Mac](../../lab/METAL.md). `python3 -B engine/batch/report.py` checks the saved data without starting Metal.

## Work that was discarded

The table totals all runs by workload. An unused offer includes any that expired. A late handoff still costs its full work and counts as late even if the consumer chose the extra image. Writes include the current compute outputs and all speculative outputs. Capacity is one additional viewport for P and two for B, allocated before timing.

| Client | Load | Commands | Extra writes | Used next | Used second | Unused | Total writes |
|---|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q | normal | 4075 | 0 | 0 | 0 | 0 | 4075 |
| M4 Pro · P | normal | 2761 | 2433 | 1316 | 0 | 1117 | 5194 |
| M4 Pro · B | normal | 2364 | 4063 | 1058 | 653 | 2352 | 6427 |
| M4 Pro · Q | stress | 2035 | 0 | 0 | 0 | 0 | 2035 |
| M4 Pro · P | stress | 1380 | 1216 | 660 | 0 | 556 | 2596 |
| M4 Pro · B | stress | 1180 | 2027 | 529 | 327 | 1171 | 3207 |
| M5 Max · Q | normal | 4080 | 0 | 0 | 0 | 0 | 4080 |
| M5 Max · P | normal | 2761 | 2434 | 1319 | 0 | 1115 | 5195 |
| M5 Max · B | normal | 2363 | 4060 | 1063 | 654 | 2343 | 6423 |
| M5 Max · Q | stress | 2040 | 0 | 0 | 0 | 0 | 2040 |
| M5 Max · P | stress | 1380 | 1216 | 660 | 0 | 556 | 2596 |
| M5 Max · B | stress | 1180 | 2028 | 532 | 328 | 1168 | 3208 |

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on each Mac. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. The benchmark reuses the same writable destination on an ordered GPU queue. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client and per Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. Instances counts rectangles for an instanced draw or one for an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Source and extra MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 705 | 0 | 0.002597 | 0.000000 |
| M4 Pro · Q | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004234 |
| M4 Pro · P | 1 | 29.578 | 705 | 9 | 0.002597 | 0.004234 |
| M4 Pro · B | 1 | 35.578 | 705 | 9 | 0.002597 | 0.004234 |
| M5 Max · F | 1 | 18.016 | 705 | 0 | 0.002597 | 0.000000 |
| M5 Max · Q | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004238 |
| M5 Max · P | 1 | 29.641 | 705 | 9 | 0.002597 | 0.004238 |
| M5 Max · B | 1 | 35.703 | 705 | 9 | 0.002597 | 0.004238 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 568.37 | 118.45 | 60.12 | 148.81 | 149.51 | 3895.51 | 9701 |
| M4 Pro · Q | 220.88 | 53.41 | 25.67 | 121.97 | 175.66 | 6169.21 | 4075 |
| M4 Pro · P | 77.74 | 51.99 | 62.53 | 128.02 | 177.69 | 12579.17 | 2761 |
| M4 Pro · B | 104.59 | 69.71 | 60.00 | 134.00 | 178.85 | 9664.27 | 2364 |
| M5 Max · F | 283.28 | 215.42 | 349.51 | 216.55 | 217.72 | 6256.98 | 9720 |
| M5 Max · Q | 112.65 | 38.54 | 141.28 | 170.01 | 183.04 | 2065.50 | 4080 |
| M5 Max · P | 93.86 | 41.52 | 112.55 | 176.08 | 181.70 | 2571.58 | 2761 |
| M5 Max · B | 70.09 | 50.14 | 101.31 | 182.15 | 186.49 | 4019.24 | 2363 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 45.627 | 15.938 | 0.251 | 97.907 | 583.615 | 118.701 |
| M4 Pro · Q | 50.918 | 20.316 | 0.565 | 133.548 | 241.138 | 54.005 |
| M4 Pro · P | 51.407 | 21.316 | 0.523 | 133.571 | 100.309 | 52.512 |
| M4 Pro · B | 53.319 | 21.434 | 0.542 | 133.587 | 127.576 | 70.125 |
| M5 Max · F | 56.851 | 24.230 | 0.187 | 126.211 | 307.181 | 215.612 |
| M5 Max · Q | 61.125 | 32.425 | 0.290 | 67.251 | 144.157 | 38.824 |
| M5 Max · P | 63.631 | 32.982 | 0.280 | 99.563 | 120.557 | 41.730 |
| M5 Max · B | 59.209 | 31.518 | 0.584 | 97.219 | 101.354 | 50.717 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q → P | −20.9% (8) | +4.1% (3) | +5.0% (0) | +0.1% (3) | +17.6% (3) | +589.7% (1) | 0 | 0 |
| M4 Pro · Q → B | −26.4% (7) | +39.0% (1) | +9.8% (0) | +2.0% (2) | −15.3% (5) | +23.7% (2) | 0 | 0 |
| M4 Pro · F → Q | −62.7% (8) | −55.6% (8) | −18.0% (8) | +17.5% (1) | −48.7% (7) | −18.0% (4) | 4 | 3 |
| M4 Pro · F → P | −79.6% (8) | −56.1% (8) | −14.0% (8) | +18.5% (2) | −30.5% (6) | +623.6% (2) | 2 | 1 |
| M4 Pro · F → B | −74.9% (8) | −41.1% (8) | −9.9% (8) | +19.3% (1) | −42.4% (5) | +30.9% (4) | 4 | 4 |
| M4 Pro · P → B | −5.0% (5) | +22.7% (0) | +4.7% (0) | +0.4% (4) | −15.7% (5) | −23.1% (5) | 0 | 0 |
| M5 Max · Q → P | −19.0% (7) | +12.8% (3) | +3.5% (0) | +1.7% (3) | −15.0% (8) | −2.5% (5) | 0 | 0 |
| M5 Max · Q → B | −36.7% (8) | +24.2% (3) | +7.2% (0) | +4.2% (2) | −29.0% (8) | +17.1% (4) | 0 | 0 |
| M5 Max · F → Q | −59.1% (8) | −67.7% (8) | −21.4% (8) | −17.1% (8) | −61.2% (8) | −24.7% (6) | 6 | 6 |
| M5 Max · F → P | −68.0% (8) | −69.5% (8) | −18.5% (8) | −17.0% (8) | −68.0% (8) | −22.9% (7) | 7 | 6 |
| M5 Max · F → B | −73.9% (8) | −69.6% (8) | −15.7% (8) | −15.7% (7) | −71.3% (8) | −7.9% (7) | 7 | 5 |
| M5 Max · P → B | −23.0% (8) | +14.2% (2) | +3.5% (0) | +3.7% (1) | −8.6% (7) | +2.0% (4) | 0 | 0 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · Q → P | 1 | 1 | +14019.15 | +1.38 | +6409.96 | +6428.69 | Fail |
| M4 Pro · Q → B | 2 | 2 | +3703.57 | -3327.15 | +3495.06 | +3475.88 | Fail |
| M4 Pro · F → Q | 4 | 4 | +819.18 | -24.33 | +2273.70 | +2285.33 | Fail |
| M4 Pro · F → P | 2 | 2 | +14001.83 | +1842.34 | +8683.66 | +8714.02 | Fail |
| M4 Pro · F → B | 4 | 4 | +3698.47 | +3540.90 | +5768.75 | +5761.21 | Fail |
| M4 Pro · P → B | 5 | 5 | -1190.84 | -5060.20 | -2914.91 | -2952.81 | Fail |
| M5 Max · Q → P | 5 | 5 | +765.29 | -1008.54 | +506.09 | +510.98 | Fail |
| M5 Max · Q → B | 4 | 3 | +562.45 | +407.55 | +1953.74 | +1956.19 | Fail |
| M5 Max · F → Q | 6 | 6 | -1841.28 | -1638.25 | -4191.48 | -4199.10 | Fail |
| M5 Max · F → P | 7 | 7 | -95.51 | -5992.82 | -3685.40 | -3688.12 | Pass |
| M5 Max · F → B | 7 | 7 | -161.36 | -229.22 | -2237.74 | -2242.92 | Pass |
| M5 Max · P → B | 4 | 4 | +1407.48 | +0.86 | +1447.66 | +1445.20 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 745 | 1481 | 2098 | 42 | 19 | 42 | 152 | 127 | 152 | Fail |
| M4 Pro · Q | 263 | 400 | 1664 | 39 | 23 | 39 | 83 | 72 | 83 | Fail |
| M4 Pro · P | 232 | 392 | 1370 | 13 | 5 | 13 | 67 | 60 | 67 | Fail |
| M4 Pro · B | 198 | 563 | 1662 | 24 | 6 | 24 | 77 | 69 | 77 | Fail |
| M5 Max · F | 167 | 2592 | 2694 | 6 | 0 | 6 | 112 | 108 | 112 | Fail |
| M5 Max · Q | 104 | 1952 | 1374 | 6 | 1 | 6 | 60 | 60 | 60 | Fail |
| M5 Max · P | 113 | 2275 | 1269 | 6 | 0 | 6 | 60 | 60 | 60 | Fail |
| M5 Max · B | 97 | 3283 | 2769 | 9 | 1 | 9 | 60 | 60 | 60 | Fail |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 19 / 0 / 1 / 20 / 2 | 80 / 47 / 7 / 16 / 2 |
| M4 Pro · Q | 23 / 0 / 2 / 12 / 2 | 72 / 0 / 1 / 9 / 1 |
| M4 Pro · P | 5 / 0 / 0 / 8 / 0 | 60 / 0 / 0 / 7 / 0 |
| M4 Pro · B | 5 / 1 / 1 / 15 / 2 | 69 / 0 / 0 / 7 / 1 |
| M5 Max · F | 0 / 0 / 0 / 5 / 1 | 60 / 48 / 0 / 3 / 1 |
| M5 Max · Q | 1 / 0 / 0 / 5 / 0 | 60 / 0 / 0 / 0 / 0 |
| M5 Max · P | 0 / 0 / 0 / 5 / 1 | 60 / 0 / 0 / 0 / 0 |
| M5 Max · B | 1 / 0 / 0 / 5 / 3 | 60 / 0 / 0 / 0 / 0 |

### Handoffs without new GPU work

Handoffs include ready whole origins and any correctly precomputed fraction. CPU and due times are median per-run P99s for successful handoffs. Command CPU is the CPU submission P99 among requests with GPU work. During pressure the slot-free method may hand off a read-only view when both writable slots are reserved. Under lease counts those deliveries that still met the original deadline. Misses include expired requests in both classes.

| Method | Handoffs | CPU µs | Due µs | Command CPU µs | Miss whole | Miss fraction | Under lease | Stress whole | Stress fraction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q | 5622 | 27.1 | 286.8 | 222.6 | 18 | 21 | 48 | 67 | 16 |
| M4 Pro · P | 6954 | 14.0 | 447.5 | 129.2 | 2 | 11 | 48 | 60 | 7 |
| M4 Pro · B | 7350 | 21.4 | 278.7 | 232.3 | 1 | 23 | 48 | 65 | 12 |
| M5 Max · Q | 5639 | 16.2 | 119.5 | 94.4 | 1 | 5 | 48 | 60 | 0 |
| M5 Max · P | 6959 | 14.5 | 531.2 | 135.5 | 0 | 6 | 48 | 60 | 0 |
| M5 Max · B | 7356 | 12.5 | 620.0 | 105.9 | 1 | 8 | 48 | 60 | 0 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.90 | 30.06 | 50.87 | 30.10 | 51.22 | 0 | 9071 | 10006 |
| M4 Pro · Q | 50.05 | 29.22 | 50.05 | 29.22 | 52.32 | 0 | 8357 | 8561 |
| M4 Pro · P | 50.03 | 29.21 | 50.04 | 29.21 | 50.05 | 0 | 8357 | 8470 |
| M4 Pro · B | 50.03 | 29.20 | 50.04 | 29.22 | 50.05 | 0 | 8358 | 8487 |
| M5 Max · F | 50.74 | 29.91 | 50.77 | 29.88 | 51.27 | 0 | 8669 | 10500 |
| M5 Max · Q | 50.03 | 29.20 | 50.03 | 29.20 | 50.04 | 0 | 8348 | 8438 |
| M5 Max · P | 50.02 | 29.20 | 50.02 | 29.20 | 50.94 | 0 | 8349 | 8472 |
| M5 Max · B | 50.02 | 29.19 | 50.02 | 29.19 | 50.13 | 0 | 8348 | 8542 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M5 Max per-run data](m5/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M5 Max exact stops](m5/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max late requests](m5/late.csv)
