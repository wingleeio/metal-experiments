# Switching the last Metal encoder

**Compute cut end footprint by about 25% for the full page and 28% for the dictionary on both Macs.** Replacing the dictionary draw with the identical dictionary compute pass saved about 37 MiB on M4 Pro and 55 MiB on M5 Max. Both switches also cut median paired CPU time on both chips. The results do not support a universal throughput or power recommendation.

The compute dictionary (K) reached the lowest end footprint, **94.56 MiB on M4 Pro and 142.98 MiB on M5 Max**. Against the full-page draw it cut paired median CPU time by 25.32% and 28.05%, and end footprint by 36.56% and 33.82%. Its GPU time fell 17.44% on M4 Pro and rose 74.30% on M5 Max in the paired comparison. Neither power comparison against that full-page draw passed. K finished all 9,720 normal requests on time on M5 Max, with a GPU P99 above the intended target. It missed **110 of 9,720** on M4 Pro.

### What changed between tests?

We repeated the same F and D draws from the [previous study](../direct/README.md). F went from 7 to 115 misses on M4 Pro and from zero to 21 on M5 Max. The comparison includes unusually busy intervals. The control's pooled device power went from 32.1 to 1,514 mW and from 537 to 9,086 mW respectively. These are different runs on shared hardware. A zero from the earlier run cannot be used to forecast the later one.

Across the four normal methods there were 38,880 requests per chip. On M4 Pro, 7,687 fell into meter intervals averaging at least 5 W and 311 of those missed. The other 31,193 had 429 misses. On M5 Max, 7,562 coincided with at least 5 W and seven missed. Another 31,302 coincided with lower readings and 27 missed. Sixteen M5 Max dates were between meter intervals. All were on time. This 5 W grouping is exploratory. No measured interval is removed from the timing or power scores. A meter interval includes many requests and other GPU clients.

On M5 Max, 19 of the 21 F misses occurred in one run. Across all 21, the submission function returned on time but the GPU started late 13 times. Four GPU spans crossed their deadline, three attempts found no free slot and one submission returned late with a late GPU start. The [individual records](../../../lab/metal/normal.csv) retain each timestamp relative to the due date.

## One pass, two ways

| Source | Draw | Compute | Retained source |
|---|---|---|---:|
| Full Metal-painted IOSurface | F | T | 18.016 MiB |
| Scene dictionary and R8 mask | D | K | 0.819 MiB |

The app needs a final 1,531 × 961 BGRA8 texture. The draw issues one triangle through `scroll_encode`. The [compute functions](write.metal) use the same Q16 coordinate, wrap, fractional filter and inverted output as the [fragment functions](../direct/page.metal). Dream submits `scroll_compute` with 32 × 4 groups and `scroll_lookup` with 32 × 8 groups for the dictionary. There is no extra copy or pass. All preparation waits happen before measurement. Both versions use classic Metal with two bounded submissions and keep the motion owner current even when they skip a request.

