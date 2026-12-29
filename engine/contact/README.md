# Prepare direct input before a delayed callback

**Immediate publication made the correct image available for all 4,448 ordinary contact dates.** At this handoff, the median time between the scheduled packet arrival and an available texture fell from 6.90 ms to 0.024 ms on M5 Max. The median P99 dropped from 8.25 to 1.29 ms. Neither number includes a GPU reader or a display. All six remaining missed requests in this arm were during momentum. Do not count a late callback as a presented frame.

| M5 Max, eight ordinary runs | F, redraw | R, ring | I, immediate | L, latter half |
|---|---:|---:|---:|---:|
| Median CPU ms | 294.32 | 51.40 | 52.96 | 52.63 |
| Median process mJ | 322.37 | 86.17 | 85.50 | 85.81 |
| Median end MiB | 216.00 | 26.28 | 26.28 | 26.30 |
| Median contact handler P99 µs | 1.29 | 1.19 | 21.69 | 18.83 |
| Median arrival to available ms | 7.58 | 6.90 | 0.024 | 6.90 |
| Offers during input | 0 | 0 | 6,368 | 1,935 |
| Offers covering a requested contact | 0 | 0 | 4,448 | 1,923 |
| Missed callbacks or late images, all gestures | 13 | 1 | 9 | 2 |
| Of those, missed during direct contact | 7 | 0 | 3 | 0 |
| Earlier images covering those misses | 0 | 0 | 3 | 0 |
| Requests with neither result by the deadline | 13 | 1 | 6 | 2 |

Every client received the same 796 direct packets per run. There were 240 more packets than requested contact positions. The immediate method processes those events on arrival. The median P99 handler cost rose by 20.5 µs over R. The total number of stores barely changed because the ring only touches newly exposed or altered pixels. Whole-GPU energy fell in just five of the eight matched comparisons of I with F. There is no general energy claim for the device.

## The measured 14, 0, 28 px discontinuity

At [tick 1,534](m5/stalls.csv), receipt 923 requested 1,724 physical pixels. We restored both preceding service offsets and the [original 9.400 ms delay](../ring/README.md). In I the packet entered 1.133 ms before the date and its texture was ready **1.131 ms before the date**. The callback actually ran 9.422 ms after the date. A synchronous consumer of the earlier publication could have used that position. A consumer waiting for the callback missed it. The experiment cannot tell whether a window would have displayed it.

[The extra replay](stalls.py) includes this delay and 21 further 5, 10, 20 and 50 ms interruptions. All three clients missed 46 callbacks. L covered seven of those misses. I covered 16. **In all 30 uncovered cases the input handler itself first ran after the deadline.** A stalled callback blocked the same owner's next input. See `contact_after_deadline` in [the decoded counts](m5/contact.csv). The [two-lane test](../lane/README.md) separates event service from the delayed observer and charges for the final GPU write.

The original pressure trace is different. It leases the dynamic slots as well as delaying callbacks. Out of 4,860 requests, R, I and L each missed 108. I already had 32 usable positions, 16 on an expired callback and 16 when both slots were reserved. L had 24. The earlier handoff remained unavailable for 76 of the 108 in I.

## Repeating the handoff on M4 Pro

The [additional capture](m4/contact.csv) reproduced the early handoff. On I the median contact latency fell from R's 6.912 ms to 0.044 ms, the median run P99 from 8.106 ms to 0.116 ms. The median contact handler P99 increased from 2.75 to 47.02 µs. I covered all 4,448 ordinary contact dates, including [tick 1,584](m4/late.csv) where the observer ran 12.98 ms late. The missed callback stays in the count. In the [added interruption run](m4/stalls.csv) I again recovered 16 of 46 delayed opportunities and the input itself arrived too late on the other 30.

Against F the paired CPU reduction was 73.9%, process energy 61.9% and end footprint 82.5%. The meter recorded lower GPU energy in every pair, with pooled power from 653 to 425 mW. The worst ordinary CPU P99 was 325 µs, above the 300 µs goal. These results stop before the final reader. On M5 Max the whole-device energy signal was weaker. The [separate input test](../lane/README.md) adds the GPU destination and checks that the held image survives until handoff.

## Scope and reproduction

[Contact.h](Contact.h) lets one owner update the page after accepting a direct packet. It never changes the momentum path. Only the same accepted packet at the identical Q16 offset can serve the subsequent callback. New input invalidates the previous offer. L looks at the phase on entry. Offers in a reserved interval are forbidden. A single synchronous reader completes the handoff before the next mutation. Do not pass this mutable texture across threads without retaining a reader lease.

