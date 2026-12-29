# Reduce the peak when preparing for a long pause

**Keep the renderer warm for frequent stops. When idle memory matters more, make an early copy on a temporary queue.** With the packed page the latter option M cut median idle footprint from 134.0 to 31.7 MiB on M4 Pro, and from 201.3 to 35.6 MiB on M5 Max. Compared with making that copy on the render queue at the pause, it cut lifetime peak in every block, by a median 79.9 and 128.0 MiB. The extra mirror occupies about 3.4 MiB during interaction, or 18.2 MiB with a full-width source.

All 512 local dates with M across the two page types and both Macs were met. The warm renderer H and the late copy B also met all dates in this sample. [B had misses in the earlier trial](../wake/README.md). Delaying the worker in T missed one M4 Pro date. It failed the decision rule. These are short, controlled sequences with the same one-second pause. They do not prove a guarantee for the next wake.

The packed transition paid for those idle savings. On M4 Pro H used 3.92 ms of CPU and M used 27.91 ms. On M5 Max it was 1.69 versus 15.57 ms. Median measured process energy also rose on each Mac. A memory-pressure signal or a sufficiently long idle interval may justify that trade. This test does not determine an energy break-even interval. Use H if the user may resume immediately.

## When to make the CPU copy

The bridge keeps an immutable mirror in a [Metal shared buffer](../wake/DMWake.m). B makes it at the transition to idle, using the already active render queue. M makes the same copy on a short-lived, separate queue **before** the first warm draw. It retains only the mirror after the transfer completes. T changes one other decision, signaling the worker only after the first CPU-filled texture is ready. H has no mirror or renderer restart. It keeps the active queue throughout.

