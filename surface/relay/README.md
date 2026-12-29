# Let the compositor finish movement the app has already received

On the M5 Max the revised handoff moved in the intended direction on **361 of 361** tested steps where application updates were blocked, the reference was moving and the latest input was already in the app. **342 of those images matched the uninterrupted scroll byte for byte.** A manual layer update held the position on all 361. These are 1,531 × 961 images from an offscreen Metal compositor on a local 120 Hz clock. The test has no window, display callback or presentation feedback.

The change helps at the end of a flick. In the steady script, a 50 ms pause just after the final input pushed the four manual stops to 100.0, 87.5, 100.0 and 87.5 ms. The handoff kept them at their uninterrupted **50.0, 37.5, 50.0 and 37.5 ms**. Start the same pause one sample earlier, before the app learns about the input, and *both* versions take the longer times. These numbers cannot replace the [80.88 ms screen measurement](../finish/README.md). They isolate the cost of the app missing a turn after input.

[What if the app misses the first callback?](../arrival/README.md) · [Cost on both Macs](paired/README.md) · [Original plan](PLAN.md) · [Revision plan](OVERLAP.md) · [Pixel failure and fix](GEOMETRY.md)

## Implementation

1. Paint the static scroll group once using Dream and a 32 × 8 Metal kernel. Keep one guarded, 18.02 MiB IOSurface. Divide its presentation into [three overlapping sections](Pages.h) and repeat the one section visible across wrap. Changing a single parent transform moves all four. This avoids app Metal submissions during movement. The system still composites each requested image.
2. At each input, update the same [native scroll filter](../../src/Glide.h) used for the manual comparison. Finger contact immediately takes over and cancels any old animation. The policy never predicts an input. On sparse momentum calculate the remaining *known* positions on a copy of the state. The [plan](Relay.h) admits at most 3.5 physical pixels and 26 keys, with a monotone path to the exact target. Fall back to sampling when those constraints fail.
3. Install one [Core Animation curve](Layer.h) with a fixed endpoint. Pause the app display link until fresh input or another reason to update. New input replaces the old curve in the same transaction. At an interruption the remaining filter state is recovered from the elapsed clock, with a bounded loop. The model layer already holds the endpoint. No callback is required to retire the animation. Constructing the animation does allocate objects.
4. The first handoff, H, required every active increment to be slow or final. One previous, faster increment could delay the handoff until after the app stalled. [J](paired/overlap.patch) can include that increment as soon as any current increment qualifies. All durations and the interpolation stay the same. B keeps manual updates on the same page.

## What moved during a pause

For each sparse momentum or end packet, [gate the application](packets.py) 1 ms before the **second** eligible sample, for 5, 10, 20 or 50 ms. Separately gate it 1 ms before the **first** eligible sample for 50 ms. The test withholds all layer mutations in those intervals and samples the real compositor at the requested dates. This is controlled fault injection. No assumption about how often a scheduler will produce this pattern enters the counts.

| Moving reference samples inside a pause | Count | B manual moved | H first moved | J revised moved | J matched uninterrupted image |
|---|---:|---:|---:|---:|---:|
| Latest packet already received | 361 | 0 | 311 | 361 | 342 |
| Newer input queued during the pause | 74 | 0 | 53 | 59 | 0 |
| Pause begins before the triggering input | 216 | 0 | 95 | 121 | 0 |

Movement requires a changed Q16 position, a changed image hash and a measured displacement in the reference direction. A few changed hashes without changed positions inflated the earlier count based on hashes alone. Equality compares the full BGRA image against the uninterrupted manual cache. The [2,007 rows](paired/stalls/blocked.csv) also include stationary reference samples. There are repeated exposures of the same two scripted gestures. Treat the counts as coverage of these cases, without extrapolating a probability to real users.

* All 206 images in the first row with 5, 10 and 20 ms pauses matched exactly. All 19 misses in the first row occurred during 50 ms tests after an earlier delay to a packet in that gesture. An app can have the latest input while still being behind. The largest position error in that row was 1.495 px rounded up. The separate overlap tests can be off by 6 px.
* Of the 32 [continuous and irregular stops](paired/stalls/endpoints.csv) in the four normal pause tests, 26 ended on schedule with J. The [manual control](stalls/endpoints.csv) finished late on all 32. Six delays remained in legs 2 and 4 of the irregular script where the end is a separate packet with no movement. The slowest exact end with J took **114.57 ms**. The largest immediate step after an irregular 50 ms pause fell from 2.457 to 0.500 px. This measures recovery, without imposing a bound on the error during the pause.
* Without pauses, J changed the layer 982 times for 1,215 requested samples on the continuous trace and 376 times for 469 on the irregular one. The manual path changed it on every requested sample. The [96 clock and interruption checks](paired/stalls/phases.csv) include 32 alignments for each script. Direct contact remains exact. A dedicated seam and touch script covers both directions and both backing scales.
* [B and H](stalls/stress.csv) contributed 21,894 full-size image checks. [J](paired/stalls/stress.csv) added 10,947. Separately the [position sweep](sweep/sweep.json) checked all 3,072 integer origins exactly and one additional fractional origin in every row. With the sectioned source, the maximum channel difference against ideal interpolation was one and projected position error stayed below 0.004 px.

## When to use it

J is for a **stable, opaque scroll group**, with a known 120 Hz clock and dimensions. Rebuild the cache on changes to content, viewport, scale or color treatment. The demo has fixed content and a fixed viewport. A general engine needs eligibility checks for live content, masks, video, nonlocal effects and per-frame script dependencies. The local harness includes compositor timing and sometimes waits on resource reuse. The interactive version uses the AppKit owner and a pausable view display link. It does not run the benchmark loop. Its window timing, event coalescing, adaptive refresh behavior and power on an actual desktop remain unverified.

The [isolated-session host](demo.m) uses J by default when explicitly requested with `./Smooth.command --live --relay`. Space toggles the manual reference and Esc closes. Optional selectors are `--manual`, `--list` and `--screen N`. Read the [WindowServer incident](../INCIDENT.md) first. Keep a work session on the offline path. `./surface/relay/application.sh` builds and checks arguments without opening the host.

## Reproduce without a display link

From the repository root audit the saved measurements using Python 3.9+, a C compiler and `patch`.

```sh
python3 -B surface/relay/sweep.py
python3 -B surface/relay/stress.py
python3 -B surface/relay/report.py
python3 -B surface/relay/paired/stalls.py
python3 -B surface/relay/paired/report.py
```

On the [build Mac](../../README.md#build-on-a-mac), the commands below generate new data. The last check compares new images to saved B and H images from the M5 Max. Use the same compositor environment for that comparison. For a new Mac, follow the [portable comparison](paired/README.md) to render all four clients locally.

```sh
./build.sh
./floor/build.sh --work-only
./surface/tile/build.sh
./surface/relay/build.sh
./surface/relay/application.sh
python3 -B surface/relay/sweep.py build/new-position-check --collect
python3 -B surface/relay/stress.py build/new-pauses --collect
python3 -B surface/relay/run.py build/new-handoff
python3 -B surface/relay/report.py build/new-handoff --write
python3 -B surface/relay/paired/package.py build/ScrollHandoff
build/ScrollHandoff/Check.command --out pixels
python3 -B surface/relay/paired/stalls.py build/new-revised --kit build/ScrollHandoff
```
