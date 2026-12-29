# Where 80.9 ms went

**The renderer spent five extra refresh intervals on the last 1.006 physical pixels.** In the fourth [live card stop](../baseline/REPORT.md) the final movement was sampled at 5.9 ms and first reached a positive presentation opportunity at 39.2 ms. The application spread the remaining distance over six submissions. At 120 Hz this added 41.7 ms. The integer renderer finished its slowest of four stops at 32.2 ms but held one unchanged image for 216.7 ms.

The [taper](../../src/Glide.h) keeps the first and last increments at 10% of a small remaining distance, then redistributes the middle 80% across three periods. This brings the 80.9 ms stop to **72.5 ms on its recorded schedule**. A different stop now determines the maximum of 76.8 ms. Resolving the remaining gap to the integer renderer requires earlier first presentation as well as changes to the final movement.

## Which part is still reducible?

For the first card stop, the final event adds 2.0 physical pixels. Without predicting that input, capping each nominal step at 0.4 px requires at least five changed images. The first positive opportunity is at 35.14 ms. Four more 120 Hz intervals give a lower bound of 68.48 ms. Requiring a last increment no larger than 0.2 px as well gives a minimum of six images, because four increments of 0.4 plus 0.2 can spend only 1.8 px. The actual six-step response already reaches this 76.81 ms bound on that schedule. The limits here are design choices in continuous geometry. The measured byte projections vary slightly after rounding.

Even allowing an immediate jump, the fourth end cannot finish before its first positive opportunity at 39.22 ms. The old 32.2 ms figure is the slowest of **another renderer's** four actual stops, with a different presentation schedule. It is wrong to add a faster submission time measured in a private texture to the old display times and report that as a new stop. The [retained ending](../coast/README.md) tests how to remove repeated application work after the first sample while keeping the same geometry.

## Matched visual results

Every row below uses the same archived input and timing opportunities. Only the first row has actual presentation feedback for these images. The point of the comparison is to identify changes attributable to the code. It does not establish how a new window session will present. The [four direct stops](data/stops.csv) are development examples. The other 308 include sparse, irregular and delayed document input.

| Terminal policy | Attempts to first exact submission | Exact stop median / P95 (ms) | First exact attempts with zero time | Stops over 1 px | Median final step (px) |
|---|---:|---:|---:|---:|---:|
| Extended | 1,918 | 73.0 / 88.6 | 0 | 2 | 0.117 |
| Immediate | 312 | 30.9 / 42.3 | 5 | 245 | 1.678 |
| 0.4 px target | 1,301 | 60.3 / 74.6 | 5 | 2 | 0.348 |
| 0.5 px target | 1,091 | 53.5 / 70.6 | 4 | 3 | 0.500 |
| 0.75 px target | 816 | 44.2 / 58.5 | 8 | 9 | 0.635 |
| Five equal steps (`finish`) | 1,647 | 65.4 / 80.8 | 1 | 2 | 0.208 |
| Taper (`taper`) | 1,763 | 69.4 / 81.9 | 0 | 2 | 0.128 |

* **Five equal steps** reached exact rest sooner in 270 of 312 stops, and 42 tied. The individual last step grew in 266 stops and the median peak change in consecutive displacements rose from 0.202 to 0.386 px. Equal peak speed was insufficient to preserve the stop.
* **Taper** reached exact rest sooner in 155 stops. The other 157 tied. It reached half a pixel sooner in 90 and later in zero. The longest interval between changed images stayed equal in every case, with a maximum of 33.33 ms. The last step increased in seven comparisons. Four involved missing presentations. The largest step anywhere in the slow section increased in 139 comparisons. The median of the variation measure rose from 0.243 to 0.308. This is a real cost in the movement profile.
* **Both** preserved all direct finger and pre-end positions. Both left the two pre-existing steps over a pixel in the irregular worker input. Neither introduced another. No candidate reversed direction. No higher-cost control was removed from the [paired table](data/paired.csv).

