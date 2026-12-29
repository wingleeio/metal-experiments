# Identical movement on two Apple GPUs

**Moving an already-painted page took less CPU time and less process memory in all 16 pairs on the two Macs.** GPU time also fell in most pairs. Whole-GPU power only followed consistently on the M4 Pro. Both caches kept the same 140 changes through the four slow endings when checked against recorded M5 Max opportunities. There is no new screen timing for either Mac.

The useful distinction is how much the renderer pays for the same movement. Running a faster integer control can also remove updates that would have made the stop look smoother. To separate the two effects, S, B and F take exactly the same 1,091 Q16 positions and request times. A separately prices the 830 integer redraws from [Scroll](../baseline/REPORT.md).

| Path | Metal work in each replay | Storage | Local compositor |
|---|---|---:|---|
| A · Scroll | Retained integer pass on every update | Two 1531 × 961 viewports | One layer with alternating images |
| S · Subpixel redraw | Direct 32 × 8 compute over the viewport on every update | Two 1531 × 961 viewports | One layer with alternating images |
| B · Full cache | One preparation dispatch, then update the scroll transform | 18.02 MiB | Two layers sharing one IOSurface |
| F · Smaller cache | Same, with [four constant regions](../bands/README.md) collapsed | 10.89 MiB | Eight layers with [contentsCenter](../center/README.md) |

All use the same Dream geometry. The three subpixel arms use the [selected kernel](../tile/README.md) and [shorter taper](../finish/README.md). S is a fresh classic Metal control under the same queue protocol as A. It differs from the original Smooth executable. The local compositor renders to a Metal texture without a window on all four paths.

## Against the same subpixel redraw

Each value is the median of eight paired percentage changes. Counts in parentheses are decreases. **All four** counts blocks in which CPU time, GPU time, whole-GPU power and end footprint all fell together. Process energy is a separate estimate. It is not added to whole-GPU energy.

| Device and cache | CPU time | GPU time | GPU power | End footprint | Process energy | All four |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · B | −41.3% (8) | −32.6% (7) | −33.8% (7) | −32.9% (8) | −34.6% (7) | 7/8 |
| M4 Pro · F | −32.4% (8) | −29.1% (8) | −33.2% (8) | −35.8% (8) | −24.2% (7) | 8/8 |
| M5 Max · B | −38.2% (8) | −32.1% (6) | +14.0% (3) | −34.9% (8) | −38.0% (8) | 3/8 |
| M5 Max · F | −31.5% (8) | −25.4% (6) | −0.4% (4) | −36.8% (8) | −32.2% (8) | 4/8 |

**Prefer B for lower CPU cost.** Moving the smaller page F used an extra 14.4% CPU time on M4 Pro and 7.8% on M5 Max compared with B at the same positions. Prefer F if the page budget requires the 7.125 MiB backing saving. Extra layers also changed GPU time by +5.0% and +8.3% respectively. Compression by itself has no consistent power benefit here. For a changing page or unsupported geometry, keep the redraw path. These results price a long-lived, eligible static group.

## Against the integer Scroll control

The baseline matters. Compared with A, F saved much less memory. This comparison still charges the additional 261 updates. Same block definitions as above.

| Device and cache | CPU time | GPU time | GPU power | End footprint | Process energy | All four |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · B | −24.2% (8) | −46.7% (8) | −43.5% (8) | +0.35% (2) | −29.7% (8) | 2/8 |
| M4 Pro · F | −12.1% (7) | −44.3% (8) | −43.5% (8) | −3.65% (8) | −15.1% (6) | 7/8 |
| M5 Max · B | −18.4% (6) | −44.9% (6) | −3.5% (5) | +2.16% (0) | −20.2% (8) | 0/8 |
| M5 Max · F | −12.0% (6) | −44.0% (6) | +6.1% (4) | −0.80% (8) | −12.6% (8) | 3/8 |

The separate [12-block M5 Max test](../center/README.md) also saw CPU, GPU time and end footprint reductions with F against A. Its device power change went the other way, −2.9% with 7/12 pairs lower. This result failed to repeat.

