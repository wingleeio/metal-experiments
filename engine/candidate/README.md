# A cheaper scrolling texture with a shorter ending

**Q cut CPU and GPU time and end footprint on both chips. It still lost one near-rest change on each.** An app that accepts a read-only texture can return the correct image on 705 of the 1,215 original requests without submitting a GPU command. The remaining 510 positions require filtering. A compute pass avoids the larger render allocation we measured with [view plus draw](../views/README.md). Any additional draw by a consumer must be costed separately.

| Q vs full draw F | CPU time | GPU time | End memory | Peak memory | Pooled device power | Misses of 9,720 |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro | −53.4% | −62.6% | −18.0% | **+18.1%** | −4,288 mW | 19 → 36 |
| M5 Max | −60.7% | −34.6% | −20.9% | −16.6% | **+8.3 mW** | 14 → 2 |

The percentages are medians of matched changes. The absolute power figures divide total estimated GPU energy by total time for each method. On M4 Pro, activity from all GPU clients varied by watts between runs. A renderer-specific four-watt savings cannot be inferred from this counter. On M5 Max, Q drew less in six of eight blocks but the two increases outweighed those savings in the aggregate. The process energy counter fell in all eight pairs on both chips. This is a different measurement.

All 32 ordinary exact dates per chip succeeded for Q. The last 250 ms still matter. The [local deadline reconstruction](../../lab/playout/README.md) found one hold of an extra period on M4 Pro and one on M5 Max. In each affected segment the largest gap between changed images rose from 8.33 to 16.67 ms. The overall peak step stayed below 0.403 px. The M5 Max hold increased the largest change in step size on that gesture from 0.202 to 0.382 px. The [next experiment](../batch/PLAN.md) tests whether preparing movement early helps.

**No general release pass.** On M4 Pro, 23 requests had expired at admission and another 13 finished late. On M5 Max two were late. One missed during the GPU queue interval and the other during execution. Q missed the aggregate deadline target on M4 Pro and the GPU P99 target on M5 Max. In matched blocks all four costs fell and misses did not increase in three of eight on M4 Pro and four of eight on M5 Max. [M4 Pro decisions](m4/decision.csv) · [M5 Max decisions](m5/decision.csv)

## What changed about the ending

Relative to the prior guarded movement, **only eight requests changed**, four at the end of gesture 2 and four at the end of gesture 4. The first exact image now belongs to ticks 920 and 1736 respectively. The harness still requests the original last dates 921 and 1737. The two repeated images cannot receive extra motion credit. Comparing each matched F and T readback, and each V and Q readback, gave identical full-frame hashes and projection records. Nine fractional hashes differ between F and Q due to filtering the reversed source. The greatest absolute error was under 0.0026 physical pixels.

## Selecting an image

All clients receive the same guarded input and [bounded finish](../finish/README.md). The stop comparison uses the original dates including two deliberately repeated requests after the shorter response reaches its endpoint. F renders a full-page sample to a viewport texture. T produces the same pixels with a compute encoder. V and Q can return one of 3,072 ready textures on an integer origin. For fractions V draws and Q uses the [Dream compute encoder](../../src/scroll.dream). The two compute clients require a destination with shader-write usage.

1. Prepare the immutable page, render resources and the [DMViews](../views/DMViews.h) table on a worker before publication. Only enable the table for consumers that can sample read-only textures. Charge the metadata as well as the backing buffer. If the budget is tight or table construction fails, retain the original page. T can read it without a table.
2. Check the incoming generation, origin and actual deadline. A failed deadline is a skip. On a whole offset `[views viewAt:y]` can return a ready texture even if both render slots are reserved. Do not write to it, discard its backing, or wait for a callback for this case.
3. For a fraction on Q, first acquire a free destination and command buffer. Call `dmEncodeFraction` from [DMFilter.h](DMFilter.h). On T call the filter directly on the original full-width page. The filter ends its own compute encoder. Handle failure without publishing a stale target. Commit the command and order subsequent users after it. Do not block the presentation thread waiting for the GPU.
4. Treat every returned image as belonging to a generation and request number. If an older command retires after a new whole-row result, do not display that older image. Keep a separate reader lease for every mutable destination that can outlive its command. The app may reuse a destination immediately only if its accesses are correctly ordered. This replay orders its writes on one queue and has no external reader retaining the output.

[Viewport adapter](Viewport.h) · [Compute implementation](DMFilter.m) · [Kernel](DMFilter.metal) · [Nonblocking admission](client.patch)

## Run

