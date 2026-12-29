# Smooth the change of speed before the final stop

**The revised rule removes a repeated 0.5 → 9.5 px speed change in the rendered output.** Over six momentum sections the largest change of speed at an ordinary M5 Max deadline fell from 9 to 3 px per tick with client A. On M4 Pro the largest observed change fell from 10 to 4.25. A still missed 17 of 9,720 ordinary requests on that Mac. This remains a research path. See the [follow-up that avoids starting a GPU command for a fractional position](../edges/README.md).

| A relative to a matching redraw F | M4 Pro | M5 Max |
|---|---:|---:|
| CPU time | −67.6% | −70.0% |
| GPU time | −63.8% | −72.5% |
| Process energy | −68.6% | −70.9% |
| End memory | −13.9% | −18.2% |
| Peak memory | −8.9% | −11.3% |
| Whole-GPU power | −62.5% | +23.1% |
| Pairs with lower GPU energy | 6 of 8 | 4 of 8 |
| Ordinary misses, F → A | 17 → 17 | 0 → 0 |

Percentages are medians of eight within-block changes. **Neither GPU passed the power test.** The device was shared. On M4 Pro the meter ranged from 8.58 mW to 12.61 W just for A. On M5 Max both launch orders raised the median power reading for A relative to F. A also exceeded the 500 µs execution P99 target on M5 Max. A smaller total amount of application GPU work did not establish a reduction in overall GPU power.

## What made it to the next deadline

The [observations](confirmed/costs.csv) cover four completed and two interrupted sections of momentum. The [calculation](response.py) starts with the preceding contact velocity, then uses measured position differences, including every zero. The earlier and revised movements come from separate trials with different background activity. For the intended comparison, every image has the full refresh interval to become available. For the observed comparison, a consumer holds the most recent timely result when the newer result is late.

| Ordinary A | Intended peak speed change | Worst observed | Median total variation | Lost changes in momentum | Late first fractions |
|---|---:|---:|---:|---:|---:|
| M4 Pro, previous | 9.00 | 10.00 | 325.42 | 5 | 4 / 40 |
| M4 Pro, revised | 3.00 | 4.25 | 196.30 | 15 | 12 / 40 |
| M5 Max, previous | 9.00 | 9.00 | 325.42 | 0 | 0 / 40 |
| M5 Max, revised | 3.00 | 3.00 | 188.42 | 0 | 0 / 40 |

A lost change means a repeated image on a date where the intended image changed. The revised M4 Pro run lost 15 of 5,256 intended changes in momentum. It still met all 32 scheduled exact stops, as did M5 Max. In the [first-fraction records](confirmed/first.csv), five transitions per run followed gaps of at least one second between fractional requests. All 12 missed M4 Pro cases came at ticks 432, 813 and 1,645. Those CPU handoffs returned in less than 0.52 ms. The GPU started 8.17–11.83 ms after the scheduled request. The timestamps identify the wait without proving what powered down.

[Per run](confirmed/paths.csv) · [Each momentum section](confirmed/sections.csv) · [Measured deadline reconstruction](../../lab/playout/README.md)

## A visible speed change before the last 250 ms

At the first transition the delivered movement was 6, 4, 6, 4 physical pixels. The [older layer images](../finish/handoff/continuous-0-B.images.csv) measured approximately 6, 0.5, 9.5, 0.5. A 4 px input had been allowed to create all 3.5 px of deferred distance at once. The next 6 px input both moved the page and released the entire deferred amount. This is a real defect in the trajectory even on a clock with every sample present.

The [new images](layer/continuous-0-C.images.csv) measured 6, 3, 6, 4. All four transitions changed in the same direction.

| First changed tick | Delivered | Previous output | Revised output |
|---|---|---|---|
| 423 | 6, 4, 6, 4 | 6, 0.5, 9.5, 0.5 | 6, 3, 6, 4 |
| 787 | 5, 4, 5, 4 | 5, 0.5, 8.5, 0.5 | 5, 3, 5, 4 |
| 1,236 | 6, 4, 6, 4 | 6, 0.5, 9.5, 0.5 | 6, 3, 6, 4 |
| 1,623 | 5, 4, 5, 4 | 5, 0.5, 8.5, 0.5 | 5, 3, 5, 4 |

