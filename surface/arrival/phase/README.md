# A two-pixel jump after two stalls

The app already knew of a pixel of movement. Its handoff rule left that pixel tied to the next callback. When two callbacks were delayed in succession, the position limit forced a two-pixel jump. It took a change to the **handoff decision** to remove this jump. A faster shader alone would have drawn the same positions.

[Where it happened](COVER.md) · [Original 1,280 shifted stops](data/held-summary.csv) · [First follow-up](coverage/first-summary.csv) · [Second](coverage/second-summary.csv) · [Final policy](BOUNDARY.md)

## Inspect the problematic sequence

On the continuous script, offset the input phase by 1,041 µs. Begin the 50 ms interruption 4 ms before the next sample of each sparse movement or explicit end. These gates can overlap. In the third scored gesture the old owner R reached 2,505 px at tick 1291, with an unapplied pixel left. The display clock kept running while the app could not update.

| Nominal date | Previous path | What caused the change |
|---|---:|---|
| 1292–1303 | 2,505 px | Known movement stayed in the app. |
| 1304 | 2,503.5 px | Two events arrived together. The new target was 2,500 px, and the filter limits its lag to 3.5 px. |
| 1305–1310 | 2,503.5 px | The response length reached eight periods. Only responses strictly longer than eight could run on their own. |
| 1311 | 2,501.5 px | Another 2 px arrived. The lag limit forced an immediate two-pixel step. |

A **small tolerance** matters here. The source time is rounded to microseconds. Twice an interval of 33,333 µs gives a response about 0.67 µs short of eight nominal periods. Counting only exact equality still loses the earlier movement.

## What changed

The [on-receipt owner R](../README.md) remains the control. Each version first needs two consecutive stable observations. It pauses between events and never generates a callback to learn the phase.

* **P** can keep [a qualified phase](clock.patch) when a subsequent observation is still on the same grid within 350 µs. The maximum gap is half a second. Contact, a changed screen and an invalid clock reset that confidence.
* **D** adds [delay-aware motion](LAG.md). Compare elapsed source time with elapsed assigned samples. On a newly delayed impulse, only the new distance can spend less time. Never extrapolate past an observed target. A delayed empty end can close a small outstanding movement in three to five nominal steps. The [filter](glide.patch) and [re-entry](relay.patch) changes are isolated from the original.
* **C and E** extend the animation rule to *every* maximum-length short impulse on P and D respectively. They removed the seven and ten jumps in the two sets. Each policy delayed 56 stops in the first set and 71 in the second. The earlier automated response removed a real callback that the owner was using to refresh its timing. The next input then reached an expired clock. This rule is rejected.
* **F and G** apply the [narrower rule](risk.patch) to P and D. Cover a short impulse near the eight-period limit if two moves of that size would exceed 3.5 px. Avoid starting a new curve [on a clock tie](tie.patch). Otherwise an input coincident with a sample can inadvertently hold the first key for two samples. Real input still cancels movement immediately. Approval of a changed curve never advances a replaced sample twice.

## Cost in motion

The three sets each contain 320 schedules and four scored ends per schedule. The first drove the investigation. The second exposed the tie behavior. The [third](boundary/third-summary.csv) used previously untested timing offsets drawn after fixing the policy and seed. The underlying movement comes from the **same two input scripts**. These are logical trajectories. Each comparison uses the same packet and gate times. Quieter or faster outcomes in a private texture cannot prove how the display will deliver them.

| Across 3,840 stops | R | F | G |
|---|---:|---:|---:|
| Exact rest by the uninterrupted sample | 2,454 | 2,662 | 2,672 |
| Earlier than R | — | 227 | 583 |
| Later than R | — | 0 | 0 |
| Median exact stop (ms) | 48.96 | 48.66 | 48.66 |
| P95 (ms) | 102.75 | 102.57 | 93.54 |
| Maximum (ms) | 115.61 | 115.61 | 109.88 |
| Steps over 1 px in the final 250 ms through rest | 21 | 0 | 0 |
| Larger final step than R | — | 87 | 426 |
| Larger peak change in consecutive steps than R | — | 57 | 336 |
| Longer maximum hold than R | — | 25 | 35 |
| Shorter maximum hold than R | — | 83 | 83 |

Time starts at the last source movement, even if an empty end arrives later. On time means reaching the exact target without pending work by the corresponding uninterrupted sample. The final region starts 250 ms before delivery of that movement, or at the beginning of momentum if later. Holds count consecutive unchanged dates **between** changed samples in that region. Starting 400 ms before the movement includes larger earlier steps, up to 1.5 px on the revised irregular script. There were no reversals. A recovery of six periods is possible. So is a new hold six periods longer. The largest individual increase in the last step with G was 0.120 px.

