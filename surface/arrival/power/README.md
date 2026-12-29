# Energy with all 1,129 input deliveries

Caching an opaque group saved CPU and GPU time in **all 16 rounds on both Macs**. The reduction in metered GPU power was much smaller on the M5 Max. Both chips passed the [predefined active and total tests](PLAN.md) when switching between clients in balanced short sections. The earlier [uninterrupted experiments](../cost/README.md) failed the total power test. The size and even the sign of the result depend on how the work is scheduled and what else uses the GPU.

The controls are a full subpixel redraw **S** and a cached full-width page with installation on receipt **R**. The motion, requested local images and event sequence match. The new [guarded policy](../phase/README.md) has its own tests. This study measures R. No test here presents a drawable.

| Per Mac, S → R | M4 Pro | M5 Max |
|---|---:|---:|
| CPU time, paired median change | −37.29% | −34.01% |
| GPU execution, paired median change | −31.14% | −37.09% |
| Process energy, paired median change | −33.59% | −36.53% |
| Total GPU energy (J) | 88.72 → 78.35 | 499.30 → 493.65 |
| Pooled GPU power (mW) | 175.76 → 155.20 | 1,003.17 → 992.35 |
| Change, including inactive intervals | −11.69% | −1.08% |
| Rounds with lower GPU energy | 14/16 | 13/16 |
| Completions over 8.33 ms per 38,880 requests | 435 → 341 | 41 → 40 |
| Slowest completion (ms) | 29.12 → 85.52 | 16.73 → 14.84 |
| R installation returned ≥1 ms before sample | 799/800 | 800/800 |

An energy total includes two copies of each method over 16 rounds. The median change in CPU, GPU execution and process energy uses the relative difference within each round. This comparison does not price startup, measure battery drain or separate WindowServer consumption. [M4 Pro totals](m4/totals.csv) · [M5 Max totals](m5/totals.csv)

## Did the power difference survive the controls?

| Within a group, R minus S | M4 Pro | M5 Max |
|---|---:|---:|
| Active groups with lower power | 734/784 | 469/784 |
| Median active difference (mW) | −19.68 | −14.41 |
| S on the outside (mW) | −19.85 | −9.29 |
| R on the outside (mW) | −19.48 | −20.42 |
| No commands (mW) | 0.00 | −5.43 |
| S vs S (mW) | −0.16 | +1.78 |
| R vs R (mW) | −0.05 | +0.02 |
| One-sided randomization probability | 0.00005 | 0.00005 |
| Pooled difference including all intervals (mW) | −20.55 | −10.82 |

Inactive sections matter. On M5 Max, the pooled average for active sections went from 1,015.43 to 996.28 mW. The pooled inactive average moved in the opposite direction, from 962.99 to 979.49 mW. On M4 Pro the equivalent pairs were 197.81 → 165.15 mW and 103.51 → 122.61 mW. The table uses paired medians for the controls. The last line uses every interval weighted by duration. See the [M4 Pro](m4/split.csv) and [M5 Max](m5/split.csv) breakdowns.

## Where the late work accumulated

On the M4 Pro the redraw finished late 435 times and R 341 times, out of 38,880 requested images per method. The largest lateness in each method occurred during the same group of four. R made fewer late completions in 15 of 16 rounds, while its slowest individual completion took **85.52 ms** versus **29.12 ms** for S.

For R, 291 requests first crossed one nominal period between the end of CPU composition work and the start of the GPU command. Another 13 were still in the preceding submission, 19 entered late after that stage, two were in slot acquisition, three in host work, and 13 during GPU execution. This classifies where an already delayed request crossed its limit, without attributing the full time to that stage.

In [group 283](m4/overruns.csv), the r client spent 59.29 ms between returning from request 466 and the start of its GPU command. The following request, 467, was already 15.79 ms late at entry. It took another **68.91 ms** to obtain the designated slot. The final GPU command took **0.125 ms**. Ten of the worst delayed R requests were in this one group. The [next experiment](../admission/README.md) preserves the entry delays of the entire recorded round. It tests dropping expired work and protecting both slots without changing the score for a missed request.

