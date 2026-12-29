# One Dream draw to a Metal texture

This test is for an app that **already needs to write its own final Metal texture**. A static window that can delegate motion to Core Animation can keep the [on-input handoff](../phase/README.md). The direct draw still needs a scheduled app submission for every requested position. It cannot replace an independent compositor during an application stall.

All four implementations use the same 1,129 input packets, the guarded filter, an identical 1,531 × 961 BGRA8 destination, the [same two nonblocking slots](../admission/README.md), and a maximum of one GPU command per accepted image. Every direct renderer uses the Dream `scroll_encode` entry point, a single triangle, opaque output, a discard load action and a store to the target. Readbacks are outside timed intervals. There is no test window.

| Client | What is retained between updates | What runs at a sample |
|---|---|---|
| N | Full-width Metal page on four layers | Core Animation samples the group and writes the local texture |
| F | The same full-width IOSurface | One filtered texture sample per pixel |
| X | A 462 × 1,729 texture and two coordinate maps | Map the physical pixel to the smaller image and sample it |
| D | A scene dictionary and an R8 glyph atlas | Select the operation for the pixel and compute its coverage |

## How the two small representations work

The [coordinate pass](Coordinates.h) places a cut at every rectangle edge. It retains every column and row in glyph cells. Between cuts all contributing primitives are identical on that axis. For a run of identical original rows, keep one representative and mark which original rows use that same sample for the next pixel. Interpolate only at a real boundary. The extra row at the bottom contains the first row of the page so wrapping needs no second draw. The preparation kernel reads the original [compact scene](../../compact/Dictionary.h) at representative positions, directly into the smaller private texture. It never needs a full-size page during setup. The [native tests](test.c) cover 640 list and card layouts, invalid dimensions, mask boundaries and wrap.

The [fragment function](page.metal) for D reads the direct dictionary by 32-pixel horizontal group. Solid groups contribute a color. Other groups map the pixel to an edge or a glyph. This avoids the backing texture entirely. It requires an eligible, immutable group. Shapes, overlapping text or blending outside the [span representation](../../../src/Pack.c) need a different draw. Source storage includes the allocated size of the buffer and atlas for D, the lookup buffer and texture for X, and the IOSurface allocation for N and F. Process memory includes the destination and runtime overhead. These measures have different scopes.

## The full page was the most consistent choice

**F used less CPU time, GPU time, process energy and end memory than N in every normal pair on both chips.** It had the fewest missed requests on both devices, tied with X on M5 Max. Both F and D were below the 300 µs CPU submission and 500 µs GPU thresholds on the two devices at the median of the eight per-run P99s. F was the only client to stay below a 0.1% aggregate late-or-skipped rate on both normal schedules. Some individual runs were slower. A local GPU completion has no associated physical presentation timestamp.

On M4 Pro, F also used less whole-GPU power in eight of eight pairs. On M5 Max, power fell in six of eight F pairs but **rose by 41.0 mW** when pooled. F fails the power check on that Mac. D retained just 0.819 MiB and had the smallest median end footprint, but had more local misses than F on both machines. X was smaller than F in source storage and still had the largest median peak footprint. The [queue and memory experiment](../slots/PLAN.md) tests what happens on the first command and during idle.

### Cost of one normal replay

The following figures are per-run medians except for whole-GPU power, which divides total GPU joules by total measured duration. CPU time includes input and command handling. The process energy counter and GPU rail overlap in time and have different scopes. GPU time uses the union of the recorded command intervals.

| Client | CPU ms | GPU ms | Process mJ | Pooled GPU mW | End MiB | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · N | 730.2 | 159.7 | 49.9 | 32.1 | 152.65 | 152.65 |
| M4 Pro · F | 525.3 | 115.7 | 31.1 | 21.6 | 148.91 | 148.91 |
| M4 Pro · X | 540.6 | 119.1 | 31.6 | 23.1 | 134.42 | 214.22 |
| M4 Pro · D | 517.5 | 149.9 | 31.4 | 25.3 | 131.59 | 133.28 |
| M5 Max · N | 406.4 | 110.8 | 424.8 | 537.1 | 228.07 | 229.34 |
| M5 Max · F | 299.1 | 75.4 | 313.5 | 578.1 | 215.96 | 215.96 |
| M5 Max · X | 267.1 | 107.2 | 331.7 | 691.3 | 213.54 | 329.45 |
| M5 Max · D | 284.5 | 102.1 | 285.3 | 610.5 | 198.30 | 198.31 |

