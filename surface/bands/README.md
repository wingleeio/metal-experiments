# A smaller source for cached scrolling

On the M5 Max, an immutable 1,531 × 3,074 card page fit in **10.89 MiB** instead of **18.02 MiB**. The renderer found four strips by inspecting the Dream drawing commands and painted just 907 columns. Every output row still had 1,531 columns. The final process footprint fell by 6.35 MiB in the median pair against the full cache. This version spent more CPU time to move the extra layers. The [next comparison](../center/README.md) measures the GPU work of the local compositor and tries a layout with fewer layers.

## What qualifies

[Plan.h](Plan.h) excludes glyph cells, item edges and both adjacent guard columns before choosing a constant span. A span is constant **across** each row. Colors can change between rows. [Cache.h](Cache.h) narrows the eligible rectangles and builds a compact index directly from the narrowed geometry. The Metal kernel paints the smaller IOSurface once. No full-size intermediate texture or CPU pixel scan is required in the application. The static path releases the producer after setup. A pair of vertically overlapping layer groups share the same image to implement wraparound. The application changes the scroll transform of their common parent. A separate view on each side of a compressed region retains the unchanged pixels at 1:1.

This is specific to an opaque group whose entire drawing vocabulary is known. The geometry test considers every glyph cell even if all the ink is elsewhere. It cannot prove that an arbitrary web image, mask, shader or backdrop has constant columns. Ineligible or small runs keep their original width. The experimental app falls back to a full-width paint if planning fails or the scale is outside the checked set. A real page needs invalidation when content changes.

## Serial test

The [plan](PLAN.md) and [two rejected layouts](ALIGN.md) preceded the measurement. All 32 processes replayed the same 1,129 recorded script packets over 13.42 s each. The retained control used the 830 integer updates actually submitted. The other three used the same 1,091 subpixel updates including a [tapered end](../finish/README.md). The host used the recorded submission schedule, an explicit wait between the producer and local compositor when needed, and a completion fence after each composition. CPU totals charge those waits and the host. Each row gives medians from eight runs. Setup refers to source preparation. The process energy estimate excludes that preparation.

| Arm | Storage columns | Layers with pixels | Source surface MiB | Setup CPU ms | Replay CPU ms | Process mJ | End MiB | Device GPU mW |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A · Retained pass | 1,531 | 1 | 11.28 for two viewports | 14.32 | 518.62 | 556.20 | 224.59 | 786 |
| B · Full cache | 1,531 | 2 | 18.02 | 23.22 | 396.27 | 437.33 | 227.60 | 719 |
| C · Two bands | 1,199 | 10 | 14.27 | 25.27 | 417.46 | 472.09 | 224.53 | 678 |
| D · Four bands | 907 | 18 | 10.89 | 24.47 | 420.27 | 488.51 | 221.27 | 746 |

Median percent changes below compare within each block. Parentheses count blocks with a decrease. GPU mW covers every GPU user. The process estimate and whole-device GPU power overlap in time and cannot be added.

| Candidate vs reference | CPU | Instructions | Process energy | End footprint | GPU power |
|---|---:|---:|---:|---:|---:|
| B vs A | −24.4% (8) | −29.6% (8) | −20.6% (8) | +1.31% (0) | −5.4% (6) |
| C vs A | −21.0% (7) | −7.9% (8) | −15.1% (8) | +0.02% (3) | −10.0% (7) |
| D vs A | −17.8% (8) | +13.4% (0) | −12.2% (8) | −1.48% (8) | −4.1% (5) |
| C vs B | +5.0% (2) | +30.8% (0) | +8.3% (1) | −1.35% (8) | −2.2% (5) |
| D vs B | +6.6% (2) | +61.1% (0) | +14.6% (0) | −2.79% (8) | +1.2% (3) |

D reduced surface storage by 39.55% compared to B. The extra work is measurable. The application's layer mutation and transaction time grew by 5.9% and the local render calls cost 13.2% more wall time. Device GPU power ranged from 389 to 4,240 mW and CPU power from 49.8 to 59.8 W. Changes of a few percent in the device reading do not support a claim about the incremental power of this application. There is no timestamp for the compositor command in this first test. A fence interval combines encoding, scheduling, waiting and GPU work.

[All trials](data/trials.csv) · [Summary](data/summary.csv) · [Paired changes](data/changes.csv) · [Sample intervals](data/energy.csv)

## Image checks

The app test uses the same scale, guard rows and wrap as the comparison. The separate [offline harness](run.py) compared the actual Metal source byte by byte with the full-width paint, and rendered 20,008 complete output images under Metal validation. **All 14,158 integer images were exact.** Fractional images differed from the original cache in 1,367 cases across scenes and scales. Maximum error from an ideal blend was one channel value. The maximum projected error was 0.00260 physical pixels. No previously distinct movement collapsed or reversed above the 0.004 px tolerance. Two unchanged offsets at 1× acquired a different hash, one in C and one in D. Treat these as rounding differences. The new layouts cannot be called byte identical at fractional positions. [Every workload](data/pixels.csv)

[Native layout tests](../../tests/bands.c) cover 2,240 page configurations, adversarial input and glyph boundaries. The [integer sweeps](alignment) also check all 3,072 integer scroll origins on the selected shapes. The resulting acceptance is limited to these layouts and this hardware.

## Reproduce

From the repository root, the first command rebuilds the report from the archive. Hardware reproduction requires the [Mac build](../../README.md), a new output directory per run and the local power sampler. The optional history sweep keeps the failures of the earlier layouts visible. The cost run repeats its own pixel checks.

```sh
python3 -B surface/bands/report.py
./build.sh
./floor/build.sh --work-only
./surface/tile/build.sh
./surface/bands/build.sh
python3 -B surface/bands/sweep.py build/new-sweeps --history
python3 -B surface/bands/run.py build/new-band-images --images-only
python3 -B surface/bands/run.py build/new-bands
python3 -B surface/bands/report.py build/new-bands --write
./surface/bands/application.sh
```

The last command only builds the isolated-session app and checks its configuration. The `--bands 2` and `--bands 4` options on Smooth select a compressed page. With `--bench` the reference is the same full-width cache and motion. Both use a one-column timing strip. That strip carries timing for one edge only. There is no window validation of these layouts. Read the [incident report](../INCIDENT.md) before considering any live session.
