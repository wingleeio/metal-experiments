# What a retained viewport costs with the compositor running

**Caching helped CPU time and process energy. The power result was split.** Compared with an integer render pass, a single Metal paint followed by Core Animation transforms used 20.4% less process CPU and 21.6% less process energy in the median matched pair. This includes all 261 additional fractional-motion updates. End footprint rose 1.2%. GPU power was lower in four pairs and higher in four.

These are M5 Max **offscreen** measurements on macOS 26.4. The [plan](PLAN.md) requires a real CARenderer composition of each recorded position on the GPU. The test process includes the local compositor. It runs no application, display link, window or WindowServer client with visible content. [The earlier window test](../baseline/REPORT.md) and [the renderer alone](../original/README.md) measure different costs.

## Whole replay

All arms use the same four measured strokes on the 1531 × 961 card viewport. A and B use the integer renderer's recorded positions and commit times. C and D use the [tapered schedule](../finish/README.md) derived from Smooth, including retries. Each path pays for the complete target at every position. Each column below is the median of eight fresh processes.

| Path | Composites | Process CPU ms | Process mJ | Device GPU mW | End MiB | Peak MiB | Serial P99 µs |
|---|---:|---:|---:|---:|---:|---:|---:|
| A · original render pass | 830 | 503.0 | 571.7 | 726 | 224.5 | 224.6 | 2,152 |
| B · cached integer | 830 | 294.3 | 323.6 | 689 | 226.6 | 226.7 | 2,143 |
| C · direct 32 × 8 compute | 1,091 | 531.4 | 634.4 | 727 | 350.1 | 350.1 | 2,252 |
| D · cached tapered | 1,091 | 372.3 | 438.1 | 739 | 227.4 | 227.5 | 1,561 |

For the next table, subtract the reference within each block, divide by that block's reference and take the median of eight percentages. Parentheses count lower-cost pairs. These results can differ in sign from ratios of the unpaired medians above.

| Comparison | CPU | Instructions | Process energy | Whole GPU power | End footprint |
|---|---:|---:|---:|---:|---:|
| B vs A, same integer positions | −41.1% (8) | −47.3% (8) | −42.9% (8) | −2.4% (4) | +0.9% (1) |
| D vs C, same tapered positions | −31.4% (6) | −36.8% (8) | −29.4% (8) | +3.1% (4) | −35.1% (8) |
| D vs B, cost of extra motion on the cache | +35.5% (0) | +34.7% (0) | +40.9% (1) | +3.3% (2) | +0.4% (0) |
| D vs A, complete change | −20.4% (7) | −29.1% (8) | −21.6% (8) | −2.0% (4) | +1.2% (0) |
| C vs A, redraw with extra motion | +19.0% (2) | +12.1% (0) | +11.7% (1) | −3.4% (4) | +55.9% (0) |

D vs A reduced the combined encoding, layer update and compositor call P99 by 28.1% in the paired median, with eight reductions. That wall interval **excludes** the explicit synchronization waits. Serial P99 above includes them. Serial completion happened sooner relative to due time at P99 in seven pairs. This is a property of this test harness. Use actual presentation timestamps to evaluate a display.

[All 32 trials](data/trials.csv) · [Summary](data/summary.csv) · [All paired deltas](data/changes.csv) · [Meter](data/energy.csv) · [Execution order and hashes](data/environment.json)

## What the GPU and memory numbers include

* **A and C** render into alternating viewport-sized IOSurfaces. The test waits for the new foreground before changing the layer contents. The median accumulated foreground command durations were 241.9 ms for A and 79.0 ms for C. D and B make no per-frame foreground Metal submission. They both require GPU work for composition. There is no isolated GPU timestamp for the latter in this test.
* **B and D** paint one 1531 × 3074 surface, including two guard rows. Both layers share that surface. The producer queue and renderer are released before the compositor is created. The one-time GPU paint took about 0.11 ms. Source setup CPU was 12.6 / 23.5 / 15.1 / 22.8 ms in A / B / C / D order. Setup is separate from the replay. Short-lived pages may never repay it.
* **Memory** for the source surfaces was 11.28 MiB for the pair of viewports and 18.02 MiB for the shared page. Before composing, process footprint was 6.9 / 26.5 / 7.9 / 26.6 MiB respectively. At that point A and C have never submitted work. After warming both stages C has two kinds of active queue. [Queue first use](../../floor/REPORT.md#when-the-memory-saving-appears) can cost much more than explicit resource sizes alone suggest. The approximately 227 MiB for D includes keeping the test compositor in this process.
* **Synchronization** in the [harness](host.m) includes a queue fence after every composition in every arm. The first two-stage wait in A and C and the final fence are counted in process CPU. They prevent reuse of unfinished surfaces. They can favor caching compared with an asynchronous presentation loop. The cumulative final fence wall time rose from a median 287 ms in A to 790 ms in D. Fence wait includes scheduling delays and cannot be used as compositor GPU duration. These waits do not belong in a display callback.
* **Power** is the whole GPU over complete meter intervals, including other clients. Coverage exceeded 97.5% in every trial. Readings spanned 385–1,380 mW and the gross CPU rail spanned 17–56 W. The process energy estimate has a different accounting boundary. Do not add it to the device readings.
* **Timing** uses 32 processes and 30,736 full compositions over 429.46 measured seconds. Arm order is balanced and the four starts in each block have a common phase relative to an absolute 120 Hz test clock. Eight phases are tested. This is independent of physical display timing. 136 starts were over 1 ms late. Five were more than one period late, all in B. Ten A and ten B compositions finished more than one period after their recorded due times. No work was omitted.

## Did motion survive the extra stage?

The separate validation run rendered and read all 3,842 full-size targets with Metal API validation. Every A and B pair matched byte for byte. Every C and D integer image matched. At the 467 fractional positions, **425 pairs differed**. Each path deviated from the independent linear row blend by at most one BGRA8 code value. The largest position errors projected onto adjacent integer images were 0.00192 pixels for C and 0.00260 for D, rounded upward. The maximum between the two projections was 0.00304 px.

At the 1,079 position changes D introduced no new repeat or reversal over 0.004 px. At one repeated fractional position the cached output changed some bytes while C stayed identical. Both schedules reached the same final integer image. Every timed process also checked its final output. These measurements test rendered geometry. They cannot verify presentation pacing or how a physical flick feels.

[Pair check](data/pixels.csv) · [A](data/A.images.csv) · [B](data/B.images.csv) · [C](data/C.images.csv) · [D](data/D.images.csv)

## Reproduce

The first command audits archived data with Python and a C compiler. Rebuilding and running on hardware needs the pinned Dream compiler, Metal 4 and the local power reader. Choose a fresh results directory each time. Use `--images-only` on the run command for validation without power sampling.

```sh
python3 -B surface/composition/report.py

./build.sh
./surface/tile/build.sh
./surface/composition/build.sh
python3 -B surface/composition/run.py build/new-composition
python3 -B surface/composition/report.py build/new-composition --write
```