### Cadence at the same requested positions

For each client there were 9,720 original requests on each chip across eight matched blocks. P99s are medians of run P99s in microseconds. Submit starts at entry and ends when the command returns. GPU covers execution. Due starts at the requested time and ends at local completion. Contact covers direct input from scheduled delivery through handler return. The longest duration in milliseconds is the worst request to completion among actual submissions. Every skip counts in the miss total even though a skipped request has no completion time.

| Client | Submit P99 | GPU P99 | Due P99 | Contact P99 | Misses | Skips | Longest stale run | Worst ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · N | 570 | 224 | 2052 | 487 | 11 | 3 | 2 | 10.11 |
| M4 Pro · F | 232 | 190 | 1701 | 286 | 7 | 2 | 2 | 11.15 |
| M4 Pro · X | 246 | 105 | 1815 | 442 | 17 | 6 | 2 | 10.79 |
| M4 Pro · D | 237 | 129 | 1787 | 443 | 14 | 4 | 1 | 10.85 |
| M5 Max · N | 252 | 211 | 1143 | 451 | 4 | 0 | 2 | 12.82 |
| M5 Max · F | 133 | 64 | 1247 | 295 | 0 | 0 | 0 | 7.35 |
| M5 Max · X | 124 | 513 | 1156 | 41 | 0 | 0 | 0 | 7.26 |
| M5 Max · D | 125 | 336 | 1173 | 303 | 2 | 0 | 1 | 9.16 |

### Setup matters

Only the preparation worker synchronizes with the one-time paint for this path. The application-owned queue uses at most two unfinished images and never waits on a GPU command during a timed attempt. D requires no page paint. Setup includes creating the source and destination and preparing the pipeline. Ready is the process footprint after setup and before 16 warm-up samples. The peak counter includes setup.

| Client | Source MiB | Setup wall ms | Setup CPU ms | Paint GPU ms | Ready MiB | End MiB | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · N | 18.016 | 50.41 | 20.69 | 0.265 | 28.41 | 152.65 | 152.65 |
| M4 Pro · F | 18.016 | 45.71 | 16.18 | 0.260 | 98.02 | 148.91 | 148.91 |
| M4 Pro · X | 3.509 | 45.03 | 14.75 | 0.065 | 91.49 | 134.42 | 214.22 |
| M4 Pro · D | 0.819 | 41.63 | 12.33 | 0.000 | 6.96 | 131.59 | 133.28 |
| M5 Max · N | 18.016 | 57.49 | 31.85 | 0.110 | 28.75 | 228.07 | 229.34 |
| M5 Max · F | 18.016 | 53.90 | 24.80 | 0.110 | 130.87 | 215.96 | 215.96 |
| M5 Max · X | 3.540 | 47.16 | 21.78 | 0.039 | 139.62 | 213.54 | 329.45 |
| M5 Max · D | 0.819 | 43.18 | 16.97 | 0.000 | 7.88 | 198.30 | 198.31 |

### Pixel checks

Each chip rendered every requested image through all four paths and checked all 3,072 integer origins with each direct draw. Every integer matched. Every fractional sample was within one channel level of the ideal byte blend and within 0.004 px by projection onto bracketing whole images. All clients kept the same direction and visible steps as N. No repeated fractional coordinate acquired an extra digest change. The differences below are image hashes relative to N within 1,215 requests. N matched the prior R readbacks. The fractional images from the three direct draws are not byte-identical to N.