Taper shortens only an already-eligible final response with at most 4/3 px left. Its weights at 120 Hz are 10%, 25%, 30%, 25%, 10%. Larger distances keep the original 10%, 20%, 20%, 20%, 20%, 10%. Sampling uses elapsed time at other refresh rates. The cap on elapsed time prevents a late callback from spending two periods at once. A missing presentation can still combine steps. A new touch, reversal, cancellation or backward clock resets the coast. A separate zero-motion end still closes it. The app stages state until encoding succeeds. Re-sampling the same ended packet at exactly the same target consumes nothing, including after the 3.5 px correction limit.

## What was actually tested

The [native replay](replay.c) recovers the 24 MHz tick grid and microsecond input clock from the [78 full-window launches](data/trials.csv), using each driver's original sampling clock. The old implementation reproduces the Q16 shader positions and pending flags of **all 87,203 submissions** including warmup. Inputs were scripted. There is no new physical gesture. The two exploratory short finishes were added after the [first five controls](PLAN.md).

The endpoint clock starts with the final movement, including a later zero-distance end where present. A zero presentation time receives no credit. For an earlier hypothetical endpoint, a later positive opportunity for the same terminal packet is required to count a retry. All 312 stops had such evidence or succeeded on the first attempt. Timing opportunities after a new gesture cannot resolve the previous one. Retries under live scheduling may differ.

The GPU rendered 3,104 distinct offsets at full resolution through four paths. Metal 4 and classic Metal, indexed and linear, matched on every output byte on the M5 Max. The movement measurement projects the output onto the two integer rows bracketing that position. A separate ideal-byte blend differed by two code values on two channels at list Q16 163581293, consistent with the [earlier image checks](../stop/REPORT.md). The geometry of a changing list was tested with fixed colors. The timing comes from the original changing-list experiment. The images do not test every changing palette.

[Card readbacks](data/cards.csv) · [List](data/list.csv) · [Wide list](data/wide.csv). The final step is the last nonzero projected displacement. Peak change compares consecutive steps, including rest and a zero after a gap over 1.5 nominal intervals. Variation is their summed absolute change divided by the distance traveled. These are proxies for a sharp stop. They cannot certify how a trackpad gesture feels.

## Cost of equal steps

The [second plan](COST.md) measured the equal-step version before the taper was added. The M5 Max ran 32 fresh offscreen processes, 28,640 real Metal 4 submissions over 419.3 s. Four pairs per workload compare the same renderer using the original and shortened schedules. The whole replay removes only four of 1,083 list draws and four of 1,093 card draws. The separate endpoint test repeats the four recorded finishes 32 times per process, with 128 stops per 12.8 s. Both paths charge all attempts up to a positive endpoint. Motion decoding is outside timing.

| Median within-pair change | CPU time | GPU time | Process energy | Device GPU power | End footprint |
|---|---:|---:|---:|---:|---:|
| Whole list | −15.4% | +51.0% | −7.5% | −2.2% | +0.04% |
| Whole cards | −5.4% | −8.6% | −4.1% | +6.4% | +0.03% |
| List stops only | −17.4% | +28.5% | −18.4% | +2.2% | +0.03% |
| Card stops only | −19.4% | −30.5% | −9.7% | +0.6% | −0.01% |

Process energy fell in all eight endpoint pairs. Whole-gesture cost was noisy. List GPU time fell in only two of four whole replays. Card GPU power rose in all four. Power includes other GPU clients. The CPU was under substantial background load. Neither the absolute energy nor the paired GPU timings establish a power win. The [dispatch study](../tile/README.md) separately prices the tapered version and a change affecting the whole gesture.

[Raw measurements](cost) · [Medians](cost/summary.csv) · [All deltas](cost/changes.csv). The [measured source snapshot](cost/inputs.tar.gz) preserves the original equal-step harness. The audit checks its hashes without executing it. Current code must reproduce every recorded due time and Q16 value.

## Reproduce

The first two commands use archived GPU results and require a C compiler and Python. The second group runs on Apple silicon with Metal 4, the pinned Dream toolchain and local power counters. All commands below avoid windows and display links. Use new directories for new runs.

```sh
python3 -B surface/finish/report.py
python3 -B surface/finish/cost.py

./build.sh
./surface/finish/check.sh build/new-endpoints
./surface/compact/build.sh
python3 -B surface/finish/cost.py build/new-cost --measure
```

The app supports both filters on the full-drawable split driver. See the [test interruption](../INCIDENT.md) before considering a live test. Neither variant is promoted as the default.
