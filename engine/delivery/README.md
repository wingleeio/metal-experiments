# Input scheduling and Metal output in one replay

**Adaptive input consistently improved contact response. The compact GPU writer failed the full comparison on both Macs.** F → D reduced median time to a completed contact image from 7.82 to 0.81 ms on M4 Pro and from 7.50 to 0.59 ms in a lighter M5 Max repeat. In all three series, D used at least 19% less CPU, 19% less process energy and 31% less peak memory by median paired change. GPU time went up on the M4 Pro and in the repeat. No series passed the device power or P99 tests.

The independent input clock is worth keeping. On M4 Pro, M used the full-page GPU path and delivered 0.91 ms median contact readiness. It held zero momentum changes in both schedules. D reduced the median by another 0.095 ms but lost three changes in each schedule. On the first M5 Max comparison, M lost 29 ordinary changes and D lost none. There is no single winning GPU writer here. See [shared Metal destinations](../mapped/README.md) for an alternative under the same input policy.

This comparison charges both the scheduler and the final GPU image. It keeps the [movement](../entry/RULE.md), [timing rule](../merge/DMRate.h), three output leases, two command slots and the local observer constant. The source and encoder change together. The tests use an app-owned BGRA8 destination at 1,531 × 961 physical pixels. All four methods run on the same independent producer. Only the two adaptive methods group closely spaced direct packets.

| Method | Final write | Start of direct-contact work |
|---|---|---|
| F | Sample full static surface | Scheduled date |
| M | Same as F | On input with adaptive cutoff |
| K | Dream compute from a compact dictionary | Scheduled date |
| D | Same as K | On input with adaptive cutoff |

Compare F → D for the primary decision, F → M and K → D to isolate scheduling, and F → K and M → D to isolate the source and encoder. The dictionary saves an intermediate full-size source but requires a shader-writable output. The sampler requires a render attachment. For a cached layer that can move without either application write, see [composition](../composed/README.md).

## Hardware results

The F → D decision is fixed in the [comparison plan](PLAN.md). Read the conservative power and tail timing checks separately from median resource use.

| Chip | Cost | Contact | Motion | Power | Targets | All |
|---|---|---|---|---|---|---|
| M4 Pro | Fail | Pass | Fail | Fail | Fail | Fail |
| M5 Max | Pass | Pass | Pass | Fail | Fail | Fail |
| M5 repeat | Fail | Pass | Fail | Fail | Fail | Fail |

### Ordinary work

Medians of eight fresh processes per method except pooled device power and total writes. CPU and GPU time cover the full replay after warm-up. Peak memory includes setup. A requested position can generate several writes if a later packet supersedes the first.

| Method | CPU ms | GPU ms | Process mJ | Peak MiB | End MiB | GPU mW | Writes |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 677.5 | 876.0 | 52.3 | 161.0 | 160.9 | 606.2 | 9,719 |
| M4 Pro · M | 676.3 | 985.1 | 51.4 | 161.0 | 161.0 | 617.2 | 9,737 |
| M4 Pro · K | 510.0 | 1490.7 | 40.1 | 106.5 | 106.3 | 611.4 | 9,719 |
| M4 Pro · D | 503.5 | 1340.3 | 40.3 | 106.5 | 106.3 | 600.2 | 9,736 |
| M5 Max · F | 146.5 | 49.8 | 284.5 | 227.6 | 227.5 | 20086.8 | 9,717 |
| M5 Max · M | 146.7 | 66.2 | 297.5 | 227.6 | 227.5 | 17828.8 | 9,742 |
| M5 Max · K | 124.6 | 46.1 | 220.8 | 154.7 | 154.7 | 17227.2 | 9,720 |
| M5 Max · D | 112.8 | 42.9 | 225.5 | 155.0 | 154.7 | 19247.0 | 9,739 |
| M5 repeat · F | 248.5 | 74.9 | 394.3 | 227.9 | 227.6 | 652.6 | 9,720 |
| M5 repeat · M | 264.3 | 109.6 | 409.9 | 227.7 | 227.6 | 437.3 | 9,735 |
| M5 repeat · K | 212.7 | 56.2 | 300.9 | 154.8 | 154.7 | 478.5 | 9,720 |
| M5 repeat · D | 184.0 | 117.2 | 260.3 | 154.8 | 154.7 | 554.8 | 9,738 |

### Matched changes

