# Install the movement before the app loses its turn

A momentum event can reach the app several milliseconds before the next display sample. The [previous handoff](../relay/README.md) waited for the callback before installing the animation. A pause in between left the compositor running the previous curve. The new handler can install the same bounded curve on receipt, with its first key scheduled for the next nominal sample.

**26 of 32 stops finished on time instead of zero** in this test. The pause started 1 ms before the first nominal sample after a sparse event or explicit end. All four continuous stops kept their uninterrupted timing for every pause duration. On the irregular script, two later end markers were still delayed under some conditions. When the pause started before *delivery* of the triggering input, neither approach kept any of the eight stops on schedule.

This experiment uses actual Metal and Core Animation output on the M5 Max. The event and compositor clocks are scripted. It measures an opportunity to avoid an extra application delay. It does not measure the time at which a pixel reached the display.

[Measured cost of every delivery](cost/README.md) · [Recorded M4 Pro installations](cost/m4/install.csv) · [Recorded M5 Max installations](cost/m5/install.csv)

Further tests tracked [whole-GPU energy in balanced sections](power/README.md), [a smaller backing store](narrow/README.md), [handoff near a timing boundary](phase/README.md) and [a two-slot Metal queue](admission/README.md). The last two use G as the revised on-input policy. The original policy R remains the cost reference.

## Where this helps

For the four continuous stops with a 50 ms pause, waiting for the callback (J) took 100.0, 87.5, 100.0 and 87.5 ms from the last movement. The early path (R) took **50.0, 37.5, 50.0 and 37.5 ms**. In that script R reproduced every uninterrupted image with 5, 10 and 20 ms pauses. With 50 ms pauses, 53 of 1,765 R samples differed. The greatest step immediately after a pause dropped from 2.00 to 0.345 px.

For the irregular input the largest immediate recovery step after a 50 ms pause fell from 2.50 to 0.50 px. At 5, 10 and 20 ms the largest recovery step **increased** from about 0.32 to 0.63 px. The longest 50 ms case ended at **114.57 ms** with both methods. On its second leg the separate end marker was available only at nominal tick 605. Uninterrupted movement would have already ended at tick 603. At tick 604 the image still had 2.2 px to travel. The revised owner could not schedule that end early.

| Pause just before the sample | Moving steps with latest input delivered | J moving | R moving | J exact images | R exact images |
|---|---:|---:|---:|---:|---:|
| 5 ms | 37 | 30 | 37 | 0 | 34 |
| 10 ms | 73 | 59 | 73 | 0 | 67 |
| 20 ms | 101 | 80 | 101 | 0 | 96 |
| 50 ms | 163 | 107 | 163 | 0 | 143 |
| Total | 374 | 276 | 374 | 0 | 340 |

* **Delivered** means the event could run before that sample, accounting for previous blocked intervals. **Accepted** means the app actually used it in its layer state. J had accepted none of the latest packets on these 374 steps. R had accepted 358. For the other 16 it was still moving from earlier input. A changed Q16 offset, changed image digest and measured displacement in the desired direction are all required to count movement. Equality checks the full BGRA image against the uninterrupted J image at the same date.
* There were 71 more moving steps during these pauses with a newer input still in the queue. J moved on 32, R on 54. Neither matched any of the 71 uninterrupted images. The additional before-delivery trial with 50 ms pauses had 216 moving steps, 205 with input still queued. No exact matches occurred on that separate trial.
* This tests a different point of interruption from the earlier [361 known steps](../relay/README.md#what-moved-during-a-pause), where the app could already have installed the animation by the previous sample. The two totals describe different cases. Never combine them into a frame-drop rate.

[All samples during blocked movement](data/steps.csv) · [Stops](data/endpoints.csv) · [Full-script results](data/summary.csv) · [Test specified before collection](PLAN.md)

## Implementation and validation

[Arrival.h](Arrival.h) uses the last two consecutive regular 120 Hz samples and the processing time of the current packet. It rejects a stale anchor after 0.5 seconds and requires a 1 ms lead for a new installation. These settings are candidate limits. Time until the next layer sample is not the time left before the system's transaction cutoff. If timing or motion is ineligible, continue using the callback. Detecting a new touch cancels the old movement immediately.

When another packet replaces a provisional curve before its first sample, rebuild from the same saved baseline so the tick is charged once. This also allows a reversal or contact to take over at once. The handler cannot see the planned gate. An [independent schedule](clock.py) delays all events caught inside a pause until the owner is available. Events and sample calls are submitted to the [native owner](Events.h) in time order. A blocked sample can compose but cannot update that owner.

* Across [96 phase cases](data/phases.csv) and 102,016 samples without pauses, both paths exactly preserved every reference position and pending flag. The 32 continuous phases used 661 fewer application callback calls in the replay. The 32 irregular phases used 505 fewer. There was no change to the number of layer mutations on these uninterrupted scripts.
* The [full image audit](images.py) covered 35,728 offscreen images. A separate [cancellation test](interrupt.py) checked 2,688 more at 1× and 2×, including mid-curve contact and same-tick replacements in both directions. All uninterrupted sample pairs matched. Every integer image was exact, fractional images stayed within one channel level, and projected position error relative to the issued transform stayed below 0.004 px. In the cancellation test R installed 22 animations and made 86 mutations, compared with J's 14 and 78. The cost of a provisional installation can be wasted.
* This owner delivers **all direct contacts**. The continuous script issued 1,222 layer changes including 796 contact calls. The [earlier resource comparison](../relay/paired/README.md) took the latest contact per sample, with 982 layer updates for J. Its CPU and power numbers cannot be applied to R. These checks measure images, changes and scheduled callback calls. They cannot establish R's power consumption or a live wakeup count.

The opt-in app uses the same proposal and installation code. In a dedicated isolated test session `./Smooth.command --live --relay --on-input` selects R. Omitting `--on-input` selects J. Space toggles between the selected policy and manual layer movement. The [WindowServer incident](../INCIDENT.md) remains unresolved. Keep work desktops on the offscreen path. The display link can vary in phase or frequency. There is no physical display validation of this revision.

## Reproduce

The first two commands check the saved results using Python 3.9+, a C compiler and `patch`. The remaining commands generate fresh GPU results on an [Apple silicon build Mac](../../README.md#build-on-a-mac). The app build runs only a configuration check.

```sh
python3 -B surface/arrival/report.py
python3 -B surface/arrival/interrupt.py

./build.sh
./surface/tile/build.sh
./surface/balance/build.sh
./surface/arrival/build.sh
./surface/relay/application.sh
python3 -B surface/arrival/images.py build/arrival-images --collect
python3 -B surface/arrival/report.py build/arrival-images --write
python3 -B surface/arrival/interrupt.py build/interrupt-images --collect
```
