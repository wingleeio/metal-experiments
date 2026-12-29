# Can the device stay off while the page moves?

**Sometimes.** On M4 Pro, in four sections of sustained whole-pixel motion per replay, the staged view path Q had 168 of 285 complete intervals in the GPU’s OFF state, against zero with a draw. On M5 Max neither renderer had a fully off interval. Both Macs issued zero application GPU commands with Q in those same stretches, with 12,744 requested textures per method per chip.

Across the full replays, paired median CPU and GPU times fell 57% and 57% on M4 Pro, 60% and 65% on M5 Max. The median paired power changes were much smaller than the pooled differences. They were −12.63 mW and −23.91 mW. Omitting one M4 Pro pair can reverse the pooled sign. Three complete command executions fell inside intervals marked entirely OFF in the full M4 Pro traces. None fell inside OFF intervals in the selected whole-pixel stretches. Treat the state counter as supporting evidence at the interval scale.

Q still increased peak memory on M4 Pro and had 84 late or skipped requests against 76. On M5 Max it had eight against 28. These results support avoiding a command when the requested texture is already available. They do not establish a minimum device power or the energy cost of a display. The [last trial](../../engine/lean/README.md) isolates the preparation and storage trade.

## Check the complete gesture first

F draws the final texture. Q uses the staged whole-row views from the [combined trial](../../engine/candidate/README.md) and a compute pass for the fractions. L paints the same views directly. Every method uses the [bounded stop](../../engine/finish/README.md). For Q the 24 pairs come from three trials. L has eight pairs from the [last trial](../../engine/lean/README.md). Never add L and Q as independent pairs. They share eight F runs. For a given chip and method every intended image hash agrees across studies. The direct and staged versions have identical intended pixels.

All percentages below are medians of changes within pairs, measured against F. Parentheses count reductions. Process energy uses the process counter separately from the whole GPU. Each trial starts a new process. The setup columns include CPU setup and GPU painting, respectively.

| Compared with F | CPU | GPU | Instructions | Process energy | End memory | Peak memory | CPU + setup | GPU + paint |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · L | -59.0% (8) | -75.1% (8) | -46.2% (8) | -58.3% (7) | -18.1% (8) | -9.0% (5) | -56.4% (8) | -75.0% (8) |
| M4 Pro · Q | -57.0% (22) | -57.4% (24) | -44.0% (24) | -57.3% (23) | -18.0% (24) | +16.3% (2) | -54.0% (22) | -57.0% (24) |
| M5 Max · L | -61.8% (8) | -60.3% (8) | -49.9% (8) | -57.6% (8) | -21.1% (8) | -15.8% (8) | -56.6% (8) | -60.2% (8) |
| M5 Max · Q | -59.7% (24) | -64.5% (23) | -51.2% (24) | -59.7% (24) | -21.0% (24) | -15.6% (24) | -52.5% (24) | -63.1% (23) |

Each arrow goes from F to the named method. Misses include every expired, skipped or late request. Lost counts requested changes that were unavailable at the deadline in the last 250 ms of each movement through the stop. Longer counts gaps that exceeded the largest planned gap for that ending. Later counts endpoints that stayed off target beyond the scheduled stable end. These checks use the [local motion audit](../playout/README.md). A second chance to show a correct position does not erase the original miss.

| Compared with F | Requests each | Commands | Misses | Lost | Longer | Later | All four | Plus peak | Plus timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · L | 9,720 | 9,714 → 4,037 | 15 → 161 | 0 → 0 | 0 → 0 | 0 → 0 | 6/8 | 3/8 | 2/8 |
| M4 Pro · Q | 29,160 | 29,127 → 12,217 | 76 → 84 | 6 → 7 | 3 → 4 | 0 → 0 | 14/24 | 2/24 | 0/24 |
| M5 Max · L | 9,720 | 9,720 → 4,080 | 8 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 5/8 | 5/8 | 5/8 |
| M5 Max · Q | 29,160 | 29,159 → 12,240 | 28 → 8 | 0 → 1 | 0 → 1 | 0 → 0 | 16/24 | 16/24 | 14/24 |

All four counts pairs with lower CPU time, GPU time, end footprint and measured GPU power together. Plus peak additionally requires lower peak footprint. Plus timing also requires zero candidate misses, lost changes and later endpoints. This last column is a stricter retrospective check on each pair. It does not supersede any study’s original thresholds for device energy or P99.

## When only integer origins are needed

