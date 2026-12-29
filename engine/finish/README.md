# The last 1.006 pixels

**On the fourth card gesture the original application waited through five more refreshes after its first positive presentation. The bounded ending needs three.** On that recording the exact position would have appeared at 64.22 ms instead of 80.88 ms. The longest of the four stops is then 76.81 ms. The earlier integer renderer's [32.19 ms maximum](../../surface/baseline/REPORT.md) remains faster.

The first column of times below uses the original presentations. The other columns are counterfactual. They replay identical input at the original sampling times, render the new pixels on an M5 Max, then use only the recorded opportunities with a positive presentation time. No display was opened for those alternatives. The first opportunity for leg 4 was at 39.22 ms. The table makes no assumption that a different renderer would get those exact dates in a window.

| Card stop | Original ms | Prior taper ms | Bounded ms | 0.5 px control ms |
|---|---:|---:|---:|---:|
| 1 | 76.81 | 76.81 | 76.81 | 68.48 |
| 2 | 72.61 | 64.28 | 55.95 | 47.61 |
| 3 | 68.41 | 68.41 | 68.41 | 60.08 |
| 4 | 80.88 | 72.55 | 64.22 | 64.22 |

[Real Core Animation readbacks during app stalls](HANDOFF.md) cover the same bounded header set as the experimental app. The [separate five-sample option](../five/README.md) lowers the largest projected card time again, to 68.48 ms, at a higher terminal speed.

## The trade

A natural stop has a finite distance already received from the OS. For an isolated final movement at 120 Hz, [DMFinish.h](DMFinish.h) sets the first and last increments to half the interior speed. Cap any increment at 0.4 physical px and the change in consecutive increments at 0.2 px when starting and ending at rest. In n ≥ 2 samples this permits a total of at most (n − 1) × 0.4 px. The weights 1, 2, …, 2, 1 attain the bound. Use the least sufficient count and scale all weights to finish exactly. A remainder up to 0.2 px can finish in a single step. Four samples suffice for 1.00625 px. A 2 px stop still takes six. The rule does not predict future input or change direct contact. It only operates inside the existing eligibility test.

The limit is on the isolated profile. Image rounding, speed at the previous sample and skipped presentations matter. The largest projected change on leg 4 rose from 0.203 to 0.336 px. Its last increment grew from 0.101 to 0.168 px. The largest single step across the four gestures stayed at 0.401 px. The alternative 0.5 px setting caused another jump over a pixel in the wider replay. Keep it as a sensitivity check.

| All 312 stops | Attempts to exact | Median ms | P95 ms | Max ms | Zero first exact | Over 1 px | Median last step px |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 1,918 | 72.98 | 88.58 | 99.08 | 0 | 2 | 0.117 |
| Taper | 1,763 | 69.35 | 81.87 | 91.00 | 0 | 2 | 0.128 |
| Bounded | 1,614 | 68.74 | 81.14 | 89.28 | 4 | 2 | 0.173 |
| 0.5 px | 1,420 | 62.16 | 77.03 | 86.82 | 7 | 3 | 0.250 |

Bounded finishes earlier than the [original](data/extended.csv) on 156 stops and ties on 156. Compared with [taper](data/taper.csv), 141 finish sooner and none later. Across both comparisons there are no new reversals or longer gaps between changed images. Against original the last step increases in 155 cases and the peak change in displacement increases in 134. The median peak change across all 312 stays at 0.202 px.

Four Bounded first exact attempts fall on dates with a zero presentation time. Those attempts receive no screen credit. Only a later positive opportunity reaching the same exact position counts. If an application sleeps on submission, it could strand the last image. [The existing last-image acknowledgement](../../src/main.m) illustrates bounded recovery with a generation check. Keep retries separate from normal motion and never let stale retries replace fresh input.

## Delayed delivery and sampling

The independent [guarded owner](../../surface/arrival/phase/README.md) test used 5–50 ms interruptions, 3,840 shifted endings and a further 1,280 with an independent seed. These are logical timestamps. The baseline G has the previous taper. All methods reuse the same event deliveries. The final 250 ms through rest and a wider 400 ms window are checked individually.

| Bounded vs G | Ends | Sooner | Later | Longer holds | Larger last step | Larger peak change |
|---|---:|---:|---:|---:|---:|---:|
| Prior schedules | 3,840 | 1,324 | 0 | 0 | 1,550 | 1,279 |
| New schedules | 1,280 | 422 | 0 | 0 | 490 | 422 |
| All | 5,120 | 1,746 | 0 | 0 | 2,040 | 1,701 |

No new one-pixel jumps or reversals occurred. The median time to exact rest changed from 48.44 to 47.88 ms. The worst remained 109.88 ms. This rule helps short terminal distances. It does not generally hide late input. The [integrated test](../candidate/README.md) charges the rendering costs using the same new movement on every client.

## Verify

From the repository root run `python3 -B engine/finish/report.py` and `python3 -B engine/finish/shifted.py`. They rebuild the native owners in temporary directories. The first checks all 78 historical traces against their original positions before pricing the new ones. The second checks the three old G controls and independently reconstructs the fourth set. The [unit check](check.c) covers both signs and all 131,072 positive Q16 distances through two pixels with each setting.

Run `./engine/finish/check.sh` on a Metal 4 Mac for fresh pixels. It keeps results in a new directory. This uses the original [offline image verifier](../../floor/stop_pixels.h) with the full-size cards, list and wide list. The archived run renders 2,771 positions across those three sizes. Both classic Metal and Metal 4 test the indexed and linear paths. They must agree byte for byte. The analytic blend comparison found one list position with two of 5,184,000 channels differing by two levels. The limit here is the original two-level [readback test](../../surface/finish/report.py). The separate viewport comparisons use a one-level limit.

[Decision plan](PLAN.md) · [Stop records](data/stops.csv) · [Summary](data/summary.csv) · [Shifted schedules](shifted/summary.csv) · [Fresh holdout](shifted/fourth.csv) · [Generation code](build.py)