For the tables above, the clock starts at the scheduled delivery. Successful contact dates use the earlier qualifying handler finish or the ordinary texture-ready time. The P99 and median columns are medians of per-run statistics. [The results](m5/contact.csv) retain each missed callback, offer, superseded position, lease conflict and handler cost. The tables below use the original **callback** definitions, including the original packet timestamp in the last table. Those contact times exclude the benefit of an independent handler consumer.

Use `./Metal.command contact audit` to check the Metal images. Use `./Metal.command contact time` for the 48 launches and the three separate delay replays. `python3 -B engine/contact/report.py` verifies the saved data without a window.

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on both M4 Pro and M5 Max. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. F writes a destination on an ordered GPU queue. The CPU paths release a read-only Metal view after synchronous handoff. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client on each Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. One instance denotes an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Storage MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M4 Pro · R | 1 | 12.750 | 801 | 377 | 0.003526 | 0.003934 |
| M4 Pro · I | 1 | 12.750 | 801 | 377 | 0.003526 | 0.003934 |
| M4 Pro · L | 1 | 12.750 | 801 | 377 | 0.003526 | 0.003934 |
| M5 Max · F | 1 | 18.016 | 801 | 0 | 0.002597 | 0.000000 |
| M5 Max · R | 1 | 12.749 | 801 | 377 | 0.003523 | 0.003943 |
| M5 Max · I | 1 | 12.749 | 801 | 377 | 0.003523 | 0.003943 |
| M5 Max · L | 1 | 12.749 | 801 | 377 | 0.003523 | 0.003943 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 364.09 | 906.77 | 45.94 | 148.77 | 148.77 | 653.34 | 9720 |
| M4 Pro · R | 98.12 | 0.00 | 17.78 | 26.01 | 116.22 | 446.56 | 0 |
| M4 Pro · I | 97.42 | 0.00 | 17.96 | 26.03 | 116.24 | 425.11 | 0 |
| M4 Pro · L | 100.28 | 0.00 | 16.72 | 26.03 | 116.24 | 387.71 | 0 |
| M5 Max · F | 294.32 | 209.93 | 322.37 | 216.00 | 217.02 | 671.63 | 9718 |
| M5 Max · R | 51.40 | 0.00 | 86.17 | 26.28 | 164.46 | 634.60 | 0 |
| M5 Max · I | 52.96 | 0.00 | 85.50 | 26.28 | 164.57 | 623.19 | 0 |
| M5 Max · L | 52.63 | 0.00 | 85.81 | 26.30 | 164.55 | 559.58 | 0 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 46.524 | 16.092 | 0.214 | 95.024 | 380.184 | 906.886 |
| M4 Pro · R | 55.592 | 25.294 | 0.154 | 50.290 | 123.246 | 0.154 |
| M4 Pro · I | 56.104 | 25.598 | 0.162 | 50.305 | 123.016 | 0.162 |
| M4 Pro · L | 55.756 | 25.323 | 0.154 | 50.298 | 125.602 | 0.154 |
| M5 Max · F | 52.955 | 24.803 | 0.110 | 126.274 | 320.964 | 210.038 |
| M5 Max · R | 62.487 | 34.416 | 1.011 | 50.563 | 85.680 | 1.011 |
| M5 Max · I | 64.848 | 34.689 | 0.139 | 50.571 | 87.799 | 0.139 |
| M5 Max · L | 67.121 | 35.453 | 0.139 | 50.579 | 88.086 | 0.139 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F → R | −73.3% (8) | −100.0% (8) | −82.5% (8) | −21.9% (8) | −62.5% (8) | −35.2% (8) | 8 | 8 |
| M4 Pro · F → I | −73.9% (8) | −100.0% (8) | −82.5% (8) | −21.9% (8) | −61.9% (8) | −37.6% (8) | 8 | 7 |
| M4 Pro · F → L | −72.8% (8) | −100.0% (8) | −82.5% (8) | −21.9% (8) | −64.4% (8) | −37.2% (8) | 8 | 7 |
| M5 Max · F → R | −82.4% (8) | −100.0% (8) | −87.8% (8) | −24.1% (8) | −72.9% (8) | −0.4% (4) | 4 | 4 |
| M5 Max · F → I | −82.6% (8) | −100.0% (8) | −87.8% (8) | −24.0% (8) | −73.2% (8) | −9.3% (5) | 5 | 4 |
| M5 Max · F → L | −82.5% (8) | −100.0% (8) | −87.8% (8) | −24.0% (8) | −73.4% (8) | −13.8% (6) | 6 | 6 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F → R | 8 | 8 | -204.28 | -222.96 | -206.78 | -206.86 | Pass |
| M4 Pro · F → I | 8 | 8 | -261.12 | -226.24 | -228.23 | -228.13 | Pass |
| M4 Pro · F → L | 8 | 8 | -238.51 | -226.30 | -265.64 | -265.23 | Pass |
| M5 Max · F → R | 4 | 4 | -10.15 | -19.14 | -37.03 | -37.58 | Fail |
| M5 Max · F → I | 5 | 5 | -22.04 | -91.35 | -48.44 | -48.04 | Fail |
| M5 Max · F → L | 6 | 6 | -46.55 | -179.91 | -112.05 | -112.48 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 262 | 5195 | 4903 | 0 | 0 | 0 | 114 | 108 | 114 | Fail |
| M4 Pro · R | 492 | n/a | 265 | 0 | 0 | 0 | 108 | 108 | 108 | Fail |
| M4 Pro · I | 325 | n/a | 251 | 1 | 1 | 1 | 109 | 109 | 109 | Fail |
| M4 Pro · L | 464 | n/a | 249 | 1 | 1 | 1 | 108 | 108 | 108 | Fail |
| M5 Max · F | 212 | 1422 | 2103 | 13 | 2 | 13 | 116 | 109 | 116 | Fail |
| M5 Max · R | 91 | n/a | 1066 | 1 | 0 | 1 | 108 | 108 | 108 | Pass |
| M5 Max · I | 91 | n/a | 1933 | 9 | 7 | 9 | 108 | 108 | 108 | Pass |
| M5 Max · L | 101 | n/a | 1564 | 2 | 2 | 2 | 108 | 108 | 108 | Pass |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 0 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 3 / 3 |
| M4 Pro · R | 0 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |
| M4 Pro · I | 1 / 0 / 0 / 0 / 0 | 61 / 48 / 0 / 0 / 0 |
| M4 Pro · L | 1 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |
| M5 Max · F | 2 / 0 / 0 / 8 / 3 | 61 / 48 / 0 / 6 / 1 |
| M5 Max · R | 0 / 0 / 1 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |
| M5 Max · I | 7 / 0 / 2 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |
| M5 Max · L | 2 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 0 / 0 |

