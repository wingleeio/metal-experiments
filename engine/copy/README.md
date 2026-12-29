# Pay for the destination with one GPU command

**The compact dictionary used less CPU time, process energy and memory than a full-page draw on both chips. GPU execution went in opposite directions.** On M5 Max the dictionary saved 14.6% in GPU time by the median paired comparison and passed the whole-device power check. It missed 10 of 9,720 ordinary dates and 168 of 4,860 under pressure. The ordinary rate is 0.103%. It fails a strict target below 0.1%. The direct compute path had the fewest misses but cost more median paired GPU time.

On M4 Pro, K cut paired CPU 23.3%, process energy 28.0% and peak footprint 36.7%. GPU time increased 12.2%. Measured GPU energy was lower in only five of eight pairs. K missed three of 9,720 ordinary dates against four for F, and lost one momentum change against two. All 32 exact stops per method were timely. The worst K GPU P99 reached 7.83 ms. This is a CPU and space tradeoff on this Mac.

| M5 Max against redraw F | Compute C | Copy or compute H | Dictionary K |
|---|---:|---:|---:|
| Process CPU | −21.9% | −18.0% | −24.1% |
| GPU execution | +5.4% | −6.4% | −14.6% |
| Process energy | −22.2% | −13.7% | −23.5% |
| End footprint | −25.6% | −25.5% | −33.8% |
| Peak footprint | −24.8% | −25.3% | −33.8% |
| Whole-GPU power | +3.4% | −4.4% | −2.5% |
| Pairs with lower whole-GPU energy | 3 of 8 | 7 of 8 | 7 of 8 |
| Ordinary misses | 2 | 7 | 10 |
| Lost ordinary momentum changes | 1 | 4 | 6 |
| Pressure misses | 115 | 151 | 168 |

On M5 Max the control missed ten ordinary requests and 136 under pressure. It lost seven ordinary momentum changes. All 32 ordinary exact stops per method were timely. A good final event can conceal a bad approach to rest. All five [long-idle restarts](m5/first.csv) in each run were on time on every path.

There were **48** transitions from an integer request to a fractional request per run. They include short intervening integer runs that the restart count excludes. The [transition log](m5/starts.csv) covers all 2,304 cases with the prior integer run length, handler time, GPU time, completion delay and any skip.

| M5 Max | Late among 384 ordinary | Late among 192 under pressure | Median CPU µs, ordinary | Median GPU µs, ordinary |
|---|---:|---:|---:|---:|
| F | 1 | 1 | 75.4 | 61.4 |
| C | 0 | 0 | 53.0 | 52.9 |
| H | 0 | 2 | 51.3 | 52.6 |
| K | 1 | 2 | 49.2 | 45.6 |

On the [M4 Pro transitions](m4/starts.csv), K met all 384 ordinary and 192 interrupted transitions. Its ordinary median CPU and GPU times were 93.9 and 78.4 µs. All four methods met all 40 ordinary [long-idle restarts](m4/first.csv). The [three late requests for K](m4/late.csv) all entered the handler at least 5.98 ms into the 8.33 ms budget. Two GPU writes then took over 4 ms each. The third took 80 µs, with 14 µs left at GPU start.

At tick 78 on M5 Max in ordinary block 8, K completed at 8.396 ms after its date. Entry already took 4.767 ms of the budget. The GPU ran for 46 µs. The missed transition follows a single integer request. H's two pressure misses include a refusal before encoding.

Percentages are medians of eight within-block changes. Whole-GPU power is particularly sensitive to the background. Pooled power fell from 469 mW with F to 389 mW with K. The paired median change was only −2.5%. The [earlier dictionary comparison](../../surface/arrival/dispatch/README.md) on the same chip showed a GPU time increase under a different workload and background. The new savings describe this run. There was no M4 Pro confirmation with this movement.

## One five-request interruption on M5 Max

In block five of K, [requests 914, 916 and 917](m5/late.csv) first ran on the GPU 11.685, 14.611 and 18.151 ms after their dates. The CPU had returned by 5.005, 2.437 and 6.452 ms. Request 915 finished in time. Both command slots remained in use for requests 918 and 919. At the deadline reader, [the fifth momentum section](m5/sections.csv) changed 110 times instead of 113 and used the wrong position on five dates. The exact ending still met its date. A shorter shader cannot by itself fix the preceding wait in the queue.

## Which operation to use on M5 Max

[C and H](DMTransfer.h) share a private uncompressed 1,531 × 3,073 paint and the same Dream compute writes on fractions. H switches to a hardware copy for a whole offset. It made 4,128 single-rectangle and 2,280 two-rectangle copies across the eight ordinary runs. Every validated C/H output was identical. Median per-run whole-position GPU durations were 52.9 µs for C and 57.0 µs for H. H used more process energy than C in every pair. Prefer C over H for the combined process cost and timing in this comparison. The [transfer breakdown](m5/transfers.csv) retains the fractional and whole timings independently.

