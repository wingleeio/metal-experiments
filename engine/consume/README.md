# Include the final GPU reader before choosing the path

**Use a direct draw when the application already has a render target.** The [single-ring savings](../ring/README.md) apply to producing a read-only texture. In this M5 Max comparison the blit from a ring saved GPU time and end memory but increased process energy and lost two motion changes. Reading the ring with a draw used more CPU, process energy and memory. A private page is an alternative with a modest CPU saving. None of the alternatives demonstrated a whole-GPU power benefit.

| Compared to F | P, private draw | B, ring blit | T, ring draw |
|---|---:|---:|---:|
| CPU time | −7.7% | +4.0% | +9.1% |
| GPU execution | −1.9% | −14.9% | −3.1% |
| Process energy | −1.8% | +8.4% | +15.7% |
| End footprint | +0.3% | −19.2% | +2.9% |
| Pairs with lower GPU energy | 2 of 8 | 3 of 8 | 2 of 8 |
| Ordinary misses per 9,720 | 0 | 3 | 0 |
| Pressure misses per 4,860 | 110 | 117 | 118 |

Relative changes are medians of eight paired changes. The F control missed 0 ordinary and 127 pressure requests. None of the four clients held the worst ordinary GPU P99 below 500 µs. This is a shared device. Measured GPU execution and whole-GPU energy answer different questions.

## Three misses in sequence

The [raw late rows](m5/late.csv) show all three ordinary B misses clustered in block 1. At tick 1,108 the CPU returned in 121 µs from the scheduled date. GPU execution began 16.517 ms after that date. At tick 1,109 the CPU returned within 506 µs but execution began at 8.764 ms. Tick 1,110 found both slots in use and skipped the write. The [momentum reconstruction](m5/sections.csv) found three wrong positions and two missing changes. All four paths delivered all 40 first fractional samples following a long whole-pixel stretch on ordinary input. The original misses and empty slot are included in the tables below.

The [follow-up](../copy/README.md) tests whether the blit needs a CPU-patched intermediate at all.

## How the test differs from a read-only handoff

Each accepted update must populate the same kind of app-owned 1,531 × 961 BGRA8 texture. A single dedicated queue orders writes to it. F uses the ordinary full-page draw. P [paints 3,073 rows](Destination.metal) directly into a private Metal texture, including a guard for filtering. It then uses the same sampler and full-screen triangle. B and T give that triangle or the blit [the exact filtered position](../ring/DMRingPage.h) in a shared viewport bank. B copies all pixels with a Metal blit. T requests one texel per fragment and writes the final render attachment. Both count the CPU work before encoding.

Each ring bank is associated with the command slot that last read it. The [client](Destination.h) records that command on the bank before committing. The next mutation requires a completed or failed prior reader. Validation attempts a premature acquisition and requires it to fail. The [verifier](report.py) checks the memory layout and independently reconstructs every physical wrap for admitted updates. The final bytes of B and T must reproduce the earlier two-bank output for all requested positions. F reproduces the original draw. There is no swapchain or physical display measurement.

```sh
./Metal.command consume audit
./Metal.command consume time
python3 -B engine/consume/report.py
```

