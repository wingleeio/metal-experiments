# Cost and stop time for a continuous replay

**Reusing the painted page reduced all four costs in 12 of 16 M4 Pro pairs and 13 of 16 M5 Max pairs.** Median paired CPU fell 38% and 34%, GPU time fell 33% and 30%, and end footprint fell 33% and 35%. Both devices passed the planned resource test and failed the timing test. The comparison holds movement constant. It answers whether sharing a page saves work when following this trajectory. The local renderer cannot establish what a panel displayed.

Power is the least stable result. M5 Max saved just 5.92 mW pooled. On M4 Pro, whole-GPU differences of several **watts** in three runs dominate the pooled percentage. The median difference by launch order was only 17–18 mW. The [short repeated sections](../guarded/README.md) previously showed a power increase on M5 Max. The full-session and short-section results do not support a universal power saving.

The M4 Pro candidate finished 44 of 19,440 images late (0.226%). The worst stop was 67.07 ms from the last movement. In block 16, leg 3, the final position was scheduled 50.00 ms after that movement. At tick 1,346 the client entered 0.077 ms after the scheduled date and finished layer work at 0.092 ms. The local compositor returned at 15.782 ms. GPU work started at 16.825 ms and ended at 17.068 ms. The missed date was already lost on the CPU. That points to a concrete change to test for clients that can [hand off the exact texture](../../../engine/views/PLAN.md).

## Same commands in fresh processes

Each pair submits the same 1,215 requested images over about 14.4 seconds. The S control issues a new Dream Metal viewport draw at each position and sends it to a local compositor. G uses one full-width Metal-painted page, applies direct contact immediately and installs the [guarded handoff](../phase/README.md) for qualified momentum. Both include the local compositor. Each launch pays for all 1,129 scheduled input deliveries. The [short-interval comparison](../guarded/README.md) uses the same motion owner but a different process lifetime. Only the [earlier window launches](../../baseline/REPORT.md) include screen feedback.

Each Mac ran 16 pairs. All eight starting phases appear in each half in randomized order. For each phase, one pair has S first and one G first. All method-level entries are medians per process except pooled GPU power, which is total GPU energy divided by the total measured duration. The CPU and GPU columns cover the timed event replay. The memory columns are physical footprint after it and across the entire process lifetime.

| Client | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | Pooled GPU mW |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | 1171.0 | 239.7 | 89.4 | 227.1 | 229.5 | 1137.2 |
| M4 Pro · G | 718.9 | 160.5 | 55.5 | 152.7 | 155.1 | 583.6 |
| M5 Max · S | 615.1 | 153.9 | 737.8 | 349.0 | 349.0 | 446.2 |
| M5 Max · G | 413.7 | 120.7 | 503.2 | 228.0 | 228.0 | 440.3 |

Calculate each percentage within its pair before taking the median. Parentheses count reductions in 16 pairs. Four counts pairs where CPU time, GPU time, end memory and whole-GPU power all fell together. Cadence also requires the same or fewer local requests overdue. The device and process counters overlap. Do not add them.

| G vs S | CPU | GPU | Process energy | End memory | Peak memory | GPU power | Four | Cadence |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro | −38.31% (13) | −33.38% (16) | −38.20% (15) | −32.70% (16) | −32.46% (16) | −34.84% (15) | 12 | 7 |
| M5 Max | −34.35% (16) | −29.94% (16) | −33.29% (16) | −34.71% (16) | −34.71% (16) | −4.06% (13) | 13 | 13 |

The [resource test](PLAN.md) requires lower medians in all four primary costs, less GPU energy in at least 13 pairs, lower median power in both orders and lower pooled power. Whole-GPU power includes other clients. Each order column gives a median difference in mW. The timing test requires both P99 thresholds on every G launch and under 0.1% late completions overall. The requirements apply separately to each Mac.

| Mac | Lower joules / 16 | S first mW | G first mW | Pooled mW change | Pooled % | Cost | Timing |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro | 15 | −17.50 | −18.23 | −553.53 | −48.68% | Pass | Fail |
| M5 Max | 13 | −21.24 | −8.48 | −5.92 | −1.33% | Pass | Fail |

### Timing and missed opportunities

