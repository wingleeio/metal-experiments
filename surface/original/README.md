# What the extra 261 draws cost

The [original card replay](../baseline/REPORT.md) gave Scroll 830 submissions and Smooth 1,093. The new finish needs 1,091 at the recorded opportunities. There are two different questions here. Can we make a given set of images cheaper, and does enough of the saving survive the extra 261 draws to justify the change?

| Path | Kernel | Images per replay | Motion |
|---|---|---:|---|
| A · Scroll | Classic retained Metal render pass | 830 | Original integer offsets |
| B · Direct | Direct operations, Metal 4, 32 × 8 | 830 | Exactly the same integer offsets and times as A |
| C · Smooth | Map, Metal 4, 32 × 4 | 1,093 | Original extended response |
| D · Taper | Direct operations, Metal 4, 32 × 8 | 1,091 | Tapered response to small endings |

All four reference the same 1,129 scripted inputs on the same 1531 × 961 card document. The [plan](PLAN.md) schedules original measured commit times, including work that did not make it to the display. A and B keep the original timing. D shortens part of C’s response. The [motion study](../finish/README.md) explains the change and the remaining regressions. This test times rendering into two private textures on an M5 Max, macOS 26.4. It excludes input delivery, filter calculations, AppKit, display callbacks, drawables, the compositor and scanout.

## Tighter replay clock

**The CPU, process energy and memory improvements held up. GPU time and whole-device GPU power got worse.** We repeated the full comparison with the [predefined timing change](PRECISE.md). At each recorded time the harness requests a one-shot absolute timer with less coalescing. The application does not use this timer. Only 39 of 30,752 starts were more than 1 ms late compared with 25,508 on the first clock. None were a full nominal period late, and one D command finished beyond a period from its due time. There were no slot waits. This counts test timing errors, without attributing presentation to an offscreen image.

| Path | Process CPU ms | GPU ms | Submit P99 µs | GPU P99 µs | End MiB | Process mJ | Whole GPU mW |
|---|---:|---:|---:|---:|---:|---:|---:|
| A · Scroll | 148.9 | 166.6 | 107.5 | 990 | 202.9 | 241.0 | 778 |
| B · Direct | 94.2 | 153.2 | 78.4 | 829 | 148.7 | 148.7 | 837 |
| C · Smooth | 121.6 | 231.7 | 77.3 | 913 | 149.3 | 189.7 | 834 |
| D · Taper | 132.1 | 260.7 | 83.0 | 1,092 | 148.7 | 182.1 | 820 |

The top table is the median of eight runs. Below, each cell gives the median of the eight **within-block** percentage changes, with the number of lower-cost pairs in parentheses. Marginal medians and paired percentages can even differ in sign.

| Comparison | CPU | GPU | End footprint | Process energy | Whole GPU power |
|---|---:|---:|---:|---:|---:|
| B vs A, same images | −37.2% (8) | −14.5% (4) | −26.7% (8) | −33.5% (8) | +5.0% (2) |
| C vs A, Smooth | −21.7% (7) | +19.9% (3) | −26.4% (8) | −22.1% (6) | +3.5% (2) |
| D vs A, 261 extra draws | −14.2% (8) | +28.7% (3) | −26.7% (8) | −25.6% (8) | +13.3% (1) |
| D vs C, fractional variants | +10.6% (2) | −2.7% (4) | −0.4% (8) | +3.1% (3) | +4.7% (3) |

**The middle of the distribution hides long GPU intervals.** A's median run-level per-draw GPU time was 135.1 µs and D's was 44.5 µs. Summing all the durations is very different. For example, D's third run took 867 ms of reported GPU time compared with 48 ms in its fifth, even though the two command medians were about 45 and 44 µs. A had 1,237 intervals at least 500 µs long, D had 2,146. The CPU wall interval through submission reached 300 µs on one A command and eight D commands. These are real timing tails. They cannot identify which component of the system caused each delay.

The first and second studies ran at different times with other system activity. Differences across the two studies cannot be assigned entirely to the timer. D's GPU and power regressions in this more accurately paced comparison rule out claiming a repeatable saving in those metrics. The [composition experiment](../composition/README.md) separately charges the extra updates on a Metal-painted layer cache. Its local compositor and serial fences give it a different accounting boundary.

[All tighter-clock trials](precise/trials.csv) · [Cost summary](precise/summary.csv) · [Every paired change](precise/changes.csv) · [Whole-device samples](precise/energy.csv) · [Environment and fingerprints](precise/environment.json)