At a regular 120 Hz cadence the [handler](DMCadence.h) keeps one pixel of already received motion available for the next date during eligible fast momentum. This temporarily delays one pixel. A missing next event spends only that pixel, reaching the last received target. At lower speed [the limit](DMEntry.h) constrains the growth of deferred movement. The code lives in [the generated owner](build.py) and does not read the scene ID, request number or future input. New contact supersedes the pending movement. A different refresh rate, irregular input or a reset bypasses the new rule. The [bounded ending](../finish/README.md) is unchanged.

## Tests that changed the implementation

The first [choice](CHOICE.md) improved all four original transitions but worsened total absolute change in velocity on all 128 initial irregular legs. The [narrower rule](RULE.md) requires two consecutive changes at approximately one per refresh on both the event and sample clocks. The final results retain both the initial failures and subsequent trials.

* The [full phase sweep](confirmed/sweep.csv) replayed every integer microsecond offset within a 120 Hz interval. Across 33,336 faster legs, 29,069 had a smaller peak speed change. None had a higher peak. The largest peak over the entire set remained 27 px per tick because some shifted inputs coalesced. Total variation fell 29.0% in aggregate. It still rose on 400 individual legs. Sum of squared changes rose in 233. Mean lag fell from 1.357 to 1.208 px. Counts of stationary dates never increased. The 33,336 irregular legs were unchanged. These are different phases of two fixed inputs, not independent gestures.
* All 66,672 leg endings preserved the last 400 ms and the exact stop. See every [faster phase](confirmed/continuous.csv.gz), [irregular phase](confirmed/mixed.csv.gz) and the [development phases](confirmed/phases.csv). The separate [8,960 interrupted endings](confirmed/sensitivity.csv) showed no new larger last step, larger peak, longer hold, reversal or later exact stop relative to the control. The slowest was 113.83 ms on **both** paths.
* [Core Animation readbacks](layer/changes.csv) on M5 Max covered 20,655 full-size positions. Of 672 changed coordinates, 654 changed the rendered bytes. At 18 the requested change was at most two units of Q16 near an integer and the 8-bit output was identical. Every coordinate in common reproduced exactly the same bytes. The largest measured position error was 0.00351 px. All [48 stop dates](layer/endpoints.csv) were unchanged. Four of 32 interrupted dates were still late. The [separate service test](../anchor/README.md) varies whether input continues during a callback gap.

## Reproduction and controls

F draws from a prepared full-width page. Q prepares read-only views after an extra conversion. L paints those views directly into their final buffer. A additionally prepares at most one known upcoming fraction if the local animation can continue without the app. These are the four [single-paint clients](../lean/README.md) measured again, at identical positions within this trial. Of 1,215 requests, 801 were whole positions and 414 were fractional. Exactly 112 intended positions changed from the older rule. A new draw F is the cost control. Comparing separate studies cannot isolate a change in machine load.

Use `./Metal.command entry audit` for the Metal image check or `./Metal.command entry time` for a fresh [two-stage test](../../lab/METAL.md). The checkout also includes these reproducible checks.

```sh
./engine/entry/test.sh --sanitize
python3 -B engine/entry/motion.py
python3 -B engine/entry/robust.py
python3 -B engine/entry/robust.py --final
python3 -B engine/entry/sweep.py
python3 -B engine/entry/layer.py
python3 -B engine/entry/report.py
python3 -B engine/entry/response.py
```

With the tile build ready, `./engine/entry/application.sh` also compiles the experimental host and checks argument parsing. The app, timing study and [layer test](layer.py) use the same movement headers. The app hands a translated layer to Core Animation. A benchmark returning a prepared Metal texture does not time that layer, the window system or the display. Keep the [live incident](../../surface/INCIDENT.md) in mind.

## Optional preparation during scrolling

Commands and writes are totals. Extra writes count even if unused. An expired offer counts as unused. A prepares only one step. A different input or position invalidates that offer.