## Absolute scale

Columns are separate medians. The percentage tables compare within blocks. In particular the unpaired GPU-duration medians on M5 Max give a different ordering. The full distribution is important.

| Device | Path | CPU ms | GPU ms | Whole GPU mW | End MiB | Peak MiB | Process mJ |
|---|---|---:|---:|---:|---:|---:|---:|
| M4 Pro | A | 941.6 | 271.2 | 58.2 | 151.63 | 153.21 | 71.6 |
| | S | 1,223.4 | 213.1 | 49.0 | 226.74 | 229.20 | 83.5 |
| | B | 701.1 | 144.1 | 32.5 | 152.18 | 154.63 | 49.3 |
| | F | 857.3 | 151.3 | 32.8 | 145.61 | 148.06 | 57.9 |
| M5 Max | A | 254.5 | 340.1 | 755.5 | 222.13 | 222.21 | 514.8 |
| | S | 324.8 | 281.0 | 706.0 | 348.75 | 348.79 | 686.9 |
| | B | 206.9 | 287.7 | 1,076.2 | 226.94 | 226.94 | 433.6 |
| | F | 209.7 | 294.3 | 813.4 | 220.35 | 220.40 | 459.4 |

The M4 Pro ran macOS 27.0.1. The M5 Max ran 26.4. Workload, OS and GPU operating conditions differ between the machines. Each table measures a process that also runs a local compositor. S keeps its compute pipeline and viewport renderer alongside that compositor. B and F release the producer after painting. Differences in total process footprint are much larger than the raw surface difference. No runtime memory category is inferred from a texture's nominal size.

Source setup CPU on S/B/F was 14.3/17.5/18.1 ms on the M4 Pro and 12.3/18.0/20.5 ms on the M5 Max. With source setup charged, F's paired CPU reduction against S remained 31.7% and 27.7%. One-time GPU paint was 0.142 and 0.074 ms for F. All setup, warmup and common compositor initialization are outside the timed power readings.

### Power and order

M4 Pro's smaller page saved **16.30 mW** against S in the median pair. The medians for the two execution orders were −16.30 and −15.76 mW. Removing any one whole block left the median between −16.56 and −16.04 mW. Two device readings for A and B in block 5 were much higher than typical at about 1,964 and 1,587 mW. Both remain in the results. Neither was an S or F run.

M5 Max's F against S changed by −3.14 mW in the median pair. Leaving out one block put the estimate anywhere from −31.37 to +25.09 mW. The order medians were −3.14 and +90.28 mW. A reading includes everything using the GPU while that trial runs. The range across individual trials was 420 to 1,627 mW. The data cannot establish how much power this process alone consumed. The [short-interval check](../switch/README.md) brought the readings closer together. Six of eight replays used less energy with F, below the planned minimum of seven. Pooled energy increased.

## Check what moved

[The image audit](motion.py) joins each requested position back to its archived commit, preserving the original zero presentation reports. It uses the output of the current device's local compositor. The result measures whether changing the rendering could introduce a hold or reversal on **those same opportunities**. It cannot establish time to glass for these candidates. The M4 Pro readbacks use the same M5 Max opportunities.

* Each device passed 4,933 whole-frame checks and 6,144 integer sweep frames. The second pass through F at all 830 integer script positions was exact. The two caches each differed from S on 425 fractional images. The maximum channel error from the ideal blend was one value. Projected positions were within 0.00260 physical pixels.
* In the four stop windows the subpixel paths each produced 140 changes, no repeats or reversals, and the same four exact endpoints. The longest interval between changes was 25.0 ms. The worst movement over the slow part was **0.40065 px or less** for S and **0.40225 px or less** for the caches. The largest last step in the caches was below 0.200 px. A produced eight changes, a 216.7 ms gap and a 2 px step.
* There were 11 repeated requested positions across the full subpixel replay. On both machines the two caches each had one hash change at an unchanged 1614.5 px, outside the four slow endings. The change in projected position was below 0.000001 px. A hash difference alone need not be a visible movement.
* The tapered fourth stop reaches 72.55 ms on these opportunities, compared with the original Smooth 80.88 ms. The worst is now the first stop at 76.81 ms. Scroll's slowest measured stop was 32.19 ms. The additional time remains a real cost.

