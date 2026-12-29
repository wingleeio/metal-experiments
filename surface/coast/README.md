# One transaction for a known ending

After an explicit momentum end the remaining target is known. On a static page, one Core Animation keyframe sequence can move a Metal-painted image to that target. **Across 81 tested motions, all 949 sampled animation images matched the frame-by-frame control byte for byte.** All 81 interruption tests switched immediately to the new position and stayed there. This is a full-size, local [CARenderer](https://developer.apple.com/documentation/quartzcore/carenderer/init%28mtltexture%3Aoptions%3A%29-1cr0b) test on the M5 Max. No window, hidden app or display link was used.

## A setting that changed the answer

The first implementation combined `kCAAnimationLinear` for calculation with a separate `CAMediaTimingFunction` named `linear`. The first key, final key and all exact stops looked plausible. Comparing every frame exposed intermediate errors of up to 0.05255 physical pixels and 12 byte values in one channel. Three samples that should have been at integer positions were off.

The [current code](Layer.h) uses linear keyframe calculation and explicit key times. It leaves the outer timing function unset. [Only one line differs](named-linear/Layer.h) in the first implementation. Re-running the entire measurement removed the differences from manual positioning. This identifies a setting that affected this OS, code and duration range. There is no assumption about the implementation of Apple's interpolation algorithm.

| Core Animation path | Sampled images | Identical to manual | Integer images in error | Largest channel error vs ideal blend | Peak projected position error |
|---|---:|---:|---:|---:|---:|
| Manual positioning | 949 | 949 | 0 | 1 | 0.00257 px |
| Linear calculation plus named linear timing | 949 | 567 | 3 | 12 | 0.05255 px |
| Linear calculation alone | 949 | 949 | 0 | 1 | 0.00257 px |

[Current summary](data/summary.csv) · [First summary](named-linear/summary.csv) · [Individual sequences](data/images.csv) · [Plan](PLAN.md)

## When it applies

[The planner](Coast.h) takes a copy of the native tapered state once the last movement is sampled. It computes up to eight positions with the same nominal period and unchanged end input. It checks direction, finite coordinates, bounds, final position, and maximum remaining travel. The app still owns the input. It must cancel any old layer animation on contact or invalidation. The prepared sequence takes the short route across the document seam using the [two overlapping layers](../../src/Surface.h) sharing one opaque IOSurface. Both layers reference one Metal painting. No coverage is synthesized from a screenshot.

The [reconstruction](capture.py) matches the Q16 position and pending flag at all 87,203 submitted samples in the archived full-window studies. The source input was scripted. Of 312 ends, 212 from 53 static runs qualified. The 100 changing-page cases stay out. The [attempt counts](data/plans.csv) at recorded opportunities include 1,213 tapered attempts up to the first positive exact endpoint across those 212 ends, including 16 zero reports. One successful handoff per end could remove 1,001 subsequent calls. Neither success of the handoff nor the rate of retries on a live display is known. For the four direct card ends, the corresponding count is 22 attempts versus four handoffs, less than 2% of a complete 1,091-update gesture.

The supported use is the retained static layer tree. This path has no narrow telemetry drawable and cannot report a presentation timestamp. It is independent of the full-frame Metal driver. A live app still has to manage transaction time, recontact and interruption, occlusion, the wake race and actual frame feedback. The test changes the distribution of work. It does not eliminate compositor work or measure the response of an actual trackpad.

## What the gate checks

* At each 120 Hz key and halfway between keys, the [hardware check](pixels.m) draws the actual layers into a BGRA8 Metal target. It reads the whole image and compares it with a second renderer's integer images, with linear interpolation in between. The unwrapped position estimate uses the projection between those integer rows. All 261 integer samples on the selected path were exact. There were no repeats or reversals during the moving portion.
* Repeated poses are shared within each geometry. There are 66 distinct recorded plans at the test's decimal precision and 15 extra geometry boundary cases. Each is also interrupted with a new contact position, sampled once immediately and once after the old finish time. That adds 243 images. The [list](data/list.csv), [wide list](data/wide.csv) and [cards](data/cards.csv) each include the manual, animated and interrupted forms.
* The program drives the **offscreen compositor's** sample time explicitly. The manual control sets the transform on every sample. The selected layer receives one update before the first sample. No application transform change occurs during playback. An independent check covers 1,536 plans at eight nominal refresh rates. The image check uses a 120 Hz grid at 2× scale. Mutation wall times from this validation pass include instrumentation and are excluded from the [equal-work cost comparison](COST.md).

## What changed when we charged the compositor?

The [timing study](COST.md) used 212 static ends in their recorded order within each geometry. Each episode starts at the first known sample after the end event and plays the planned sequence at 120 Hz. It is a dense test of the finish alone. Clock periods follow one another without inserting the intervening gestures. Each card launch used 727 images from 132 ends. List and wide-list launches repeated their inputs three and four times to give comparable durations of 792 images from 144 ends and 704 images from 128 ends. Each arm forced **the same number of offscreen compositions**.

48 fresh processes, 35,568 compositions and 296.4 measured seconds. Each value below is the median of eight paired percentage changes from a transform update per nominal tick to a single installation per end. Parentheses count lower pairs.

| Cost | Cards | List | Wide list |
|---|---:|---:|---:|
| Layer updates | −81.8% (8) | −81.8% (8) | −81.8% (8) |
| Total wall time changing layers | −63.7% (8) | −58.7% (8) | −58.4% (8) |
| Update P99 when changing a layer | +71.8% (1) | +139.6% (0) | +131.7% (0) |
| CPU instructions, whole process | −2.4% (8) | −2.5% (8) | −2.5% (8) |
| CPU time, whole process | −4.8% (8) | −1.2% (4) | +1.2% (3) |
| Process energy estimate | +0.7% (4) | −8.3% (8) | −3.8% (6) |
| Gross GPU power | −3.0% (6) | −5.8% (5) | −0.4% (4) |
| CPU path through CARenderer P99 | −10.9% (7) | +9.2% (2) | +19.4% (1) |

An individual install creates a keyframe animation and object arrays. Keep that allocation and transaction work off the Metal callback. The P99 wall time from sample through the CARenderer call went from 289 to 283 µs on cards, 277 to 308 µs on list, and 288 to 334 µs on wide list. Eight calls returned beyond a nominal period from their due times. Three began at least one period late. These are CPU-side times in a harness. The final queue drain is included in process accounting. The CARenderer call alone does not supply GPU completion or presentation time.

Both variants held the same surfaces. Before attaching the local compositor, the median footprints were about 26–28 MiB. After rendering, the test process included the local GPU work and ended around 225–228 MiB. There is no memory win from changing the timing function or reducing layer updates. The process energy estimate is separate from GPU power across the entire machine.

**Validation ran twice.** During the first check, 18 of 727 card images differed from the manual controls that included intermediate half-period samples. No power trial started. The [revised protocol and diagnostic](NOMINAL.md) records the exact condition. Holding the sample ordering fixed, the second gate found the same hashes for manual and keyframed motion at all 2,223 positions, or 4,446 readbacks. Each was also checked against independent geometry. The largest fractional channel discrepancy was one. The maximum position error was 0.00257 px, and integer results were exact. Relative to the earlier half-period controls, the nominal sequence yielded a different hash at 18 card, 15 list and 32 wide-list positions in both arms. A prior sample can matter even when the current position is the same.

[All launch medians](cost/summary.csv) · [Every paired cost](cost/changes.csv) · [Raw CPU and scene timings](cost/trials.csv) · [Whole GPU measurements](cost/energy.csv) · [Inputs and outputs](cost)

## Reproduce

The audit recompiles the small native motion evaluator. It checks both source manifests, every plan, sample order, seam, projection and image comparison. The second group builds a new hardware gate on an Apple silicon Mac with the pinned Dream build tools. Use a new destination.

```sh
python3 -B surface/coast/audit.py
python3 -B surface/coast/report.py

./build.sh
./surface/coast/build.sh
python3 -B surface/coast/audit.py build/new-keyframes
./surface/tile/build.sh
./surface/coast/bench.sh
python3 -B surface/coast/cost.py build/new-layer-cost
python3 -B surface/coast/report.py build/new-layer-cost --write
```
