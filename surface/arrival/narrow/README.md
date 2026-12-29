# What four narrower regions cost

Reducing the source from **18.02 to 10.89 MiB** eliminates 7.125 MiB of page allocation for these opaque cards. The [layout](Narrow.h) draws from a single guarded IOSurface. The Dream geometry proves four groups of columns have no horizontal variation. One [calculated strip](../../bands/Plan.h) per group keeps the detailed pixels and two representative columns. Core Animation stretches just that middle region. Both vertical copies share the same allocation. A single transform controls all eight layers. [R](../README.md) uses the same on-receipt handler with four layers reading a full-width page.

## How often did an image differ?

Each Mac rendered **87,088 images**, using a local compositor on Metal. Ten of twelve layouts failed a 159-image screen. Some failed by one code value at an integer position. They are rejected. The four-region version with one vertical chunk passed with both separate strips and center stretching. Of those layouts, center stretching used eight content layers compared with eighteen for the separate strips, so the [plan](PLAN.md) took it to the main tests. This is an exploratory selection. The other passing screen did not go through full validation.

| Per GPU | Images | M4 Pro peak error | M5 Max peak error |
|---|---:|---:|---:|
| Twelve layout screens, including failures | 1,908 | See [M4 Pro](m4/summary.csv) | See [M5 Max](m5/summary.csv) |
| Selected layout, all integer origins at 1× and 2× | 6,144 | 0 px | 0 px |
| Independent fractional phase per origin at both scales | 6,144 | 0.003602 px | 0.003601 px |
| Full page, motion and interruption | 36,446 | 0.003508 px | 0.003508 px |
| Smaller page, same samples | 36,446 | 0.003508 px | 0.003508 px |

Each motion set included 24,288 integer images. Every integer was exact. Fractional images differed from ideal by at most one channel level. The full and compact caches differed from each other on **6,337 of 12,158 fractional images** on each GPU. No measured movement disappeared or reversed using the 0.004 px criterion. At repeated fractional positions there were 96 additional image digest changes on each chip. This is a difference at rest. Subpixel movement inferred from the whole image can hide changes to individual pixels. Both chips used the same source generation and offsets, including wraparound, replacements, explicit ends, recontact and injected app pauses.

At stationary fractional coordinates, the smaller page changed digest 148 times and R 52 times on each GPU. The greatest measured change in those coordinates on the smaller page was below 0.0000013 px. All 6,144 exact integer positions and all scored endpoints passed. Static hash stability still favors R.

## The smaller cache traded time for space

N shaved **6.55 MiB** from end footprint on both GPUs, measured as the median within matched pairs vs R. The saving in physical footprint differs from the reduction in source allocation. On the M4 Pro every N trial used more CPU time and GPU time than its R partner. On M5 Max the CPU increase was smaller and four of eight GPU times fell. Compared with R, **zero of eight** pairs on either Mac reduced all four of CPU time, GPU time, whole-GPU power and end footprint simultaneously. The full page is the first choice for this interaction when there is room for it.

The eight trials in each row were paired within a balanced block. Each entry gives the median of the percentage changes in the eight pairs, followed by the count with a lower cost. S is a new full subpixel viewport followed by composition. B moves the full cached page manually. R moves that page on receipt and installs eligible curves. N only changes its storage and sampling geometry. All four process every one of the 1,129 input deliveries. The local compositor checks all 1,215 requested images before timing. Production timing covers the uninterrupted event stream, with no validation layer or image readback inside the measured loop. The [input study](../cost/README.md) defines these measures.