[Plan](PLAN.md) · [Portable build](package.py) · [Deadline reconstruction](../../lab/playout/README.md) · [Setup](../../lab/METAL.md)

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on M5 Max. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. The benchmark reuses the same writable destination on an ordered GPU queue. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client on M5 Max, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. One instance denotes an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Storage MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M5 Max · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M5 Max · P | 1 | 18.625 | 801 | 0 | 0.002597 | 0.000000 |
| M5 Max · B | 1 | 23.989 | 801 | 377 | 0.003523 | 0.003943 |
| M5 Max · T | 1 | 23.989 | 801 | 377 | 0.003523 | 0.003943 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M5 Max · F | 237.02 | 94.60 | 313.65 | 215.38 | 215.52 | 720.63 | 9720 |
| M5 Max · P | 198.49 | 79.43 | 302.00 | 216.02 | 216.17 | 798.27 | 9720 |
| M5 Max · B | 262.69 | 69.89 | 343.06 | 174.10 | 174.13 | 770.58 | 9719 |
| M5 Max · T | 272.61 | 81.40 | 366.33 | 221.62 | 221.64 | 849.67 | 9720 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M5 Max · F | 43.705 | 20.763 | 0.110 | 141.063 | 258.146 | 94.709 |
| M5 Max · P | 40.539 | 16.986 | 0.108 | 154.711 | 215.624 | 79.535 |
| M5 Max · B | 58.084 | 32.865 | 0.139 | 63.790 | 292.983 | 70.029 |
| M5 Max · T | 62.236 | 34.469 | 0.139 | 63.860 | 307.747 | 81.543 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M5 Max · F → P | −7.7% (7) | −1.9% (4) | +0.3% (0) | +0.3% (2) | −1.8% (6) | +23.6% (2) | 0 | 0 |
| M5 Max · F → B | +4.0% (3) | −14.9% (6) | −19.2% (8) | −19.2% (8) | +8.4% (1) | +4.1% (3) | 1 | 1 |
| M5 Max · F → T | +9.1% (3) | −3.1% (5) | +2.9% (0) | +2.8% (2) | +15.7% (0) | +18.8% (2) | 0 | 0 |
| M5 Max · P → B | +24.9% (2) | −10.3% (5) | −19.4% (8) | −19.4% (8) | +18.3% (0) | −1.5% (4) | 0 | 0 |
| M5 Max · P → T | +25.3% (1) | +1.0% (4) | +2.6% (0) | +2.5% (3) | +22.2% (0) | +6.4% (2) | 0 | 0 |
| M5 Max · B → T | +15.5% (2) | +18.1% (2) | +27.3% (0) | +27.2% (0) | +8.8% (1) | +5.0% (2) | 0 | 0 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M5 Max · F → P | 2 | 2 | +328.72 | -89.29 | +77.63 | +77.92 | Fail |
| M5 Max · F → B | 3 | 3 | -194.07 | +142.23 | +49.95 | +49.93 | Fail |
| M5 Max · F → T | 2 | 2 | +318.79 | -30.05 | +129.04 | +129.85 | Fail |
| M5 Max · P → B | 4 | 4 | -58.32 | -19.75 | -27.68 | -27.99 | Fail |
| M5 Max · P → T | 2 | 2 | +78.44 | -40.26 | +51.40 | +51.93 | Fail |
| M5 Max · B → T | 2 | 2 | +111.03 | -20.51 | +79.09 | +79.92 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M5 Max · F | 135 | 1578 | 1040 | 0 | 0 | 0 | 127 | 109 | 127 | Fail |
| M5 Max · P | 139 | 1456 | 789 | 0 | 0 | 0 | 110 | 108 | 110 | Fail |
| M5 Max · B | 228 | 2060 | 1129 | 3 | 1 | 3 | 117 | 110 | 117 | Fail |
| M5 Max · T | 223 | 1547 | 932 | 0 | 0 | 0 | 118 | 108 | 118 | Fail |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M5 Max · F | 0 / 0 / 0 / 0 / 0 | 62 / 47 / 0 / 16 / 2 |
| M5 Max · P | 0 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 2 / 0 |
| M5 Max · B | 0 / 1 / 0 / 2 / 0 | 62 / 48 / 0 / 6 / 1 |
| M5 Max · T | 0 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 7 / 3 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M5 Max · F | 50.67 | 29.79 | 50.61 | 29.80 | 50.83 | 0 | 8757 | 9195 |
| M5 Max · P | 50.60 | 29.73 | 50.62 | 29.78 | 51.31 | 0 | 8855 | 9077 |
| M5 Max · B | 50.67 | 29.79 | 50.67 | 29.83 | 52.14 | 0 | 8859 | 9278 |
| M5 Max · T | 50.66 | 29.93 | 50.69 | 29.73 | 50.83 | 0 | 8826 | 9216 |

[Plan](PLAN.md) · [Verifier](report.py) · [M5 Max per-run data](m5/trials.csv) · [M5 Max exact stops](m5/ends.csv) · [M5 Max late requests](m5/late.csv)
