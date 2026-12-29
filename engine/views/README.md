# Returning an immutable texture on whole pixels

**Avoiding 703 of 1,215 possible draws cut CPU time by about half. It added 10–11 MiB at the end of the replay.** V met all 9,720 ordinary dates on M5 Max and missed 30 on M4 Pro. Among the 4,860 requests under pressure V missed 60 and 67 respectively. On both Macs it returned 48 whole-position textures on time while both render slots were held. The original draw could not take those opportunities. Neither device met the 500 µs GPU P99 requirement on every launch. A texture becoming available and an image reaching the screen are separate observations.

| Client | Output and consumer |
|---|---|
| F | Draw every position directly into the requested destination. |
| V | Hand off an immutable texture at a whole origin. Filter once for every fraction. |
| D | Run F and draw its output to a second texture. |
| C | Run V and draw its output to that same second texture. |

An application that can draw directly into the last destination should prefer F over C. C used 33.9% and 25.2% more GPU time than F on M4 Pro and M5 Max. When the separate viewport is mandatory, C saved 23.9% and 22.5% of GPU time relative to D. Only the F → V pair on M5 Max passed the device power check. On M4 Pro the same comparison added almost 3 W pooled. The work and power rankings diverge sharply under shared load. The [compute follow-up](../candidate/README.md) more than recovered the end memory. It increased peak memory on M4 Pro.

The worst F stop took 79.24 ms on M4 Pro. In block 6 the fourth exact request needed four additional dates to recover. All 32 V stops on each chip met their first exact dates. The slowest V stop was 50.66 ms on M4 Pro and 50.09 ms on M5 Max.

## Reproducing the original version

The [recorded implementation](recorded/DMViews.m) and [header](recorded/DMViews.h) are the exact files used by the original views, candidate and batch kits. Rebuilding an earlier experiment uses its original source manifest. The [current implementation](DMViews.m) accepts the same inputs. It also lets the painter fill the destination without an intermediate IOSurface. The [single-paint experiment](../lean/README.md) measures this update.

## Use in a renderer