| Client | Source MiB | Integer requests | Max error px | Max vs N px | Different hashes | Extra changes at rest |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · N | 18.016 | 703 | 0.002597 | 0.000000 | 0 | 0 |
| M4 Pro · F | 18.016 | 703 | 0.002597 | 0.001176 | 71 | 0 |
| M4 Pro · X | 3.509 | 703 | 0.002597 | 0.000802 | 70 | 0 |
| M4 Pro · D | 0.819 | 703 | 0.001912 | 0.002830 | 472 | 0 |
| M5 Max · N | 18.016 | 703 | 0.002597 | 0.000000 | 0 | 0 |
| M5 Max · F | 18.016 | 703 | 0.002597 | 0.001176 | 71 | 0 |
| M5 Max · X | 3.540 | 703 | 0.002597 | 0.000799 | 70 | 0 |
| M5 Max · D | 0.819 | 703 | 0.001911 | 0.002833 | 472 | 0 |

### Can the app still fall behind?

The [admission stress protocol](../admission/README.md) combines measured entry delays with forced resource pressure. Every client processed the same 1,129 inputs on each of four additional runs. These 4,860 requests per row are excluded from the ordinary power comparison. The test kept positions current in the filter when a local image was dropped. All methods still had runs of 13 consecutive stale requests. Gate maximum covers sample entry through the admission decision.

| Client | Skipped | Late commands | Misses | Longest stale run | Worst stale px | Gate max ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · N | 113 | 20 | 133 | 13 | 104 | 1.319 |
| M4 Pro · F | 108 | 10 | 118 | 13 | 104 | 0.152 |
| M4 Pro · X | 112 | 8 | 120 | 13 | 104 | 0.219 |
| M4 Pro · D | 108 | 3 | 111 | 13 | 104 | 0.082 |
| M5 Max · N | 108 | 4 | 112 | 13 | 104 | 0.228 |
| M5 Max · F | 109 | 3 | 112 | 13 | 104 | 0.100 |
| M5 Max · X | 108 | 3 | 111 | 13 | 104 | 0.235 |
| M5 Max · D | 108 | 5 | 113 | 13 | 104 | 0.140 |

### Within each block

Each cost is the median of eight paired percentage changes. Parentheses count pairs with a reduction. The last two columns count pairs in which all four of CPU time, GPU time, physical end footprint and GPU power went down, and how many of these also had no additional misses. The direct renderers run the native motion owner but replace layer mutation and the local compositor with their own final pass. Timing for an on-receipt change on the direct path measures the logical transition, with no Core Animation transaction.

| Candidate vs control | CPU time | GPU time | Process energy | End memory | GPU power | Four | Also kept cadence |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F vs N | −27.08% (8) | −27.59% (8) | −34.70% (8) | −2.43% (8) | −33.27% (8) | 8 | 5 |
| M4 Pro · X vs N | −26.31% (8) | −25.43% (8) | −32.73% (8) | −11.94% (8) | −27.99% (8) | 8 | 4 |
| M4 Pro · D vs N | −28.60% (8) | −6.12% (8) | −32.99% (8) | −13.79% (8) | −21.08% (8) | 8 | 3 |
| M4 Pro · X vs F | +3.97% (1) | +2.90% (0) | −1.24% (4) | −9.75% (8) | +6.34% (0) | 0 | 0 |
| M4 Pro · D vs F | −1.67% (5) | +29.70% (0) | +0.62% (4) | −11.65% (8) | +17.08% (0) | 0 | 0 |
| M4 Pro · D vs X | −3.07% (7) | +25.85% (0) | +3.21% (3) | −2.10% (8) | +9.30% (0) | 0 | 0 |
| M5 Max · F vs N | −26.38% (8) | −29.62% (8) | −30.32% (8) | −5.32% (8) | −5.57% (6) | 6 | 6 |
| M5 Max · X vs N | −34.82% (8) | −10.19% (7) | −29.25% (8) | −6.39% (6) | −13.53% (6) | 4 | 4 |
| M5 Max · D vs N | −30.94% (8) | −11.80% (5) | −34.08% (8) | −13.00% (8) | +2.67% (4) | 3 | 2 |
| M5 Max · X vs F | −4.07% (7) | +11.74% (2) | −1.51% (5) | −1.13% (4) | −10.65% (6) | 0 | 0 |
| M5 Max · D vs F | −5.93% (5) | +23.47% (1) | −6.84% (6) | −8.17% (8) | +2.54% (4) | 1 | 1 |
| M5 Max · D vs X | +6.25% (3) | +3.59% (4) | −5.63% (6) | −6.87% (8) | +10.76% (2) | 0 | 0 |