A schedule-only rule finds four periods with 531 changing requests in each 1,215-request replay. Their half-open tick ranges are [289, 423), [655, 787), [1114, 1236) and [1480, 1623). Each period lasts at least one second. Each used a different integer origin at every tick. Both methods must supply an image at every one of those ticks. For energy, retain only complete meter intervals inside those spans and remove a margin of three periods on each side. The margin reduces contamination from neighboring work. It cannot exclude other apps.

| Compared with F | Requests each | Commands | Misses | Meter s | GPU active % | GPU mW | Intervals | All OFF | OFF and zero mJ | Conflicts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · L | 4,248 | 4,247 → 0 | 4 → 54 | 25.13 → 26.23 | 53.84 → 39.95 | 17,769.17 → 13,061.41 | 95 → 99 | 0 → 42 | 0 → 42 | 0 → 0 |
| M4 Pro · Q | 12,744 | 12,731 → 0 | 37 → 18 | 76.17 → 75.79 | 33.78 → 25.72 | 8,555.79 → 7,765.46 | 287 → 285 | 0 → 168 | 0 → 168 | 0 → 0 |
| M5 Max · L | 4,248 | 4,248 → 0 | 0 → 0 | 25.49 → 25.55 | 35.47 → 33.99 | 2,851.04 → 2,936.03 | 97 → 97 | 0 → 0 | 0 → 0 | 0 → 0 |
| M5 Max · Q | 12,744 | 12,743 → 0 | 15 → 1 | 76.37 → 75.54 | 32.82 → 29.37 | 3,236.68 → 1,406.63 | 290 → 287 | 0 → 0 | 0 → 0 | 0 → 0 |

Activity is the fraction of GPUPH ticks outside the OFF state. All OFF counts intervals with neither P1 nor other active state ticks. Conflicts count entire logged command executions inside such intervals. The two clocks and counters have different resolution. An OFF interval alone does not certify an energy saving. These outputs have no downstream texture reader in the timed loop. WindowServer, display or reader costs would require measurements in the actual application.

## How sensitive was power to order and background work?

Every measured interval contributes to the pooled result. Convert the sum of measured millijoules to mW by dividing by the covered seconds. Each arm uses its own measured duration. The primary study tables also report values extrapolated to full replay length. The smaller integer intervals can differ in coverage, so compare their rates. All deltas below are in mW. Negative means less measured power with the named method. First and last split the median paired difference by which method ran first. Omit one is the range of pooled differences after omitting any one pair in turn. No pair was omitted for the reported change. Lower counts pairs with lower average GPU power, followed by the number with fewer active ticks as a percentage of total ticks.

### Full replay

| GPU and trial | Active % | Pooled GPU mW | Pooled change | Median change | F first | F last | Omit one | Lower power | Lower activity |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q · Combined | 25.84 → 7.13 | 5,147.37 → 837.97 | -4309.39 | -656.22 | -2383.77 | -656.22 | -4936.21 to -1281.70 | 7/8 | 8/8 |
| M4 Pro · Q · Ahead | 20.39 → 28.85 | 3,883.73 → 6,169.06 | +2285.33 | -4.71 | +819.18 | -24.33 | +648.81 to +2674.71 | 4/8 | 5/8 |
| M4 Pro · Q · Paint | 52.98 → 50.64 | 18,150.69 → 17,288.23 | -862.46 | -12.12 | -12.84 | +2.28 | -1072.83 to +17.93 | 5/8 | 5/8 |
| M4 Pro · L · Paint | 52.98 → 48.08 | 18,150.69 → 15,230.65 | -2920.04 | -12.72 | +544.30 | -1797.44 | -3969.05 to +427.05 | 6/8 | 7/8 |
| M4 Pro · Q · Pooled | 33.07 → 28.87 | 9,063.52 → 8,103.70 | -959.81 | -12.63 | -12.56 | -13.01 | -1597.01 to +104.58 | 16/24 | 18/24 |
| M5 Max · Q · Combined | 17.23 → 25.96 | 452.84 → 461.61 | +8.76 | -21.50 | -29.89 | -19.40 | -48.48 to +68.32 | 6/8 | 6/8 |
| M5 Max · Q · Ahead | 38.96 → 34.12 | 6,269.63 → 2,070.53 | -4199.10 | -1638.25 | -1841.28 | -1638.25 | -5070.40 to -2171.50 | 6/8 | 6/8 |
| M5 Max · Q · Paint | 30.73 → 33.52 | 2,203.30 → 2,644.43 | +441.14 | -8.48 | -2.17 | -8.48 | -943.14 to +1617.31 | 5/8 | 5/8 |
| M5 Max · L · Paint | 30.73 → 38.35 | 2,203.30 → 3,394.24 | +1190.94 | -15.14 | +30.05 | -43.95 | -500.34 to +1914.59 | 5/8 | 5/8 |
| M5 Max · Q · Pooled | 28.94 → 31.19 | 2,968.23 → 1,723.42 | -1244.81 | -23.91 | -30.69 | -19.40 | -1732.83 to -500.45 | 17/24 | 17/24 |

