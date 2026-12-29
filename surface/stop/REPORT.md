# The cost of filling a 158 ms hole

For offline verification, use `python3 -B surface/verify.py` at the repository root. Live protocols below are for isolated sessions only. A later test was interrupted by a [WindowServer crash](../INCIDENT.md).

**The longest interval between different images at the end of a coast fell from 158.3 to 25.0 ms on both tested displays.** At 120 Hz those are 19 and 3 refresh periods. The short response (map) had already fixed large steps, but exhausted the movement from one packet before the next arrived. Lengthening the response for small, widely spaced momentum deltas bought more continuous motion. It cost more submissions than the short response.

[Protocol](PLAN.md) · [Input](../../lab/fixtures/continuous.csv) · [Response function](../../src/Glide.h) · [Window scoring](../report.py) · [Pixel analysis](positions.py)

## What actually moved

For every reported position during each coast, take the actual Q16 shader uniform, including the preceding position. Re-render each distinct input into a full-size BGRA8 texture on an M4 Pro and an M5 Max. Compare the output byte for byte between linear and indexed shaders and between classic Metal and Metal 4. Hash the pixels to count identical results. Use the contrast between adjacent whole-pixel reference images to estimate the fractional motion. Match each projection to the measured M5 Max presentation timestamp. These are new hardware readbacks of the recorded positions. There is no screen capture or claim about photons reaching the eye.

| Scene and path | Changed / transitions | Longest gap in changes | Peak step px | Median variation per px |
|---|---:|---:|---:|---:|
| List, Glide | 298 / 298 | 158.33 ms | 0.750 | 0.520 |
| List, map | 267 / 267 | 166.67 ms | 0.800 | 0.506 |
| List, extended | 535 / 535 | 25.00 ms | 0.800 | 0.348 |
| List, worker | 554 / 562 | 25.00 ms | 0.446 | 0.286 |
| Cards, Glide | 301 / 301 | 158.33 ms | 0.438 | 0.501 |
| Cards, map | 268 / 268 | 158.33 ms | 0.438 | 0.486 |
| Cards, extended | 568 / 568 | 25.00 ms | 0.403 | 0.238 |
| Cards, worker | 578 / 587 | 25.00 ms | 0.401 | 0.244 |

[List M4](data/contact0-m4-images.csv) · [List M5](data/contact0-m5-images.csv) · [Cards M4](data/contact1-m4-images.csv) · [Cards M5](data/contact1-m5-images.csv). Sixteen stops per row. Variation is the sum of absolute changes in displacement between successive reports divided by total travel. Add zero at both ends and at an interruption longer than 1.5 periods. Smaller values mean fewer or smaller abrupt speed changes. This diagnostic is sensitive to the number of samples. It does not measure human preference.

On each machine, the 790 list and 796 card positions agreed across all four implementations. The two machines use their own [native grayscale glyphs](../../floor/ATLAS.md). The projection stayed within 0.005 px of the uniform. There was **one failed precision check** against an independent, ideal integer-row blend. At list offset 163581293 in Q16, two of 5,184,000 channels differed by two levels. The one-level check held elsewhere. The analyzer prints and checks this exception. No reverse steps were observed. Counting changed *uniforms* would have missed 17 pairs of identical images on the worker path.

## The trade during a flick

Same [M5 Max setup](../REPORT.md), now four blocks of six launches per display. Every path had 20/20 starts, 4/4 turns in the correct direction and 16/16 exact stops per scene. No overshoot, momentum reversal or individual momentum step over one pixel was recorded in those blocks. Only the first five rows per scene timestamp a whole viewport. The surface row timestamps a synchronized edge.

| Path | Clean / 16 | Missing positions | Step errors | First move ms | Direct P95 ms | CPU ms | App GPU ms | End MiB | GPU mW |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [List](data/contact0/summary.csv) Glide | 10 | 40 | 153 | 29.9 | 31.4 | 447 | 472 | 223 | 851 |
| Map | 8 | 35 | 36 | 32.3 | 34.5 | 354 | 513 | 164 | 970 |
| Extended | 6 | 89 | 86 | 32.9 | 36.7 | 437 | 507 | 164 | 853 |
| Private | 5 | 48 | 46 | 30.8 | 34.0 | 401 | 483 | 181 | 830 |
| Worker | 2 | 107 | 97 | 17.8 | 29.5 | 394 | 99 | 155 | 1,242 |
| Surface | 6 | 75 | 72 | 29.9 | 33.7 | 310 | — | 31 | 968 |
| [Cards](data/contact1/summary.csv) Glide | 4 | 59 | 222 | 34.1 | 31.6 | 307 | 151 | 226 | 1,268 |
| Map | 11 | 5 | 5 | 34.3 | 34.4 | 259 | 55 | 166 | 1,290 |
| Extended | 13 | 5 | 4 | 32.8 | 33.9 | 333 | 56 | 166 | 1,327 |
| Private | 13 | 15 | 11 | 31.5 | 36.1 | 328 | 57 | 184 | 1,254 |
| Worker | 11 | 6 | 7 | 16.2 | 24.6 | 324 | 82 | 155 | 1,336 |
| Surface | 14 | 1 | 1 | 34.8 | 35.3 | 315 | — | 33 | 1,269 |

