# What the local compositor actually cost

On the M5 Max, the full cache B completed **261 more updates** than the retained integer control A. It took **20.2% less CPU time, 39.5% less GPU time and 27.0% less process energy** over the whole replay. All three fell in every one of 12 paired comparisons. The app paid 4.84 MiB more in the median pair at the end. The smaller cache F erased that increase at the cost of some CPU and energy savings. This comparison uses actual Metal command timestamps for both the redraw and the local compositor.

**No live presentation took place.** The offscreen host renders all positions, including late ones. It has a different memory footprint, queue and scheduling model from a browser or WindowServer. The [cross-device comparison](../replica/README.md) also tests a subpixel redraw at exactly the cache's positions and times.

## Per replay on M5 Max, macOS 26.4

The six paths use identical 1531 × 961 cards and the same 1,129 scripted input events. A uses Scroll's 830 integer commits. All other paths have the 1,091 [tapered](../finish/README.md) positions, dates and idle gaps. Medians of 12 complete runs per path follow. Times cover the 13.42 s replay after warmup. The last column includes other GPU clients.

| Path | Source MiB | CPU ms | GPU ms | Process mJ | End MiB | GPU mW |
|---|---:|---:|---:|---:|---:|---:|
| A · Two viewport render targets | 11.28 | 325.1 | 357.7 | 540.3 | 222.49 | 881 |
| B · Full page, 2 layers | 18.02 | 213.0 | 200.0 | 409.0 | 227.22 | 695 |
| C · Two bands, 10 layers | 14.27 | 242.3 | 231.0 | 447.2 | 224.27 | 694 |
| D · Four bands, 18 layers | 10.89 | 259.9 | 225.1 | 537.4 | 220.68 | 841 |
| E · Two bands, 4 layers | 14.27 | 223.4 | 259.9 | 468.1 | 224.01 | 1,007 |
| F · Four bands, 8 layers | 10.89 | 255.9 | 200.5 | 463.6 | 220.72 | 892 |

The source is measured IOSurface allocation. End footprint includes the local compositor. It cannot be substituted for the app-only footprint in the [window study](../baseline/REPORT.md). The process and device energy readings have different scopes. Do not add them.

## What changed in matched blocks

Each cell is the median percentage difference within the 12 blocks. Parentheses give the number of decreases. Percentages can differ from ratios of the preceding medians, including in sign.

| Subject vs reference | CPU time | GPU time | Process energy | End footprint | Device GPU power |
|---|---:|---:|---:|---:|---:|
| B vs A | −20.2% (12) | −39.5% (12) | −27.0% (12) | +2.17% (0) | −3.4% (9) |
| C vs A | −11.8% (10) | −39.7% (10) | −16.3% (9) | +0.74% (2) | −9.8% (12) |
| D vs A | −8.4% (9) | −25.3% (9) | +1.5% (5) | −0.78% (12) | −1.4% (7) |
| E vs A | −15.3% (11) | −41.5% (9) | −11.2% (10) | +0.73% (2) | −3.8% (9) |
| F vs A | −12.4% (11) | −40.7% (10) | −10.4% (8) | −0.76% (12) | −2.9% (7) |
| E vs C | −4.4% (9) | −7.1% (9) | +1.3% (6) | −0.11% (7) | +5.2% (5) |
| F vs D | −5.4% (7) | −8.3% (9) | −13.9% (9) | +0.01% (4) | −4.1% (6) |
| E vs B | +10.2% (5) | +5.3% (4) | +17.7% (2) | −1.42% (12) | +0.3% (6) |
| F vs B | +9.4% (4) | +10.3% (5) | +16.2% (2) | −2.88% (12) | +3.7% (6) |

* B is the first choice for CPU efficiency. F is useful under memory pressure. F cuts page storage from 18.02 to 10.89 MiB. Using eight layers saved 22.0% of retired instructions against D in the paired median. In all twelve pairs F still retired more instructions than B.
* C gave the strongest device-power result against A. Its median paired difference was −96.7 mW and all pairs were lower. The C–B power difference was −0.09%, split six each way. Among multiple exploratory choices this is weak evidence for compression itself reducing power. Individual trials ranged from 380 to 1,684 mW and GPU active time from 12.9% to 51.8%. CPU power ranged from 13.1 to 50.4 W. No external GPU activity was subtracted. F vs A ranged from −452 to +913 mW. A reliable reduction on a physical display needs separate evidence.
* Source setup CPU medians were 13.1 ms for A, 19.0 for B and 20.9 for F. A did no up-front GPU paint. B spent 0.111 ms on it and F spent 0.074 ms. Adding those measured source costs to the replay still gives B a CPU and GPU time reduction of 17.3% and 39.2%, respectively, and F a reduction of 9.7% and 40.7%. This sum excludes common compositor initialization and the 16 warmup images. The process and power results cover the timed interval only.

