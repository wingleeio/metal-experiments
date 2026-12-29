# What happens when GPU power readings are closer together?

**The M5 Max still gave no reliable reduction in whole-GPU power.** When we alternated the same short sections of scrolling, the small cache F used 13.2 mW less than the subpixel redraw S in the median pair. It used less energy over six of eight complete replays. We required seven [before collecting the data](PLAN.md). Two large increases outweighed the other six decreases. Gross GPU energy across **all** measured sections was 105.49 J with F against 102.56 J with S.

These are readings from one GPU shared with other clients. The [uninterrupted runs](../replica/README.md) remain the primary comparison. This experiment changes application activity about four times a second. Between each change it drains outstanding work and waits. It has no new display results.

## What changed at a shorter interval

The Apple M5 Max ran macOS 26.4. Each comparison uses 512 section pairs with the same position schedule. The two order columns each have 256 pairs. A negative difference favors the first named renderer in each row. The energy column counts whole replays.

| Target minus reference | Median mW | Reference ran first | Target ran first | Lower sections | Lower energy |
|---|---:|---:|---:|---:|---:|
| F smaller cache − S redraw | −13.23 | −10.27 | −17.22 | 308/512 | 6/8 |
| B full-width cache − S redraw | −10.15 | −12.36 | −8.38 | 305/512 | 5/8 |
| F smaller cache − B full-width | −0.28 | +2.99 | −2.51 | 258/512 | 4/8 |
| S redraw − I idle | +50.60 | +48.13 | +53.85 | 128/512 | 2/8 |
| B full-width − I idle | +31.86 | +40.49 | +28.06 | 151/512 | 2/8 |
| F smaller cache − I idle | +28.61 | +24.80 | +33.34 | 164/512 | 2/8 |

* F minus S ranged from −218 to +127 mW between the 10th and 90th percentiles. The median integrated change was −295 mJ per replay. Rounds five and six added 2.97 and 3.83 J. Both stay in the comparison. [All differences](data/changes.csv)
* The input contains pauses. A secondary [check by activity](data/activity.csv) found **−9.90 mW even in the 120 pairs when neither renderer sent commands**. During the other 392 pairs the median difference was −13.80 mW. Charging that difference entirely to the rendering algorithm would be unjustified.
* The idle client uses the driver's sleep and the rendering clients use an absolute deadline for each section. The idle brackets lasted longer, a median 14.91 s per replay versus 14.52–14.53 s. All power calculations use the actual sample duration. Comparing idle energy without accounting for the extra time exaggerates its cost.

## Whole replays assembled from the sections

Time columns are medians per replay. Power in the last column divides all measured energy by all measured time. It includes concurrent system activity.

| Arm | CPU ms | GPU ms | Median GPU mW | All readings mW |
|---|---:|---:|---:|---:|
| I idle | — | — | 709 | 851 |
| S redraw | 567.2 | 345.3 | 755 | 882 |
| B full-width | 357.8 | 251.5 | 744 | 886 |
| F smaller | 375.0 | 248.8 | 742 | 907 |

Across 26,184 compositions and 34,912 commands, 468.23 seconds were bracketed. Out of 8,728 requests per rendering client, S/B/F respectively finished 16/11/14 more than one nominal 120 Hz period after the requested time. Of these 0/4/2 were already that late on arrival. Worst times were 14.11/15.31/23.37 ms. F waited on slot reuse three times. The other arms never did. These counts exclude the mandatory drains between sections. [Timing totals and absolute power](data/pooled.csv)


## What was bracketed

The [plan](PLAN.md) specifies eight replays. Each has 64 sections of the original [tape](data/input-S.txt). The active section lasts about 210 ms. Each rendering client drains both slots and waits for at least the end of its section. Every arm, including the no-render interval, gets another 8.33 ms before the closing sample. Each interval has a separate preceding gap of at least 20 ms. Samples of the gaps stay in [energy.csv](data/energy.csv) and do not enter the paired differences. The last image of each renderer must match its original M5 Max output at the end of every round.

The three rendering processes remain resident, sharing the GPU with the rest of the machine. I submits no commands. S redraws the entire viewport, B moves the full-width cached page and F moves the smaller cache. Every foreground command and local composition has a GPU timestamp. The method sums the union of Metal command intervals and counts waits for slot reuse. Each client's CPU time includes the replay driver. Only the device meter is used for the power comparison. Rendering and meter processes have no display links or drawables.

* [All 2,048 intervals](data/slices.csv) · [Replay totals](data/totals.csv) · [Paired differences](data/changes.csv) · [Command clocks](data/frames.csv.gz) · [Scheduling and hashes](data/environment.json)
* The [interleaved client](client.m) includes the same generated host code and uses the identical Metal library as the uninterrupted M5 Max study. The [meter](meter.patch) requests one new sample at a time. The [audit](report.py) reconstructs every comparison from the raw rows.

## Reproduce

The first command requires only the checkout and Python 3.9+. To collect again, use the pinned Dream revision and the [Mac build tools](../../README.md#build-on-a-mac). This diagnostic requires the matching compiler output and final image hashes for the M5 Max recording, plus the optional IOReport energy channels. Use the [portable checker](../replica/README.md#reproduce-the-comparison) for a different machine. Choose a new output directory. Leave capture off and other GPU work low.

```sh
python3 -B surface/switch/report.py
./build.sh
./surface/tile/build.sh
./surface/switch/build.sh
python3 -B surface/switch/run.py build/new-power
python3 -B surface/switch/report.py build/new-power --write
```

A protocol check with `--probe` runs just one round. The report refuses to publish it as a measured comparison.
