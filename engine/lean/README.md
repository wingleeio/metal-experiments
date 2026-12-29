# Paint into the final page and prepare only known steps

**A had the best combination of ordinary cost and motion in this comparison.** It handed off every requested change in the last 250 ms through all 96 stops across both Macs and both workloads. The largest measured step there was 0.4023 physical px or less. All ordinary endpoints were ready by 50.10 ms after the final movement. Under pressure, 65 M4 Pro and 64 M5 Max requests missed elsewhere in the gesture. These are local texture results, including the CPU handoff. The [deadline reconstruction](../../lab/playout/README.md) uses the original cutoff on every request.

| A compared with a same-position draw F | M4 Pro | M5 Max |
|---|---:|---:|
| CPU time | −61.6% | −68.2% |
| GPU execution | −77.5% | −67.5% |
| Process energy | −57.3% | −64.5% |
| End footprint | −14.0% | −18.2% |
| Peak footprint | −0.8% | −11.7% |
| Whole-GPU power within pairs | −4.8% | −10.0% |
| Pairs with lower measured GPU energy | 5 / 8 | 6 / 8 |
| Ordinary late or skipped requests | 15 → 6 | 8 → 0 |

The percentages are median changes within the eight pairs. Both chips saved CPU time, GPU time and end footprint in **every** pair. Power reversed with launch order on each Mac. M4 Pro readings for A alone ranged from 11 mW to 36.6 W. The power criterion failed on both devices. On M5 Max the GPU P99 exceeded 500 µs in blocks 3, 4 and 8. Block 4 reached 2.04 ms. The other five blocks were below 352 µs. No individual M5 Max A request missed its ordinary deadline. The P99 criterion still failed.

## What changed the decision

* **Preparing the page.** The one-stage L path eliminated the original peak regression. Compared with Q, L cut median paired peak footprint by 14.6% on M4 Pro and 0.2% on M5 Max. That second difference is small and only four pairs improved. On M4 Pro, L missed 161 ordinary dates. A good aggregate memory result by itself does not warrant choosing L.
* **Preparing the next position.** A uses one extra 6 MiB image. Against L, median paired CPU time fell about 13% on each Mac. GPU time fell 5% on M4 Pro and 12% on M5 Max. End footprint rose 4.9% and 3.6%. In ordinary runs 920 of 984 early writes were used on each Mac. That is 93.5%, compared with about 54% in the [broader policy](../batch/README.md). The studies used different machine loads.
* **First fractional image after a command-free stretch.** Four of [the six late M4 Pro requests](m4/late.csv) were at ticks 423 twice, 787 and 1,623. Each started immediately after at least one second of whole-pixel movement. The CPU returned within 0.31 ms but the GPU started after 9.1 ms. On the other two missed dates, entry took 10.84 ms and 4.93 ms respectively. In the latter case the GPU started at 8.39 ms. A [separate activity check](../../lab/residency/README.md) compares whole-pixel movement with drawing at every request.

The study evaluated the same bounded movement for all four methods. A timely texture can still contain a bad movement. At the first transition above the intended steps were 6, 0.5 and 9.5 px. The existing speed threshold accumulated 3.5 px of lag and immediately released it. The last-quarter-second test alone cannot detect this earlier change.

## Lifetime of the source

F paints a full-width IOSurface and draws each position. Q converts the same source into a [shared backing buffer and read-only views](../views/DMViews.h). It writes one output with compute for each fractional position. L omits the IOSurface. It calls the new worker initializer with an encoder that paints the backing buffer in its final orientation, including the wrap region. The renderer, source dictionary and temporary queue can then retire. L and Q use the same final sampling kernel. A additionally prepares one fraction while an existing animation can continue independently. A keeps the [same invalidation and admission checks](../batch/README.md).

The [direct shader](All.metal) reads the same packed Dream colors and glyph coverage as the full-page control. It writes row `period - 1 - (y % period)` at output row `y`. The [adapter](Viewport.h) uses `scroll_lookup` for the new paint and `scroll_compute` for fractional sampling. Make the table on a preparation worker. Its block only encodes. The initializer commits, waits for completion there and rejects failed work before creating the views. Do not call it on the input or display thread. The old table must remain alive for outstanding readers if the page generation changes.