Each row covers **19,440** requests. Submit begins when the request enters the app. It includes any delay acquiring a slot and the call into the local compositor. GPU time takes the union of command intervals for the requested image. The worst columns use the highest of the 16 P99s. Other percentiles are medians of launch values. Due runs from the scheduled image request to GPU completion. Contact ages the most recently represented direct input at that completion. It does not measure finger-to-photon latency. The units are microseconds except for the last two counts. A finish over one period late is a miss. This experiment pays for all images, even if they wait for a slot.

| Client | Submit P99 | Worst | GPU P99 | Worst | Due P99 | Contact P50 | Contact P99 | Late | Waits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | 972 | 2461 | 230 | 2473 | 2365 | 7774 | 9767 | 47 | 9 |
| M4 Pro · G | 569 | 1576 | 231 | 1711 | 2030 | 7849 | 9600 | 44 | 11 |
| M5 Max · S | 392 | 431 | 163 | 2300 | 1390 | 7550 | 8843 | 2 | 1 |
| M5 Max · G | 275 | 323 | 258 | 1540 | 1372 | 7591 | 8878 | 2 | 0 |

The [deadline labels](../guarded/README.md#account-for-every-late-request) use the first measured stage that was past one period. Worst ms is the longest completion among overdue requests.

| Client | Previous | Entry | Slot | Host | Start | Producer | Gap | Compositor | Worst ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | 13 | 8 | 0 | 1 | 10 | 1 | 13 | 1 | 53.99 |
| M4 Pro · G | 11 | 8 | 4 | 4 | 15 | 0 | 0 | 2 | 69.84 |
| M5 Max · S | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 12.78 |
| M5 Max · G | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 15.53 |

### The precise stop

For each of the four scored gestures, start at the timestamp of the final source movement. Measure the first local completion with that packet and the first local completion at its exact Q16 target. Both clients have the same movement and therefore the same planned stop. The table presents milliseconds, with one median per leg and the median and maximum across 64 stops for each client. There is no physical presentation timestamp in this comparison. These are scripted deliveries on a shared machine.

| Client | Leg 1 | Leg 2 | Leg 3 | Leg 4 | Median exact | Max exact | Median first | Max first |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | 50.91 | 38.41 | 50.92 | 38.42 | 45.75 | 51.35 | 7.12 | 10.15 |
| M4 Pro · G | 50.93 | 38.44 | 50.95 | 38.45 | 44.71 | 67.07 | 7.15 | 9.81 |
| M5 Max · S | 50.70 | 38.21 | 50.71 | 38.22 | 44.73 | 52.00 | 7.28 | 9.84 |
| M5 Max · G | 50.78 | 38.26 | 50.77 | 38.26 | 44.54 | 51.52 | 7.08 | 9.63 |

[M4 Pro paired costs](m4/paired.csv) · [M5 Max pairs](m5/paired.csv) · [M4 Pro stops](m4/ends.csv) · [M5 Max stops](m5/ends.csv) · [M4 Pro launches](m4/trials.csv) · [M5 Max launches](m5/trials.csv)

## Reproduction

`python3 -B surface/arrival/continuous/report.py` in a full checkout rebuilds the archived tables from the [saved M4 Pro](m4) and [M5 Max](m5) commands and power records. It checks the exact source identities, schedule, installations, receipts, input targets, counters and late work. The inherited log identifiers use R for G and S for redraw.

To collect, first complete [the guarded kit measurement](../guarded/README.md#reproduce-the-checks) in `build/Guard`. Reuse the same kit and its `measure` directory without rebuilding. The collector verifies the program hashes and rerenders every position of the uninterrupted version against the results of the short-section test before it starts the meter.

```sh
(cd build/Guard && /usr/bin/python3 -B ../../surface/arrival/continuous/collect.py longer)
python3 -B surface/arrival/continuous/report.py build/Guard/longer --reference build/Guard/measure --write
python3 -B surface/arrival/continuous/report.py build/Guard/longer --reference build/Guard/measure
```

On another configuration use `--base /path/to/verified-event-results` with each verification command, the same directory as the reference for the short-section test. Always use a fresh collector destination. The collector supports `--probe` for a two-launch check. Probe data may only be verified without `--write`. This workflow uses no application windows.

[Collector](collect.py) · [Audit](report.py) · [Measurement plan](PLAN.md)