Counts are totals across four launches. Durations, peak percentiles, end footprint and whole-GPU power are medians across launches. Times in the CPU and app GPU columns cover the entire replay after warmup. First movement uses the first nonzero input of a start. Direct age runs from the chosen input timestamp to the reported presentation. No preset wins all columns.

* **Extended vs Glide on [cards](data/contact1/paired.csv)**. Pairing by launch block, total app GPU time fell 62.7% and end footprint fell 26.2% in four of four comparisons. Per positive report, CPU fell 11.1% and GPU time fell 65.8% at the median. CPU time over the entire run fell in only two pairs. The paired median was −3.4% while the unpaired median times above were higher. Whole-GPU power rose in four pairs, median +3.8%. The process energy rate rose 18.2%. Extra coast frames have a cost.
* **Extended vs Glide on the [list](data/contact0/paired.csv)**. End footprint fell 26.4% and CPU per report fell 10.2% at the paired median. Total app GPU duration rose 12.0%. Device GPU power fell in two pairs and rose in two. A 1.6% median decline is weak evidence. The contact shortfall and age worsened.
* **Motion budget**. Only spend distance already reported. For a continuing inertial step of at most two physical pixels separated by over 33 ms, spread it over up to 200 ms with a short acceleration and deceleration. A final small increment can absorb pending movement and finish in six ticks. A new touch cancels the response. The outstanding distance is bounded at 3.5 px. In both scenes the measured maximum grew from 1.94 to 2.69 px. Exact settling still completed sooner. The median slowest stop per replay went from 93.6 to 78.4 ms for the list, and from 92.5 to 75.3 ms for cards.
* **Other choices**. The worker can block for a drawable off the UI thread. It started movement faster on both displays. The private image bought little on cards for 18 MiB more. Surface cut end footprint substantially but startup still allocates GPU resources. Only its edge has timing feedback.
* **Constant motion**. With filters inactive, [cards](data/clock1/summary.csv) had zero gaps and 3,584 positive reports on map, with one gap for Glide. The [list](data/clock0/summary.csv) had 22 gaps on map and one for Glide. Both results differ materially from the [earlier clock run](../REPORT.md). A single run is an unreliable selection rule.

## Critical path

Median of the four launch P99s for extended was 82 µs on the list and 76 µs on cards from the display callback through submission. Both fit the 300 µs CPU target. For app GPU duration the corresponding P99s were 1,497 and 52 µs. Only cards fit the 500 µs GPU target. The list still had 261 zero times out of 4,390 submissions across the whole replay. Cards had 63 of 4,393. Both had zero measured returns past the presentation deadline. A timestamped skip is charged separately from an input position absent in a scored interval. These results rule out describing the result as consistently meeting a 0.1% miss target.

## Irregular input

The [separate mixed replay](data/mixed1/summary.csv) has 16 stops per case across four launches. Extended had no steps over one pixel and a worst gap of 16.67 ms. Glide had two large steps and a 25 ms gap. Short map had six large steps. Extended got 1,469 positive and 74 zero reports against Glide's 1,500 and 60. First motion took 54.6 ms against 46.3. Paired app GPU time fell 63.6% while whole-GPU energy per positive report fell just 0.5%, with improvements in two pairs. This test includes failed presentations even when the final endpoint was correct.

## Rebuild the experiment

Use revision `085e65c` for the measured renderer and the current tree for the extended image checks. Follow the [Mac build instructions](../../README.md#build-on-a-mac) and run `./lab/build-tools.sh`. The [window patch](../cache/window.patch) adds a private texture case to a separate executable. The same executable runs all paths in this group. Use a fresh destination and choose an awake 120 Hz display.

```sh
./surface/cache/build.sh
./surface/cache/window.sh
python3 surface/stop/pair.py contact build/stop-cards --cards --screen 1
python3 surface/report.py build/stop-cards
python3 surface/stop/pair.py contact build/stop-list --screen 0
python3 surface/report.py build/stop-list
```

For the archived traces, regenerate and check the inputs at the current revision. `--stops` selects the odd-size cards. `--stops-list` uses the 1440 × 900 list. `surface/verify.py` also reconstructs the full tables without a GPU.

```sh
python3 surface/stop/positions.py contact0 >build/offsets.txt
./floor/check.sh --stops-list <build/offsets.txt >build/images.csv
python3 surface/stop/positions.py contact0 --readback build/images.csv
python3 -B surface/verify.py
```