Each cell gives the median percent change within a block and the number of lower values in eight blocks. A smaller total command count alone does not demonstrate lower GPU energy. The raw counter comparisons use the same intervals for both readings.

| Pair | CPU | GPU | Process mJ | Peak MiB | End MiB | GPU mW | Contact ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F → D | −24.8% (8) | +107.7% (0) | −22.9% (8) | −33.8% (8) | −33.9% (8) | −3.9% (5) | −89.5% (8) |
| M4 Pro · F → M | +0.6% (4) | +14.7% (4) | −0.8% (5) | +0.049% (2) | +0.049% (2) | +0.4% (4) | −88.4% (8) |
| M4 Pro · K → D | −3.4% (6) | −10.5% (5) | +0.027% (4) | +0.1% (2) | +0.1% (2) | −0.7% (6) | −89.6% (8) |
| M4 Pro · F → K | −23.4% (8) | +112.8% (1) | −23.4% (8) | −33.8% (8) | −33.9% (8) | −0.1% (4) | +0.8% (1) |
| M4 Pro · M → D | −25.2% (8) | +33.9% (0) | −20.9% (8) | −34.0% (8) | −34.0% (8) | −4.8% (6) | −10.4% (8) |
| M5 Max · F → D | −20.4% (7) | −15.8% (5) | −20.0% (8) | −32.0% (8) | −32.0% (8) | +1.7% (1) | −98.5% (8) |
| M5 Max · F → M | −0.5% (4) | +43.6% (1) | +2.5% (3) | +0.024% (4) | −0.000% (4) | +1.1% (3) | −93.7% (8) |
| M5 Max · K → D | −8.1% (6) | −7.0% (4) | −1.3% (4) | −0.015% (4) | +0.000% (3) | +0.2% (4) | −98.5% (8) |
| M5 Max · F → K | −13.5% (7) | −2.1% (4) | −22.3% (8) | −32.0% (8) | −32.0% (8) | +1.6% (3) | −3.2% (7) |
| M5 Max · M → D | −20.1% (8) | −40.3% (5) | −22.2% (8) | −32.0% (8) | −32.0% (8) | +0.7% (4) | −75.9% (8) |
| M5 repeat · F → D | −19.6% (8) | +11.3% (4) | −30.8% (8) | −32.1% (8) | −32.0% (8) | −3.1% (6) | −92.2% (8) |
| M5 repeat · F → M | +4.0% (3) | +32.8% (3) | −2.0% (5) | −0.1% (4) | +0.010% (2) | −15.9% (6) | −91.1% (8) |
| M5 repeat · K → D | −0.3% (5) | +65.9% (1) | −11.5% (6) | +0.040% (3) | +0.045% (1) | +0.9% (4) | −92.0% (8) |
| M5 repeat · F → K | −14.3% (6) | −22.2% (7) | −20.0% (7) | −32.0% (8) | −32.0% (8) | −9.3% (6) | −0.8% (6) |
| M5 repeat · M → D | −27.6% (8) | +5.9% (3) | −28.5% (8) | −32.0% (8) | −32.0% (8) | +0.8% (4) | −10.1% (7) |

### Ordinary response

For contact, use the median run P50 and P99 from the scheduled arrival of the last contributing packet through CPU return and GPU completion. The start column counts which of 4,448 contact images were ready at the beginning of the interval. CPU and GPU P99 show the worst ordinary run. Count all 9,720 requested dates, 5,256 intended changes in momentum and 40 exact endings. The last 250 ms column counts holds in that subset. Peak Δ is the largest change in speed, in physical px per tick. Stop records the worst of the 32 card endpoints measured from the final source event.

