# What the guarded handoff actually saved

**CPU time, GPU execution and process energy fell in every matched round on both Macs. Whole-GPU power failed the overall check on both.** Against the same requested positions, M4 Pro used 37.66% less CPU time and 26.67% less GPU time. M5 Max used 34.30% less CPU and 33.17% less GPU time. M4 Pro pooled power was 4.11% lower but only 12 of the required 13 rounds had lower energy. On M5 Max, total GPU energy **rose 50.29 J**. Power went up by 101.80 mW.

The [previous R measurements](../power/README.md) passed both overall power checks. Different background loads rule out treating two separate comparisons against redraw as a controlled estimate of how G changed R's power. The [four-pair head-to-head comparison](../admission/README.md) was too small for that claim.

**The largest M4 Pro delay got worse.** The guarded path finished 400 images late versus 510 for redraw. Its worst request took 75.22 ms versus 61.48 ms. Of those 400 late G requests, 299 passed a refresh period after the host had finished and before the GPU started. On M5 Max late completions fell from 34 to 6 and the worst duration fell to 11.65 ms. Neither the short-segment result nor the [uninterrupted replays](../continuous/README.md) measure the displayed frame.

## Compare the exact handoff with a redraw

S is a subpixel Dream draw of every requested image followed by local composition. G paints the full-width opaque page once with Metal. It applies contacts immediately and gives a layer a short movement made from events already received. The [G policy](../phase/README.md) covers a two-pixel step after a stall. It has 796 direct changes, 397 callbacks, 25 new installations on receipt and one more on a later callback during this uninterrupted script. Both clients process 1,129 deliveries and request the same 1,215 positions. All 4,860 preflight images on each machine were compared with [prior matching images](../cost/README.md).

The first three rows are **paired median changes**, with the number of rounds using less in parentheses. Device energy, late completions and waits are totals. The energy and time denominators include the measured idle sections. A late completion is a local image more than one 120 Hz interval from its scheduled request. The test charges all images and any waiting. It measures no physical presentation. A different [admission test](../admission/README.md) trades waiting for skipping a request.

| Redraw → guarded | M4 Pro | M5 Max |
|---|---:|---:|
| CPU time | −37.66% (16/16) | −34.30% (16/16) |
| GPU execution | −26.67% (16/16) | −33.17% (16/16) |
| Process energy | −36.39% (16/16) | −36.84% (16/16) |
| Total GPU energy in J | 1853.66 → 1778.41 | 860.93 → 911.22 |
| Whole GPU power in mW | 3672.99 → 3521.99 | 1731.84 → 1833.64 |
| Pooled change | −4.11% | +5.88% |
| Rounds with lower GPU energy | 12/16 | 8/16 |
| Over 8.33 ms per 38,880 | 510 → 400 | 34 → 6 |
| Worst completion in ms | 61.48 → 75.22 | 16.40 → 11.65 |
| Waits | 58 → 38 | 0 → 0 |
| On-input installation ≥1 ms early | 794/800 | 800/800 |
| Power decision, active then overall | Pass / Fail | Pass / Fail |

The measurement includes the local Metal compositor. A whole-GPU reading covers other clients, too. The process counter overlaps it. Startup, the one-time paint and WindowServer delivery are outside scope. This short-section design measures neither total battery drain nor the footprint of one renderer in isolation. For peak and end memory of an app-owned destination see [the component](../../../engine/README.md).

## Check the sign of the power change

Use 64 groups per round, repeated for 16 rounds. A group contains four copies of one 27-date piece, ordered S G G S or G S S G. Two independent clients implement each method. The orders balance eight to eight per piece. Every study retains all 4,096 sampled intervals. That leaves 784 active groups and 240 without a command. Summing joules over all intervals and dividing by elapsed seconds gives the pooled value. Most comparisons below are medians within a group. A busy interval can change one measure more than the other. Power entries use mW.

