# The cost of moving the same pixels

**Keep Glide as the reference.** On the M5 Max a single indexed compute dispatch saved about 58 MiB and cut GPU duration per positive report by 45% on the list and 65% on the cards in the [matched 120 Hz runs](#what-the-meter-saw-at-120-hz). CPU savings were smaller. The card scene missed more positions. The measured whole-GPU power change reversed in a later run. See [why a stop can pause with no missing drawables](#can-a-stop-look-uneven-with-no-missing-drawables) and [how lag changes produce double steps](#the-frame-before-and-the-frame-after-a-hitch). No combination established perfect pacing or a minimum energy budget.

The archive covers 566 valid launches, 396,375 measured submissions and 581 offscreen blocks, plus 13 launches in two abandoned sequences. The [offline audit](verify.py) rechecked 290,969 motion samples and found no changed direct positions. Only the test renderer received generated motion. The [browser study](../physics/README.md) inspects actual binaries.

[Run a comparison](#reproduce) · [Inspect the browser paths](../physics/README.md) · [First study of the momentum tail](../lab/REPORT.md)

## What reached the display

The [locked follow-up](SELECTED.md) used two fixed 120 Hz displays. Each path ran six times on each display, with the same 1531 × 961 physical pixels, dense cards, Metal 4, [1,129 packets](../lab/fixtures/continuous.csv) and causal momentum response. Each run includes five starts, an interruption, a reversal, four complete stops and four 800 ms windows of steady contact. Delivery includes jitter. This is generated input for comparing the renderer. No browser was driven with it.

Each cell below aggregates six launches. A clean window requires all 96 positive presentation times, the right phase, interior spacings within 20% of one refresh, no boundary gap longer than 1.2 refreshes, and no displacement error above one physical pixel plus one Q16 unit. Shortfall counts missing positions against 96 in each window. Bad steps count adjacent positions that exceed that displacement tolerance. Neither measure is the number of dropped drawables.

| Display and path | Clean / 24 | Shortfall | Bad steps | First move, ms | Contact age P95, ms | Zero reports / submitted |
|---|---:|---:|---:|---:|---:|---:|
| 0 · Glide | 5 | 162 | 377 | 30.59 | 35.96 | 478 / 6,161 |
| 0 · Opaque | 7 | 138 | 276 | 31.81 | 37.16 | 419 / 6,158 |
| 0 · Glide on worker | 3 | 268 | 567 | 15.74 | 29.61 | 24 / 5,562 |
| 0 · Opaque on worker | 3 | 188 | 411 | 17.92 | 29.06 | 24 / 5,777 |
| 1 · Glide | 1 | 160 | 250 | 36.77 | 37.00 | 295 / 6,124 |
| 1 · Opaque | 1 | 172 | 243 | 33.76 | 41.76 | 340 / 6,086 |
| 1 · Glide on worker | 7 | 146 | 209 | 23.42 | 30.70 | 29 / 5,875 |
| 1 · Opaque on worker | 10 | 89 | 102 | 18.16 | 29.82 | 24 / 6,025 |

First movement is the median time from the first nonzero packet timestamp to the first changed position reported presented, across successful starts. Contact age is the median of per-launch 95th percentiles from sampled event timestamp to presentation. Neither includes touch sensing before the input timestamp or panel scanout. The worker comparison changes the driver, drawable count and retry policy together. The opaque split path and both workers also opt into startup confirmation. Labels in the raw tables are `original`, `opaque`, `serialPlain` and `serial`.

The shorter [mixed-gesture screen](data/front/summary.csv) gives a reason to try a worker. Onset improved from 43.91 to 22.34 ms and the count of tail steps larger than a pixel fell from five to zero. The worker had 1,460 positive times out of 1,492 submitted. [All 32 zeros](data/front/motion.csv) requested the previously reported position. Glide had 1,417 positives of 1,555 and only 29 of its 138 zeros requested the previously reported position. This comparison changes content preparation and scheduling together.

In the locked follow-up all 240 starts were observed. All 48 first turns went the right way. All 192 stops reached the exact target. Direct positions were unchanged at submission. One measured tail step exceeded one pixel in this group, on opaque split on display 1. The largest settling time for the opaque worker was 112.06 ms. [Display 0](data/hold0/summary.csv) · [Display 1](data/hold1/summary.csv) · [Window scoring](../lab/continuous.py)

**A low zero count can hide poor movement.** On display 0 the opaque worker had 183 long gaps within contact windows with no intervening zero report. In 37 the next drawable acquisition exceeded 1.2 periods. Another 336 steps had a regular presentation interval and the wrong distance. All 336 also had irregular spacing of the sampled input timestamps. The renderer can display exactly the latest position and still move unevenly. These associations do not assign fault to one thread. [Gap breakdown on 0](data/hold0/gaps.csv) · [Gap breakdown on 1](data/hold1/gaps.csv)

| Display and path | App CPU, one core | CPU µs / positive | CPU path P99 µs | GPU µs / submit | GPU P99 µs | GPU mW | End MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 · Glide | 3.41% | 474 | 107 | 523 | 1,844 | 919 | 225.2 |
| 0 · Opaque | 3.35% | 459 | 103 | 495 | 1,585 | 979 | 225.2 |
| 0 · Glide on worker | 3.18% | 474 | 105 | 232 | 538 | 977 | 215.5 |
| 0 · Opaque on worker | 2.91% | 408 | 99 | 152 | 493 | 1,084 | 215.2 |
| 1 · Glide | 2.93% | 413 | 105 | 179 | 1,013 | 2,236 | 225.8 |
| 1 · Opaque | 2.98% | 412 | 102 | 133 | 1,255 | 1,963 | 225.7 |
| 1 · Glide on worker | 2.73% | 377 | 105 | 275 | 1,162 | 1,790 | 215.8 |
| 1 · Opaque on worker | 2.74% | 364 | 102 | 153 | 1,057 | 1,714 | 215.3 |

CPU time per positive report includes other app threads and work spent on unsuccessful attempts. The CPU path measures elapsed critical work after acquisition for a worker. Its wait happens away from the display-link callback. Median P99 acquisition for the opaque worker was 13.54 and 13.44 ms. It has no display-link deadline telemetry. GPU times are elapsed execution times of our command buffers. GPU power is **gross device-wide**. The test order, OS load and compositor activity differed between the two blocks. The screens alone cannot explain the difference.

## Where the GPU savings held up

The [initial screen](data/scan/summary.csv) compared nine paths in 36 launches. In one Metal 4 comparison, Glide averaged 554 µs of GPU duration per submission and opaque 475 µs. Other runs moved the opposite way. Even a clear-only pass has scheduling costs. To separate the cost of the pixels from the rate at which macOS accepted frames, we ran a fixed-work experiment.

A warmed classic Metal queue renders 16 offsets per command buffer into an offscreen BGRA8 texture. The test **waits** after each buffer, outside the presentation code. A fixed block performs 800 batches on a 4 ms schedule, retaining any overrun. All paths do the same 12,800 passes. This high rate makes small differences in GPU cost measurable. It is deliberately far above ordinary scroll traffic. [Initial list](data/list-fixed/summary.csv) · [Initial cards](data/cards-fixed/summary.csv) · [Separate saturated throughput](data/list-saturated/summary.csv)

The follow-up alternated 12 adjacent pairs per scene with an idle block before and after each pair. Each path rendered 153,600 passes per scene. Values are medians **of within-pair differences** and of individual percentage changes. Each lower count is out of 12. Absolute paired differences can differ from the difference of the marginal medians.

| Change | GPU µs / pass | Lower | Whole GPU mW | Lower | App CPU µs / pass |
|---|---:|---:|---:|---:|---:|
| [List, Glide → opaque](data/list-pairs/deltas.csv) | −6.43 (−9.6%) | 12 | −185 (−15.8%) | 12 | +0.13 |
| [Cards, Glide → opaque](data/cards-pairs/deltas.csv) | −37.00 (−35.7%) | 12 | −1,582 (−52.1%) | 12 | −1.06 |
| [List, opaque → two pipelines](data/list-materials/deltas.csv) | −1.31 | 7 | −60 | 10 | −0.28 |
| [Cards, opaque → two pipelines](data/cards-materials/deltas.csv) | −3.49 | 8 | −51 | 7 | −0.75 |

The first two GPU results kept their sign in both orders. CPU results were mixed. On cards, separating the material pipelines **added** 3.09 µs when opaque ran first and saved 6.27 µs in reverse order. Keep the simpler single draw for now. [On-screen materials](data/material/summary.csv) and [instrumented vertex and fragment diagnostics](data/stages/summary.csv) are supporting checks. Stage timestamps can overlap and include scheduling. Adding them would not yield total GPU duration.

## What changed in Metal

* Dream produces a repeating group of 32 rows of height 96 pixels. [Glide](../src/scroll.dream) uses a fixed list of 16-byte quads. [Compact geometry](../src/Pack.c) keeps only live 8-byte records and retains blending. [Opaque spans](../src/scroll.metal) resolve the final paint owner before submission, keep the transitions needed for fractional movement, and combine glyph coverage with the appropriate background. They write opaque pixels in one pass. The builder rejects unsupported input. These are specialized optimizations for this retained group, with no arbitrary DOM stacking, image decode, clip chains or live video.
* At 1440 × 900, reported list content resources dropped from 96 to 41.25 KiB. This count omits drawables, allocator space, CPU scratch, driver memory and any offscreen cache. A saved 55 KiB cannot explain hundreds of MiB of process footprint. The two full-color cache comparisons need roughly 17.5 MiB of retained backing here. They allow a one-level channel error and are controls. A blank draw has no useful image. A [cached layer control](data/front/summary.csv) took 0.50% app CPU and 64.3 MiB, with no per-drawable feedback for judging visible motion.
* The compact, opaque and two-pipeline variants matched **5,363,830,800 bytes per GPU** against Glide in the [M5 Max](data/pixels-final.csv) and [M4 Pro](data/pixels-m4.csv) tests. Seven shapes, 18 offsets, both Metal APIs, dynamic generations, an odd width, a one-pixel height and wraparound are covered. This qualifies the tested pixels. It cannot establish display cadence.
* The [first packer](data/prepared-prior.csv) walked too much horizontal space when content changed. [Bounding work by geometry](data/prepared-current.csv) brought median CPU time for 8192-wide changing cards from 4,331 to 196 µs per generation. [Validating a geometry template before recoloring](data/prepared-palette.csv) reached 121 µs. At 1440 pixels, list recoloring took 3.48 µs versus Glide's 5.15. Changing cards took 124 µs versus 4.70. The extra preparation belongs on the producer, and high edit rates can erase any CPU savings.

## Where memory goes

A [separate process per case](context.m) held its own resources alive, sampled after setup, after first use and after 12 offscreen submissions, then dropped the queue. Physical footprint in MiB is the median of three measurements on this system.

| Warm case | Physical MiB |
|---|---:|
| Empty command | 6.84 |
| Transfer only | 124.20 |
| Clear and store | 188.83 |
| Clear, queue limit of one | 188.88 |
| Metal 4 clear | 193.70 |
| Opaque | 197.22 |
| Metal 4 opaque | 202.20 |

The classic clear case was at 6.67 MiB before its first pass. At warm idle the graphics ledger read 178.44 MiB while Metal reported 6.42 MiB allocated. These are different accounting views and cannot be added. Releasing the opaque queue left 15.83 MiB in classic Metal and 20.88 MiB in Metal 4. This test implicates resources tied to first use of a queue on this machine. It does not identify the driver's individual allocations or establish a fixed tax for all Metal apps. [Raw samples](data/context.csv)

* **Reuse the first available allocator.** In [the slot comparison](data/slots/summary.csv) the median amount reported by the Metal 4 allocators went from 7,034 to 2,394 KiB. The process ended at 218.1 versus 222.8 MiB. Busy slots remain ineligible. Two drawables alone did little for footprint.
* **Trim after a long pause.** In [the four-second spacing test](data/pause/summary.csv), replacing a completed queue after 1.2 seconds of quiet reduced end footprint from 223.0 to 41.7 MiB on the split driver, and 214.7 to 31.6 MiB on the worker. Each treatment retired 20 queues. CPU rose from 0.72% to 0.86% and 0.66% to 0.81% respectively. The worker gained two large tail steps from a baseline of zero. End footprint does not describe active use. Reserve retirement for real memory pressure or long idle.
* **Check the first paint.** [Fourteen static launches](data/idle/summary.csv) recorded zero measured submissions but five lacked a confirmed first paint. [Repeating startup](data/start/summary.csv) with bounded confirmation produced 12 successes in 12 launches across two drivers, versus 11 in 12 without the option. It makes a finite number of attempts. A quiet blank window cannot pass as a rendering win.

## Stress and negative controls

* **Continuous clock.** At 1,375 physical px/s, the [blank control](data/drive0/summary.csv) had 189 zero presentation times in 6,465 submissions. Every one had an on-time present return and GPU finish. On the [larger card test](data/drive1/summary.csv) the blank control had 480 in 6,337. On that test opaque had 351 in 6,434 and Glide had 231 in 6,441. Application deadlines and the compositor's reported outcome are separate observations. Even blank draws cannot isolate WindowServer, the driver, scheduling and feedback artifacts from one another.
* **Larger images.** At [2608 × 1600](data/large/summary.csv) Glide and opaque split took 758 and 536 GPU µs per submission. The opaque path had six tail steps above one pixel against zero for Glide. The opaque worker took 306 µs with one large step. All three reached 16 exact stops.
* **Refresh request.** Asking for [60 Hz on a fixed 120 Hz display](data/sixty/summary.csv) took 0.89% app CPU for Glide and 1.00% for opaque, with 35 and 36 large tail steps. Both reached all 16 stops. A true 60 Hz panel may behave differently.
* **Document stalls.** At 30 requested updates/s, the producer waits inside the document worker, preserving the active scene. The [publication counts](data/producer/summary.csv) include warmup. At 50 ms the producer completed fewer updates. These are timer and processing delays, even though the counter for failure to find a free slot stayed at zero. All 160 measured stops were exact. Busy periods varied during the test, so the apparent peak at 20 ms is not a threshold.

| Stall | Publications, Glide / opaque | Zero reports, Glide / opaque | Tail steps > 1 px, Glide / opaque | App CPU, Glide / opaque |
|---|---:|---:|---:|---:|
| 0 ms | 1,221 / 1,221 | 1 / 0 | 0 / 0 | 2.13% / 2.69% |
| 5 ms | 1,220 / 1,220 | 12 / 0 | 0 / 0 | 2.19% / 2.90% |
| 10 ms | 1,220 / 1,220 | 11 / 18 | 1 / 0 | 2.19% / 2.88% |
| 20 ms | 1,220 / 1,220 | 67 / 79 | 7 / 7 | 2.48% / 3.32% |
| 50 ms | 765 / 765 | 2 / 0 | 0 / 1 | 2.11% / 2.39% |

[Delaying every 23rd callback](data/late/summary.csv) by 11 ms yielded 70 late present returns on Glide and 74 on opaque. The traces counted 107 and 122 zero presentation reports. GPU finish times were still before the requested presentation times. These counts have different definitions and can overlap. We kept all 32 complete stops.

## Can compute save active memory?

[Indexed compute](LOOKUP.md) makes the drawable writable and runs a single classic Metal dispatch, without a preliminary graphics pass. It shares scanlines with identical paint owners. A 32-column group has one owner when uniform and individual entries otherwise. The glyph atlas remains single channel. Only immutable groups that pass validation are eligible. The owner words have a 4 MiB bound, in addition to a 45,640-byte header and other resources.

An early version on the M4 Pro disagreed by one green channel level at pixel (114, 23) on the 800 × 3072 wrap case. We rejected it. The render and compute pipelines had rounded the palette differently. Preserving two rounding points produced exact equality over [893,971,800 bytes on M4 Pro](data/lookup-m4.csv) and [the same bytes on M5 Max](data/lookup.csv). All seven shapes here are **static**.

* Across [four fresh process pairs](data/lookup-context.csv), median warm offscreen process footprint went from 196.38 MiB with classic opaque rendering to 141.19 MiB with compute, even though Metal's allocation counter went from 6.36 to 6.94 MiB. The [incremental CPU cost to build the index](data/lookup-prepare.csv) was 696 µs for the 1440-wide list, 824 µs for 1531-wide cards and 3.12 ms for 8192-wide cards. These times exclude the span pass and allocation. The index bytes include both levels and the header.
* At equal work, app CPU per pass fell in all 12 pairs per scene. Median paired changes were −72.1% on the [list](data/list-lookup/deltas.csv) and −72.0% on [cards](data/cards-lookup/deltas.csv). GPU duration **rose** by 8.2% and 20.2%. Median gross GPU power rose by 145 and 21 mW, with both signs observed. This loop amortizes queue costs across 16 passes. It is unsuitable for estimating an app-wide CPU percentage.
* In the [windowed list test](data/lookup/summary.csv), the same classic comparison went from 218.1 to 162.9 MiB, 1.43% to 1.32% of one core, 85.6 to 56.6 µs per submission and 1,322 to 1,062 gross GPU mW. Median first movement took 51.08 ms with compute versus 48.45 ms with opaque. Compute produced one tail step above one pixel versus five for classic opaque and zero for Metal 4 opaque. Four launches per path are too few for a general power claim. Computing the same pixels on a different schedule changed the relative costs.
* On [dense cards on display 1](data/contact/summary.csv), the same comparison saved a similar amount of memory (220.7 to 165.3 MiB) and reduced CPU from 2.67% to 2.35%. GPU duration went from 115.5 to 78.6 µs per submission. This time gross GPU power moved the **other way**, from 1,473 to 1,566 mW. Opaque had 4/16 clean windows, lookup 3/16. Across the four treatments in that block all 64 stops were exact and no tail step exceeded one pixel.

## What one fewer lookup buys

A solid pixel initially used a row index, group entry and palette. The [flat group map](FLAT.md) puts the final color of uniform regions directly in its first level. A paired dispatch can reuse that value for the adjacent pixel. Mixed regions and glyphs still have to resolve the correct coverage. The extra directory costs `4 × 3072 × ceil(width / 32)` bytes, or 540 KiB at width 1440. Building it increased median index construction CPU time from 696 to 713 µs for that list and from 824 to 828 µs for 1531-wide cards. [Preparation](data/flat-prepare.csv) · [1,787,943,600 matching bytes on M5 Max](data/flat.csv) · [M4 Pro](data/flat-m4.csv)

Matched changes below are medians of within-block percentages against classic opaque, eight blocks of 12,800 passes per treatment in a balanced four-way crossover. A negative percentage means lower cost. The final column shows how many paired meter readings were lower.

| Scene and compute path | CPU / pass | GPU / pass | Gross GPU mW | Lower mW |
|---|---:|---:|---:|---:|
| [List, map](data/list-flat/opaque-map.csv) | −72.1% | −9.6% | +5.0% | 1/8 |
| [List, pair](data/list-flat/opaque-pair.csv) | −70.4% | −14.6% | +0.2% | 4/8 |
| [Cards, map](data/cards-flat/opaque-map.csv) | −71.1% | −8.1% | −4.1% | 4/8 |
| [Cards, pair](data/cards-flat/opaque-pair.csv) | −72.5% | −7.8% | +10.0% | 2/8 |

Map finished faster on the GPU than opaque in seven of eight blocks for each scene. Compared **directly to lookup** it cut GPU duration by 12.3% on the [list](data/list-flat/lookup-map.csv) and 21.4% on [cards](data/cards-flat/lookup-map.csv). Power decreased in seven and five of those comparisons. That made map a reasonable candidate for further study. It did not establish a power advantage over the original renderer.

### Direct comparison with original Glide

The high-rate [follow-up](CADENCE.md) removed an indirect comparison through opaque. Each path rendered 153,600 passes per scene. Each paired change below is the median of 12 block differences divided by their individual baselines. The table's absolute values are separate medians. All timings include late batches.

| Scene and measure | Original linear | Map | Paired change | Lower blocks |
|---|---:|---:|---:|---:|
| [List](data/list-direct/deltas.csv) CPU µs/pass | 21.80 | 6.18 | −71.6% | 12/12 |
| List GPU µs/pass | 69.62 | 66.48 | −4.1% | 11/12 |
| List GPU mW | 1,282 | 1,143 | −10.9% | 12/12 |
| List gross GPU µJ/pass | 320 | 286 | −10.9% | 12/12 |
| [Cards](data/cards-direct/deltas.csv) CPU µs/pass | 22.21 | 6.26 | −71.9% | 12/12 |
| Cards GPU µs/pass | 105.24 | 71.53 | −31.7% | 12/12 |
| Cards GPU mW | 2,919 | 1,343 | −53.6% | 12/12 |
| Cards gross GPU µJ/pass | 730 | 336 | −53.6% | 12/12 |

The sign of CPU, GPU and power differences held in both orders. The median GPU power change was −142 mW on the list and −1,535 mW on cards. Estimated energy above adjacent idle fell from 144 to 108 µJ/pass on the list and 547 to 157 µJ/pass on cards. These subtract the same idle bracket from both paths. The measurements are related and cannot be counted as independent replications. During cards the median share of sampled GPU ticks outside off and P1 went from 38% to 0%. The high-work experiment can reach different operating states from a desktop rendering one frame at a time.

[All list blocks](data/list-direct/per_block.csv) · [All card blocks](data/cards-direct/per_block.csv). The fixed-work schedule has 800 timed batches per active block. Across those blocks the number that overran their 4 ms slot went from 764 to 741 on the list and 1,015 to 801 on cards. These are throughput diagnostics. They do not correspond to missed screen refreshes.

### What repeated on the M4 Pro

**The map path used less CPU and less whole-GPU energy in all 24 pairs. Its GPU time got worse on the list in all 12 pairs.** The M5 Max list result did not carry over. GPU duration alone would have picked the more energy-intensive path here.

The M4 Pro ran the [specified schedule](SECOND.md) on macOS 27.0.1 with AC power at the beginning and end of each test. Thermal state was nominal in all 74 blocks. The [transfer kit](data/paired-kit.json) contained the same Dream archive and shaders for both Macs. The earlier M5 Max direct test and this M4 Pro test used identical shaders and [workload code](work.m) across two source revisions, with separately built host executables. The M4 Pro had no useful second GPU, CPU or DRAM energy channel. The main GPU meter covered at least 84.0% of every list block and 90.8% of every card block, using only complete contiguous intervals. Gross energy per pass scales each block's mean whole-GPU power by elapsed time and divides by total passes. Each row gives two medians, then the median paired percentage.

| Scene and measure | Linear | Map | Paired change | Lower blocks |
|---|---:|---:|---:|---:|
| [List](data/list-m4/deltas.csv) CPU µs/pass | 65.53 | 16.70 | −74.5% | 12/12 |
| List GPU µs/pass | 81.08 | 104.01 | **+28.2%** | 0/12 |
| List GPU mW | 841 | 789 | −6.3% | 12/12 |
| List gross GPU µJ/pass | 210 | 197 | −6.3% | 12/12 |
| [Cards](data/cards-m4/deltas.csv) CPU µs/pass | 62.81 | 16.71 | −73.7% | 12/12 |
| Cards GPU µs/pass | 165.98 | 120.86 | −27.4% | 12/12 |
| Cards GPU mW | 2,290 | 899 | −60.6% | 12/12 |
| Cards gross GPU µJ/pass | 573 | 225 | −60.6% | 12/12 |

The signs held in both orders. On the list the indexed path added 22.5–23.1 µs of GPU time per pass, while the sampled share of GPU ticks in the off state increased from 22.4% to 37.6%. This does not identify a cause for the timing difference. The card baseline overran 3,921 of 9,600 batch deadlines. Map overran 214. The list counts were 180 and 139. All blocks lasted 3.200–3.210 seconds to the nearest millisecond and every active block completed all 12,800 passes. We kept all overruns. The driver waits for each **16-pass offscreen batch** in this throughput diagnostic. No such wait is needed for presentation. These numbers cannot establish 120 Hz energy or smoothness. [List records](data/list-m4/per_block.csv) · [Card records](data/cards-m4/per_block.csv)

### When the memory saving appears

At 1440 × 900, each path ran in four fresh processes in [balanced order](context.sh) per Mac. After twelve frames and a 100 ms pause we measured process footprint, then released the queue, retained the target and renderer, and measured again 100 ms later. All 16 warmed comparisons favored map. The table shows paired median **map minus linear** changes in MiB. Negative numbers favor map.

| Device and API | Ready before first draw | Warm | After queue release |
|---|---:|---:|---:|
| [M5 Max](data/direct-context-deltas.csv) classic | +1.43 | −54.23 | −1.39 |
| M5 Max Metal 4 | +1.42 | −57.66 | −4.80 |
| [M4 Pro](data/direct-context-m4-deltas.csv) classic | +1.48 | −36.25 | +0.86 |
| M4 Pro Metal 4 | +1.48 | −39.55 | −4.45 |

The index costs memory to prepare. Even with the queue warm the device's allocation counter was about 1 MiB **higher** with map. Most of the process savings appeared in charged graphics memory after the first draw and went away with queue release. A resource inventory that omits that charge would rank the paths incorrectly. The queue experiment cannot identify individual driver allocations or prove when the system will reclaim memory. [All M5 Max measurements](data/direct-context.csv) · [All M4 Pro measurements](data/direct-context-m4.csv) · [Paired analysis](queue_memory.py)

### Active desktop

This block compared the classic workers head to head. All four workers use two drawables and confirmation on startup. The original Glide reference uses Metal 4, the display link and three drawables. The original-to-map comparison changes the renderer, driver and API together. Each row contains four launches and 16 sustained contact windows.

| Display and path | Clean / 16 | Shortfall | Bad steps | First move ms | CPU µs / positive | GPU µs / submit | GPU mW | End MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 · Glide | 0 | 154 | 309 | 30.76 | 355 | 566 | 937 | 225.7 |
| 0 · Opaque | 0 | 191 | 350 | 21.53 | 338 | 172 | 1,031 | 209.3 |
| 0 · Lookup | 1 | 182 | 280 | 22.16 | 305 | 133 | 1,038 | 154.0 |
| 0 · Map | 0 | 124 | 310 | 20.17 | 299 | 109 | 1,135 | 154.8 |
| 0 · Pair | 0 | 196 | 378 | 16.35 | 310 | 172 | 1,056 | 154.8 |
| 1 · Glide | 12 | 10 | 89 | 32.83 | 342 | 149 | 1,264 | 225.5 |
| 1 · Opaque | 12 | 0 | 21 | 18.17 | 319 | 116 | 1,216 | 209.1 |
| 1 · Lookup | 15 | 1 | 1 | 18.67 | 296 | 70 | 1,216 | 153.8 |
| 1 · Map | 14 | 3 | 2 | 18.05 | 298 | 57 | 1,221 | 154.5 |
| 1 · Pair | 15 | 2 | 1 | 18.33 | 286 | 48 | 1,197 | 154.5 |

[Display 0](data/index0/summary.csv) · [Display 1](data/index1/summary.csv). All 160 stops were exact and all 40 turns went the right way on the first reported direct sample. Map's median CPU path P99 was 182 and 153 µs. GPU P99 was 568 and 76 µs. The 500 µs GPU goal failed on display 0. Both screens showed about 71 MiB less memory than the original. Most of that difference persisted when holding the API and drawable count fixed against opaque.

### Two kinds of uneven movement

Across the first five contact studies ([hold 0](data/hold0/gaps.csv), [hold 1](data/hold1/gaps.csv), [contact](data/contact/gaps.csv), [index 0](data/index0/gaps.csv), [index 1](data/index1/gaps.csv)), there were 36,791 adjacent positive pairs within fixed windows.

* **A long interval.** Of 2,626 intervals longer than 1.2 periods, 1,881 came from consecutive attempts. In all 1,881, both GPU work and the present call for the later frame had finished by the *earlier* reported presentation time. In 1,234 of those cases the source timestamps also advanced by one nominal interval within tolerance. A regular source timestamp does not establish punctual delivery. These logs cannot identify the latch cutoff, internal compositor buffering or panel timing. They do show that reducing the GPU command duration alone is an incomplete remedy.
* **The wrong distance on time.** Of 34,165 pairs with regular reported timing, 4,020 had a step more than one pixel plus one Q16 unit from the expected movement. All 4,020 also had irregular spacing between the source timestamps selected by the renderer. The actual sampling calls were spaced regularly in 1,855 of those cases. A display callback can run on time and sample two positions that represent unequal intervals. [Definitions and counters](intervals.py)

These observations apply to direct, constant-speed contact in this fixture. Momentum stops, intentional still frames, initial paint, and launch or wake delays are outside these windows.

## Timing requests and the two Metal APIs

The [worker timing experiment](CADENCE.md) varied **only the timing request** on classic map. Each row is four launches. A grid target requires a recent positive anchor. Without one, the worker requests immediate presentation. The minimum-duration option requests one nominal period.

| Display and request | Clean / 16 | Shortfall | Bad steps | First move ms | Contact age P95 ms |
|---|---:|---:|---:|---:|---:|
| 0 · Immediate | 2 | 144 | 399 | 17.83 | 30.06 |
| 0 · Grid | 3 | 144 | 272 | 22.25 | 30.82 |
| 0 · Minimum | 2 | 170 | 324 | 21.91 | 30.04 |
| 1 · Immediate | 14 | 1 | 2 | 18.09 | 22.63 |
| 1 · Grid | 8 | 14 | 18 | 18.70 | 23.42 |
| 1 · Minimum | 9 | 4 | 207 | 17.94 | 20.94 |

[Display 0](data/cadence0/summary.csv) · [Display 1](data/cadence1/summary.csv). All 96 stops were exact. Neither request cleared the two-display gate. Every explicit grid request got a positive time. Yet [1,267 / 3,696](data/cadence0/requests.csv) and [895 / 4,040](data/cadence1/requests.csv) were more than 20% of a period later than the intended grid boundary. A constant lag need not disturb spacing. A change in lag can.

The [Metal 4 follow-up](COMPUTE4.md) kept the same serial acquisition worker, startup policy and two drawables for **every** path. The extended [M4 Pro](data/indexed4-m4.csv) and [M5 Max](data/indexed4.csv) offscreen gates checked **5,363,830,800 bytes per GPU** against Glide for the three indexed kernels, seven static shapes, both APIs and 18 offsets. No byte differed. Map 4 uses a reusable argument table per free slot. Pinned also reuses the first available allocator and pins the static scene.

| Display and worker | Clean / 16 | Shortfall | Bad steps | First move ms | CPU path P99 µs | GPU P99 µs | End MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 · Linear 4 | 0 | 147 | 381 | 16.66 | 110 | 571 | 215.8 |
| 0 · Classic map | 0 | 138 | 337 | 20.69 | 167 | 391 | 154.8 |
| 0 · Map 4 | 0 | 147 | 397 | 15.33 | 84 | 405 | 156.1 |
| 0 · Pinned | 0 | 155 | 293 | 22.31 | 88 | 343 | 155.5 |
| 1 · Linear 4 | 4 | 20 | 290 | 25.38 | 87 | 1,423 | 215.9 |
| 1 · Classic map | 7 | 14 | 10 | 18.33 | 129 | 75 | 154.5 |
| 1 · Map 4 | 11 | 19 | 16 | 22.13 | 77 | 75 | 156.1 |
| 1 · Pinned | 1 | 16 | 61 | 22.30 | 76 | 162 | 155.8 |

[Display 0](data/api0/summary.csv) · [Display 1](data/api1/summary.csv). All 128 complete stops reached their exact endpoints. No tested tail step exceeded one pixel. All 32 turns moved in the intended direction on the first reported direct sample. A low submission P99 excludes time spent waiting for a drawable on the worker. The classic-to-4 change shortened the call path on both displays. It failed to preserve all of the classic map positions. Pinning did not produce a consistent improvement.

## Can a stop look uneven with no missing drawables?

**Every one of the 128 tested stops contained a pause and a small restart.** There were no zero or unknown reports in the scored tails. Every one of the 2,443 position changes produced a different bitmap in an offscreen readback. Those facts still permit uneven movement. The gaps tell us why.

We rechecked all [display 0](data/api0/tails.csv) and [display 1](data/api1/tails.csv) stops, covering the four API treatments above. We used the same complete windows and the positive report immediately before each window. [Every interval](data/stop-intervals.csv) is classified from the previous frame’s pending state, its target and the scheduled delivery of the first new position. This is the lab’s [controlled input](../lab/fixtures/continuous.csv). The fixture's due times describe the schedule. Actual dispatch to the app can run late. The [live probe](../physics/README.md#read-the-coast-intervals) uses the delivery time recorded inside the view.

| Previous report and next input | Intervals | Longer than 12.5 ms | Longest |
|---|---:|---:|---:|
| Motion still pending | 2,187 | 165 | 16.67 ms |
| At target, next change already due | 41 | 19 | 25.00 ms |
| At target, next change due later | 215 | 214 | 166.67 ms |

There was exactly one gap over 50 ms per stop. All 128 were in the last row. The median gap was 133.33 ms, with the next change due a median 122.21 ms after the earlier report. The median from that due time to the next positive was 14.45 ms. The medians are computed separately. The new report moved just 0.03125 or 0.0625 px. The input changes defining these gaps were scheduled 192–216 ms apart. **This is a restart after a quiet stretch in the test input.** Counting the whole gap as dropped frames would blame the renderer for motion it had no instruction to perform. Conversely, 165 intervals took more than 1.5 refresh periods while motion was pending, so these tests do exhibit pacing problems too.

This distinguishes two ways a late coast can feel wrong. A direct replay of sparse positions can stop and start. An uninterrupted supply of positions can still suffer a missed opportunity or a recovery step. A display callback fix cannot supply an unknown future delta. Lengthening every response to span the longest gap would delay the endpoint and risk dragging old movement into the next contact. Measure which case a real flick exhibits before changing physics.

### Did the pixels follow those positions?

The [readback protocol](STOP-PIXELS.md) recovered all 85 distinct Q16 offsets without rounding ambiguity. The new test used the archived shaders, the same 1531 × 961 cards and the original renderer's two adjacent integer frames to estimate fractional progress. These are new offscreen renders of logged positions. The two display traces both originated on the M5 Max.

* On **each** of the [M5 Max](data/stops.csv) and [M4 Pro](data/stops-m4.csv), the linear and map paths on classic Metal and Metal 4 agreed across 1,500,716,820 compared bytes. All 85 image digests were distinct. The largest deviation from rounded linear interpolation was one BGRA8 code. The maximum logged step was 0.4375 px. The largest fitted step was 0.43762 px. No fitted step reversed or repeated, and the largest difference from the requested step was below 0.00067 px. [Results by trace and GPU](data/stop-transitions.csv)
* **Across** the two Macs the 85 corresponding native image digests all differed. A [two-way control](ATLAS.md) isolated the input. The grayscale atlas drawn by Core Text differed at 604 of 49,152 coverage bytes, each by one, across 83 cells. Capturing the bitmap left the native result unchanged. Exchanging just that bitmap before packing and upload reproduced the other Mac’s entire report in both directions, including every image digest. [Report and atlas hashes](data/atlas.json). No font bitmap is published. The control does not identify why the CPU-side glyphs differed.

For this scene, a subpixel position survives to the output texture. The image coefficient measures agreement with a linear transition in stored channel space. It cannot measure the light from the panel, perceived smoothness or an individual’s gesture.

## What the meter saw at 120 Hz

This is the comparison to use for **active window costs**. Original and map both use Metal 4, the same dedicated CAMetalDisplayLink on display 1 and the same unmodified timing policy. The list covers 1440 × 900 physical pixels and the cards 1531 × 961. Both move at 1,375 physical pixels/s, evaluated at the display link's target presentation timestamp. This checks known motion through a real display pipeline. It says nothing about human response time. There were 12 adjacent launch pairs for each scene with alternate starting order. Each launch requested 8.5 seconds after 1.5 seconds of warmup. Observed durations ranged from 8.90 to 9.01 seconds.

The cost denominator includes **all work**, divided by positive presentation reports. This charges unsuccessful submissions. Gross GPU energy per report estimates whole-GPU mW times measured seconds divided by reports, with the appropriate unit conversion. All power figures here are machine-wide. The two absolute columns are separate medians. The relative change uses the median of 12 paired percentages.

| Scene and measure | Original | Map | Paired change | Lower / 12 |
|---|---:|---:|---:|---:|
| [List](data/rail0/original-map.csv) CPU µs / positive | 280.65 | 247.46 | −13.1% | 11 |
| GPU µs / positive | 88.44 | 48.45 | −45.4% | 11 |
| End footprint MiB | 222.59 | 164.95 | −25.9% | 12 |
| GPU mW | 1,955 | 1,894 | −1.1% | 9 |
| Gross GPU µJ / positive | 16,411 | 15,929 | −1.0% | 10 |
| [Cards](data/rail1/original-map.csv) CPU µs / positive | 298.11 | 295.36 | −5.7% | 8 |
| GPU µs / positive | 150.72 | 51.68 | −64.9% | 12 |
| End footprint MiB | 225.47 | 167.46 | −25.7% | 12 |
| GPU mW | 1,673 | 1,600 | −4.4% | 10 |
| Gross GPU µJ / positive | 13,950 | 13,352 | −4.3% | 10 |

The paired gross GPU power changes were −22 and −72 mW. Both orders had the same sign, with different magnitudes (cards −192 mW original first, −69 mW map first). The [list](data/rail0/summary.csv) moved from 3.31% to 2.95% of one core. The [cards](data/rail1/summary.csv) moved from 3.57% to 3.52%. Median CPU path P99 moved from 97 to 71 µs and 95 to 74 µs respectively. Median GPU P99 fell from 93 to 55 µs and 155 to 54 µs. Those are per-launch quantile medians.

| Active path | Positive / estimated opportunities | Pooled reports/s | Zero | Missing targets | Gaps | Bad steps | Uninterrupted / 12 |
|---|---:|---:|---:|---:|---:|---:|---:|
| List · Original | 12,777 / 12,940 | 118.48 | 156 | 7 | 162 | 156 | 2 |
| List · Map | 12,765 / 12,921 | 118.56 | 146 | 10 | 159 | 147 | 1 |
| Cards · Original | 12,897 / 12,949 | 119.52 | 50 | 2 | 52 | 52 | 2 |
| Cards · Map | 12,818 / 12,896 | 119.30 | 74 | 4 | 74 | 73 | 2 |

Gaps count missing nominal periods between consecutive positives. Bad steps count displacement differences above one pixel from the nominal step of 11.4583 px. Uninterrupted requires measured callback coverage including the boundaries, all positive reports, target and presentation spacings within 20% of one period, and no bad steps. The [list](data/rail0/link.csv) and [card](data/rail1/link.csv) checks also track **alignment** to within 20% of the predicted time, separately from spacing. These checks include no startup or standby interval. Across the 48 launches no measured present return or GPU end was late. The net throughput difference was small. The extra card gaps prevented a general recommendation.

### The frame before and the frame after a hitch

We compared **51,209** adjacent positive reports across the [list](data/rail0/transitions.csv) and [cards](data/rail1/transitions.csv). The error is `actual − target` measured in nominal periods, classified only within 0.2 of an integer. A phase change describes timestamps. It does not identify a particular process or hardware cause.

* **Extra pause.** In 318 pairs, error grew from zero to one period as targets advanced one refresh and actual presentation advanced two. Every time, the later frame's GPU work and present call had already finished by the earlier frame's actual presentation timestamp.
* **Double step.** In 324 pairs the error went from one period back to zero. The targets were two periods apart, but visible reports were one period apart. All 324 advanced twice the expected distance within the tolerance. Exactly one zero-time drawable intervened in 321 of them. These 324 account for 324 of 327 wrong steps at ordinary reported spacing.
* The two counts need not match. Runs can begin or end with different latencies. Longer gaps and other transitions stay in the [per-launch tables](data/rail1/phase.csv). These tests use a known clock trajectory. An end-of-flick jump under physical input can have other causes.

### Can one more frame of requested latency fix it?

We repeated the cards with five treatments, four launches per display. [Protocol and runtime restriction](LINK.md) · [Display 0](data/sync0/summary.csv) · [Display 1](data/sync1/summary.csv). The number after each path is the latency request. All rows use Metal 4 except classic. Miss rates pool positive reports against estimated opportunities within a display and path.

| Path | Display 0 missed | Display 1 missed | Display 0 bad steps | Display 1 bad steps | Display 0 GPU P99 µs | Display 1 GPU P99 µs |
|---|---:|---:|---:|---:|---:|---:|
| Original 1 | 11.98% | 3.64% | 514 | 152 | 1,989 | 480 |
| Original 2 | 13.35% | 3.46% | 570 | 145 | 1,968 | 322 |
| Map 1 | 15.20% | 1.69% | 651 | 72 | 2,093 | 213 |
| Map 2 | 12.79% | 3.88% | 547 | 163 | 2,011 | 139 |
| Classic map 1 | 11.81% | 5.33% | 470 | 215 | 2,015 | 343 |

Both requests still predicted about 24.95 ms from callback to display. No measured return or GPU end was late. **None of the 40 launches was uninterrupted.** The higher request improved one display and regressed the other for each Metal 4 path. Active map still ended near 167 MiB versus 225 MiB on both displays. Gross GPU mW for the latency-one comparison moved from 1,219 to 1,259 on display 0 and 1,797 to 2,052 on display 1. This directly limits the earlier power conclusion. The 1.1% and 4.4% reductions are specific to those pairs. The [same](data/sync0/transitions.csv) [two patterns](data/sync1/transitions.csv) recurred 2,483 and 2,479 times respectively. The displays shared a desktop, and measurements were sequential. Their differences cannot be assigned to the hardware alone.

### A measured pause and double step

In [card run map-02](data/rail1/map-02.csv.gz), the renderer moved at a fixed 1,375 px/s. These are actual submissions in the [first short example](data/rail1/lag-examples.csv) in this block. Each interval and displacement starts at the previous positive report. GPU lead is the target display time minus the GPU end. The app requested ordinary presentation. The layer reported time zero for 416.

| Submission | Target interval, ms | Reported interval, ms | Travel, physical px | GPU lead, ms |
|---:|---:|---:|---:|---:|
| 414 | 8.33 | 8.33 | 11.46 | 24.35 |
| 415 | 8.33 | 16.67 | 11.46 | 24.34 |
| 416 | — | No positive time | — | 24.36 |
| 417 | 16.67 | 8.33 | 22.92 | 24.34 |
| 418 | 8.33 | 8.33 | 11.46 | 24.40 |

At the sample for 417, the handler for 415 was still **17.38 ms** away and the zero report for 416 was **25.71 ms** away. Both calls for 417 had already returned before either result arrived. We cannot use that zero callback to repair 417.

The long interval and double step can also be far apart. We found every contiguous run of positive reports with one extra period of lag. We paired only runs starting with the exact extra-pause pattern above and ending with the two-target recovery. The three duration columns span the first late presentation through the recovery, with both endpoints observed. Some runs have further irregularities inside. The [classifier](episodes.py) keeps those, the unpaired runs and the boundary cases in the downloadable data.

| Study | One-period runs | Paired | Only one late report in pair | Median ms | P90 ms | Longest ms |
|---|---:|---:|---:|---:|---:|---:|
| [List, 24 launches](data/rail0/lag-summary.csv) | 250 | 220 | 9 | 133.33 | 749.99 | 4,766.62 |
| [Cards, 24 launches](data/rail1/lag-summary.csv) | 95 | 84 | 16 | 58.33 | 500.00 | 4,633.30 |
| [Latency, display 0](data/sync0/lag-summary.csv) | 2,133 | 2,102 | 626 | 16.67 | 50.00 | 150.00 |
| [Latency, display 1](data/sync1/lag-summary.csv) | 413 | 330 | 63 | 58.33 | 683.33 | 3,274.98 |

These are **durations of an additional refresh of lag**. Content can continue to move on every refresh during that time. In the list and cards, 271 of 304 paired runs had regular one-period target and actual intervals throughout the interior, counting single-report interiors as regular. The compact example file limits illustrated runs to five late reports with ordinary neighbors and one intervening zero at the exit. There is no duration cut in the counts.

### Could earlier feedback predict a recovery?

In all 324 recoveries in the first comparison and 2,479 in the later latency block, the callback for the immediately preceding positive arrived after the new commit and present calls returned. In the 321 and 2,365 cases with an intervening zero, **every** such zero also arrived too late. At 294 of the first 324 recoveries at least one handler for the same run of lag had arrived by sampling. This is a retrospective observation. The app could not know when the run would end.

The [fixed rules](FEEDBACK.md) score earlier feedback on every measured submission after the first measured positive in each launch. `Late` flags if the most recent available positive by submission order was one refresh late. `Gap` uses the two-period jump from the previous submitted target. It cannot see that an intermediate drawable will have no positive time. `Both` requires both. The denominators differ from positive-to-positive pairs because flags can occur on unpresented submissions.

| Study and rule | Flags | Correct / recoveries | Other positives flagged | Zeros flagged | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| 24 pairs · Late | 15,152 | 296 / 324 | 14,504 | 352 | 1.95% | 91.36% |
| 24 pairs · Gap | 15 | 3 / 324 | 8 | 4 | 20.00% | 0.93% |
| 24 pairs · Both | 10 | 2 / 324 | 6 | 2 | 20.00% | 0.62% |
| Latency · Late | 20,346 | 996 / 2,479 | 17,525 | 1,825 | 4.90% | 40.18% |
| Latency · Gap | 267 | 114 / 2,479 | 141 | 12 | 42.70% | 4.60% |
| Latency · Both | 256 | 114 / 2,479 | 134 | 8 | 44.53% | 4.60% |

The first block contains 51,634 scored submissions across the [list](data/rail0/signal-summary.csv) and [cards](data/rail1/signal-summary.csv). The second contains 42,442 across [display 0](data/sync0/signal-summary.csv) and [display 1](data/sync1/signal-summary.csv). In two of its 296 correct flags the Late rule used a delayed report from an earlier run of lag. No flag changes a rendered position. These three rules give poor support for slowing motion whenever lag was last observed. Use the callback for measurement and for confirming the final pose. Keep a new direct movement responsive even when earlier results are pending.

## Allocation and energy checks

I repeated the indexed card path with [allocation markers](../lab/heap.py) in a separate build. Each of eight runs covers 120 submissions after the first 60. The schedule reverses order and includes both submission threads. The [call-site check](data/heap-map/call-sites.txt) found no direct call to the checked allocation functions from the ten Dream operations. It cannot see through Objective-C dispatch. The [heap records](data/heap-map/summary.csv) show why that matters.

| API | Traced submissions | Heap events per submission | Allocated bytes per submission | VM events |
|---|---:|---:|---:|---:|
| Classic Metal | 480 | 12 | 1,520 | 0 |
| Metal 4 | 480 | 25 | 2,109 | 0 |

Every grouped stack's next external frame was in an Apple component. The [classic](data/heap-map/link3-01.csv) and [Metal 4](data/heap-map/link4-02.csv) groups include command encoding, driver calls and drawable presentation. The instrumented renderer requests timing and presentation feedback. These are allocation events in the traced call trees, including that instrumentation. They measure neither net retained bytes nor all system allocations. A literal zero-allocation claim for the complete path fails here.

Could we attribute GPU power to this process? The [offscreen diagnostic](ledger.m) read the current task's GPU utilization field on the [M5 Max](data/task-gpu.csv) and [M4 Pro](data/task-gpu-m4.csv). Each machine ran four blocks of 960 passes interleaved with three idle checks. Metal timestamps showed positive execution intervals in every active block. Every task read succeeded and the utilization delta stayed zero. Both devices exposed only the timestamp set to this probe. [XNU's accounting code](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/task.c#L6390-L6483) accumulates time in this field. Even a working time counter would need an independent energy measurement. The device-wide meter remains the only GPU power result in this study.

## What to keep

Keep the full-resolution static map option for retained, opaque repeating content where image checks pass. Prepare it away from presentation, fall back to the existing renderer on unsupported content, and budget the index against the saved queue memory. Keep first-paint confirmation, retain resources across brief pauses, and test long-idle retirement separately. Keep direct movement, a catch during momentum and the natural tail separate. No result supports changing the default solely on the basis of a shorter encoding or GPU interval.

## Measurement boundaries

The [plan](PLAN.md), [replication gate](SELECTED.md), [compute comparison](LOOKUP.md), [flat map follow-up](FLAT.md) and [launch flags](plan.json) describe the stages. This is a retained scroll group on one shared M5 Max desktop, macOS 26.4, at 2× scale on two fixed 120 Hz Studio Display XDRs. M4 Pro results cover offscreen pixel equality, paired render costs, process memory and the counter diagnostic. All visible presentation results here come from the M5 Max. We did not capture the screen or change display settings. Other processes were active. The short repeats characterize these two displays on one shared system. Two earlier blocks abandoned after occlusion are archived [here](data/front-occluded) and [here](data/front-occluded-2) with all 13 launches excluded from scores. Repeated attempts after occlusion stay in the corresponding test directory. High load alone is never an exclusion.

* **Motion.** A submitted offset is associated with a positive [drawable presentation time](https://developer.apple.com/documentation/metal/mtldrawable/presentedtime). A reported zero stays zero, an absent handler stays unknown, and a skipped callback or skipped submission has its own accounting. A zero on an unchanged pose need not imply a visible hitch. A positive report says nothing about the age or correctness of the pixels. The [independent integrator](trajectory.py) checks every sampled replay against the delivered packet history within 1/65,536 of a pixel. No optical timing, human input data or browser trajectory was captured.
* **Time.** The [deadline to request presentation](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink/update/targettimestamp) differs from the requested display time. We record present return, GPU start, GPU finish and positive presentation times separately. An [elapsed GPU interval](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpustarttime) can reflect contention. A command buffer that finishes early may still miss presentation. The compute experiments disable [framebuffer-only access](https://developer.apple.com/documentation/quartzcore/cametallayer/framebufferonly) to support direct writes.
* **Power.** A separate [research executable](../lab/energy.m) uses macOS IOReport, an undocumented interface. Energy deltas in mJ divided by elapsed seconds give mW. Require contiguous, complete samples wholly inside the measured time with at least 80% coverage. Sample spacing is about 250 ms. Whole GPU includes other clients, compositing and concurrent work. Whole CPU and DRAM are also shared. A task energy counter is recorded separately and cannot attribute GPU power. An adjacent idle subtraction in the offscreen tables is an estimate and can be negative. We did not measure wall power, battery life or the competitor's framework.
* **Aggregation.** Each visible treatment runs in a fresh process. We alternate seeded orders with their reverses. Counts sum across launches, cost and percentile columns take the median across launches, maxima use the worst launch, and onset pools successful starts. Measured elapsed time can exceed the requested time. Use the actual timestamps for rates. Compare like scenes and equal motion. A lower CPU total can simply mean fewer completed frames.

## Reproduce

After the [Mac build prerequisites](../README.md#build-on-a-mac), use a logged-in, unobstructed desktop with screen capture off. The measurement runs exercise the real GPU. Use fresh output directories. Switch to a supported display before running a screen-specific block. These commands do not change system settings.

```sh
./floor/build.sh
./floor/check.sh
./floor/check.sh --lookup
./floor/check.sh --flat
./floor/check.sh --indexed4
./floor/check-link.sh
./floor/ledger.sh
python3 scripts/call_sites.py
python3 lab/heap.py build/heap-map --measure --map
./Floor.command --bench --cards --power
./Floor.command --bench --cards --power --on-demand 2 --submit-on-worker
./Floor.command --mode glide-lookup --bench --cards --power
./Floor.command --mode glide-map --metal4 --bench --cards --power --on-demand 2 --submit-on-worker
```

`--bench` uses a generated gesture on the renderer. For real contact choose `./Floor.command` or `./Floor.command --record-compare`. The latter records in the lab window and replays the same input locally. The launchers support `--screen`, `--retire-ms 1200` and, on Metal 4, `--reuse-first`. Omit `--power` if the reader is unavailable. The launcher is a quick check in a fixed order at 1440 × 900. The controlled card window is 1531 × 961. To reproduce controlled blocks, run these examples one at a time.

```sh
python3 floor/run.py hold0 build/hold0
python3 floor/report.py build/hold0
python3 floor/deltas.py build/hold0 original serial
python3 floor/work.py build/list-pairs --scene list --measure fixed --paired
python3 floor/deltas.py build/list-pairs linear opaque
python3 floor/work.py build/cards-flat --scene cards --measure fixed --flat
python3 floor/work.py build/list-direct --scene list --measure fixed --direct
python3 floor/deltas.py build/list-direct linear map
python3 floor/run.py rail1 build/rail1
python3 floor/report.py build/rail1
python3 floor/deltas.py build/rail1 original map
python3 floor/run.py sync1 build/sync1
python3 floor/report.py build/sync1
./floor/context.sh --lookup
./floor/prepare.sh --flat
```

Use `python3 floor/verify.py` with Python 3.9 or later to reconstruct the saved tables without a GPU. The [source snapshots](data/sources) and the revision map in [verify.py](verify.py) identify the renderer used in each stage. For the exact historical implementation, check out the matching Git revision separately, build with the pinned Dream toolchain, then use the current analysis scripts on the new output. The meter and binary hashes record the artifacts run here. Different SDKs and build paths can change those hashes.