Use `./Metal.command candidate audit` for the pixel audit or `./Metal.command candidate time` to include all 48 timed processes. A [portable kit](../../lab/METAL.md#copy-an-extended-kit) works on a second Mac. For edge cases run `./engine/candidate/test.sh --sanitize` after `./build.sh`. It compares 714 pairs of view and compute results on a small, unaligned page. `python3 -B engine/candidate/report.py` rechecks the archived traces, inputs, geometry, per-request admissions, images and measured energy without opening a GPU device. Use `python3 -B lab/metal.py` for the shorter eligibility report.

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on each Mac. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. The benchmark reuses the same writable destination on an ordered GPU queue. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client and per Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. Instances counts rectangles for an instanced draw or one for an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Source MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 705 | 0 | 0.002597 | 0.000000 |
| M4 Pro · T | 1 | 18.016 | 705 | 0 | 0.002597 | 0.000000 |
| M4 Pro · V | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004234 |
| M4 Pro · Q | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004234 |
| M5 Max · F | 1 | 18.016 | 705 | 0 | 0.002597 | 0.000000 |
| M5 Max · T | 1 | 18.016 | 705 | 0 | 0.002597 | 0.000000 |
| M5 Max · V | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004238 |
| M5 Max · Q | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004238 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 358.99 | 139.61 | 121.84 | 148.84 | 149.61 | 5131.41 | 9712 |
| M4 Pro · T | 376.09 | 114.41 | 32.25 | 111.56 | 135.40 | 3459.34 | 9715 |
| M4 Pro · V | 201.73 | 52.58 | 65.50 | 159.33 | 181.22 | 8000.69 | 4072 |
| M4 Pro · Q | 205.73 | 50.97 | 22.79 | 121.99 | 177.03 | 843.10 | 4065 |
| M5 Max · F | 298.29 | 115.22 | 338.77 | 216.16 | 217.28 | 453.32 | 9719 |
| M5 Max · T | 238.06 | 164.14 | 259.54 | 160.54 | 160.60 | 416.60 | 9712 |
| M5 Max · V | 136.48 | 45.23 | 182.25 | 226.59 | 235.06 | 416.50 | 4080 |
| M5 Max · Q | 120.23 | 82.09 | 136.57 | 171.02 | 183.39 | 461.64 | 4080 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 45.977 | 16.009 | 0.230 | 97.969 | 373.449 | 139.849 |
| M4 Pro · T | 46.687 | 16.445 | 0.216 | 101.860 | 392.836 | 114.642 |
| M4 Pro · V | 51.722 | 20.972 | 0.612 | 133.735 | 222.701 | 53.174 |
| M4 Pro · Q | 51.923 | 20.834 | 0.595 | 133.649 | 225.599 | 51.578 |
| M5 Max · F | 49.052 | 23.614 | 0.110 | 130.821 | 322.815 | 115.327 |
| M5 Max · T | 49.768 | 24.449 | 0.110 | 139.586 | 262.534 | 164.248 |
| M5 Max · V | 57.749 | 32.255 | 0.280 | 82.477 | 166.498 | 46.533 |
| M5 Max · Q | 59.741 | 33.703 | 0.281 | 110.704 | 154.728 | 82.366 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F → Q | −53.4% (6) | −62.6% (8) | −18.0% (8) | +18.1% (0) | −77.1% (8) | −51.7% (7) | 5 | 3 |
| M4 Pro · T → Q | −46.6% (6) | −55.6% (8) | +9.4% (0) | +32.3% (0) | −43.5% (6) | −47.5% (7) | 0 | 0 |
| M4 Pro · V → Q | +13.0% (4) | −6.3% (4) | −23.4% (8) | −1.3% (6) | −61.5% (6) | −51.0% (5) | 0 | 0 |
| M4 Pro · F → T | −23.5% (6) | −20.5% (5) | −25.1% (8) | −9.5% (8) | −20.5% (7) | −2.5% (5) | 0 | 0 |
| M4 Pro · F → V | −48.3% (7) | −57.9% (7) | +7.0% (0) | +20.9% (0) | −38.2% (7) | −26.9% (5) | 0 | 0 |
| M5 Max · F → Q | −60.7% (8) | −34.6% (7) | −20.9% (8) | −16.6% (8) | −59.6% (8) | −5.4% (6) | 5 | 4 |
| M5 Max · T → Q | −50.5% (8) | −61.3% (8) | +6.5% (0) | +13.1% (0) | −49.7% (8) | −5.3% (6) | 0 | 0 |
| M5 Max · V → Q | −14.9% (8) | +77.7% (2) | −24.5% (8) | −21.6% (8) | −21.2% (8) | +0.5% (2) | 0 | 0 |
| M5 Max · F → T | −20.7% (8) | +32.2% (3) | −25.7% (8) | −26.1% (8) | −20.2% (8) | −0.8% (6) | 2 | 2 |
| M5 Max · F → V | −56.2% (8) | −60.0% (8) | +4.8% (0) | +6.7% (0) | −48.9% (8) | −8.3% (6) | 0 | 0 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F → Q | 7 | 7 | -2383.77 | -656.22 | -4288.32 | -4309.39 | Pass |
| M4 Pro · T → Q | 7 | 7 | -824.23 | -12.05 | -2616.24 | -2615.04 | Pass |
| M4 Pro · V → Q | 5 | 5 | -3959.26 | -2902.05 | -7157.59 | -7161.73 | Fail |
| M4 Pro · F → T | 5 | 5 | -0.72 | +172.20 | -1672.07 | -1694.35 | Fail |
| M4 Pro · F → V | 5 | 5 | +1575.04 | -12.70 | +2869.27 | +2852.34 | Fail |
| M5 Max · F → Q | 6 | 6 | -29.89 | -19.40 | +8.31 | +8.76 | Fail |
| M5 Max · T → Q | 6 | 6 | -29.20 | +41.93 | +45.03 | +45.04 | Fail |
| M5 Max · V → Q | 2 | 1 | -0.55 | +10.21 | +45.13 | +45.60 | Fail |
| M5 Max · F → T | 6 | 5 | +0.28 | -5.60 | -36.72 | -36.28 | Fail |
| M5 Max · F → V | 6 | 6 | -39.72 | -0.77 | -36.82 | -36.84 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 362 | 1642 | 1768 | 19 | 8 | 19 | 121 | 113 | 121 | Fail |
| M4 Pro · T | 178 | 276 | 1499 | 15 | 5 | 15 | 116 | 109 | 116 | Fail |
| M4 Pro · V | 277 | 1516 | 1574 | 29 | 10 | 29 | 74 | 65 | 74 | Fail |
| M4 Pro · Q | 200 | 321 | 1383 | 36 | 23 | 36 | 86 | 77 | 86 | Fail |
| M5 Max · F | 194 | 1465 | 1043 | 14 | 1 | 14 | 122 | 110 | 122 | Fail |
| M5 Max · T | 110 | 2032 | 1895 | 22 | 8 | 22 | 134 | 118 | 133 | Fail |
| M5 Max · V | 120 | 1276 | 1280 | 1 | 1 | 1 | 68 | 64 | 68 | Fail |
| M5 Max · Q | 87 | 2064 | 1672 | 2 | 0 | 2 | 69 | 61 | 69 | Fail |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 7 / 1 / 3 / 7 / 1 | 65 / 48 / 0 / 5 / 3 |
| M4 Pro · T | 5 / 0 / 1 / 9 / 0 | 61 / 48 / 0 / 7 / 0 |
| M4 Pro · V | 8 / 2 / 4 / 15 / 0 | 65 / 0 / 0 / 9 / 0 |
| M4 Pro · Q | 23 / 0 / 0 / 12 / 1 | 76 / 1 / 1 / 6 / 2 |
| M5 Max · F | 0 / 1 / 0 / 13 / 0 | 62 / 48 / 0 / 12 / 0 |
| M5 Max · T | 6 / 2 / 0 / 14 / 0 | 69 / 49 / 1 / 14 / 1 |
| M5 Max · V | 1 / 0 / 0 / 0 / 0 | 64 / 0 / 0 / 4 / 0 |
| M5 Max · Q | 0 / 0 / 0 / 1 / 1 | 61 / 0 / 0 / 7 / 1 |

### Whole positions without GPU work

CPU and due times are median per-run P99s for successful handoffs. Command CPU is the CPU submission P99 among requests with GPU work. During pressure the slot-free method may hand off a read-only view when both writable slots are reserved. Under lease counts those deliveries that still met the original deadline. Misses include expired requests in both classes.

| Method | Handoffs | CPU µs | Due µs | Command CPU µs | Miss whole | Miss fraction | Under lease | Stress whole | Stress fraction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · V | 5638 | 24.7 | 228.1 | 263.5 | 2 | 27 | 48 | 62 | 12 |
| M4 Pro · Q | 5632 | 30.1 | 477.7 | 209.7 | 8 | 28 | 48 | 68 | 18 |
| M5 Max · V | 5639 | 15.3 | 371.6 | 131.4 | 1 | 0 | 48 | 62 | 6 |
| M5 Max · Q | 5640 | 15.0 | 451.4 | 91.7 | 0 | 2 | 48 | 60 | 9 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.69 | 29.93 | 50.54 | 29.90 | 50.88 | 0 | 8794 | 10005 |
| M4 Pro · T | 50.71 | 29.83 | 50.75 | 29.81 | 51.90 | 0 | 9008 | 9759 |
| M4 Pro · V | 50.04 | 29.21 | 50.04 | 29.21 | 50.08 | 0 | 8358 | 8493 |
| M4 Pro · Q | 50.04 | 29.20 | 50.05 | 29.22 | 50.20 | 0 | 8359 | 8544 |
| M5 Max · F | 50.68 | 29.82 | 50.66 | 29.84 | 51.03 | 0 | 8922 | 9383 |
| M5 Max · T | 50.64 | 29.79 | 50.66 | 29.80 | 52.23 | 0 | 8919 | 10333 |
| M5 Max · V | 50.03 | 29.19 | 50.03 | 29.20 | 50.17 | 0 | 8350 | 8414 |
| M5 Max · Q | 50.03 | 29.20 | 50.03 | 29.19 | 50.30 | 0 | 8349 | 8411 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M5 Max per-run data](m5/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M5 Max exact stops](m5/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max late requests](m5/late.csv)