## Timing limits

The command intervals include the local [compositor queue](../center/README.md#what-the-clock-means). Each matched set uses 8 balanced blocks, 32 processes, 32,824 timed images, 48,192 command intervals and 429.46 measured seconds. The meter covered at least 96.2% of every trial. All completed and all results are included.

On M5 Max, every local command group finished within one 120 Hz interval of its requested replay time. On M4 Pro the corresponding overruns were 21/6,640 for A, 27/8,728 for S and 17/8,728 for **each cache**. For F, nine of the 17 were already late at arrival. One crossed the interval at slot reuse, two during submission and five after the host returned but before GPU start. The longest F elapsed time from request to completion was 41.79 ms. A presentation design has to tolerate delays larger than the median. This timing harness preserves all commands and can wait at a slot boundary. A live compositor would need to resample or skip.

| Median of run P99s | S | B | F |
|---|---:|---:|---:|
| M4 Pro submission µs | 1,039 | 622 | 728 |
| M4 Pro GPU µs | 232 | 238 | 187 |
| M5 Max submission µs | 296 | 184 | 193 |
| M5 Max GPU µs | 2,943 | 1,412 | 1,465 |

Neither machine met both the 300 µs submission and 500 µs GPU goals in this experiment. A local overrun is not a measured frame drop. The harness has no display link, drawables or WindowServer presentation feedback. Only the [earlier window data](../baseline/REPORT.md) have actual display reports.

[Plan](PLAN.md) · [M4 Pro comparisons](m4/changes.csv) · [M5 Max comparisons](m5/changes.csv) · [M4 Pro joint counts](m4/joint.csv) · [M5 Max joint counts](m5/joint.csv) · [M4 Pro motion](m4/motion.csv) · [M5 Max motion](m5/motion.csv) · [M4 Pro timing](m4/late.csv) · [M5 Max timing](m5/late.csv)


## Reproduce the comparison

The root checkout includes the measurements. Running these audits uses the saved images and command intervals, a C compiler for the taped input filter, Python 3.9+ and `patch`. They work without a display.

```sh
./Review.command
python3 -B surface/replica/report.py
python3 -B surface/replica/motion.py
python3 -B surface/replica/diagnose.py
```

To run on another Apple silicon Mac, prepare the portable directory from the root with the [pinned Dream toolchain](../../README.md#build-on-a-mac). Only the packaging machine needs the compiler for Dream and the Metal shader library.

```sh
./surface/tile/build.sh
python3 -B surface/replica/package.py build/ScrollCosts
```

Copy the generated `ScrollCosts` directory to a Mac with macOS 26+ and Command Line Tools. Start there. The first command checks pixels. The second repeats that gate before about eight minutes of replay and power measurement. Keep other GPU activity low and screen capture off. The third command rechecks the timing data with no compilation or GPU work. Each collection needs a fresh destination.

```sh
./Check.command
./Check.command --time --out measure
/usr/bin/python3 -B runcheck.py --verify measure
```

The [link script](Check.command) is a template for the generated directory. It checks its manifest first. The kit contains the Dream objects, shaders and synthetic positions. It has no application or gesture recorder. It uses the same optional, undocumented IOReport sampler as the [other measurements](../../floor/REPORT.md). An unsupported meter prevents the timing study. Pixel validation can run by itself.

The [archived kit manifest](m5/KIT.sha256) is identical on both machines. The original M5 Max attempt passed every image and ended **before any timed process**, when the energy sampler returned no bytes in ten seconds. A separate three-sample check succeeded. The complete run used the same binaries, input and gates. New kits allow the meter up to 60 seconds to return the first samples. `--archived` on the packaging command retains the original ten-second limit. The actual replay and sample-coverage rules are unchanged.