## Original replay clock

Eight order-balanced blocks, 32 fresh processes, 30,752 submissions, 429.7 seconds measured. Median cost per replay is shown below. Device GPU power includes all GPU users. The process energy estimate is separate.

| Path | CPU ms | GPU ms | Submit P99 µs | GPU P99 µs | End MiB | Process mJ | Whole GPU mW |
|---|---:|---:|---:|---:|---:|---:|---:|
| A · Scroll | 208.9 | 204.7 | 144.7 | 1,457 | 210.9 | 215.0 | 793 |
| B · Direct | 132.9 | 125.2 | 94.6 | 1,577 | 149.7 | 128.4 | 768 |
| C · Smooth | 170.8 | 83.4 | 87.6 | 596 | 150.2 | 160.1 | 769 |
| D · Taper | 167.9 | 119.1 | 86.7 | 1,262 | 149.6 | 163.4 | 806 |

The following are medians of **paired** percentage changes. Parentheses count lower-cost pairs out of eight. Taking ratios of the medians above gives different values.

| Comparison | CPU | GPU | End footprint | Process energy | Whole GPU power |
|---|---:|---:|---:|---:|---:|
| B vs A, same images | −35.9% (8) | −42.2% (7) | −29.0% (8) | −40.1% (8) | −4.6% (6) |
| C vs A, original Smooth motion | −17.4% (8) | −54.4% (6) | −28.8% (8) | −24.6% (8) | −6.1% (5) |
| D vs A, 261 extra draws | −19.5% (8) | −43.7% (5) | −29.0% (8) | −26.6% (8) | −0.008% (4) |
| D vs C, fractional variants | −1.7% (5) | +14.1% (2) | −0.4% (8) | −0.2% (4) | +5.8% (3) |

B raised the GPU duration P99 by 13.5% in the paired median. D vs A lowered it in just four blocks. D saved 61.2 MiB versus A and 0.55 MiB versus C in the paired medians. Most of that first saving comes from switching from an instanced render pass to an indexed compute pass. [Queue memory tests](../../floor/REPORT.md#when-the-memory-saving-appears) showed the effect of warming the two paths. D uses a **larger** scene table than A.

**This clock was late.** Using `mach_wait_until`, 25,508 of the 30,752 encodes began over 1 ms after the requested time. A and B began more than one nominal period late 112 and 105 times. C and D did so 19 and 14 times. No slot waits were necessary. Delays bunch commands together and may change costs and power states. Keep this result separate from the [tighter timing protocol](PRECISE.md). No offscreen overrun counts as a display miss.

[All trials](data/trials.csv) · [Cost summary](data/summary.csv) · [Every paired change](data/changes.csv) · [Whole-device samples](data/energy.csv) · [Environment and fingerprints](data/environment.json)

## What the measurements include

The [original encoder](Classic.h) calls the retained pass from `Scroll.command`. The [harness](main.patch) uses the original queue for this path and the pinned Metal 4 queue for all compute paths. It checks the effective user-interactive QoS class. The host sleeps only in this offline workload generator. When both slots are busy, it records and charges a wait to preserve the workload. In the live code such a slot shortage would decline the update. Each path warms both slots before timing. CPU time includes system time, the replay clock and completion callbacks. GPU time sums command intervals from completion feedback. Submission time starts before encoding and ends after commit returns. The GPU P99 uses individual commands within a launch before taking a median across launches.

[B against A](data/B.images.csv) compares every byte on all 830 consecutive original positions, including repeated images. Both [Smooth](data/C.images.csv) and [Taper](data/D.images.csv) use the independent full-size fractional checks from the [dispatch screen](../tile/README.md). No image comparisons were skipped. The audit below checks original trace hashes, times, positions, row counts, image stream hashes, feedback completeness, slot reuse, energy coverage and every aggregate. The original texture checks used the Metal validation layer. The timing runs disabled it.

## Reproduce

Run the audit on archived files from the project root. The native motion reconstruction requires a C compiler. Rebuilding the executables also needs macOS 26+, Metal tools and the pinned Dream compiler. Use new, empty output paths and run the measurements one at a time.

```sh
python3 -B surface/original/report.py
python3 -B surface/original/precise.py

./build.sh
./surface/tile/build.sh
./surface/original/build.sh
python3 -B surface/original/run.py build/new-original
python3 -B surface/original/report.py build/new-original --write

./surface/original/precise.sh
python3 -B surface/original/precise.py build/new-precise --measure
```