| Client | Load | Commands | Extra writes | Used next | Used second | Unused | Total writes |
|---|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q | normal | 3311 | 0 | 0 | 0 | 0 | 3311 |
| M4 Pro · L | normal | 3312 | 0 | 0 | 0 | 0 | 3312 |
| M4 Pro · A | normal | 2392 | 984 | 919 | 0 | 65 | 3376 |
| M4 Pro · Q | stress | 1654 | 0 | 0 | 0 | 0 | 1654 |
| M4 Pro · L | stress | 1656 | 0 | 0 | 0 | 0 | 1656 |
| M4 Pro · A | stress | 1196 | 492 | 460 | 0 | 32 | 1688 |
| M5 Max · Q | normal | 3312 | 0 | 0 | 0 | 0 | 3312 |
| M5 Max · L | normal | 3312 | 0 | 0 | 0 | 0 | 3312 |
| M5 Max · A | normal | 2392 | 984 | 920 | 0 | 64 | 3376 |
| M5 Max · Q | stress | 1656 | 0 | 0 | 0 | 0 | 1656 |
| M5 Max · L | stress | 1656 | 0 | 0 | 0 | 0 | 1656 |
| M5 Max · A | stress | 1196 | 492 | 460 | 0 | 32 | 1688 |

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on each Mac. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. The benchmark reuses the same writable destination on an ordered GPU queue. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client and per Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. Instances counts rectangles for an instanced draw or one for an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Source and extra MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M4 Pro · Q | 1 | 23.578 | 801 | 9 | 0.002597 | 0.004234 |
| M4 Pro · L | 1 | 23.578 | 801 | 9 | 0.002597 | 0.004234 |
| M4 Pro · A | 1 | 29.578 | 801 | 9 | 0.002597 | 0.004234 |
| M5 Max · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M5 Max · Q | 1 | 23.578 | 801 | 9 | 0.002597 | 0.004238 |
| M5 Max · L | 1 | 23.578 | 801 | 9 | 0.002597 | 0.004238 |
| M5 Max · A | 1 | 29.641 | 801 | 9 | 0.002597 | 0.004238 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 549.15 | 116.95 | 39.81 | 148.81 | 148.81 | 7153.67 | 9714 |
| M4 Pro · Q | 132.48 | 40.61 | 36.80 | 122.17 | 166.96 | 11893.32 | 3311 |
| M4 Pro · L | 195.97 | 41.85 | 15.10 | 122.30 | 148.38 | 6094.32 | 3312 |
| M4 Pro · A | 168.42 | 45.58 | 13.27 | 128.23 | 136.64 | 3184.64 | 2392 |
| M5 Max · F | 260.54 | 76.66 | 334.82 | 215.35 | 215.42 | 489.50 | 9720 |
| M5 Max · Q | 99.25 | 21.01 | 112.71 | 170.29 | 184.02 | 1374.44 | 3312 |
| M5 Max · L | 95.29 | 26.36 | 116.83 | 170.12 | 180.09 | 737.46 | 3312 |
| M5 Max · A | 70.67 | 31.76 | 101.53 | 176.14 | 191.98 | 1056.70 | 2392 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 46.828 | 16.265 | 0.233 | 97.555 | 564.247 | 117.191 |
| M4 Pro · Q | 55.064 | 21.905 | 0.463 | 133.298 | 154.566 | 41.063 |
| M4 Pro · L | 47.583 | 17.446 | 0.335 | 116.305 | 213.094 | 42.160 |
| M4 Pro · A | 47.147 | 17.178 | 0.334 | 112.368 | 185.574 | 45.918 |
| M5 Max · F | 47.875 | 22.823 | 0.110 | 130.172 | 283.361 | 76.773 |
| M5 Max · Q | 57.335 | 32.068 | 0.279 | 173.883 | 128.079 | 21.673 |
| M5 Max · L | 48.860 | 24.365 | 0.139 | 161.618 | 117.609 | 26.502 |
| M5 Max · A | 49.918 | 24.577 | 0.139 | 158.493 | 96.328 | 31.899 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q → L | +1.0% (4) | +0.4% (4) | +0.1% (2) | −11.6% (7) | +2.4% (4) | −4.2% (7) | 0 | 0 |
| M4 Pro · L → A | −11.6% (6) | +6.0% (2) | +4.9% (0) | −3.5% (6) | −22.6% (6) | −7.4% (7) | 0 | 0 |
| M4 Pro · F → Q | −64.5% (8) | −66.4% (8) | −17.9% (8) | +11.3% (1) | −60.0% (7) | −31.4% (5) | 5 | 1 |
| M4 Pro · F → L | −65.0% (7) | −64.4% (8) | −17.9% (8) | −1.1% (6) | −60.0% (8) | −60.7% (6) | 5 | 2 |
| M4 Pro · F → A | −67.6% (7) | −63.8% (8) | −13.9% (8) | −8.9% (6) | −68.6% (7) | −62.5% (6) | 5 | 0 |
| M4 Pro · Q → A | +15.2% (4) | +6.4% (2) | +4.9% (0) | −12.5% (8) | −25.1% (8) | −28.1% (8) | 0 | 0 |
| M5 Max · Q → L | +0.0% (4) | +2.0% (3) | −0.1% (7) | −1.9% (7) | +1.9% (3) | −3.7% (6) | 1 | 1 |
| M5 Max · L → A | −22.2% (7) | −0.5% (4) | +3.5% (0) | +6.3% (2) | −16.2% (7) | +0.2% (4) | 0 | 0 |
| M5 Max · F → Q | −64.0% (8) | −72.6% (8) | −20.9% (8) | −14.6% (8) | −65.4% (8) | −0.9% (4) | 4 | 3 |
| M5 Max · F → L | −61.5% (8) | −69.5% (8) | −21.0% (8) | −17.2% (8) | −64.7% (8) | −5.3% (5) | 5 | 5 |
| M5 Max · F → A | −70.0% (8) | −72.5% (8) | −18.2% (8) | −11.3% (8) | −70.9% (8) | +23.1% (4) | 4 | 4 |
| M5 Max · Q → A | −16.6% (8) | −2.9% (5) | +3.4% (0) | +2.2% (2) | −16.8% (7) | −2.1% (6) | 0 | 0 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · Q → L | 7 | 7 | -471.08 | -0.04 | -5799.00 | -5778.40 | Pass |
| M4 Pro · L → A | 7 | 6 | -0.44 | -5635.26 | -2909.68 | -2927.40 | Pass |
| M4 Pro · F → Q | 5 | 5 | -14.38 | +939.39 | +4739.66 | +4798.47 | Fail |
| M4 Pro · F → L | 6 | 6 | -14.98 | -14.15 | -1059.34 | -979.93 | Fail |
| M4 Pro · F → A | 6 | 6 | -15.13 | -14.89 | -3969.02 | -3907.33 | Fail |
| M4 Pro · Q → A | 8 | 8 | -7108.88 | -4597.88 | -8708.68 | -8705.80 | Pass |
| M5 Max · Q → L | 6 | 6 | -155.86 | -32.73 | -636.98 | -641.17 | Fail |
| M5 Max · L → A | 4 | 4 | -1.65 | +50.04 | +319.24 | +320.17 | Fail |
| M5 Max · F → Q | 4 | 4 | +1307.47 | +0.86 | +884.93 | +888.42 | Fail |
| M5 Max · F → L | 5 | 5 | -38.62 | +86.37 | +247.96 | +247.25 | Fail |
| M5 Max · F → A | 4 | 4 | +157.07 | +179.46 | +567.19 | +567.42 | Fail |
| M5 Max · Q → A | 6 | 5 | -105.83 | +187.76 | -317.74 | -321.00 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 345 | 1078 | 1643 | 17 | 6 | 17 | 120 | 110 | 120 | Fail |
| M4 Pro · Q | 188 | 351 | 1183 | 11 | 2 | 11 | 71 | 64 | 71 | Fail |
| M4 Pro · L | 181 | 395 | 1473 | 18 | 0 | 18 | 75 | 65 | 75 | Fail |
| M4 Pro · A | 177 | 363 | 1420 | 17 | 3 | 17 | 69 | 61 | 69 | Fail |
| M5 Max · F | 187 | 1465 | 1046 | 0 | 0 | 0 | 124 | 109 | 124 | Fail |
| M5 Max · Q | 91 | 1791 | 883 | 1 | 0 | 1 | 60 | 60 | 60 | Fail |
| M5 Max · L | 85 | 1875 | 735 | 0 | 0 | 0 | 60 | 60 | 60 | Fail |
| M5 Max · A | 84 | 1506 | 852 | 0 | 0 | 0 | 62 | 62 | 62 | Fail |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 4 / 2 / 1 / 8 / 2 | 62 / 48 / 2 / 7 / 1 |
| M4 Pro · Q | 2 / 0 / 0 / 8 / 1 | 64 / 0 / 1 / 5 / 1 |
| M4 Pro · L | 0 / 0 / 1 / 17 / 0 | 65 / 0 / 0 / 10 / 0 |
| M4 Pro · A | 3 / 0 / 0 / 13 / 1 | 61 / 0 / 0 / 8 / 0 |
| M5 Max · F | 0 / 0 / 0 / 0 / 0 | 61 / 48 / 1 / 14 / 0 |
| M5 Max · Q | 0 / 0 / 0 / 1 / 0 | 60 / 0 / 0 / 0 / 0 |
| M5 Max · L | 0 / 0 / 0 / 0 / 0 | 60 / 0 / 0 / 0 / 0 |
| M5 Max · A | 0 / 0 / 0 / 0 / 0 | 62 / 0 / 0 / 0 / 0 |

