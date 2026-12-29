# What the revised handoff cost on two Macs

The app painted the static card group once with Dream and Metal and then moved it using a transform and 25 animations. CPU time, GPU time and process footprint fell in **16 out of 16 pairs** against a full subpixel redraw, eight per Mac. Whole-GPU power also fell in all eight M4 Pro pairs. It rose in four M5 Max pairs. The [movement experiment](../README.md) explains which delayed updates the animations can cover.

## Equal work

Each trial requested the same **1,215 full-size images** on the same 14.44 s timeline, including gestures and idle gaps. Every client ran the same native input filter and offscreen compositor. There were eight blocks of four trials per Mac. Each client came first twice and preceded each other client four times. Each Mac ran 38,880 timed compositions and recorded 48,600 Metal command intervals. Timing is separate from image readback. All trials count.

| Path | What the app does | App Metal redraws | Layer changes | Animations |
|---|---|---:|---:|---:|
| S | Redraw every viewport with the same 32 × 8 kernel | 1,215 | 1,215 | 0 |
| B | Change the cached image's transform manually | 0 | 1,215 | 0 |
| H | Hand over the remainder once all active increments are slow or final | 0 | 995 | 24 |
| J | Hand over as soon as any increment is slow or final | 0 | 982 | 25 |

S has two viewport surfaces, 11.28 MiB. The three caches each share one 18.02 MiB page across four sections and can release the producer after setup. This explains how they can have a larger source but a smaller final process. S includes the GPU dependency between producing and consuming each new viewport. Its output positions, image size and dates match J. The [original Scroll comparison](../../replica/README.md) is separate and has fewer, integer movements.

## Results

Values are median within-block percentage changes. Parentheses count blocks with a decrease. The last column counts blocks where CPU time, GPU time, whole-GPU power and end footprint *all* fell. Process energy is the separate per-process estimate. Never add it to the device energy reading.

| J compared with | CPU time | GPU time | GPU power | End footprint | Process energy | All four |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | −34.7% (8) | −29.8% (8) | −41.0% (8) | −32.8% (8) | −39.2% (7) | 8/8 |
| M5 Max · S | −35.3% (8) | −32.7% (8) | +3.5% (4) | −34.6% (8) | −36.3% (8) | 4/8 |
| M4 Pro · B | +14.1% (2) | −3.9% (6) | −1.1% (7) | +0.06% (2) | −34.7% (6) | 1/8 |
| M5 Max · B | −2.5% (5) | −4.3% (5) | +3.9% (4) | +0.10% (1) | −3.0% (6) | 0/8 |
| M4 Pro · H | −1.0% (6) | −0.7% (6) | −2.3% (6) | −0.06% (5) | −3.2% (5) | 2/8 |
| M5 Max · H | +1.7% (3) | −1.6% (5) | +7.4% (2) | −0.01% (4) | −3.0% (5) | 0/8 |

* **Most savings come from reuse.** J saves 233 layer changes against B, or 19.2%. This helps the app keep moving when delayed. J also has to build animations, and the local compositor evaluates them. Per-update layer time at P99 rose by 68.7% on M4 Pro and 36.2% on M5 Max. On the M4 Pro total CPU time rose against B despite 2.1% fewer retired instructions. Use B as the CPU control.
* **Preparation counts.** Adding setup CPU and the first GPU paint to replay times, J still saves 34.3% CPU and 29.7% GPU on M4 Pro and 32.8% CPU and 32.6% GPU on M5 Max against S. These sums exclude common compositor initialization and 16 warmup frames. Energy results cover the measured replay only.
* **Earlier test.** On the [first two-client M5 Max comparison](../data/changes.csv), H reduced total layer update time by 9.95% against B. Total CPU time rose by 3.52%, GPU time by 3.65% and GPU power by 3.21%. Changing the layer less often did not establish a lower total cost.
* **Images.** On each Mac, B, H and J produced the same bytes at all 1,215 positions without pauses. All 703 integer images matched S. Of the 512 fractional samples, 472 differed from S. The maximum error from ideal interpolation was one channel level. The maximum error in projected position was under 0.00260 physical pixels. No changed reference image was lost or reversed. This is a within-machine comparison. Rasterized text differs between the OS releases.

## Power and timing limits

