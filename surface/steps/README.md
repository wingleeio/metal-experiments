# A last update for 0.003 pixels

The [first card stop](data/stops.csv) on the input-driven worker spent one extra 120 Hz interval on 0.003 physical pixels. On its recorded opportunities, advancing the already-known finish once per committed update would reach the same target at **74.51 ms instead of 82.84 ms**. The last nonzero step then becomes 0.200 px. This is separate from the 80.88 ms display-link case, which has different timing and receives **no benefit** from this change.

## Cause and fix

This driver has no display target. It times work when a drawable becomes available. The old worker charged less than one period for short acquisition intervals and at most one period for longer ones. Even if the corresponding images appeared on consecutive refreshes, the deficit persisted through the ending. A small remaining distance kept the worker awake for another update.

[Step.h](Step.h) applies only to a previously sampled explicit end with one eligible final movement and an unchanged packet at nominal 120 Hz. It tops up an early interval to exactly one period. It gives no extra credit to a late sample. A duplicate clock consumes no motion. The [worker integration](app.patch) stages the state on the stack until submission. A failed encode leaves the accepted state alone. It does not anticipate the last event, alter contact, change direction or add momentum. It cannot ensure that the display presents every accepted update.

## What changed

The [predefined test](PLAN.md) used all 78 traces and 87,203 submissions of the [end study](../finish/README.md), including warmup. The extended control regenerated every original shader offset and pending flag. A second pass checked the images at all 2,734 distinct offsets on the M5 Max using classic and Metal 4 with both indexed and linear drawing. The same recorded opportunities were used for all policies. Timings below are for the **48 demand-worker stops**. The other 264 stops use display targets. Their endpoints did not change. All inputs are scripts played through the app. There were no additional live launches.

| Ending | Attempts through first exact position | Exact median / P95 / worst ms | Last step median / P95 px | Median variation per px |
|---|---:|---:|---:|---:|
| Extended | 334 | 74.14 / 88.66 / 94.33 | 0.074 / 0.277 | 0.251 |
| Extended with worker clock | 288 | 65.92 / 81.87 / 86.00 | 0.168 / 0.315 | 0.244 |
| Taper | 311 | 70.98 / 86.00 / 91.00 | 0.086 / 0.277 | 0.304 |
| Taper with worker clock | 265 | 63.92 / 78.48 / 82.67 | 0.168 / 0.315 | 0.307 |

* **46 earlier, 2 tied, 0 later** with either curve against its own control. No first exact attempt fell on a zero report in this set. These 334 worker terminal opportunities contained no zero reports. This comparison cannot tell how often a different clock would lose an image in a window.
* With the extended curve the last step grew in 28 cases and shrank in 17. The peak over the slow segment increased in 9, by at most 0.00236 px. Variation fell in 26 and rose in 16. Peak step change rose in 9. The largest gap between changes stayed at 25 ms. The two pre-existing steps above 1 px on irregular input remained. No reversals appeared.
* `equal` counts identical image pairs over the full recorded window, including opportunities **after** a hypothetical earlier finish. It grew from 24 to 52 for the extended curve. There are 46 unused opportunities after reaching the new endpoint. The last update would be suppressed when the worker has no other pending work. This is a count of potential submissions avoided. It cannot establish a whole-gesture power saving.
* Using the short taper as well gives a lower median, but its median variation and peak steps are worse. The optional worker binary uses only the extended filter so the two workers differ in how they spend time at the end.

[All stops](data/stops.csv) · [Matched differences](data/changes.csv) · [Groups including irregular input](data/summary.csv) · [Submission checks](data/trials.csv)

## Reproduce

The archive check uses a C compiler and Python. The next three commands use the [Mac toolchain](../../README.md), exercise the GPU without a window, and build the optional app with configuration-only checks.

```sh
python3 -B surface/steps/report.py
./build.sh
./surface/steps/check.sh build/new-worker-clock
./surface/steps/application.sh
```

On the isolated-session launcher the switch is `--on-demand 2 --step-clock`. In benchmark mode it compares the same worker with and without the change. It requires the original shader library in both builds. The [native tests](../../tests/steps.c) check both signs, wrap, jitter, duplicate times, interrupt and failure handling. No window timing result for this binary is available. Read the [desktop incident](../INCIDENT.md) first.