### Whole-pixel sections

| GPU and trial | Active % | Pooled GPU mW | Pooled change | Median change | F first | F last | Omit one | Lower power | Lower activity |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · Q · Combined | 26.81 → 3.64 | 4,750.20 → 767.95 | -3982.25 | -34.34 | -3275.76 | -33.63 | -4817.85 to -1150.54 | 7/8 | 7/8 |
| M4 Pro · Q · Ahead | 21.07 → 25.32 | 3,307.72 → 6,044.31 | +2736.59 | -25.24 | +44.66 | -64.81 | +615.63 to +3285.50 | 5/8 | 6/8 |
| M4 Pro · Q · Paint | 53.84 → 48.42 | 17,769.17 → 16,559.38 | -1209.80 | -32.93 | -34.77 | -6.64 | -1833.21 to +50.65 | 5/8 | 6/8 |
| M4 Pro · L · Paint | 53.84 → 39.95 | 17,769.17 → 13,061.41 | -4707.76 | -32.65 | +79.36 | -1951.78 | -5529.80 to -1091.45 | 6/8 | 7/8 |
| M4 Pro · Q · Pooled | 33.78 → 25.72 | 8,555.79 → 7,765.46 | -790.33 | -33.45 | -33.42 | -33.63 | -1610.03 to +188.03 | 17/24 | 19/24 |
| M5 Max · Q · Combined | 20.05 → 26.61 | 432.72 → 463.41 | +30.69 | -53.13 | -71.18 | -46.55 | -29.53 to +49.86 | 6/8 | 6/8 |
| M5 Max · Q · Ahead | 43.33 → 31.09 | 6,528.68 → 1,474.70 | -5053.99 | -911.01 | -899.56 | -3336.57 | -5879.82 to -2696.71 | 7/8 | 6/8 |
| M5 Max · Q · Paint | 35.47 → 30.41 | 2,851.04 → 2,290.36 | -560.68 | -39.03 | -91.97 | +21.75 | -1216.03 to +575.60 | 5/8 | 6/8 |
| M5 Max · L · Paint | 35.47 → 33.99 | 2,851.04 → 2,936.03 | +84.99 | -38.19 | -33.58 | -113.19 | -701.65 to +773.28 | 6/8 | 6/8 |
| M5 Max · Q · Pooled | 32.82 → 29.37 | 3,236.68 → 1,406.63 | -1830.06 | -53.13 | -71.18 | -46.55 | -2082.62 to -986.52 | 18/24 | 18/24 |


### Other meter channels during full replays

Thermal shows the number of pairs with matching thermal state codes at the sampled time. A match does not establish identical background activity or a stable clock rate. All runs remain in the comparison. These independent readings describe the shared machine. Some channels were identically zero on M4 Pro and are marked unavailable. The alternate GPU channel can overlap the main GPU reading. Never sum these columns or use the process energy counter to fill missing hardware values.

| Compared with F | Measured seconds | GPU mW | Alternate GPU mW | CPU mW | DRAM mW | Thermal |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · L | 113.31 → 113.23 | 18,150.69 → 15,230.65 | Unavailable | Unavailable | Unavailable | 8/8 |
| M4 Pro · Q | 339.58 → 339.58 | 9,063.52 → 8,103.70 | Unavailable | Unavailable | Unavailable | 24/24 |
| M5 Max · L | 112.16 → 113.69 | 2,203.30 → 3,394.24 | 2,189.44 → 3,380.76 | 42,541.39 → 40,384.76 | 3,506.27 → 3,407.46 | 6/8 |
| M5 Max · Q | 337.84 → 340.22 | 2,968.23 → 1,723.42 | 2,952.78 → 1,713.23 | 46,371.44 → 46,814.44 | 3,533.16 → 3,433.87 | 21/24 |

Recheck the comparisons offline with `python3 -B lab/residency/report.py`. This checks the meter and command log hashes, position sequence, full image evidence, archived time coverage and the complete-run power and activity calculations. Recompute the motion inputs separately with `python3 -B lab/playout/report.py`.

[Analysis plan](PLAN.md) · [Script](report.py) · [Per replay and section](intervals.csv) · [Paired results](summary.csv) · [Hardware sampler](../energy.m) · [Related trial with early images](../../engine/batch/README.md)