The [predefined power check](../OVERLAP.md) required less whole-GPU energy in seven or more pairs, lower median power in both orders and lower pooled power. The M4 Pro met it for J against S. In the pairs where S ran first, J used 24.26 mW less in the median. In the other order it used 22.86 mW less. On M5 Max those numbers were **+6.14 and +111.63 mW**. Four of eight J trials used less energy. The meter covered at least 96.4% of every replay. It reads all clients on the GPU. Its samples cannot identify individual apps.

M5 Max readings varied from 375 mW to 35.53 W. In block six, B, H and J saw over 96% device activity and S saw 33%. Across all eight runs J averaged 5.01 W and S averaged 1.38 W. This includes that block. The medians of the individual run readings were 699 and 729 mW. The median of the *paired changes* was +17.09 mW. A ratio of separate medians would reverse the answer. Twenty-two of 32 M5 Max processes ended at fair thermal state and ten at nominal. All M4 Pro trials ended at nominal. The M4 Pro CPU rail produced missing or implausible values and is excluded from conclusions. The CPU-time comparison uses process accounting.

| Median of trial P99 values | Submission µs | GPU µs | Request to GPU end µs | Over 8.33 ms / 9,720 |
|---|---:|---:|---:|---:|
| M4 Pro · S | 1,052 | 228 | 2,468 | 15 |
| M4 Pro · B | 673 | 252 | 2,406 | 16 |
| M4 Pro · H | 711 | 241 | 2,594 | 18 |
| M4 Pro · J | 685 | 238 | 2,178 | 10 |
| M5 Max · S | 372 | 777 | 2,417 | 47 |
| M5 Max · B | 299 | 462 | 2,221 | 62 |
| M5 Max · H | 232 | 593 | 2,415 | 62 |
| M5 Max · J | 272 | 446 | 1,242 | 65 |

Submission spans slot availability through host return. GPU time is the union of command intervals, including the local compositor. The last column sums **all** late local completions. This test preserves every requested image and can wait on one of two slots. The submitted work never goes to a screen.

On M5 Max, 47 of J's 65 overruns crossed one period between host submission and GPU start. Eleven were late at arrival or because the previous submission was still in progress, four crossed at slot reuse, one on the host and two in compositor execution. The longest was 46.14 ms. Block three alone had 47 late images, 34 while waiting for GPU start. All of J's last four blocks finished within one nominal period. On M4 Pro, J's ten late completions comprise three late arrivals and seven between submission and GPU start. The longest was 16.10 ms. There is **no zero-drop result** for either machine.

[All M4 Pro trials](m4/trials.csv) · [Differences](m4/changes.csv) · [Joint outcomes](m4/joint.csv) · [Timing](m4/late.csv) · [Energy](m4/energy.csv)

[All M5 Max trials](m5/trials.csv) · [Differences](m5/changes.csv) · [Joint outcomes](m5/joint.csv) · [Timing](m5/late.csv) · [Energy](m5/energy.csv)

## Portable comparison

To audit the archive, run `python3 -B surface/relay/paired/report.py` from the repository root. This rechecks the matching manifests, reconstructs the inputs, validates recorded command intervals and power samples, and reproduces the tables. The separate `python3 -B surface/relay/paired/layouts.py` checks [15,976 additional images](layouts/environment.json) of the cards and list with manual and revised movement, including wrap and interruption at 1× and 2×. Each pair matched exactly. The largest projected error was 0.00351 px. The layout test used M5 Max.

To prepare the portable kit on the [build Mac](../../../README.md#build-on-a-mac), use the pinned Dream compiler and run the following commands.

```sh
./build.sh
./surface/tile/build.sh
python3 -B surface/relay/paired/package.py build/ScrollHandoff
```

Copy `build/ScrollHandoff` to an Apple silicon Mac, macOS 26+ with Command Line Tools. Run these from that folder. The first command checks all four renderers on this GPU. The second repeats the image test and measures 32 processes for about nine minutes. Each collection requires a new destination. The final check uses the recorded data.

```sh
./Check.command --out pixels
./Check.command --time --out measure
/usr/bin/python3 -B runcheck.py --verify measure
```

The [kit](package.py) has no AppKit host, window or display link. Keep screen capture off. Power testing depends on the [optional IOReport sampler](../../../lab/energy.m) and requires available energy channels. The image test is independent of it. To repeat the additional layout test on the build Mac use `python3 -B surface/relay/paired/layouts.py build/new-layouts --kit build/ScrollHandoff` after linking the kit.