| Method | Contact ms | Start | CPU µs | GPU µs | Misses | Holds | Last 250 ms | Peak Δ | Stop ms | Late ends |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 7.822 / 12.236 | 0 | 320 | 5221 | 2 | 1 | 0 | 3.00 | 54.37 | 0 |
| M4 Pro · M | 0.907 / 5.052 | 4350 | 327 | 5195 | 2 | 0 | 0 | 3.00 | 53.42 | 0 |
| M4 Pro · K | 7.886 / 14.265 | 0 | 237 | 7850 | 8 | 5 | 1 | 16.00 | 55.12 | 0 |
| M4 Pro · D | 0.812 / 7.470 | 4197 | 224 | 7853 | 3 | 3 | 0 | 4.00 | 57.51 | 0 |
| M5 Max · F | 7.247 / 9.034 | 0 | 124 | 609 | 6 | 0 | 0 | 3.00 | 51.18 | 0 |
| M5 Max · M | 0.459 / 1.964 | 4405 | 1157 | 2003 | 33 | 29 | 10 | 27.00 | 54.66 | 0 |
| M5 Max · K | 7.049 / 8.672 | 0 | 92 | 3155 | 1 | 0 | 0 | 28.00 | 50.54 | 0 |
| M5 Max · D | 0.108 / 0.796 | 4441 | 225 | 2576 | 1 | 0 | 0 | 3.00 | 50.59 | 0 |
| M5 repeat · F | 7.497 / 8.733 | 0 | 138 | 1441 | 0 | 0 | 0 | 3.00 | 50.90 | 0 |
| M5 repeat · M | 0.671 / 1.299 | 4442 | 133 | 1420 | 3 | 0 | 0 | 3.00 | 50.76 | 0 |
| M5 repeat · K | 7.478 / 8.674 | 0 | 88 | 1550 | 0 | 0 | 0 | 3.00 | 51.60 | 0 |
| M5 repeat · D | 0.588 / 1.904 | 4444 | 92 | 1801 | 1 | 1 | 0 | 4.00 | 51.05 | 0 |

### Interrupted observer

Each method had 4,860 dates, 2,628 changes during momentum and 20 exact endings. Covered means the producer completed the correct image despite the observer being late. Misses count missed texture deadlines. These categories can overlap.

| Method | Late observer | Covered | Misses | Holds | Last 250 ms | Peak Δ | Stop ms | Late ends |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 184 | 184 | 2 | 0 | 0 | 3.00 | 54.82 | 0 |
| M4 Pro · M | 184 | 184 | 0 | 0 | 0 | 3.00 | 53.91 | 0 |
| M4 Pro · K | 184 | 184 | 2 | 1 | 0 | 3.00 | 54.35 | 0 |
| M4 Pro · D | 184 | 184 | 3 | 3 | 0 | 9.00 | 54.72 | 0 |
| M5 Max · F | 184 | 184 | 0 | 0 | 0 | 3.00 | 51.47 | 0 |
| M5 Max · M | 196 | 190 | 22 | 21 | 5 | 12.00 | 50.69 | 0 |
| M5 Max · K | 190 | 182 | 27 | 16 | 5 | 8.00 | 51.70 | 0 |
| M5 Max · D | 186 | 184 | 4 | 0 | 0 | 3.00 | 51.67 | 0 |
| M5 repeat · F | 184 | 184 | 0 | 0 | 0 | 3.00 | 52.56 | 0 |
| M5 repeat · M | 184 | 184 | 1 | 0 | 0 | 3.00 | 50.69 | 0 |
| M5 repeat · K | 184 | 184 | 0 | 0 | 0 | 3.00 | 50.70 | 0 |
| M5 repeat · D | 184 | 184 | 0 | 0 | 0 | 3.00 | 50.66 | 0 |

## What missed

The [failure check](misses.py) finds every requested result missing at its deadline. A superseded early write does not count as an extra deadline. Offsets in the detail files are in microseconds relative to the start of the interval. A negative value is early. `slots` means neither of the two command slots was reusable. `previous_gpu_active` counts previous commands whose recorded GPU end fell after admission. That count can be below the number of busy slots because status can lag the GPU timestamps. A late `queue` entry means that the GPU had yet to start. A `gpu` entry crossed the deadline after execution began. These timestamps alone do not identify the root cause of a delay.

* [M4 Pro](m4/misses.csv) had six D misses, all in momentum. Each command started within 301 µs of the schedule and finished 12.04–14.05 ms after it. More CPU queue slots would have made no difference to these commands. None of the six lost changes fell in the last 250 ms.
* [First M5 Max series](m5/misses.csv) had one D miss in ordinary use. At tick 727 the handler reached its decision 1.16 ms early. The two slots were still busy. Both prior GPU timestamps had already ended. The four additional misses during interruptions were two late GPU starts followed by two unavailable slot pairs. All five were direct input.
* [M5 Max repeat](m5-repeat/misses.csv) had one D miss. At tick 1,639 the producer entered 7.93 ms after the date, returned at 7.98 ms and finished the GPU write at 9.02 ms. The write itself ran for 45 µs. The prior position therefore held for one extra interval.