[K](Target.h) reads the compiled geometry dictionary and R8 coverage with [pageDecode](../../surface/arrival/dispatch/write.metal). Its 858,880 bytes cover that source, excluding the destination, process and driver costs. K reached 142.70 MiB end footprint. The other compute paths used just over 160 MiB and F used 215.63 MiB. The final destination must accept shader writes on the compute routes. All use the same ordering, deadlines, output orientation and two-slot bound. Repeating the experiment requires a real GPU. `./Metal.command copy time` runs the full protocol and `python3 -B engine/copy/report.py` verifies the saved series.

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on both M4 Pro and M5 Max. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. The benchmark reuses the same writable destination on an ordered GPU queue. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client on each Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. One instance denotes an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Storage MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M4 Pro · C | 1 | 18.375 | 801 | 9 | 0.002597 | 0.004234 |
| M4 Pro · H | 1 | 18.375 | 801 | 9 | 0.002597 | 0.004234 |
| M4 Pro · K | 1 | 0.819 | 801 | 377 | 0.001912 | 0.001789 |
| M5 Max · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M5 Max · C | 1 | 18.625 | 801 | 9 | 0.002597 | 0.004238 |
| M5 Max · H | 1 | 18.625 | 801 | 9 | 0.002597 | 0.004238 |
| M5 Max · K | 1 | 0.819 | 801 | 377 | 0.001911 | 0.001790 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 616.63 | 1105.19 | 51.01 | 148.88 | 148.88 | 630.97 | 9718 |
| M4 Pro · C | 497.03 | 1391.29 | 37.28 | 112.01 | 112.03 | 630.71 | 9718 |
| M4 Pro · H | 523.37 | 1282.95 | 43.33 | 120.16 | 120.22 | 619.16 | 9720 |
| M4 Pro · K | 481.92 | 1307.12 | 36.26 | 94.31 | 94.31 | 625.75 | 9720 |
| M5 Max · F | 286.10 | 121.59 | 335.91 | 215.63 | 215.63 | 468.62 | 9720 |
| M5 Max · C | 232.19 | 138.44 | 256.04 | 160.42 | 162.87 | 508.60 | 9720 |
| M5 Max · H | 223.84 | 127.39 | 295.39 | 160.73 | 161.20 | 422.34 | 9720 |
| M5 Max · K | 223.33 | 110.84 | 260.53 | 142.70 | 142.85 | 389.12 | 9718 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 48.162 | 15.823 | 0.218 | 95.438 | 632.958 | 1106.844 |
| M4 Pro · C | 46.774 | 14.764 | 0.213 | 106.305 | 511.526 | 1392.584 |
| M4 Pro · H | 46.955 | 14.582 | 0.166 | 106.313 | 537.741 | 1283.052 |
| M4 Pro · K | 43.918 | 12.075 | 0.000 | 7.016 | 493.988 | 1307.121 |
| M5 Max · F | 45.663 | 21.294 | 0.110 | 127.524 | 308.296 | 121.700 |
| M5 Max · C | 45.743 | 20.341 | 0.109 | 154.735 | 254.126 | 138.546 |
| M5 Max · H | 43.736 | 19.892 | 0.110 | 154.719 | 244.548 | 127.940 |
| M5 Max · K | 37.564 | 14.532 | 0.000 | 7.172 | 237.137 | 110.844 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F → C | −22.9% (8) | +21.0% (1) | −24.8% (8) | −24.8% (8) | −27.6% (8) | +0.6% (3) | 1 | 0 |
| M4 Pro · F → H | −16.4% (8) | +10.5% (1) | −19.3% (8) | −19.3% (8) | −19.8% (7) | −1.6% (6) | 1 | 0 |
| M4 Pro · F → K | −23.3% (8) | +12.2% (2) | −36.7% (8) | −36.7% (8) | −28.0% (8) | −0.5% (5) | 2 | 2 |
| M4 Pro · C → H | +5.0% (1) | −2.1% (6) | +7.3% (0) | +7.2% (3) | +14.2% (0) | −2.4% (6) | 0 | 0 |
| M4 Pro · H → K | −7.1% (7) | −4.7% (6) | −21.5% (8) | −21.5% (8) | −13.0% (8) | +1.1% (3) | 2 | 1 |
| M5 Max · F → C | −21.9% (8) | +5.4% (4) | −25.6% (8) | −24.8% (8) | −22.2% (8) | +3.4% (3) | 1 | 1 |
| M5 Max · F → H | −18.0% (8) | −6.4% (5) | −25.5% (8) | −25.3% (8) | −13.7% (6) | −4.4% (7) | 4 | 4 |
| M5 Max · F → K | −24.1% (7) | −14.6% (6) | −33.8% (8) | −33.8% (8) | −23.5% (8) | −2.5% (7) | 5 | 3 |
| M5 Max · C → H | +3.8% (2) | +3.3% (4) | +0.2% (0) | −1.2% (4) | +12.0% (0) | −5.2% (7) | 0 | 0 |
| M5 Max · H → K | +0.8% (4) | −15.3% (6) | −11.3% (8) | −11.3% (8) | −11.9% (7) | +0.0% (4) | 1 | 1 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F → C | 3 | 3 | +10.83 | -0.91 | -0.26 | -0.30 | Fail |
| M4 Pro · F → H | 6 | 6 | -13.92 | -10.07 | -11.81 | -11.83 | Fail |
| M4 Pro · F → K | 5 | 5 | -3.24 | -2.32 | -5.22 | -5.17 | Fail |
| M4 Pro · C → H | 6 | 6 | -17.39 | -14.96 | -11.55 | -11.53 | Fail |
| M4 Pro · H → K | 3 | 3 | -0.29 | +13.55 | +6.60 | +6.66 | Fail |
| M5 Max · F → C | 3 | 3 | -0.67 | +49.16 | +39.98 | +40.88 | Fail |
| M5 Max · F → H | 7 | 7 | -14.25 | -28.48 | -46.28 | -46.23 | Pass |
| M5 Max · F → K | 7 | 6 | -25.44 | -9.60 | -79.50 | -79.56 | Pass |
| M5 Max · C → H | 7 | 6 | -68.90 | -15.71 | -86.25 | -87.10 | Pass |
| M5 Max · H → K | 4 | 3 | +0.04 | +0.99 | -33.23 | -33.33 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 347 | 5270 | 4981 | 4 | 2 | 4 | 114 | 108 | 114 | Fail |
| M4 Pro · C | 256 | 7836 | 5163 | 14 | 2 | 13 | 136 | 108 | 136 | Fail |
| M4 Pro · H | 272 | 7872 | 5055 | 7 | 0 | 6 | 121 | 108 | 121 | Fail |
| M4 Pro · K | 229 | 7825 | 5705 | 3 | 0 | 3 | 117 | 108 | 117 | Fail |
| M5 Max · F | 471 | 1099 | 1544 | 10 | 0 | 10 | 136 | 114 | 136 | Fail |
| M5 Max · C | 310 | 2256 | 2103 | 2 | 0 | 2 | 115 | 108 | 115 | Fail |
| M5 Max · H | 353 | 1616 | 938 | 7 | 0 | 7 | 151 | 120 | 151 | Fail |
| M5 Max · K | 371 | 1548 | 1393 | 10 | 2 | 10 | 168 | 118 | 168 | Fail |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 2 / 0 / 0 / 0 / 2 | 60 / 48 / 0 / 4 / 2 |
| M4 Pro · C | 0 / 2 / 2 / 2 / 8 | 60 / 48 / 0 / 3 / 25 |
| M4 Pro · H | 0 / 0 / 0 / 0 / 7 | 60 / 48 / 0 / 3 / 10 |
| M4 Pro · K | 0 / 0 / 0 / 0 / 3 | 60 / 48 / 0 / 3 / 6 |
| M5 Max · F | 0 / 0 / 0 / 8 / 2 | 66 / 48 / 1 / 21 / 0 |
| M5 Max · C | 0 / 0 / 0 / 2 / 0 | 60 / 48 / 0 / 7 / 0 |
| M5 Max · H | 0 / 0 / 0 / 5 / 2 | 71 / 49 / 0 / 29 / 2 |
| M5 Max · K | 0 / 2 / 0 / 7 / 1 | 69 / 49 / 0 / 48 / 2 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.98 | 30.02 | 50.99 | 30.04 | 54.52 | 0 | 8989 | 13203 |
| M4 Pro · C | 50.55 | 29.97 | 50.90 | 30.02 | 52.31 | 0 | 8987 | 13477 |
| M4 Pro · H | 50.86 | 30.04 | 50.98 | 30.17 | 56.79 | 0 | 9039 | 13284 |
| M4 Pro · K | 50.75 | 29.96 | 50.81 | 29.90 | 50.93 | 0 | 8954 | 13349 |
| M5 Max · F | 50.67 | 29.82 | 50.67 | 29.93 | 51.81 | 0 | 8931 | 9286 |
| M5 Max · C | 50.65 | 29.81 | 50.61 | 29.82 | 51.46 | 0 | 8790 | 10245 |
| M5 Max · H | 50.68 | 29.80 | 50.65 | 29.79 | 50.96 | 0 | 8923 | 9226 |
| M5 Max · K | 50.60 | 29.80 | 50.64 | 29.81 | 51.13 | 0 | 8899 | 9597 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max per-run data](m5/trials.csv) · [M5 Max exact stops](m5/ends.csv) · [M5 Max late requests](m5/late.csv)
