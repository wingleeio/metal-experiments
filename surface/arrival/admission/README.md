# Guarded handoff and a two-slot Metal queue

## The two-pixel step is visible in the GPU result

The [phase sweep](../phase/README.md) found 21 stops where the on-input path R moved more than one pixel between samples in the last 250 ms through rest. In every case it was leg three of the continuous script during a 50 ms interruption, with different offsets. These are selected trouble spots. They cannot establish a population rate.

On M5 Max I captured **2,894 images** for those 21 sequences, both R and the guarded version G. Each uses a Metal-painted page and a local Core Animation compositor. I measured the fractional position in the rendered bytes by projection onto the two bracketing integer images. The change was visible at the same nominal sample dates and with the **same exact stop date in all 21 cases**.

| Measured motion during those 21 stops | R | G |
|---|---:|---:|
| Largest displacement, final 250 ms through rest | 2.000 px | 0.402 px |
| Steps over 1 px during that region | 21 | 0 |
| Largest displacement, final 400 ms through rest | 2.000 px | 0.875 px |
| Steps over 1 px in that wider region | 42 | 0 |

[Measured steps](images/jumps.csv) · [One sequence on R](images/first-continuous-1041--3000-50-3-R.images.csv) · [Same sequence on G](images/first-continuous-1041--3000-50-3-G.images.csv)

A separate **19,208 images** verify G at the original pauses, including cancellation and recontact at both 1× and 2×. Across all 22,102 checks the maximum projection error was below 0.00351 px. Integer samples were exact and fractional output was within one channel level of the byte reference. G reproduced the reference hashes during uninterrupted movement. The local compositor used scripted sample dates. These pixels show what the commands produced. They provide no physical presentation timestamp.

* G finished **28 of 32** ends by the uninterrupted date when the app paused before a sample. For comparison [R kept 26 on time](../README.md). With all current movement already delivered, all 374 scored steps moved in the required direction and 349 matched the uninterrupted image byte for byte.
* Four irregular ends ran late, by 1, 2, 6 and 4 periods. During the 50 ms interruption the worst end improved from 114.57 ms to **106.23 ms**. Deferring delivery of the event itself still delayed all eight controls. The slowest of those remained 114.57 ms.
* Across the wider 3,840 shifted stops, G produced a larger last step in 426 cases and a longer maximum hold in 35. The 0.402 px peak in the table applies only to the 21 selected sequences. [Sensitivity to phase](../phase/boundary/pooled.csv) · [Every end](images/endpoints.csv) · [Motion while paused](images/steps.csv)

## The no-wait policy dropped useful opportunities

With ordinary pacing the three G clients met **4,860 of 4,860** local deadlines each. R's six misses occurred in one run. There were four matched pairs per schedule. These are too few to infer a stable miss rate or conclude that one movement policy is faster. Under deliberate slot pressure, declining work without waiting eliminated 96 submissions that were already a period late. It also gave up some requests that would have finished on time if held until the slot was free.