| Guarded minus redraw, except paired rows | M4 Pro | M5 Max |
|---|---:|---:|
| Groups with lower active power | 702/784 | 467/784 |
| Median active difference | −21.41 | −14.71 |
| Redraw at the edges | −21.71 | −16.96 |
| Guarded at the edges | −21.18 | −14.05 |
| No commands | +0.00 | +0.49 |
| Redraw vs itself | +0.11 | −1.47 |
| Guarded vs itself | −0.09 | −4.02 |
| One-sided randomization p | 0.00005 | 0.00005 |
| Pooled active power | 3646.39 → 3476.67 | 1714.92 → 1845.41 |
| Pooled inactive power | 3760.13 → 3670.62 | 1787.25 → 1795.08 |
| All intervals, pooled change | −151.00 | +101.80 |

The [decision rule](PLAN.md) requires both order medians below zero, a one-sided randomization probability below 0.01, and the absolute medians of the three controls below half the active effect. The overall check also requires less energy in 13 or more rounds and less pooled power across all measurements. The randomization check reshuffles the balanced orders 19,999 times with a plus-one correction. This is the same rule as the [prior study](../power/README.md). Separate [continuous tests](../cost/README.md) use longer intervals and a different motion policy. A pass here is specific to this schedule.

## Account for every late request

Count where one period elapsed. Previous means still handling the preceding attempt. Entry, slot and host refer to reaching the current attempt, acquiring its resources and returning from submission. Start means the first GPU command started late. Producer, gap and compositor refer respectively to the viewport draw, the interval between GPU commands, and completing the local compositor. There is no separate viewport producer for G. This identifies a measured interval. Several delays can contribute to a single overrun.

| Method | Late | Previous | Entry | Slot | Host | Start | Producer | Gap | Compositor |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · Redraw | 510 | 35 | 29 | 4 | 2 | 127 | 14 | 293 | 6 |
| M4 Pro · Guarded | 400 | 44 | 25 | 5 | 11 | 299 | 0 | 0 | 16 |
| M5 Max · Redraw | 34 | 0 | 0 | 0 | 0 | 12 | 0 | 14 | 8 |
| M5 Max · Guarded | 6 | 0 | 0 | 0 | 1 | 5 | 0 | 0 | 0 |

[M4 Pro events](m4/overruns.csv) · [M5 Max events](m5/overruns.csv) · [M4 Pro rounds](m4/totals.csv) · [M5 Max rounds](m5/totals.csv) · [Device splits on M4 Pro](m4/split.csv) · [M5 Max](m5/split.csv)

## Reproduce the checks

The [portable builder](package.py) starts with the prior comparison. It uses the same client identifiers to keep the assignment logic and meter unchanged. **R and r inside this directory's logs are the two copies of G.** S and s are the two controls. The auditor compares generated layer and timing headers byte for byte with G, verifies all action markers, and checks that the offsets are unchanged. The assignment seed is 61370419. There is no substitution of R measurements.

Use the following commands in a full checkout to audit the archived data and regenerate the late classifications in memory.

```sh
python3 -B surface/arrival/guarded/report.py
python3 -B surface/arrival/power/overruns.py --guarded
```

Use the [build prerequisites](../../../README.md#build-on-a-mac) for a new experiment. Work without screen capture. Use a new output name each time. The one-round probe is outside the final analysis. On another configuration first collect a [full event reference](../cost/README.md#audit-on-another-mac) for that chip and OS, then pass `--reference /path/to/verified-event-results` to each verifier. The kit itself needs no window.

```sh
./build.sh
./surface/tile/build.sh
python3 -B surface/arrival/guarded/package.py build/Guard
build/Guard/Check.command sample --probe
cp build/Guard/KIT.sha256 build/Guard/sample/
python3 -B surface/arrival/guarded/report.py build/Guard/sample
build/Guard/Check.command measure
cp build/Guard/KIT.sha256 build/Guard/measure/
python3 -B surface/arrival/guarded/report.py build/Guard/measure --write
python3 -B surface/arrival/power/overruns.py --guarded build/Guard/measure --write
python3 -B surface/arrival/guarded/report.py build/Guard/measure
python3 -B surface/arrival/power/overruns.py --guarded build/Guard/measure
```