### Whole-GPU decision

All changes below are mW. Order medians are candidate minus control, classified by which ran first. The pooled difference includes every measured normal interval. Whole-GPU power is a shared meter. For example, during the separate stress blocks on M4 Pro the pooled D reading was 7,727 mW compared with 25.3 mW in normal blocks. No spike is trimmed and the study does not assign it to a particular process. All 48 M4 Pro trials reported nominal thermal state. On M5 Max 39 reported nominal and nine fair.

| Candidate vs control | Lower energy / 8 | Control first | Candidate first | Pooled change | Pass (1) |
|---|---:|---:|---:|---:|---:|
| M4 Pro · F vs N | 8 | -10.7 | -10.3 | -10.5 | 1 |
| M4 Pro · X vs N | 8 | -9.1 | -9.0 | -9.0 | 1 |
| M4 Pro · D vs N | 8 | -6.7 | -7.0 | -6.8 | 1 |
| M4 Pro · X vs F | 0 | +1.4 | +1.5 | +1.5 | 0 |
| M4 Pro · D vs F | 0 | +3.7 | +3.6 | +3.7 | 0 |
| M4 Pro · D vs X | 0 | +2.1 | +2.2 | +2.2 | 0 |
| M5 Max · F vs N | 6 | -25.5 | -37.1 | +41.0 | 0 |
| M5 Max · X vs N | 6 | +9.9 | -137.8 | +154.2 | 0 |
| M5 Max · D vs N | 4 | -1.0 | +36.1 | +73.4 | 0 |
| M5 Max · X vs F | 6 | -49.2 | -72.9 | +113.2 | 0 |
| M5 Max · D vs F | 4 | +9.0 | +17.8 | +32.4 | 0 |
| M5 Max · D vs X | 2 | +36.9 | +146.2 | -80.8 | 0 |

[Raw M4 Pro records](m4) · [M5 Max](m5) · [M4 Pro paired changes](m4/differences.csv) · [M5 Max paired changes](m5/differences.csv)

## Reproduce

The [plan](PLAN.md) records the hypotheses and thresholds. The [host](host.py) uses fixed input, reversed orders, interleaved starts across eight phases and a separate four-block stress schedule. Every run uses a fresh process. The [verifier](report.py) regenerates both tapes, checks the source hashes and the order and cost of all command submissions, recomputes the frame and event statistics, and checks the validation images. One-sided power claims require lower integrated energy in seven or more of eight normal pairs, lower median power in both orders and lower overall pooled power. All meter intervals count. GPU power includes other clients.

From the repository root, audit the saved results with Python 3.9+, a C compiler and `patch`. To collect new results use the [Mac build requirements](../../../README.md#build-on-a-mac). Use an otherwise quiet machine with capture disabled. All commands below operate without a window.

```sh
python3 -B surface/arrival/direct/report.py

./build.sh
./surface/tile/build.sh
./surface/arrival/direct/build.sh
python3 -B surface/arrival/direct/package.py build/final-pass
build/final-pass/Check.command audit
build/final-pass/Check.command results time
cp build/final-pass/KIT.sha256 build/final-pass/results/
python3 -B surface/arrival/direct/report.py build/final-pass/results --write
python3 -B surface/arrival/direct/report.py build/final-pass/results
```

The kit can be copied to another arm64 Mac with the compatible SDK and command line tools. Its manifest covers the Dream objects, both Metal libraries, source, synthetic input and launcher. Use a new output directory each time. `probe` in place of `time` runs the image checks and one stress block. Probes are excluded from the comparisons. For the two published Macs the verifier requires the N readbacks to match the [earlier R images](../cost/README.md) on the same device. When reproducing elsewhere, `--reference` can point to an independently verified event run from that machine.