Run `./Metal.command lean audit` on a [configured Mac](../../lab/METAL.md) or `./Metal.command lean time` for the measurements. The kit adds [102 worker output checks](DirectTest.h) at both orientations and three heights, including invalid-budget and failed-paint cases. `python3 -B engine/lean/report.py` reconstructs the saved runs. Q, L and A must agree on all 1,215 positions. Compare the [motion actually available at each cutoff](../../lab/playout/README.md) separately.

## Optional preparation during scrolling

Commands and writes below are totals. During movement an integer view requires no work on the GPU. Extra writes are already paid for by the producer even if unused. The table charges an expired offer as unused. The A method can take at most a single step ahead.

| Client | Load | Commands | Extra writes | Used next | Used second | Unused | Total writes |
|---|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q | normal | 4077 | 0 | 0 | 0 | 0 | 4077 |
| M4 Pro · L | normal | 4037 | 0 | 0 | 0 | 0 | 4037 |
| M4 Pro · A | normal | 3160 | 984 | 920 | 0 | 64 | 4144 |
| M4 Pro · Q | stress | 2039 | 0 | 0 | 0 | 0 | 2039 |
| M4 Pro · L | stress | 2040 | 0 | 0 | 0 | 0 | 2040 |
| M4 Pro · A | stress | 1580 | 492 | 460 | 0 | 32 | 2072 |
| M5 Max · Q | normal | 4080 | 0 | 0 | 0 | 0 | 4080 |
| M5 Max · L | normal | 4080 | 0 | 0 | 0 | 0 | 4080 |
| M5 Max · A | normal | 3160 | 984 | 920 | 0 | 64 | 4144 |
| M5 Max · Q | stress | 2040 | 0 | 0 | 0 | 0 | 2040 |
| M5 Max · L | stress | 2040 | 0 | 0 | 0 | 0 | 2040 |
| M5 Max · A | stress | 1580 | 493 | 459 | 0 | 34 | 2073 |

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on each Mac. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. The benchmark reuses the same writable destination on an ordered GPU queue. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client and per Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. Instances counts rectangles for an instanced draw or one for an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Source and extra MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 705 | 0 | 0.002597 | 0.000000 |
| M4 Pro · Q | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004234 |
| M4 Pro · L | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004234 |
| M4 Pro · A | 1 | 29.578 | 705 | 9 | 0.002597 | 0.004234 |
| M5 Max · F | 1 | 18.016 | 705 | 0 | 0.002597 | 0.000000 |
| M5 Max · Q | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004238 |
| M5 Max · L | 1 | 23.578 | 705 | 9 | 0.002597 | 0.004238 |
| M5 Max · A | 1 | 29.641 | 705 | 9 | 0.002597 | 0.004238 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 383.09 | 337.72 | 68.14 | 148.97 | 148.97 | 18153.58 | 9714 |
| M4 Pro · Q | 161.26 | 57.10 | 32.64 | 122.14 | 167.63 | 17326.14 | 4077 |
| M4 Pro · L | 90.48 | 53.99 | 52.91 | 122.09 | 136.25 | 15031.31 | 4037 |
| M4 Pro · A | 82.74 | 50.70 | 55.85 | 128.05 | 147.70 | 14682.40 | 3160 |
| M5 Max · F | 284.24 | 114.12 | 342.03 | 214.69 | 214.69 | 2273.08 | 9720 |
| M5 Max · Q | 116.42 | 28.21 | 131.10 | 169.62 | 182.45 | 2667.08 | 4080 |
| M5 Max · L | 104.08 | 34.65 | 139.76 | 169.41 | 183.24 | 3391.35 | 4080 |
| M5 Max · A | 82.73 | 25.33 | 121.03 | 175.50 | 189.64 | 1797.35 | 3160 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 48.529 | 16.697 | 0.232 | 95.594 | 400.392 | 337.915 |
| M4 Pro · Q | 53.020 | 21.731 | 0.532 | 133.673 | 185.239 | 57.597 |
| M4 Pro · L | 48.065 | 17.573 | 0.287 | 111.344 | 108.551 | 54.336 |
| M4 Pro · A | 48.377 | 18.424 | 0.276 | 114.219 | 101.058 | 50.884 |
| M5 Max · F | 49.120 | 23.884 | 0.110 | 130.735 | 309.541 | 114.196 |
| M5 Max · Q | 55.744 | 31.108 | 0.280 | 179.579 | 148.876 | 28.485 |
| M5 Max · L | 48.772 | 23.511 | 0.139 | 162.547 | 128.892 | 34.746 |
| M5 Max · A | 45.468 | 21.547 | 0.140 | 163.313 | 105.514 | 25.469 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q → L | −2.3% (6) | −5.2% (8) | −0.1% (6) | −14.6% (8) | −5.1% (4) | −0.6% (4) | 2 | 1 |
| M4 Pro · L → A | −12.9% (7) | −5.1% (6) | +4.9% (0) | +5.0% (2) | −2.9% (4) | −1.3% (5) | 0 | 0 |
| M4 Pro · F → Q | −56.7% (8) | −71.7% (8) | −18.0% (8) | +12.6% (1) | −56.9% (8) | −10.9% (5) | 5 | 4 |
| M4 Pro · F → L | −59.0% (8) | −75.1% (8) | −18.1% (8) | −9.0% (5) | −58.3% (7) | −28.9% (6) | 6 | 3 |
| M4 Pro · F → A | −61.6% (8) | −77.5% (8) | −14.0% (8) | −0.8% (5) | −57.3% (6) | −4.8% (5) | 5 | 3 |
| M4 Pro · Q → A | −15.5% (6) | −10.0% (7) | +4.9% (0) | −10.5% (7) | −10.0% (5) | −1.4% (5) | 0 | 0 |
| M5 Max · Q → L | −7.9% (6) | +7.5% (1) | −0.1% (7) | −0.2% (4) | +5.3% (1) | +0.4% (3) | 1 | 1 |
| M5 Max · L → A | −13.0% (8) | −12.0% (7) | +3.6% (0) | +1.6% (3) | −13.8% (7) | +0.6% (4) | 0 | 0 |
| M5 Max · F → Q | −58.3% (8) | −65.0% (8) | −21.0% (8) | −15.2% (8) | −58.9% (8) | −1.9% (5) | 5 | 5 |
| M5 Max · F → L | −61.8% (8) | −60.3% (8) | −21.1% (8) | −15.8% (8) | −57.6% (8) | −2.9% (5) | 5 | 5 |
| M5 Max · F → A | −68.2% (8) | −67.5% (8) | −18.2% (8) | −11.7% (8) | −64.5% (8) | −10.0% (6) | 6 | 6 |
| M5 Max · Q → A | −20.5% (7) | −4.3% (6) | +3.5% (0) | +3.2% (1) | −11.2% (7) | +0.7% (4) | 0 | 0 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · Q → L | 4 | 5 | +194.78 | -1397.64 | -2294.83 | -2057.58 | Fail |
| M4 Pro · L → A | 5 | 4 | +1714.55 | -276.88 | -348.91 | -584.70 | Fail |
| M4 Pro · F → Q | 5 | 5 | -12.84 | +2.28 | -827.44 | -862.46 | Fail |
| M4 Pro · F → L | 6 | 6 | +544.30 | -1797.44 | -3122.27 | -2920.04 | Fail |
| M4 Pro · F → A | 5 | 5 | -82.89 | +267.42 | -3471.18 | -3504.74 | Fail |
| M4 Pro · Q → A | 5 | 5 | -82.10 | +316.99 | -2643.74 | -2642.28 | Fail |
| M5 Max · Q → L | 3 | 3 | -3.65 | +12.93 | +724.27 | +749.81 | Fail |
| M5 Max · L → A | 4 | 4 | -80.19 | +115.03 | -1594.00 | -1597.78 | Fail |
| M5 Max · F → Q | 5 | 5 | -2.17 | -8.48 | +394.00 | +441.14 | Fail |
| M5 Max · F → L | 5 | 5 | +30.05 | -43.95 | +1118.27 | +1190.94 | Fail |
| M5 Max · F → A | 6 | 6 | -1728.03 | +90.82 | -475.73 | -406.84 | Fail |
| M5 Max · Q → A | 4 | 3 | -78.07 | +2226.19 | -869.73 | -847.98 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 258 | 3935 | 2954 | 15 | 6 | 13 | 115 | 110 | 115 | Fail |
| M4 Pro · Q | 187 | 391 | 1110 | 9 | 3 | 9 | 63 | 61 | 63 | Pass |
| M4 Pro · L | 1954 | 467 | 1337 | 161 | 133 | 160 | 66 | 61 | 66 | Fail |
| M4 Pro · A | 190 | 427 | 941 | 6 | 1 | 6 | 65 | 60 | 65 | Pass |
| M5 Max · F | 214 | 1497 | 1278 | 8 | 0 | 8 | 123 | 110 | 123 | Fail |
| M5 Max · Q | 93 | 1833 | 825 | 0 | 0 | 0 | 60 | 60 | 60 | Fail |
| M5 Max · L | 94 | 1938 | 828 | 0 | 0 | 0 | 64 | 61 | 64 | Fail |
| M5 Max · A | 92 | 2040 | 749 | 0 | 0 | 0 | 64 | 62 | 64 | Fail |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 6 / 0 / 0 / 4 / 5 | 62 / 48 / 0 / 5 / 0 |
| M4 Pro · Q | 3 / 0 / 0 / 5 / 1 | 61 / 0 / 0 / 2 / 0 |
| M4 Pro · L | 128 / 5 / 6 / 20 / 2 | 61 / 0 / 0 / 5 / 0 |
| M4 Pro · A | 1 / 0 / 0 / 5 / 0 | 60 / 0 / 0 / 5 / 0 |
| M5 Max · F | 0 / 0 / 1 / 6 / 1 | 61 / 49 / 0 / 8 / 5 |
| M5 Max · Q | 0 / 0 / 0 / 0 / 0 | 60 / 0 / 0 / 0 / 0 |
| M5 Max · L | 0 / 0 / 0 / 0 / 0 | 61 / 0 / 0 / 2 / 1 |
| M5 Max · A | 0 / 0 / 0 / 0 / 0 | 61 / 1 / 0 / 2 / 0 |