[First stage past deadline on M4 Pro](m4/stages.csv) · [Same breakdown on M5 Max](m5/stages.csv) · [Every late M5 Max sample](m5/overruns.csv) · [Classifier](overruns.py)

On M5 Max, 32 of the 40 late R requests crossed the budget after CPU submission and before the GPU began. Six crossed during GPU work, one at entry and one during host work. This is why a small GPU duration alone cannot certify a deadline.

## How to read the measurements

S draws each requested viewport in Metal and submits that image to the local compositor. R paints one opaque page in Metal and moves it, installing eligible curves at input time. Both process every contact and keep the same nominal movement. Each 14.4 s input stream contains 1,129 deliveries and 1,215 requested compositions. R makes 796 direct changes and 25 curve installations, with 401 other changes from callbacks. S and R both include all local compositor commands. Initialization and one-time painting are outside the timed intervals.

Each Mac ran **4,096 measured intervals**. A group contains four repetitions of one 27-tick segment. The order is S R R S or R S S R. The two copies per method are separate persistent processes. Every segment gets both orders eight times each, randomized across 16 rounds. The two copies provide a same-method control. There are 784 active groups and 240 without commands. The guard interval after draining and the gaps between groups differ from a continuous gesture. [Uninterrupted results](../cost/README.md) are separate.

* The active power effect is the median of the differences within the 784 groups with work. The [test](../../balance/report.py) preserves the assignment counts per segment when randomly reassigning the measured positions 19,999 times. It counts how often a reassignment could have produced at least as many active wins. The one-sided probability uses a plus-one correction. Timing, carryover and other GPU clients can affect these readings.
* The [plan](PLAN.md) requires lower power in both order medians, a probability below 0.01 and three controls whose absolute medians each stay below half the magnitude of the active effect. Passing the overall test also requires lower energy in at least 13 rounds and lower pooled power including every measured interval.
* Pooled power divides summed joules by summed seconds. The difference between pooled averages can have a different sign from the median of the short differences. The GPU energy channel counts other clients. Process energy comes from separate process accounting. These readings cannot be added. No background subtraction, removal of spikes or substitution of process energy for GPU power enters the decision.

## Audit

The saved audit verifies source and input hashes, randomized assignments, event times, reported actions, all measured GPU command intervals and the order of the accounting windows. It checks 4,860 validation images against the two prior sets of device-specific digests. Nominal input and compositor sample dates are scripted. A local completion taking more than 8.33 ms from its request is late in the following comparisons. There is no display feedback.

[M4 Pro raw and derived files](m4) · [M5 Max raw and derived files](m5) · [Test host](host.py) · [Plan](PLAN.md) · [Verifier](report.py)

```sh
python3 -B surface/arrival/power/report.py
python3 -B surface/arrival/power/overruns.py
```

The physical test uses the [build prerequisites](../../../README.md#build-on-a-mac) and GPU energy channel. Run without capture in a fresh directory. `--probe` exercises one round without using it in the results. The strict cross-check for the two recorded configurations uses their prior reference images. On another device, collect a local reference with the [event kit](../cost/README.md) and pass `--reference /path/to/verified-event-results` to the power verifier.

```sh
./build.sh
./surface/tile/build.sh
python3 -B surface/arrival/power/package.py build/power-kit
build/power-kit/Check.command run --probe
cp build/power-kit/KIT.sha256 build/power-kit/run/
python3 -B surface/arrival/power/report.py build/power-kit/run
build/power-kit/Check.command full
cp build/power-kit/KIT.sha256 build/power-kit/full/
python3 -B surface/arrival/power/report.py build/power-kit/full --write
python3 -B surface/arrival/power/report.py build/power-kit/full
```
