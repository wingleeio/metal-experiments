# Group closely spaced contacts without delaying every packet

On M5 Max, **M avoided 238 of 240 extra commands per ordinary run and kept median contact readiness below 0.6 ms**. All 9,720 ordinary requests met the texture deadline. The response cost more GPU time than waiting for a fixed submission date. Use [the combined test](../delivery/README.md) to see what happens when the Metal encoder changes too.

## The decision

[DMRate.h](DMRate.h) stores the previous source timestamp and a two-sample counter. With two consecutive intervals below three quarters of a refresh, check if another packet at the most recent rate could arrive before the 1 ms cutoff. Wait only in that case. When waiting, keep the received position in [one pending slot](../lane/DMWindow.h). A new contact can replace it. If the next event never arrives, the one-shot expiry submits the value already held. Clear the history on a new stream, momentum or a gap. Reset it when the display period changes.

The decision uses actual handler return time and prior input timing. It never predicts a future coordinate. [The verifier](measure.py) replays the decision for every packet and checks every output against the full-size Metal readback for the matching pose. This test assumes input delivery is independent of the delayed observer.

## Ordinary input

| Method | Writes per launch | Contact median ms | At interval start / 4,448 | Deadline misses / 9,720 | CPU ms | GPU ms | Process mJ |
|---|---:|---:|---:|---:|---:|---:|---:|
| B on scheduled date | 1,215 | 7.512 | 0 | 0 | 238.8 | 80.7 | 371.8 |
| E on each input | 1,455 | 0.624 | 4,437 | 1 | 258.8 | 126.2 | 368.6 |
| W fixed cutoff | 1,215 | 6.421 | 4,270 | 0 | 227.9 | 79.5 | 349.5 |
| M adaptive | 1,217 | 0.586 | 4,443 | 0 | 203.1 | 113.1 | 347.0 |

M used 13.4% less CPU time, 11.1% less GPU execution and 10.9% less process energy than E by [paired medians](m5/paired.csv). The respective win counts were six, six and seven of eight. Against B the same rule cut CPU time 8.5% but raised GPU time 27.1%. Against W it used 21.3% more GPU time. A fixed cutoff has a real response cost. Keeping it as a backup avoids paying that cost on every isolated packet.

[The summary](m5/summary.csv) uses medians for time and memory, totals for counts, the worst run for CPU and GPU P99 and pooled power. Contact time ends at the later of CPU return or GPU completion and includes only successful dates. A deadline allows one more 120 Hz interval than the stricter start column. The [plan](PLAN.md) requires fewer commands, no increase in missed contact images and at most 0.5 ms extra median latency against E. The ordinary runs met all three.

## What remained expensive

The [decision log](m5/decisions.csv) shows 558 immediate writes on each ordinary run for 796 direct packets. There were two superseded writes and zero timer expiries. This particular input stream did not exercise a missing predicted packet. The native missing-packet test covers that fallback. Do not assume a similar win on a different input device.

Across ordinary runs the median of the run medians for a final contact draw was 64.0 µs. But [319 of 4,448](m5/parts.csv) exceeded 500 µs and accounted for 49.3% of contact GPU time. The worst CPU P99 was 137 µs and the worst GPU P99 was 1,339 µs. M's contact P99 was 1.47 ms against E's 1.32 ms. Both used about 228 MiB. Saving the duplicate work did not fix every outlier.

[Meter samples](m5/energy.csv) varied sharply over time. In the eighth ordinary block, whole-GPU power averaged 12.13 W for M and 3.18 W for E. Pooled ordinary readings were 2.18 and 1.08 W respectively, even though the median of the paired differences in percent favored M by 1.2%. Both channels [failed the energy comparison](m5/meters.csv). Only four pairs used less GPU energy with M. The device was shared. These runs cannot establish lower GPU power.

## Interrupted observer

Each method had 4,860 dates. M missed zero and kept all 2,628 scheduled momentum changes. E lost eight, B and W none. All 184 late M observer calls still had an eligible texture. The observer remained late. M's median contact time was 0.682 ms, E's was 0.646 ms. Both met every contact deadline. M had 559 direct writes per run. The largest reconstructed speed change remained 3 px per tick. See [mandatory motion checks](m5/motion.csv), [endings](m5/ends.csv), [interrupted callbacks](m5/stalls.csv) and [all misses](m5/late.csv).

## Reproduce

```sh
./engine/merge/test.sh
./Metal.command merge audit
./Metal.command merge time
python3 -B engine/merge/measure.py
```

The sanitizer test covers sparse and dense streams, changing rates, new contacts, a missing packet, a delayed timer and invalid inputs. The GPU run uses [the original two-slot producer and three output leases](../lane/README.md). Use `./Metal.command merge kit` and run `./Bench.command time` in the copied directory on a compatible Mac. The last Python command verifies the saved results without launching a window. No physical frame or system-wide scheduling guarantee follows from a texture being ready.
