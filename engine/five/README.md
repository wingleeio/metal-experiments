# Can the last two pixels finish one refresh sooner?

**Yes on this replay. The trade is a larger final movement and less margin under consecutive missed updates.** The [bounded finish](../finish/README.md) already shortened the 80.88 ms endpoint. The slowest remaining endpoint was the first, which still had two pixels left. [DMFive.h](DMFive.h) spends five samples on that case. It preserves the previous rule through 1.6 px, including the fourth ending.

| Card gesture | Measured Smooth ms | Bounded replay ms | Five replay ms | Five last step px |
|---|---:|---:|---:|---:|
| 1 | 76.81 | 76.81 | 68.48 | 0.280 |
| 2 | 72.61 | 55.95 | 55.95 | 0.167 |
| 3 | 68.41 | 68.41 | 60.08 | 0.281 |
| 4 | 80.88 | 64.22 | 64.22 | 0.168 |

Only the first timing column used live presentation feedback for those exact pixels. The alternatives use the archived positive presentation dates with new, full-size Metal readbacks. Different submission behavior can change those dates. The earlier integer path still had a faster [32.19 ms maximum](../../surface/baseline/REPORT.md). The separate [combined power study](../candidate/README.md) uses Bounded throughout.

## Why five

For a 2 px stop from rest, motion of 0.28, 0.48, 0.48, 0.48 and 0.28 px limits any adjacent pair to 0.96. Four increments cannot sum to 2 and keep both disjoint pairs below 1. With three interior increments at most 0.48, the remaining two must sum to at least 0.56. Splitting that evenly minimizes the larger endpoint. This raises the endpoint limit from 0.20 to 0.28 px. Keep the conservative variant when softness matters more than one interval of latency. Direct contact is unchanged.

## Cross-checks

| All 312 endings | Bounded | Five |
|---|---:|---:|
| Attempts through first exact position | 1,614 | 1,499 |
| First exact position with zero feedback | 4 | 5 |
| Confirmed opportunities reaching exact position | 312 | 312 |
| Median projected time to exact position | 68.74 ms | 62.18 ms |
| P95 | 81.14 ms | 80.25 ms |
| Maximum | 89.28 ms | 89.28 ms |
| Steps over one pixel on original dates, affected stops | 2 | 2 |

The first exact attempt receives no screen credit when its archived time is zero. The code requires a subsequent positive presentation at the correct position. [Every comparison](data/comparison.csv) uses the same input, original dates and scene. Five reached exact rest earlier 114 times and later zero times. It increased the last step 114 times and the peak change in displacement 108 times. No additional jump over a pixel, reversal or longer maximum change interval occurred. The two existing over-one-pixel cases involved more than 3 px of outstanding movement and fall outside the rule.

**A second missing image matters.** For each eligible interior presentation, remove its opportunity and measure the two neighboring visible positions. That leaves all original skips intact. The [2,406 possible extra gaps per policy](data/merge.csv) produced 88 merged steps over a pixel for Bounded and 90 for Five. The two increases were on list recordings with one and two original zero-feedback terminal attempts. Their largest merged changes rose from 1.199 to 1.438 px and from 1.000 to 1.239 px respectively. This sensitivity test includes delayed responses outside the nominal two-pixel profile.

In the [6,400 shifted endings](shifted/summary.csv), Five improved 1,595, tied the rest and moved the median from 47.88 to 44.66 ms. The largest stop fell from 113.83 to 109.36 ms. No new jumps above one pixel, reversals or longer maximum holds appeared. The original input scripts are shared across shifts. The [new phase holdout](shifted/fifth.csv) improved 327 of 1,280. The larger last step and acceleration are real tradeoffs. No subjective or physical display test was performed.

## Repeat

Use `python3 -B engine/five/report.py` and `python3 -B engine/five/shifted.py` to check the archived images and schedules. The compiler runs the signed Q16 tests too. On a configured Mac, `./engine/five/check.sh` repeats offscreen readback for 1,696 card, 859 list and 180 wide positions. It checks classic and Metal 4 paths and retains the original two-channel-code tolerance. Two of 5,184,000 channel values at one list offset differed from the analytic blend by two levels. All shared readback records matched the previous study.

[Plan](PLAN.md) · [Kernel](DMFive.h) · [Signed tests](test.c) · [All stops](data/stops.csv) · [Results by scene](data/summary.csv)
