# A smaller power draw in active intervals, a higher total

On the M5 Max, moving the existing page and installing known movement at the callback reduced whole-GPU power by a median **19.55 mW** across matched active intervals. The result repeated in both orders. The same test saw **10.11 mW higher** pooled power when all intervals counted. The change passed the [planned active comparison](PLAN.md) and failed the planned total-energy comparison.

This is J against S from the [callback comparison](../relay/paired/README.md). S paints the full viewport in Metal and composes it. J moves a page painted once in Metal. Both sample the latest contact for each requested image. The separate [input-time test](../arrival/cost/README.md) handles every event on receipt.

## What repeated

In 16 rounds of the same 120 Hz card workload, split each 14.44 s sequence into 64 sections. Each section ran twice for each renderer, in either S J J S order or J S S J order. Each copy ran on its own client with its own page. The average position in the sequence is the same for S and J. Both orders occur eight times per section. The two copies of the same renderer give a control with no implementation difference. Inactive sections preserve the same boundaries and submit no commands.

| Whole-GPU comparison | Median difference |
|---|---:|
| Active, J minus S | −19.55 mW |
| Active, S on the outside | −14.42 mW |
| Active, J on the outside | −25.76 mW |
| Inactive, J minus S | +0.64 mW |
| Active, two copies of S | +2.36 mW |
| Active, two copies of J | −0.93 mW |

J used less power in **474 of 784** active groups of four. It did so in 228 of 392 when S ran first and 246 of 392 when J ran first. In the 240 inactive groups, 119 favored J. None of 19,999 random reassignments with the same ordering constraints produced as many active wins. The one-sided randomization result with a plus-one correction is 0.00005. This conditions on fixed slot readings under the null. Carryover and interference from other clients limit that interpretation. It does not establish per-app power or the same saving on other computers.

## Why the total went up

Whole-GPU energy fell in **8 of 16** rounds. The [overall test](data/summary.csv) required at least 13 and lower pooled power. The meter averaged 769.35 mW during S, 779.46 mW during J. The following [breakdown](data/split.csv) was added after seeing the outcome. It retains all 4,096 measurement intervals.

| Samples | S energy | J energy | S power | J power |
|---|---:|---:|---:|---:|
| Active, 1,568 per client type | 303.15 J | 298.12 J | 794.32 mW | 781.20 mW |
| No commands, 480 per type | 80.31 J | 90.41 J | 687.76 mW | 773.76 mW |
| All | 383.46 J | 388.53 J | 769.35 mW | 779.46 mW |

The 5.03 J decrease during active work was smaller than the 10.10 J increase during intervals with no commands. The largest absolute difference in an inactive group was 14.53 W. Whole-device readings can change even when the test submits nothing. No baseline subtraction, exclusion or reassignment of these spikes went into the decision.

## Work and timing

All 38,880 nominal images per renderer count. The timestamp audit covered 116,640 Metal commands including the local compositor. In all 16 rounds J used less process CPU time, fewer instructions, less elapsed GPU time and less estimated process energy. The median paired changes were −35.9%, −42.1%, −31.3% and −37.2% respectively. CPU and GPU work include all measured sections. New processes were not created between sections.

S finished 86 images more than 8.33 ms after their requested sample date. J finished 37 late, with a longer single worst case of 18.72 ms against 17.39 ms. Two J submissions encountered a busy slot. No S submission did. Thermal state at each check was nominal. These are local completion times. The split schedule, pauses between sections, and explicit drains change the opportunities for work to queue. The experiment uses a local compositor and never presents to a display.

[Every section](data/windows.csv) · [Four-way comparisons](data/quartets.csv) · [Round totals](data/totals.csv) · [Counter samples](data/energy.csv) · [Recorded command times](data/frames.csv.gz)

## Reproduce

Run `python3 -B surface/balance/report.py` to check the saved evidence. The verifier rebuilds the order, checks each action, accepted packet, draw position, GPU interval, meter interval and output table. The validation phase compares 4,860 rendered images to prior digests, with two passes for each client type.

Use the pinned [build setup](../../README.md#build-on-a-mac) and the same rendering environment for matching hashes. In a new directory each time, run either the one-round protocol check or the full run. Use the full measurement for the decision. This requires the GPU energy channel. Keep capture disabled.

```sh
./build.sh
./surface/tile/build.sh
./surface/balance/build.sh
python3 -B surface/balance/run.py build/probe --probe
python3 -B surface/balance/report.py build/probe
python3 -B surface/balance/run.py build/full
python3 -B surface/balance/report.py build/full --write
python3 -B surface/balance/report.py build/full
```