### Handoffs without new GPU work

Handoffs include ready whole origins and any correctly precomputed fraction. CPU and due times are median per-run P99s for successful handoffs. Command CPU is the CPU submission P99 among requests with GPU work. During pressure the slot-free method may hand off a read-only view when both writable slots are reserved. Under lease counts those deliveries that still met the original deadline. Misses include expired requests in both classes.

| Method | Handoffs | CPU µs | Due µs | Command CPU µs | Miss whole | Miss fraction | Under lease | Stress whole | Stress fraction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q | 5640 | 32.3 | 177.3 | 192.9 | 0 | 9 | 48 | 60 | 3 |
| M4 Pro · L | 5550 | 25.0 | 278.7 | 198.7 | 93 | 68 | 48 | 61 | 5 |
| M4 Pro · A | 6559 | 16.5 | 137.2 | 137.8 | 1 | 5 | 48 | 60 | 5 |
| M5 Max · Q | 5640 | 15.9 | 56.6 | 92.9 | 0 | 0 | 48 | 60 | 0 |
| M5 Max · L | 5640 | 16.2 | 54.0 | 93.5 | 0 | 0 | 48 | 61 | 3 |
| M5 Max · A | 6560 | 14.2 | 59.5 | 97.9 | 0 | 0 | 47 | 61 | 3 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.82 | 30.04 | 50.53 | 30.08 | 53.31 | 0 | 8845 | 11064 |
| M4 Pro · Q | 50.04 | 29.21 | 50.04 | 29.22 | 50.05 | 0 | 8357 | 8459 |
| M4 Pro · L | 50.04 | 29.21 | 50.05 | 29.22 | 50.10 | 0 | 8358 | 8546 |
| M4 Pro · A | 50.03 | 29.20 | 50.03 | 29.21 | 50.05 | 0 | 8357 | 8407 |
| M5 Max · F | 50.68 | 29.87 | 50.67 | 29.90 | 50.75 | 0 | 8808 | 9381 |
| M5 Max · Q | 50.03 | 29.19 | 50.03 | 29.20 | 50.05 | 0 | 8349 | 8375 |
| M5 Max · L | 50.03 | 29.20 | 50.03 | 29.20 | 50.04 | 0 | 8349 | 8376 |
| M5 Max · A | 50.02 | 29.19 | 50.02 | 29.20 | 50.09 | 0 | 8348 | 8388 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M5 Max per-run data](m5/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M5 Max exact stops](m5/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max late requests](m5/late.csv)