### Read-only handoffs for all positions

CPU and due times are median per-run P99s for successful handoffs. Command CPU is the CPU submission P99 among requests with GPU work. The callback needs an exclusive bank for any position it might patch. The test models a busy bank by leasing the dynamic slots. Under lease counts those deliveries that still met the original deadline. Misses include expired requests in both classes.

| Method | Handoffs | CPU µs | Due µs | Command CPU µs | Miss whole | Miss fraction | Under lease | Stress whole | Stress fraction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · R | 9720 | 224.8 | 265.2 | n/a | 0 | 0 | 0 | 108 | 0 |
| M4 Pro · I | 9719 | 202.6 | 251.0 | n/a | 1 | 0 | 0 | 109 | 0 |
| M4 Pro · L | 9719 | 199.9 | 248.7 | n/a | 1 | 0 | 0 | 108 | 0 |
| M5 Max · R | 9720 | 88.7 | 1066.1 | n/a | 0 | 1 | 0 | 108 | 0 |
| M5 Max · I | 9713 | 86.9 | 1932.7 | n/a | 4 | 5 | 0 | 108 | 0 |
| M5 Max · L | 9718 | 81.1 | 1564.2 | n/a | 0 | 2 | 0 | 108 | 0 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.69 | 29.93 | 50.72 | 29.97 | 52.12 | 0 | 8889 | 12977 |
| M4 Pro · R | 50.13 | 29.35 | 50.13 | 29.33 | 50.24 | 0 | 8370 | 8451 |
| M4 Pro · I | 50.12 | 29.31 | 50.13 | 29.29 | 50.47 | 0 | 8355 | 8407 |
| M4 Pro · L | 50.12 | 29.30 | 50.15 | 29.34 | 50.59 | 0 | 8369 | 8465 |
| M5 Max · F | 50.62 | 29.83 | 50.67 | 29.85 | 51.19 | 0 | 8921 | 9823 |
| M5 Max · R | 50.07 | 29.24 | 50.07 | 29.24 | 50.16 | 0 | 8355 | 9176 |
| M5 Max · I | 50.07 | 29.24 | 50.07 | 29.24 | 50.41 | 0 | 8346 | 9664 |
| M5 Max · L | 50.06 | 29.23 | 50.07 | 29.24 | 51.40 | 0 | 8354 | 9276 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max per-run data](m5/trials.csv) · [M5 Max exact stops](m5/ends.csv) · [M5 Max late requests](m5/late.csv)
