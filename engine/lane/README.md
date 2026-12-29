# Separate input from a delayed observer

When an input source still works, a delayed callback need not hold up the texture. In four interrupted blocks on M5 Max, making every new contact image immediately cut missed texture deadlines from 197 to zero. **184 callback deadlines still passed before that observer ran.** This test measures what an independent consumer could have read. There is no drawable, window or live display callback.

## What happened to momentum

An [image-by-image replay](m5/motion.csv) holds the last accepted pixels if a texture misses its one-interval lease. This is stricter than a consumer that can still take an old texture after the deadline. All four methods retained 5,256 of 5,256 ordinary momentum changes. Under pressure E and W retained all 2,628. A lost five, including one within the final 250 ms of a stop. B lost six, reached a 14 px change of speed and missed an exact stop. That texture finished 60.35 ms after its source event. E and W took at most 50.76 and 51.02 ms on the same four card endings. [Stop records](m5/ends.csv) include the separate short gesture and [per-section records](m5/sections.csv) include recontact. None of the times are presentation timestamps.

## The cost of getting ahead

Eight ordinary and four interrupted blocks with 1,215 dates each at 120 Hz. [Recorded timings](m5/summary.csv) are medians of process results except counts (sums), CPU and GPU P99 and thermal state (maxima), and GPU power (pooled). The experiment retains the same 556 direct-contact positions and 659 momentum positions every time. The [full input verification](report.py) checks every packet identity, position, destination lease and GPU completion against the scheduled date. An old position cannot count for a later one.

| Producer | Ordinary misses / 9,720 | Interrupted misses / 4,860 | Late interrupted callbacks | Ready despite late callback | Ordinary direct images ready by interval start / 4,448 |
|---|---:|---:|---:|---:|---:|
| A, wait on observer | 1 | 197 | 187 | 0 | 0 |
| B, independent clock | 0 | 7 | 185 | 184 | 0 |
| E, produce on input | 0 | 0 | 184 | 184 | 4,447 |
| W, 1 ms cutoff | 0 | 1 | 184 | 184 | 4,283 |

A deadline expires one 120 Hz interval after the scheduled date. The last column uses the earlier date itself. The [interruptions](m5/stalls.csv) include 5, 10, 20 and 50 ms holds and the observed 9.400 ms late-entry case. A lost 192 contact dates and five momentum dates. B lost one contact and six momentum dates. W lost one contact. See [late entries and missing writes](m5/late.csv).

| Ordinary method | Writes per run | Contact median / P99 ms | CPU ms | GPU ms | Process mJ | End MiB |
|---|---:|---:|---:|---:|---:|---:|
| A | 1,215 | 7.48 / 8.75 | 229.8 | 113.8 | 413.5 | 228.1 |
| B | 1,215 | 7.47 / 8.73 | 235.1 | 116.6 | 460.9 | 228.1 |
| E | 1,455 | 0.63 / 1.33 | 279.2 | 200.7 | 505.4 | 228.1 |
| W | 1,215 | 6.49 / 7.72 | 236.0 | 143.8 | 435.1 | 228.1 |

Contact time starts at the scheduled arrival of the last packet for that image. It ends after both submission and GPU completion. It covers successful contacts only. Contact P99 is the median of eight run percentiles. The worst run GPU P99 exceeded 1.3 ms for every method. E used 16.7% more CPU time, 50.0% more GPU time and 20.2% more process energy than A on [paired differences](m5/paired.csv). Whole-GPU energy was lower in only three of eight pairs. The [two-channel check](m5/meters.csv) uses measured interval energy and checks the two launch orders separately. [GPU costs by phase](m5/parts.csv) include time in superseded writes. Queue delay starts at CPU return and is zero if execution already began. The [next experiment](../merge/README.md) avoids most of the superseded work.

## What the code does

[Run.m](Run.m) feeds the original input owner and private page from the [final image test](../consume/README.md). The input handler writes an actual received position. [DMWindow.h](DMWindow.h) keeps a single pending packet and a timer deadline. No displacement prediction. B, E and W pay for both the producer and the observer. There are two command slots and three distinct output textures. Each final texture stays leased through the deadline and GPU completion. A superseded, unpublished image can retire earlier once its replacement is submitted and the original GPU write is complete. Busy slots drop work without waiting.

The producer assumes access to timestamped input independent of the delayed observer, and a known clock phase. It cannot fix an AppKit thread that has yet to deliver the event or a blocked compositor. The interrupted times are injected during a real-time replay. The [plan](PLAN.md) describes the controls.

Run `./Metal.command lane audit` to verify the images or `./Metal.command lane time` for every block. `./Metal.command lane kit` builds a folder for another Apple silicon Mac. Use `./Bench.command time` inside it. `python3 -B engine/lane/report.py` reconstructs the saved experiment without Metal. `./engine/merge/test.sh` runs the native expiry and input-rate tests under sanitizers.

Run `python3 -B engine/lane/check.py` for independent checks of the verifier. It alters throwaway copies of an actual capture, rejects eight inconsistent records, checks equality and both sides of the deadline and exercises missing or disagreeing meter channels.