These cases show why pooling the two M5 Max runs would obscure useful information. The same 120 Hz schedule led to substantially different delays. Even on the quieter start the GPU P99 exceeded 500 µs in every method. All 180 D endings across all schedules were timely, despite those misses. Ending on time alone is insufficient.

## Device power and repeat

The [repeat criteria](REPEAT.md) were set during the first ordinary block, after the idle sample showed large background consumption. The [screening check](quiet.py) verifies the same build, order and validation images in both M5 Max series. The first post-test reading met the power threshold but had only 56 intervals below 1.5 W. Both observations around the repeat had 60. The CPU and GPU cost comparisons above always use matched processes within one series.

| Recording | Before mW | After mW | Range during ordinary launches mW | D used less measured GPU energy | Pooled change mW |
|---|---:|---:|---:|---:|---:|
| [M4 Pro](m4/meters.csv) | 397 | 414 | 519–652 | 5/8 | −6 |
| [M5 Max](m5/meters.csv) | 17,318 | 548 | 360–25,766 | 2/8 | −840 |
| [M5 repeat](m5-repeat/meters.csv) | 383 | 340 | 364–1,208 | 4/8 | −98 |

All rows use the main whole-GPU counter. The M4 Pro provided no usable second channel. Both channels on M5 Max failed the order and consistency requirements taken together. In the repeat, background activity rose again during the interrupted schedule, reaching 19.91 W for one launch. The tables retain that measurement. A lower pooled reading with four of eight pairs favorable does not establish a power saving.

[Work laptop trials](m4/trials.csv) · [First M5 Max trials](m5/trials.csv) · [M5 repeat trials](m5-repeat/trials.csv) · [Contact and motion checks](../lane/motion.py)

## Reproduce on a Mac

1. From a source checkout follow the [toolchain setup](../../lab/METAL.md) and run `./Metal.command delivery kit`.
2. Copy the printed kit folder intact to the other Mac. Use a matching arm64 macOS SDK and system Python. The Dream build and Metal libraries are in the kit.
3. Run `./Bench.command audit` to check image parity, or `./Bench.command time` to perform the checks and all 48 timed launches. Allow about 14 minutes. Use a stable power source. Leave recording and other GPU workloads off during the run.
4. Keep the printed `results-delivery.*` directory intact. In `data` look first at `verdicts.csv`, `summary.csv` and `motion.csv`. Each fresh run gets a new directory.

On the build machine `./Metal.command delivery time` runs the same test directly. No test application window, drawables, display link, screen recording or live input are involved. A successful benchmark verifies its data even when performance targets fail.

### Optional adjacent readings

The portable test already measures energy throughout the timed blocks. To bracket a run as in this checkout, do one audit first, then copy [context.py](context.py) to the kit and choose fresh names for each adjacent sample.

```sh
./Bench.command audit
python3 -B context.py --sample build/copy/energy context-before.csv
./Bench.command time
python3 -B context.py --sample build/copy/energy context-after.csv
```

Keep each CSV together with its adjacent JSON in the printed `data` directory. Pass that directory to `python3 -B context.py` to check the hashes, clock order, sample counts and gaps to the timed intervals. The binary must match the meter used for the timed run. These 60-interval samples are observations while the benchmark is stopped. Other clients can change their activity at any time. We use the paired, in-run readings for the power comparison. We never subtract a baseline.

## How to read the verdict

The [plan](PLAN.md) fixes the primary comparison. `cost` requires negative paired medians for process CPU, GPU execution, process energy and end and peak footprints. `motion` requires no more deadline misses, no additional held changes across momentum or in the final 250 ms, no more late exact stops and no increase in the largest change in speed. `contact` requires a lower median age for completed direct images. A zero count of lost changes alone is insufficient.

`power` uses actual complete counter intervals, including other GPU clients. Each of two GPU readings must show at least seven of eight lower measured energies, lower medians with each launch order and lower pooled power. They describe the same device. An all-zero secondary counter is reported as unavailable. A missing channel prevents a two-counter pass, regardless of the direction of the primary reading. `targets` uses the worst ordinary run CPU and GPU P99 against 300 and 500 µs and fewer than 0.1% missed ordinary dates. Interrupted results appear separately.

The [validator](report.py) reconstructs the pose and each adaptive decision from the packets already available, checks the final output digest, and accounts for superseded work. The [motion check](../lane/motion.py) keeps the last eligible image after a missed date. Completion at the end of the interval counts as on time. A late callback remains late even if the image was ready. This is the input-to-texture boundary. Screen presentation remains untested.