The destination is shared so the harness can read it back during validation. The [host](header.patch) switches its usage between render target and shader write. That matters for deployment. A [framebuffer-only drawable](https://developer.apple.com/documentation/quartzcore/cametallayer/framebufferonly) supports rendering and restricts shader writes. A conversion pass, any change in drawable optimization, and the cost of presenting to the display are outside this experiment.

Before timing, each implementation must reproduce all 3,072 integer origins, plus all 703 integer and 512 fractional requests in the motion stream. The comparison requires the same pixels on a matched source within a device, including all per-frame SHA-256 hashes. The two sources have different fractional filters. Their mutual acceptance criterion is the [direct image test](../direct/PLAN.md).

## Results

All four renderers passed the full pixel checks on both devices. T matched F and K matched D exactly. Timing is from separate trials without validation enabled. The [registered plan](PLAN.md) includes every skip. There is no new screen presentation data.

### Normal workload, 1,129 input deliveries per process

CPU and GPU time, process energy, physical footprint and lifetime peak are per-process medians across eight blocks. Pooled whole-GPU power is total GPU energy divided by total elapsed time. The device and process counters overlap.

| Encoder | CPU ms | GPU ms | Process mJ | Pooled GPU mW | End MiB | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 403.9 | 113.4 | 70.6 | 1514.0 | 149.03 | 149.75 |
| M4 Pro · D | 389.9 | 150.0 | 101.2 | 7094.2 | 131.83 | 133.96 |
| M4 Pro · T | 351.1 | 116.8 | 46.9 | 5369.6 | 111.75 | 117.90 |
| M4 Pro · K | 357.8 | 94.2 | 81.8 | 4689.9 | 94.56 | 94.61 |
| M5 Max · F | 319.0 | 272.9 | 352.9 | 9086.4 | 215.91 | 217.06 |
| M5 Max · D | 253.8 | 576.6 | 365.3 | 11711.9 | 198.23 | 198.28 |
| M5 Max · T | 203.8 | 325.2 | 297.3 | 8793.6 | 160.27 | 160.75 |
| M5 Max · K | 204.0 | 248.2 | 271.4 | 9219.6 | 142.98 | 143.17 |

### Cadence and responsiveness

Each line includes 9,720 original requests. The P99 columns are medians of eight per-run P99s in microseconds. Submit covers CPU entry through command return. Due measures request to local output. Contact measures scheduled contact to the end of input handling. Worst is the maximum of request to local output for a submitted command. Skipped requests still count as misses. The timing goals and missed-update limit were not achieved together across both Macs by any path.

| Encoder | Submit P99 | GPU P99 | Due P99 | Contact P99 | Misses | Skips | Longest stale run | Worst ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 252 | 193 | 1867 | 1146 | 115 | 40 | 6 | 26.01 |
| M4 Pro · D | 251 | 276 | 3020 | 4270 | 416 | 139 | 13 | 65.77 |
| M4 Pro · T | 170 | 237 | 1614 | 593 | 99 | 30 | 6 | 37.47 |
| M4 Pro · K | 172 | 84 | 1902 | 3307 | 110 | 34 | 5 | 47.72 |
| M5 Max · F | 139 | 812 | 1455 | 310 | 21 | 3 | 7 | 25.20 |
| M5 Max · D | 125 | 1447 | 1785 | 67 | 3 | 0 | 1 | 12.99 |
| M5 Max · T | 82 | 1530 | 2451 | 43 | 10 | 0 | 2 | 11.57 |
| M5 Max · K | 82 | 1301 | 1443 | 49 | 0 | 0 | 0 | 6.92 |

### Work paired by phase

Figures are the median of the eight paired percentage changes. Parentheses count reductions. Four counts pairs with lower CPU time, GPU time, physical end footprint and GPU power. The last column additionally tests for no increase in missed requests. The median of ratios can differ even in sign from the ratio of medians. On M5 Max, K's unpaired median GPU time of 248.2 ms was below F's 272.9 ms. Only three of the eight matched K runs had lower GPU time.

| Candidate vs control | CPU time | GPU time | Process energy | End memory | GPU power | Four | Kept cadence too |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · T vs F | −20.78% (7) | −3.36% (4) | −20.17% (7) | −25.03% (8) | −2.94% (5) | 2 | 1 |
| M4 Pro · K vs D | −19.06% (7) | −36.27% (8) | −29.92% (7) | −28.38% (8) | −13.86% (7) | 6 | 4 |
| M4 Pro · D vs F | −2.95% (4) | +37.24% (1) | +10.83% (3) | −11.59% (8) | +11.33% (1) | 1 | 0 |
| M4 Pro · K vs F | −25.32% (6) | −17.44% (8) | −24.35% (6) | −36.56% (8) | −7.39% (5) | 3 | 1 |
| M4 Pro · K vs T | −4.19% (5) | −19.46% (8) | −3.43% (6) | −15.37% (8) | −3.20% (6) | 3 | 1 |
| M5 Max · T vs F | −26.13% (8) | +11.14% (4) | −27.19% (7) | −25.79% (8) | +22.51% (2) | 2 | 2 |
| M5 Max · K vs D | −16.70% (6) | +11.67% (4) | −24.78% (8) | −27.86% (8) | −12.46% (5) | 2 | 2 |
| M5 Max · D vs F | −15.19% (7) | +49.72% (0) | −2.31% (5) | −8.19% (8) | +13.97% (1) | 0 | 0 |
| M5 Max · K vs F | −28.05% (8) | +74.30% (3) | −32.81% (7) | −33.82% (8) | +3.71% (3) | 3 | 3 |
| M5 Max · K vs T | −0.01% (4) | +5.49% (4) | −6.35% (5) | −10.84% (8) | −2.10% (4) | 1 | 1 |

### Whole-GPU results

A pass requires reduced energy in at least seven of eight pairs and lower median power in both orders as well as lower pooled power. Only K vs D on M4 Pro passed. The order medians for that pair were −5.4 and −20.3 mW. The pooled difference of −2,404.3 mW must not be treated as an isolated renderer saving. All M4 Pro processes reported nominal thermal state. The M5 Max reported nominal in 24 processes and fair in 24.

| Candidate vs control | Lower energy / 8 | Control first, mW | Candidate first, mW | Pooled Δ mW | Pass (1) |
|---|---:|---:|---:|---:|---:|
| M4 Pro · T vs F | 5 | -1.3 | +0.1 | +3855.6 | 0 |
| M4 Pro · K vs D | 7 | -5.4 | -20.3 | -2404.3 | 1 |
| M4 Pro · D vs F | 1 | +2.7 | +20.1 | +5580.2 | 0 |
| M4 Pro · K vs F | 5 | -1.1 | -2.7 | +3175.9 | 0 |
| M4 Pro · K vs T | 6 | -0.8 | -1.8 | -679.7 | 0 |
| M5 Max · T vs F | 2 | +150.5 | +77.3 | -292.8 | 0 |
| M5 Max · K vs D | 5 | +12.2 | -162.5 | -2492.3 | 0 |
| M5 Max · D vs F | 1 | +70.4 | +2976.9 | +2625.5 | 0 |
| M5 Max · K vs F | 3 | -92.1 | +15748.0 | +133.2 | 0 |
| M5 Max · K vs T | 4 | -169.4 | +3916.9 | +426.0 | 0 |

### Fresh process costs

Source size includes the allocated size of the backing plus any map or atlas. The full page needs one GPU paint. The dictionary has no page texture. Ready is the footprint at the end of setup before warmup. Count all driver and process costs when choosing a path.

| Encoder | Source MiB | Setup wall ms | Setup CPU ms | Paint GPU ms | Ready MiB | End MiB | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 18.016 | 46.65 | 16.70 | 0.214 | 91.86 | 149.03 | 149.75 |
| M4 Pro · D | 0.819 | 42.26 | 13.16 | 0.000 | 7.11 | 131.83 | 133.96 |
| M4 Pro · T | 18.016 | 48.08 | 16.76 | 0.214 | 80.06 | 111.75 | 117.90 |
| M4 Pro · K | 0.819 | 42.60 | 12.54 | 0.000 | 7.11 | 94.56 | 94.61 |
| M5 Max · F | 18.016 | 48.67 | 21.92 | 0.110 | 127.56 | 215.91 | 217.06 |
| M5 Max · D | 0.819 | 39.39 | 15.82 | 0.000 | 7.79 | 198.23 | 198.28 |
| M5 Max · T | 18.016 | 47.51 | 21.54 | 0.110 | 137.57 | 160.27 | 160.75 |
| M5 Max · K | 0.819 | 41.94 | 16.09 | 0.000 | 7.76 | 142.98 | 143.17 |

### Stress workload

These rows include 4,860 requests per device and method. The [delayed-entry and busy-slot script](../admission/README.md) is independent of the normal results. The longest stale sequences survived each encoder change.

| Encoder | Skipped | Late commands | Misses | Longest stale run | Worst stale px | Gate max ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 110 | 8 | 118 | 13 | 104 | 0.348 |
| M4 Pro · D | 109 | 6 | 115 | 13 | 104 | 3.121 |
| M4 Pro · T | 111 | 7 | 118 | 13 | 104 | 0.699 |
| M4 Pro · K | 109 | 6 | 115 | 13 | 104 | 0.429 |
| M5 Max · F | 108 | 4 | 112 | 13 | 104 | 0.300 |
| M5 Max · D | 108 | 3 | 111 | 13 | 104 | 0.365 |
| M5 Max · T | 108 | 3 | 111 | 13 | 104 | 0.516 |
| M5 Max · K | 108 | 4 | 112 | 13 | 104 | 0.173 |

[All M4 Pro trials](m4) · [M5 Max](m5) · [Paired changes on M4 Pro](m4/differences.csv) · [M5 Max](m5/differences.csv)

## Reproduction

```sh
python3 -B surface/arrival/dispatch/report.py
./Metal.command dispatch audit
./Metal.command dispatch time
```

The first command checks the archived results without running a GPU. The latter two require the [build environment](../../../README.md#build-on-a-mac). Use [the kit](../../../lab/METAL.md) to repeat on another Mac. The verifier checks per-frame hashes and schedules, recomputes costs from the original records and requires each archived render pass to match the previous [direct study](../direct/README.md) on that machine. For fresh measurements specify the prior results directory with `--reference` when available.