The [first](boundary/first.csv), [second](boundary/second.csv) and [third](boundary/third.csv) files retain results for each gesture. On the third set alone G finished earlier in 171 of 1,280 stops and tied on the rest. It recovered 51 on-time stops, eliminated four steps over a pixel in the last 250 ms, and had a larger last step on 146 stops. Its P95 was 94.41 ms against 103.83 ms. **G is the faster candidate, F changes fewer last steps.** Neither dominates on every motion measure.

All six variations passed the original 96 uninterrupted phase comparisons, 102,016 logical samples each, including interruption, same-tick replacement and seam crossing. On the uninterrupted 120 Hz continuous script at phase zero, R made 401 callbacks and 1,222 layer mutations. G made 397 and 1,218 with 26 installations instead of 25. No endpoint or nominal position changed. [Work by phase](boundary/phases.csv)

## Separate actual image checks

The [P and D checks](images/summary.csv) rendered 38,416 images in a private Metal target on the M5 Max, including both scales for cancellation and contact. With the original pre-sample gate, P and D kept 28 of 32 stops on schedule. During the 374 steps with the latest movement delivered, both moved in the intended direction. P matched 348 uninterrupted images exactly and D matched 349. The longest irregular stop went from 114.57 ms to 106.23 ms with D. With the 50 ms gate beginning **before delivery**, all eight stops were late and the worst was still 114.57 ms. [Stops](images/endpoints.csv) · [Images that should move](images/steps.csv)

The [final GPU checks and work comparison](../admission/README.md) separately test G, including the 21 problem sequences. The [original 80.88 ms stop](../../finish/README.md) was measured in a window. No value in this test replaces it as a physical display measurement.

## Why keep the 1 ms cutoff?

The [cutoff test](LEAD.md) replays the same 3,840 stops. Adding 350 µs for phase error to the observed 99th percentile of 200 R installations on each chip and rounding up gave two shorter thresholds. Each keeps 96 uninterrupted trajectories and introduces no new step over a pixel in the last 250 ms. The shorter thresholds have a cost beyond that region.

| Minimum lead to start | Rest on time | Earlier vs G | Later vs G | Longer hold vs R | Recovered / newly longer vs R | Largest two steps together |
|---|---:|---:|---:|---:|---:|---:|
| 1,000 µs (G) | 2,672 | 0 | 0 | 35 | — | 0.592 px |
| 860 µs (M4 Pro) | 2,684 | 15 | 0 | 38 | 4 / 7 | 1.035 px |
| 530 µs (M5 Max) | 2,697 | 30 | 0 | 37 | 9 / 11 | 1.808 px |
| 1 µs (extreme control) | 2,714 | 52 | 0 | 30 | 9 / 4 | 1.035 px |

The last column assumes a first sample disappears and measures movement over two periods instead. It covers the **entire** gesture for installations with at most 1 ms left. It is a counterfactual. At 530 µs, one first step alone was already 1.375 px, outside the scored end. Across all 907 such offers at this cutoff, 2 of the two-period moves exceeded 1 px. At 1 µs there were 29 such moves. The existing cutoff applies when starting an animation. At 1,000 µs, 13 observations sit on the boundary and 11 come from replacing a target already installed for the same date. The shortest replacement had just 44 µs remaining. Changing the new-installation threshold cannot protect that case.

The [detail](cutoff/edges.csv) also counts which of 200 observed installation durations would exceed the available time at each offer, with and without a 350 µs allowance. Every duration is compared with every offer. These pairings do not give an observed miss probability. The `replaced` flag denotes a further change by the *following* sample. [Outcomes by stop](cutoff/changed.csv) · [Totals](cutoff/summary.csv) · [All three sets](boundary/pooled.csv)

[Replay of the 11 replacements](cutoff/replacements.csv) with the prior animation still visible for one sample found an error of up to **0.411118 px**. Returning to the planned curve at the following date produced a maximum step of 0.411118 px and no reversal. The previous curve continues moving for that date. It covers neither multiple missed dates nor a delayed first installation.

## Reproduce

These commands exercise the native owner and compare the resulting data with the archived tables. They need Python 3.9+, a C compiler, `patch` and a few minutes. No display or GPU is required to audit saved data. The archived [image audit](render.py) checks the recorded native and Metal outputs. The final [G experiment](../admission/README.md) has a separate verifier.

```sh
python3 -B surface/arrival/phase/compare.py
python3 -B surface/arrival/phase/cover.py
python3 -B surface/arrival/phase/cover.py --boundary
python3 -B surface/arrival/phase/pooled.py
python3 -B surface/arrival/phase/lead.py
python3 -B surface/arrival/phase/replacements.py
python3 -B surface/arrival/phase/render.py
```

To generate fresh P and D images on the [build Mac](../../../README.md#build-on-a-mac), use a fresh directory. The target is a private local compositor texture. This does not create a test window.

```sh
./build.sh
./surface/tile/build.sh
./surface/balance/build.sh
./surface/arrival/phase/build.sh
python3 -B surface/arrival/phase/render.py build/phase-results --collect
python3 -B surface/arrival/phase/render.py build/phase-results
```