[DMViews](DMViews.h) builds [linear textures with different offsets into a single buffer](https://developer.apple.com/documentation/metal/mtlbuffer/maketexture%28descriptor%3Aoffset%3Abytesperrow%3A%29). The static source must be full width. A [preparation kernel](DMViews.metal) puts rows in consumer order, extending the end just enough for a viewport at the last start. The largest allowed view count and byte budget are independent. Driver object metadata is extra. Allocate on a worker, finish the preparation command there, then release the original when other readers are done. The experiment limits a page to 3,072 origins and a 32 MiB buffer. The buffer here is 23.58 MiB.

If you own the painter, [encode directly](../lean/Viewport.h) with `initWithWidth:period:height:inverted:queue:maxViews:maxBytes:paint:`. The block receives a command and an aligned BGRA8 texture with `period + max(1, height - 1)` rows. Write all rows, including the wrap region, then end encoding and return success. With inverted storage, destination row `y` reads source row `period - 1 - (y % period)`. The initializer owns commit and completion on a worker. A nil result leaves the current generation in use. Publish the new table only after success and keep the old generation alive through its last reader.

On update, call `[prepared viewAt:q16]`. A whole, valid request returns the existing shader-readable texture. Never write to that texture. If the position is fractional, draw from `prepared.filteredPage` at `[prepared offsetFor:q16]` without flipping. The old page must remain valid until prior users finish. Maintain a generation number or ordered reader so a delayed prior command cannot replace a newer view. Any new width, height, orientation, scale, content or period requires another generation. Keep the existing page draw when the incoming page is ineligible or preparation fails.

Use [the measured adapter](Viewport.h) for the exact texture descriptors, parameters and second draw. C and D use two distinct outputs and one ordered command buffer per GPU submission. For V and C, reversing the page shifts rounding on nine fractional positions. V equals C, and F equals D, including all projection records. Neither direction lost a movement. The maximum absolute error is 0.00260 px. The largest difference between V and F is 0.00424 px.

## Run

From a [configured checkout](../../lab/METAL.md) run `./Metal.command views audit` for pixels or `./Metal.command views time` for the 48 timed launches. `./engine/views/test.sh --sanitize` after `./build.sh` covers 714 positions, wrap, alignment and both orientations on small textures. `python3 -B engine/views/report.py` reconstructs both archived comparisons without opening a device. On a second Mac, transfer the `./Metal.command views kit` directory and follow the [copy instructions](../../lab/METAL.md).

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on each Mac. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. The benchmark reuses the same writable destination on an ordered GPU queue. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client and per Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. Instances counts rectangles for an instanced draw or one for an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Source MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 703 | 0 | 0.002597 | 0.000000 |
| M4 Pro · V | 1 | 23.578 | 703 | 9 | 0.002597 | 0.004234 |
| M4 Pro · D | 1 | 18.016 | 703 | 0 | 0.002597 | 0.000000 |
| M4 Pro · C | 1 | 23.578 | 703 | 9 | 0.002597 | 0.004234 |
| M5 Max · F | 1 | 18.016 | 703 | 0 | 0.002597 | 0.000000 |
| M5 Max · V | 1 | 23.578 | 703 | 9 | 0.002597 | 0.004238 |
| M5 Max · D | 1 | 18.016 | 703 | 0 | 0.002597 | 0.000000 |
| M5 Max · C | 1 | 23.578 | 703 | 9 | 0.002597 | 0.004238 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 526.90 | 117.86 | 46.54 | 148.88 | 149.58 | 1166.04 | 9708 |
| M4 Pro · V | 165.25 | 58.51 | 94.42 | 159.28 | 182.70 | 4139.85 | 4089 |
| M4 Pro · D | 621.28 | 205.92 | 49.24 | 156.05 | 157.16 | 41.90 | 9711 |
| M4 Pro · C | 531.47 | 155.53 | 45.43 | 165.37 | 167.62 | 3027.09 | 9717 |
| M5 Max · F | 293.75 | 233.66 | 311.39 | 215.90 | 215.91 | 1098.22 | 9719 |
| M5 Max · V | 141.76 | 62.11 | 169.40 | 226.59 | 237.61 | 929.12 | 4096 |
| M5 Max · D | 323.80 | 247.99 | 383.33 | 221.98 | 221.98 | 981.62 | 9720 |
| M5 Max · C | 300.47 | 170.29 | 360.70 | 232.70 | 232.83 | 875.80 | 9720 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 45.431 | 15.968 | 0.229 | 96.688 | 542.888 | 118.124 |
| M4 Pro · V | 50.579 | 20.813 | 0.573 | 133.688 | 185.844 | 59.061 |
| M4 Pro · D | 45.054 | 15.620 | 0.236 | 97.321 | 636.734 | 206.176 |
| M4 Pro · C | 50.540 | 20.727 | 0.613 | 133.766 | 552.316 | 156.139 |
| M5 Max · F | 49.934 | 22.431 | 0.110 | 138.610 | 315.630 | 233.788 |
| M5 Max · V | 63.585 | 34.582 | 1.092 | 98.438 | 174.869 | 63.111 |
| M5 Max · D | 52.878 | 22.250 | 0.110 | 142.805 | 345.587 | 249.941 |
| M5 Max · C | 60.288 | 32.403 | 1.567 | 62.844 | 333.186 | 171.631 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F → V | −50.8% (7) | −50.2% (8) | +7.0% (0) | +22.8% (0) | −33.2% (5) | +70.1% (4) | 0 | 0 |
| M4 Pro · D → C | −15.8% (8) | −23.9% (6) | +6.0% (0) | +6.8% (0) | +0.4% (4) | −22.7% (6) | 0 | 0 |
| M4 Pro · F → C | +7.1% (3) | +33.9% (1) | +11.1% (0) | +11.9% (0) | +37.6% (3) | +27.4% (1) | 0 | 0 |
| M5 Max · F → V | −49.8% (8) | −55.0% (8) | +5.0% (0) | +9.5% (0) | −44.4% (8) | −5.8% (7) | 0 | 0 |
| M5 Max · D → C | −6.3% (7) | −22.5% (8) | +4.8% (0) | +4.8% (1) | −11.9% (7) | −2.5% (6) | 0 | 0 |
| M5 Max · F → C | +2.7% (3) | +25.2% (2) | +7.8% (0) | +7.8% (0) | +9.8% (0) | −2.7% (5) | 0 | 0 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F → V | 4 | 4 | +3019.26 | +2674.09 | +2973.82 | +2972.00 | Fail |
| M4 Pro · D → C | 6 | 6 | -9.82 | +1666.20 | +2985.19 | +2996.88 | Fail |
| M4 Pro · F → C | 1 | 1 | +6.35 | +1682.30 | +1861.05 | +1865.20 | Fail |
| M5 Max · F → V | 7 | 7 | -112.81 | -27.87 | -169.10 | -171.23 | Pass |
| M5 Max · D → C | 6 | 6 | -11.03 | -147.75 | -105.82 | -107.80 | Fail |
| M5 Max · F → C | 5 | 5 | -103.50 | +0.81 | -222.42 | -224.99 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 489 | 1422 | 1677 | 26 | 13 | 26 | 130 | 120 | 130 | Fail |
| M4 Pro · V | 284 | 1824 | 1708 | 30 | 15 | 30 | 67 | 64 | 67 | Fail |
| M4 Pro · D | 343 | 311 | 2194 | 16 | 9 | 16 | 117 | 108 | 117 | Fail |
| M4 Pro · C | 457 | 3264 | 2069 | 8 | 3 | 8 | 115 | 109 | 115 | Fail |
| M5 Max · F | 148 | 2376 | 1931 | 3 | 1 | 3 | 111 | 107 | 111 | Fail |
| M5 Max · V | 146 | 3033 | 1843 | 0 | 0 | 0 | 60 | 60 | 60 | Fail |
| M5 Max · D | 179 | 2671 | 1624 | 0 | 0 | 0 | 114 | 108 | 114 | Fail |
| M5 Max · C | 171 | 2758 | 2117 | 1 | 0 | 1 | 112 | 108 | 112 | Fail |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 11 / 2 / 2 / 11 / 0 | 70 / 50 / 2 / 7 / 1 |
| M4 Pro · V | 15 / 0 / 3 / 11 / 1 | 64 / 0 / 0 / 3 / 0 |
| M4 Pro · D | 9 / 0 / 2 / 3 / 2 | 60 / 48 / 0 / 8 / 1 |
| M4 Pro · C | 3 / 0 / 0 / 2 / 3 | 61 / 48 / 0 / 6 / 0 |
| M5 Max · F | 1 / 0 / 0 / 1 / 1 | 60 / 47 / 0 / 3 / 1 |
| M5 Max · V | 0 / 0 / 0 / 0 / 0 | 60 / 0 / 0 / 0 / 0 |
| M5 Max · D | 0 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 4 / 2 |
| M5 Max · C | 0 / 0 / 0 / 1 / 0 | 60 / 48 / 0 / 3 / 1 |

### Whole positions without GPU work

CPU and due times are median per-run P99s for successful handoffs. Command CPU is the CPU submission P99 among requests with GPU work. During pressure the slot-free method may hand off a read-only view when both writable slots are reserved. Under lease counts those deliveries that still met the original deadline. Misses include expired requests in both classes.

| Method | Handoffs | CPU µs | Due µs | Command CPU µs | Miss whole | Miss fraction | Under lease | Stress whole | Stress fraction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · V | 5616 | 21.0 | 230.5 | 246.2 | 8 | 22 | 48 | 63 | 4 |
| M5 Max · V | 5624 | 18.5 | 151.0 | 151.7 | 0 | 0 | 48 | 60 | 0 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.78 | 38.29 | 50.85 | 38.32 | 79.24 | 1 | 9030 | 9806 |
| M4 Pro · V | 50.04 | 37.53 | 50.03 | 37.53 | 50.66 | 0 | 8357 | 8439 |
| M4 Pro · D | 50.91 | 38.41 | 50.94 | 38.39 | 51.31 | 0 | 9133 | 10229 |
| M4 Pro · C | 50.78 | 38.36 | 50.80 | 38.31 | 51.07 | 0 | 9052 | 10353 |
| M5 Max · F | 50.66 | 38.08 | 50.69 | 38.21 | 51.94 | 0 | 8667 | 9799 |
| M5 Max · V | 50.03 | 37.53 | 50.04 | 37.53 | 50.09 | 0 | 8349 | 8498 |
| M5 Max · D | 50.73 | 38.23 | 50.74 | 38.19 | 51.78 | 0 | 8710 | 9793 |
| M5 Max · C | 50.54 | 38.21 | 50.72 | 38.18 | 51.00 | 0 | 8655 | 9923 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M5 Max per-run data](m5/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M5 Max exact stops](m5/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max late requests](m5/late.csv)