| Clock | Client | Missed | Skipped | Late | Stale | Sent after expiry | Waits | GPU waits | Longest stale run | Worst entry to decision (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Normal | R | 6 | 0 | 6 | 6 | 3 | 0 | 0 | 1 | 0.349 |
| Normal | G | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.360 |
| Normal | N | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.249 |
| Normal | A | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.255 |
| Stress | R | 101 | 0 | 101 | 101 | 96 | 48 | 32 | 14 | 49.984 |
| Stress | G | 100 | 0 | 100 | 100 | 96 | 48 | 32 | 13 | 49.982 |
| Stress | N | 111 | 108 | 3 | 111 | 0 | 0 | 0 | 13 | 0.223 |
| Stress | A | 114 | 114 | 0 | 114 | 0 | 0 | 0 | 13 | 0.490 |

The entry-to-decision interval includes callback work, retirement and acquisition. Waits count any explicit wait for either a test lease or a command. During stress, N and A both refused 60 expired and 48 busy requests. A refused six more for lack of estimated budget. It had zero late **completions** yet more missed requests than N in total. There were no extra retries in these runs. Each denied position was superseded by a new request. The maximum stale distance grew from 84 px with G to 104 px with N and A. The longest stale run remained 13 requests. **The extra budget test did not earn its cost.**

## What it cost on M5 Max

Each row has 4,860 requested images. CPU time is process CPU across the stream, GPU time the union of GPU command intervals, and energy the separate process counter. Contact measures scheduled direct input to the end of input processing, before local output. The submission interval starts at entry and includes callback work. Each P99 is the median of four per-run P99s. The maximum uses the single worst **submitted** request-to-completion duration. Total CPU, GPU, process energy and end physical footprint are trial medians. GPU power is pooled across each row.

| Clock | Client | Submit P99 (µs) | GPU P99 (µs) | Contact P99 (µs) | Max (ms) | CPU ms | GPU ms | Process mJ | End MiB | GPU mW |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Normal | R | 246 | 1,545 | 175 | 12.75 | 390.6 | 393.0 | 497.6 | 228.3 | 1,317.3 |
| Normal | G | 277 | 1,249 | 115 | 6.44 | 362.2 | 280.9 | 521.0 | 227.8 | 1,555.8 |
| Normal | N | 204 | 2,075 | 117 | 3.59 | 288.1 | 463.4 | 476.8 | 227.7 | 1,328.2 |
| Normal | A | 217 | 1,552 | 96 | 3.36 | 301.8 | 367.8 | 505.4 | 227.6 | 1,377.0 |
| Stress | R | 319 | 1,489 | 51,753 | 78.09 | 349.8 | 260.6 | 434.9 | 230.5 | 909.2 |
| Stress | G | 284 | 1,720 | 51,559 | 77.50 | 342.3 | 391.5 | 432.0 | 230.4 | 711.7 |
| Stress | N | 212 | 1,639 | 51,516 | 8.72 | 301.6 | 407.5 | 418.5 | 228.0 | 956.0 |
| Stress | A | 248 | 1,520 | 51,516 | 7.98 | 355.4 | 303.9 | 442.0 | 228.0 | 843.9 |

The normal paired G-minus-R changes were +0.30% CPU, −14.92% GPU, +11.82% process energy, −0.10% end footprint and +12.81% GPU power. Only GPU execution fell in all four pairs. No client met the 500 µs GPU goal at the median P99. All 25 on-receipt installations per trial finished before their intended date. Thermal state was nominal in 21 trials and fair in the remaining 11. There were no exclusions. [Each trial](data/trials.csv) · [Aggregates](data/summary.csv)

The [app build](../../relay/application.sh) produces both the previous and the revised on-input movement handlers. The latter uses the same four headers as the tested G client. The isolated-session flag sequence is `./Smooth.command --live --relay --guarded` for the full-width card test. Read the [desktop incident](../../INCIDENT.md) first. This app installs movement on a system-owned layer. The N and A submission rules apply only to the app-owned destination in this test.

## What the benchmark actually submits

The owner processes the same 1,129 inputs in chronological order. It uses a 1,531 × 961 physical pixel viewport and a single full-width opaque page rendered once by the Dream Metal implementation. The offset is carried at 16 fractional bits. The app applies direct movement immediately. A short animation only covers signed movement already received. The destination is a local Metal texture managed through CARenderer. Each of the 1,215 requests is due within one nominal 120 Hz period of a scripted sample. This budget is a test choice. It has no information about a window transaction cutoff or physical presentation.

* **R** is the [original on-input policy](../README.md). **G** keeps phase across verified gaps, covers risky short movements and accounts for newly acquired delay. Both controls charge every intended image. When their next slot is unavailable they wait. The corresponding app only changes a layer and does not directly own the local compositor test queue.
* **N** uses G for movement. It skips an expired request and declines work if neither of two slots is available. **A** also reserves the observed P99 cost, including queue time. Its [bounded estimator](Admission.h) stores 128 samples and a histogram at 50 µs resolution. It uses 1 ms until it has 16 observations, then a minimum of 100 µs and maximum of 4 ms. Neither protected path waits for a Metal command to finish during an attempt. Both make at most two observations of slot availability. Layer changes and Core Animation calls still have a cost. Preparation, benchmark pacing, pixel readback and the final drain have different requirements from the submission path.
* Each denied request leaves the layer owner current and the output dirty. A newer position supersedes the earlier one. If no new request is due the benchmark can retry on the next nominal date. Once clean, the idle ticks have no pacing call or Metal submission. Waiting in the trace player reproduces a specified schedule. The host application uses event delivery and a paused display link.

The [stress tape](schedule.py) takes the entire 64-section r replay from round five on the M4 Pro. The worst completion was in group 283. Every recorded host entry delay is a lower bound for the corresponding test opportunity. The test charges real local Metal work on the M5 Max after that point. It also withholds both resource slots during four separate contact sequences for 5, 10, 20 and 50 ms. This changes the availability of resources in the benchmark and never issues a GPU wait command. It does not recreate the underlying system load that delayed the M4 Pro.

## How a missed request counts

1. Every skipped original request and every original GPU completion beyond its nominal period counts as a **miss**. A retry gets no retroactive credit. Every additional command is charged to the resources. A retry with no new request does not inflate the denominator.
2. At each original deadline inspect the most recent **completed** image. It is **stale** when the measured submission position differs from the requested Q16 offset or there is no completed image. Repeated positions can already be current. The longest run counts consecutive stale requested dates. It is a count of requests, not milliseconds.
3. For every frame the audit checks the nonblocking decision, the slot chosen, the order of earlier completions, the observed costs, the scheduled phase, accepted input, exact position, additional attempts and final image digest. It compares each movement owner to a separate native replay. The GPU and CPU work of CA, system scheduling and the benchmark itself are included in different measures. No part of this calculation measures a dropped physical frame.

[Plan](PLAN.md) · [Client](test.m) · [Admission rule](Admission.h) · [Saved timing log](data) · [All changes](data/differences.csv) · [Image checks](images)

## Reproduce

For archived results, use Python 3.9+, a C compiler and `patch` from the root of the source tree. The full hardware test uses the [pinned Dream and Mac build tools](../../../README.md#build-on-a-mac). Its digest checks are specific to the recorded M5 Max configuration. Keep screen capture off. Neither the build nor the new benchmark creates a window.

```sh
python3 -B surface/arrival/admission/images.py
python3 -B surface/arrival/admission/report.py

./build.sh
./surface/tile/build.sh
./surface/balance/build.sh
./surface/arrival/admission/build.sh
python3 -B surface/arrival/admission/images.py build/ca-edges --collect
python3 -B surface/arrival/admission/images.py build/ca-edges
python3 -B surface/arrival/admission/run.py build/ca-audit --images-only
python3 -B surface/arrival/admission/run.py build/ca-run
python3 -B surface/arrival/admission/report.py build/ca-run --write
python3 -B surface/arrival/admission/report.py build/ca-run
```

Use a new directory per run. The [power comparison](../power/README.md) has a different clock, more rounds and a dedicated decision rule. Its results are for R. The protected changes apply to an application-controlled private target. They do not control the operating system's compositor queue. The [presentation incident](../../INCIDENT.md) remains unresolved.