### Handoffs without new GPU work

Handoffs include ready whole origins and any correctly precomputed fraction. CPU and due times are median per-run P99s for successful handoffs. Command CPU is the CPU submission P99 among requests with GPU work. During pressure the slot-free method may hand off a read-only view when both writable slots are reserved. Under lease counts those deliveries that still met the original deadline. Misses include expired requests in both classes.

| Method | Handoffs | CPU µs | Due µs | Command CPU µs | Miss whole | Miss fraction | Under lease | Stress whole | Stress fraction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q | 6407 | 19.4 | 164.0 | 173.9 | 1 | 10 | 48 | 62 | 9 |
| M4 Pro · L | 6408 | 29.4 | 237.5 | 222.2 | 0 | 18 | 47 | 65 | 10 |
| M4 Pro · A | 7325 | 27.7 | 275.6 | 263.5 | 2 | 15 | 48 | 61 | 8 |
| M5 Max · Q | 6408 | 15.2 | 153.2 | 93.7 | 0 | 1 | 48 | 60 | 0 |
| M5 Max · L | 6408 | 16.0 | 72.1 | 89.6 | 0 | 0 | 48 | 60 | 0 |
| M5 Max · A | 7328 | 14.4 | 80.1 | 97.0 | 0 | 0 | 47 | 62 | 0 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.80 | 30.00 | 50.64 | 29.91 | 50.95 | 0 | 8986 | 9858 |
| M4 Pro · Q | 50.04 | 29.21 | 50.04 | 29.22 | 50.11 | 0 | 8358 | 8447 |
| M4 Pro · L | 50.04 | 29.20 | 50.05 | 29.23 | 50.09 | 0 | 8358 | 8522 |
| M4 Pro · A | 50.04 | 29.21 | 50.03 | 29.24 | 50.12 | 0 | 8358 | 8528 |
| M5 Max · F | 50.66 | 29.88 | 50.63 | 29.83 | 50.74 | 0 | 8687 | 9368 |
| M5 Max · Q | 50.03 | 29.19 | 50.03 | 29.20 | 50.06 | 0 | 8348 | 8428 |
| M5 Max · L | 50.03 | 29.20 | 50.03 | 29.20 | 50.05 | 0 | 8348 | 8380 |
| M5 Max · A | 50.02 | 29.20 | 50.02 | 29.20 | 50.03 | 0 | 8348 | 8381 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M5 Max per-run data](m5/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M5 Max exact stops](m5/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max late requests](m5/late.csv)