[Complete measurements](data/trials.csv) · [All 15 pairings](data/changes.csv) · [Medians](data/summary.csv) · [Raw energy](data/energy.csv)

## Pacing and backpressure

The following are medians of the per-run 99th percentiles in microseconds. Submission is wall time from slot availability through the end of the host call. GPU time merges the foreground and composition spans of a single image. Due to completion includes scheduling delay since the intended call time. The final two columns are counts summed over all runs.

| Path | Submission | GPU | Due to completion | Complete after 8.33 ms | Waits at slot reuse |
|---|---:|---:|---:|---:|---:|
| A | 337 | 2,088 | 2,881 | 18 / 9,960 | 1 |
| B | 190 | 922 | 1,350 | 0 / 13,092 | 0 |
| C | 242 | 1,243 | 1,722 | 0 / 13,092 | 0 |
| D | 234 | 1,447 | 1,752 | 1 / 13,092 | 0 |
| E | 200 | 1,450 | 1,717 | 0 / 13,092 | 0 |
| F | 243 | 1,519 | 1,774 | 0 / 13,092 | 0 |

B and F both stayed under 300 µs at the median submission P99. All six exceeded the proposed 500 µs GPU P99. Finishing a local command within one period does not establish that a drawable was shown or that the request had a whole period available. There are no display deadlines, presentation reports or physical input latencies in this table.

## What the clock means

The [host](bench.m) passes a [queue wrapper](MeasuredQueue.h) to [CARenderer](https://developer.apple.com/documentation/quartzcore/carenderer/init%28mtltexture%3Aoptions%3A%29-1cr0b). It forwards to the same Metal command queue as the foreground pass, records the returned command and verifies one such command per composition. A signals a Metal event from the producer and waits on the GPU before sampling the IOSurface. The CPU can continue. The previous [serial host](../bands/README.md) used explicit handoff and fence waits. In this version a slot can stall the harness only if it is being reused while its old command remains incomplete. The harness finishes all remaining work at the end.

The [audit](report.py) merges the intervals from GPUStartTime to GPUEndTime of all participating commands within a run. It removes overlaps, including between neighboring frames, and omits gaps. A command can itself include stalls. This is elapsed time under the timestamps, not active cycles, energy or a claim about other compositor queues. The largest overlap removed in a replay was 0.963 ms. Queue delay is a lower bound from the first submit call's return to GPU start, clipped to zero if work started before return. The signed gap from the app command's end to the compositor command's start is recorded separately for A.

## Gates and reproduction

The [plan](PLAN.md) assigned 72 fresh processes to 12 blocks. Each arm occupied each ordinal twice and came before each other arm six times. The test completed 75,420 timed images over 966.27 measured seconds. All runs finished in nominal or fair thermal state with at least 96.3% coverage by complete meter intervals.

The two new layouts use [contentsCenter](https://developer.apple.com/documentation/quartzcore/calayer/contentscenter) in [contentsRect](https://developer.apple.com/documentation/quartzcore/calayer/contentsrect) and [change sampling at integer positions](NEAREST.md). The filter changes are charged to E and F. The first five probes had missed an error at offset 241. The final tests required all 24,576 integer sweep images to match exactly, at both 1× and 2×. The extra 7,422 workload images covered all measured schedules plus the list and a narrow edge case. No new holds or reversals appeared. At fractional positions E and F differed from B on 175 and 240 card images respectively. Maximum channel error vs an ideal blend was one and projected error stayed below 0.00260 physical pixels. [Pixel checks](data/pixels.csv)

From the repository root, the first command checks the saved data. For hardware reproduction use the [Mac toolchain](../../README.md), run without capture and choose a fresh output directory. The final command only builds the optional app and checks argument parsing.

```sh
python3 -B surface/center/report.py
./build.sh
./floor/build.sh --work-only
./surface/tile/build.sh
./surface/center/build.sh
python3 -B surface/center/run.py build/new-center --images-only
python3 -B surface/center/run.py build/new-timing
python3 -B surface/center/report.py build/new-timing --write
./surface/bands/application.sh
```

For a separate isolated session, `--bands 4 --center` selects F and `--bands 2 --center` selects E. The `--bench` control uses the same full-width cache without stretching. Both sides time only a one-column edge in that launcher. Read the [incident](../INCIDENT.md) first. This experiment gives no evidence that launching windows is safe on a desktop in use.