All four use the same [renderer](../DMScroll.m) and image positions. A is an ordinary full-width source and P uses packed rows and columns. Both representations passed all 1,215 CPU image checks against independent reference pixels on each GPU. The hardware reads the CPU output textures in validation. The timed trial stops at the texture, with no subsequent GPU reader, system compositor or screen presentation. The CPU and GPU versions have different rounding at fractional positions. [Comparison of movement](../wake/README.md#movement-and-bytes)

The [native change](resume.m.patch) alters the lifetime and signal order in the benchmark. An application using `DMWakePage` can follow M by giving the page mirror its own transfer queue in an autorelease pool and releasing that queue before the active renderer begins drawing. Keep the mirror and the exact page generation together. Do this during preparation of an eligible page. Keep the original source alive until all consumers finish. [Owner and resource contract](../wake/README.md#integration)

## What stayed resident

Physical footprint in MiB is measured before idle, after the one-second interval, during the first eight frames, after releasing transient resources and at the lifetime peak. Values are medians across 16 launches per method and source. The last two columns compare peak changes against B **within** each block and count how often that change was negative. The warm value includes any advance copy. The extra CPU frames are allocated at the transition for all bridges.

| Case | Warm | Idle | Active | Released | Peak | Paired Δ vs B | Lower / 16 |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · AH | 148.41 | 148.41 | 148.41 | 148.41 | 148.41 | — | — |
| M4 Pro · AB | 148.41 | 60.92 | 177.99 | 166.57 | 257.91 | — | — |
| M4 Pro · AM | 166.56 | 60.89 | 177.97 | 166.68 | 177.97 | -79.92 | 16 |
| M4 Pro · AT | 166.55 | 60.88 | 177.96 | 166.68 | 177.98 | -79.93 | 16 |
| M4 Pro · PH | 133.99 | 133.99 | 133.99 | 133.99 | 133.99 | — | — |
| M4 Pro · PB | 133.98 | 31.72 | 148.84 | 137.53 | 228.75 | — | — |
| M4 Pro · PM | 137.45 | 31.72 | 148.84 | 137.56 | 148.84 | -79.92 | 16 |
| M4 Pro · PT | 137.45 | 31.71 | 148.82 | 137.54 | 148.84 | -79.91 | 16 |
| M5 Max · AH | 215.46 | 215.48 | 215.48 | 215.48 | 215.48 | — | — |
| M5 Max · AB | 215.49 | 64.60 | 245.11 | 233.84 | 373.00 | — | — |
| M5 Max · AM | 233.66 | 64.63 | 245.12 | 233.84 | 245.12 | -127.88 | 16 |
| M5 Max · AT | 233.73 | 64.74 | 245.13 | 233.84 | 245.13 | -127.87 | 16 |
| M5 Max · PH | 201.24 | 201.26 | 201.26 | 201.26 | 201.26 | — | — |
| M5 Max · PB | 201.27 | 35.62 | 216.00 | 204.72 | 344.02 | — | — |
| M5 Max · PM | 204.66 | 35.59 | 215.92 | 204.64 | 215.99 | -127.98 | 16 |
| M5 Max · PT | 204.66 | 35.63 | 215.97 | 204.69 | 216.02 | -127.97 | 16 |

### First dates after the pause

Each row covers 128 local requests, eight per launch. A miss includes a rejected request, any late submission return and any late GPU completion. The deadline is one 120 Hz interval from that request's original date. A private warmup never counts as a delivered image. The worst times are the largest measured durations over all completed requests in that category. The last two columns give the count of sequences with no successful ordinary GPU submission and the total number of CPU-supplied frames.

| Case | First median ms | First worst ms | Later worst ms | Misses | Skips | No GPU / 16 | CPU frames |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · AH | 1.420 | 1.662 | 1.170 | 0 | 0 | 0 | 0 |
| M4 Pro · AB | 4.423 | 5.413 | 2.490 | 0 | 0 | 0 | 28 |
| M4 Pro · AM | 4.498 | 5.008 | 3.593 | 0 | 0 | 0 | 31 |
| M4 Pro · AT | 4.410 | 4.844 | 5.865 | 0 | 0 | 0 | 38 |
| M4 Pro · PH | 1.272 | 1.720 | 2.033 | 0 | 0 | 0 | 0 |
| M4 Pro · PB | 2.807 | 3.883 | 3.731 | 0 | 0 | 0 | 27 |
| M4 Pro · PM | 3.529 | 3.976 | 3.330 | 0 | 0 | 0 | 28 |
| M4 Pro · PT | 3.112 | 4.071 | 8.844 | 1 | 0 | 0 | 39 |
| M5 Max · AH | 0.703 | 1.254 | 2.821 | 0 | 0 | 0 | 0 |
| M5 Max · AB | 1.061 | 1.269 | 1.362 | 0 | 0 | 0 | 16 |
| M5 Max · AM | 1.050 | 1.480 | 1.361 | 0 | 0 | 0 | 16 |
| M5 Max · AT | 1.017 | 2.529 | 2.173 | 0 | 0 | 0 | 19 |
| M5 Max · PH | 0.693 | 0.876 | 1.461 | 0 | 0 | 0 | 0 |
| M5 Max · PB | 0.787 | 1.079 | 3.501 | 0 | 0 | 0 | 16 |
| M5 Max · PM | 0.761 | 1.180 | 1.380 | 0 | 0 | 0 | 16 |
| M5 Max · PT | 0.715 | 0.997 | 1.529 | 0 | 0 | 0 | 18 |

### How much does the transition cost?

The first two columns break out early preparation and the transition immediately before idle. Combined CPU includes early preparation, changing state, waking and releasing the extra allocations. GPU includes the copy, the unpublished priming draw and regular output. Process energy includes preparation, transition and wake through drain. All values are medians of launch totals. They exclude the 32 warm draws, deliberate pause and time spent verifying results. There is no measurement of battery life here.

| Case | Early ms | Transition ms | Total CPU ms | GPU ms | Process mJ | Wake CPU ms | Wake mJ |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · AH | 0.000 | 0.001 | 4.014 | 0.853 | 0.378 | 4.006 | 0.363 |
| M4 Pro · AB | 0.000 | 3.846 | 27.377 | 1.118 | 10.839 | 23.136 | 2.193 |
| M4 Pro · AM | 3.580 | 1.245 | 29.215 | 1.435 | 18.856 | 24.232 | 1.878 |
| M4 Pro · AT | 3.590 | 1.207 | 29.819 | 1.271 | 15.949 | 24.706 | 1.924 |
| M4 Pro · PH | 0.000 | 0.001 | 3.917 | 0.866 | 0.331 | 3.909 | 0.331 |
| M4 Pro · PB | 0.000 | 3.286 | 22.596 | 0.833 | 11.048 | 19.224 | 3.174 |
| M4 Pro · PM | 2.287 | 1.204 | 27.911 | 0.833 | 11.162 | 23.892 | 1.735 |
| M4 Pro · PT | 2.423 | 1.220 | 28.760 | 0.727 | 11.262 | 24.626 | 2.112 |
| M5 Max · AH | 0.000 | 0.001 | 1.818 | 0.752 | 2.404 | 1.812 | 2.404 |
| M5 Max · AB | 0.000 | 7.558 | 15.632 | 1.040 | 39.122 | 8.005 | 25.233 |
| M5 Max · AM | 6.120 | 2.723 | 16.782 | 0.862 | 47.490 | 7.978 | 25.241 |
| M5 Max · AT | 5.789 | 2.495 | 16.389 | 1.092 | 45.641 | 7.842 | 24.418 |
| M5 Max · PH | 0.000 | 0.001 | 1.685 | 0.553 | 2.492 | 1.681 | 2.492 |
| M5 Max · PB | 0.000 | 6.762 | 14.081 | 0.586 | 39.382 | 7.674 | 23.503 |
| M5 Max · PM | 5.360 | 2.578 | 15.566 | 0.796 | 39.901 | 7.684 | 20.201 |
| M5 Max · PT | 5.014 | 2.594 | 16.355 | 1.221 | 41.181 | 7.752 | 22.586 |

## Reproduction

Run `python3 -B engine/early/study.py` from a complete checkout to audit the archived data. The [plan](PLAN.md) defines the decision. This follow-up uses the same kit as the [other wake tests](../wake/README.md#reproduction). Start in the source tree and use a fresh kit directory. The example assumes the [dependencies](../../lab/METAL.md) are installed.

```sh
./build.sh
./surface/tile/build.sh
./surface/arrival/direct/build.sh
./engine/build.sh
python3 -B engine/package.py build/EarlyKit
python3 -B engine/early/study.py --build build/EarlyKit/early-src
(cd build/EarlyKit && ./Check.command measure audit && cp KIT.sha256 measure/)
(cd build/EarlyKit && /usr/bin/python3 -B early-src/run.py early --collect)
python3 -B engine/report.py build/EarlyKit/measure --write
python3 -B engine/early/study.py build/EarlyKit/early --reference build/EarlyKit/measure
```

[M4 Pro processes](m4/processes.csv) · [M5 Max processes](m5/processes.csv) · [M4 Pro request times](m4/samples.csv) · [M5 Max request times](m5/samples.csv)
