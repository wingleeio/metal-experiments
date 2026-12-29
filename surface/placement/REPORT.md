# The same pixels on each display

For offline verification, use `python3 -B surface/verify.py` at the repository root. Live protocols below are for isolated sessions only. A later test was interrupted by a [WindowServer crash](../INCIDENT.md).

Moving the benchmark between displays changed app GPU duration **by almost a factor of ten**. It had a larger effect than switching from a list to cards on either display. At the same time the display with shorter app GPU durations had *higher* whole-GPU power in seven of eight pairs. This is a reason to compare on the same display and log both quantities.

The M5 Max drove two 120 Hz, 2× Studio Display XDRs. Each combination used a 1531 × 961 drawable, the same indexed Metal 4 kernel, extended settling and the same recorded benchmark fixture. Four launches per combination ran in randomized blocks, reversing the order on alternate blocks. No changes were made to other work on the desktop. [Protocol](PLAN.md) · [Trials](data/contact/trials.csv) · [Paired contrasts](data/contact/contrasts.csv)

| Scene · screen | Clean / 16 | Missing / 1536 | Step errors | GPU µs / positive | GPU P99 µs | GPU on % | Whole GPU mW | App CPU ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| List · 0 | 11 | 34 | 33 | 480 | 1,439 | 34.1 | 901 | 300 |
| List · 1 | 11 | 6 | 7 | 56 | 57 | 44.3 | 1,221 | 302 |
| Cards · 0 | 13 | 9 | 8 | 504 | 1,389 | 30.3 | 738 | 296 |
| Cards · 1 | 13 | 4 | 6 | 53 | 59 | 46.9 | 1,282 | 309 |

[Aggregates](data/contact/summary.csv). Counts sum across launches. Costs and P99s are medians across launches. The per-positive calculation includes command time spent on unsuccessful submissions. The same difference appears in time per *submission*. GPU on is 100% minus the fraction of state ticks marked off by the system meter. It covers the entire desktop.

* In all eight within-block screen comparisons, time per positive was lower on screen 1. The paired median difference was −425 µs for the list and −450 µs for cards. Power differences were +302 and +529 mW respectively.
* For either screen the number of clean contact windows was the same within each scene. Across all 16 runs, 80/80 starts, 16/16 turns and 64/64 stops succeeded. The worst gap at the end was 33.33 ms for cards on screen 0 and 25 ms for the other combinations. No momentum step exceeded one pixel. Matching the resolution left a large timing difference.
* This design does not isolate a firmware or display hardware cause. The desktop contents, display identity, relative phase of refreshes, scheduling and other work still vary. The timing difference alone is insufficient to choose an energy-saving strategy.

Reproduce with the [Mac build](../../README.md#build-on-a-mac) at `5975f6e` and `./lab/build-tools.sh`. Run `python3 surface/placement/paired.py build/placement` with two awake 120 Hz displays. To recalculate just the published tables use `python3 surface/placement/paired.py surface/placement/data/contact --report`.
