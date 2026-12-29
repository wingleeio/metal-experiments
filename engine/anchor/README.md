# Which pause actually delayed the last pixel?

**Keep the ordinary 1 ms guard.** Letting the input handler work during a missed display callback recovered three of four late endings without changing the [motion code](../entry/README.md). Changing the guard as well recovered the fourth on this schedule. It also caused a visible hold on another schedule.

For each pause, [the scheduler](lanes.py) retains exactly the same blocked callbacks and changes only when it services the input. No callbacks are inserted, and a missed callback still counts even if the layer moves. The test uses the 120 Hz clock of a local Core Animation compositor. These are controlled interruptions of the application side. They do not measure macOS scheduling.

* **Linked** withholds incoming packets as well as display callbacks. The four late endings are the second and fourth gestures of the irregular input at 20 and 50 ms. The last packet in each case was a separate end marker with no displacement, sent 14.5 ms after the last change. On the 50 ms pauses, both end markers reached the handler after their normal stop date. On the 20 ms pauses, the handler still had to finish part of the old movement.
* **Split** withholds display callbacks but services input on time. This models the case with a responsive event handler. The earlier code still missed one 50 ms ending by two intervals. Packet 128 was available 0.93 ms before the first missed sample. The normal handoff required at least 1 ms, and packet 129 superseded it.
* **Before** starts a 50 ms pause before the triggering packet is available. Both policies missed all eight original dates. The app cannot schedule a response to unknown movement.

## Why the new rule failed

C is the [cadence control](../entry/RULE.md). K attempts to keep the existing first key when there is less than 1 ms of lead on a moving layer. The [anchor check](DMAnchor.h) reconstructs the prior curve, rejects an exhausted or inconsistent clock and requires the same direction. The first changed key is at least one full period away. A second packet before that key is recomputed from the same baseline. Contact still cancels it.

The [native comparison](comparison.csv) counts each endpoint against its own uninterrupted schedule. The [full record](endings.csv) also compares both policies to the original date and gives the first stable visual match separately from the accepted endpoint. A hold is the number of unchanged opportunities between successive changes, excluding the rest interval. The new policy had no later accepted or visual stop, new reversal or new step over a pixel in either the last 250 or 400 ms through rest.

| Schedule | Service | Endings | Late C | Late K | Recovered | Longer hold | Larger final step | Extra installs |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Original | Linked | 32 | 4 | 4 | 0 | 0 | 0 | 1 |
| Original | Split | 32 | 1 | 0 | 1 | 0 | 0 | 1 |
| Shifted | Linked | 1,280 | 358 | 357 | 1 | 8 | 1 | 2 |
| Shifted | Split | 1,280 | 112 | 91 | 21 | 24 | 10 | 13 |

The shifted series uses eight other phases, five other interruption start offsets, two inputs, four durations and four endings each. Its [work counters](work.csv) include the added installs, callback changes and early handling. The new rule consumed available movement sooner. At one phase it exhausted that movement six samples before the next change.

## Check the rendered output

On M5 Max the [offscreen check](layer.py) collected 41,084 new full-size Metal images. Alongside 17,238 recorded controls that makes 29,161 paired positions. Every shared coordinate matched byte for byte. The [example checks](layer/examples.csv) cover the worst increase in hold, worst increase in speed change, and greatest recovery for each interruption model. At 1,080 µs of clock phase and a 748 µs shift, both versions of gesture 3 finished on tick 1,351. The old version kept moving. The new one held the exact same image for six additional ticks. **At 120 Hz that adds 50 ms to the interval between changes.** This failed the [selection rule](PLAN.md).

From the checkout, `python3 -B engine/anchor/compare.py` rebuilds the native comparison and `python3 -B engine/anchor/layer.py` checks the saved readbacks. For new local images on the build Mac, run the following with a fresh output directory.

```sh
./surface/tile/build.sh
./engine/entry/application.sh
./engine/anchor/application.sh
python3 -B engine/anchor/layer.py build/anchor-repeat --collect
```

The comparison against archived controls requires identical C build hashes. The application script only checks argument handling. The image program renders into textures without opening a window.

[Image deltas](layer/changes.csv) · [Exact stops](layer/endpoints.csv) · [File and input hashes](layer/environment.json)

## Limit the remaining animation to 100 ms

The [follow-up](LIMIT.md) tested four refinements on the original grid. A limit of 12 intervals at 120 Hz removed the longer holds. The implementation retains the existing first position only if the replacement curve fits in 100 ms. Three independent grids used the unchanged cutoff and the same service conditions. All 192 uninterrupted endings were unchanged.

| Service | Interrupted endings | Earlier exact | Later exact | Added holds | Larger last step | Larger change in speed |
|---|---:|---:|---:|---:|---:|---:|
| Input remains available | 3,840 | 19 | 0 | 0 | 5 | 5 |
| Input and observer blocked | 3,840 | 3 | 0 | 0 | 1 | 8 |

The [native results](limits.csv) show 22 earlier endpoints. That does not imply 22 deadline misses eliminated. An earlier endpoint can still be late. In the linked cases the number of late endings fell only from 1,109 to 1,108. The [changed cases](limits-changed.csv) include all six larger last steps and thirteen larger speed changes. No larger peak step, new reversal or new step above the large-movement threshold appeared. Keep the standard guard in the app for now.

```sh
python3 -B engine/anchor/limit.py
./engine/anchor/horizon.sh
python3 -B engine/anchor/short.py
```

### Did those timing changes reach the image?

The [local GPU check](short/environment.json) made 86 captures containing 44,358 new images. Together with twelve unchanged controls this gives [30,798 paired positions](short/changes.csv). The image digest changed at all 473 positions where the commands differed, and nowhere else. The largest position error of either arm was below 0.004 physical pixels.

In the [standard cases](short/endpoints.csv), H advanced the second irregular ending from 64.57 to 47.90 ms with timely input and a 50 ms observer pause. This reduced the number of late endpoints from one to zero out of 32 split endings. Both arms still missed four of 32 linked endings and eight of eight pauses that began before the relevant packet. All eight uninterrupted endings were on time with both arms.

The [29 selected cases](short/examples.csv) include every timing in the separate grids with an earlier or later endpoint, longer hold, larger last step, peak step or speed change. The rendered positions confirm all six increases in the last step (at most 0.016 px) and thirteen increases in the largest speed change (at most 0.034 px per interval). Those are small differences. This selection measures the size of the tradeoff, not how often a person would see it. These stop times are on the local compositor clock. They do not replace the original physical display measurements.