| N compared with | CPU time | GPU time | End memory | Peak memory | Process energy | Whole-GPU power | All four |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | −29.91% (7) | −29.43% (7) | −35.59% (8) | −35.47% (8) | −30.05% (7) | −32.21% (7) | 6/8 |
| M4 Pro · B | +18.96% (1) | +4.68% (3) | −4.14% (8) | −4.21% (8) | −5.43% (4) | +1.37% (4) | 0/8 |
| M4 Pro · R | +14.33% (0) | +5.78% (0) | −4.26% (8) | −4.25% (8) | +15.75% (1) | +1.87% (2) | 0/8 |
| M5 Max · S | −30.10% (8) | −27.32% (8) | −36.57% (8) | −36.57% (8) | −32.28% (8) | −7.07% (5) | 5/8 |
| M5 Max · B | +1.61% (3) | +1.59% (2) | −3.26% (8) | −3.26% (8) | +8.09% (2) | −5.15% (5) | 0/8 |
| M5 Max · R | +1.13% (2) | −4.12% (4) | −2.87% (8) | −2.87% (8) | +6.93% (1) | +0.36% (4) | 0/8 |

Power includes all GPU clients. N failed the [planned power check](../../relay/OVERLAP.md) against S on both chips. On M4 Pro N consumed less GPU energy in seven pairs and had lower power in both order medians. Pooled power rose 77.27 mW. On M5 Max five pairs favored N, one order median increased, and pooled power rose 31.11 mW. In this run R passed against S on M4 Pro, and B passed against S on M5 Max. These are additional blocks, independent of the order effects in the first event study.

The following are medians of the trial P99 times, in microseconds. The last column counts all requests that took over one nominal 120 Hz period to finish locally, including delays in reaching the sample. Each row covers 9,720 requests.

| Client | Event | Submit | GPU | Request to end | Contact to end | Over 8.33 ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | 1 | 997 | 225 | 3,184 | 10,426 | 18 |
| M4 Pro · B | 93 | 511 | 656 | 2,065 | 9,778 | 72 |
| M4 Pro · R | 189 | 525 | 223 | 2,122 | 9,319 | 9 |
| M4 Pro · N | 184 | 592 | 183 | 2,421 | 9,595 | 17 |
| M5 Max · S | 1 | 406 | 766 | 2,170 | 9,633 | 68 |
| M5 Max · B | 67 | 275 | 459 | 2,128 | 9,728 | 5 |
| M5 Max · R | 78 | 250 | 1,132 | 1,987 | 9,393 | 5 |
| M5 Max · N | 86 | 283 | 565 | 1,545 | 9,181 | 18 |

All 200 R and all 200 N animation installations on each chip returned before the intended sample. One N call on M5 Max had less than 1 ms left. This does not test a display transaction cutoff. Neither cache consistently met both the 300 µs CPU and 500 µs GPU P99 goals across devices.

[M4 Pro costs](cost-m4) · [M5 Max costs](cost-m5) · [M4 paired differences](cost-m4/changes.csv) · [M5 paired differences](cost-m5/changes.csv)

## Reproduce

The saved [image](kit.py) and [cost](verify.py) checks use Python 3.9+, a C compiler and `patch`. The new hardware runs require an Apple silicon build Mac with the [pinned Dream toolchain](../../../README.md#build-on-a-mac). The kit has no application host. Run the screen first. Only time `41c` where the output qualifies that layout. Use fresh directories for each collection.

```sh
python3 -B surface/arrival/narrow/kit.py
python3 -B surface/arrival/narrow/verify.py

./build.sh
./surface/tile/build.sh
python3 -B surface/arrival/narrow/kit.py --build build/geometry
build/geometry/Check.command results
cp build/geometry/KIT.sha256 build/geometry/results/
python3 -B surface/arrival/narrow/kit.py build/geometry/results
python3 -B surface/arrival/narrow/timing.py build/width 41c
build/width/Check.command --time --out results
cp build/width/KIT.sha256 build/width/layout.txt build/width/results/
python3 -B surface/arrival/narrow/verify.py build/width/results --write
python3 -B surface/arrival/narrow/verify.py build/width/results
```

The [optional host](../../relay/demo.m) accepts `--compact-page` with `--relay --on-input`. It verifies the dimensions and all four runs. Lists and unrecognized layouts retain the full page. `./surface/relay/application.sh` builds and checks arguments without opening a window. The [presentation incident](../../INCIDENT.md) is unresolved. The recorded costs exclude live presentation and do not establish a display miss rate.
