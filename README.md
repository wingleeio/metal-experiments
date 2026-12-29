# Dream Metal scroll lab

A macOS benchmark for measuring input, movement, local GPU completion and, in the original window trials, presentation. Dream builds the list and encodes an instanced Metal draw. AppKit supplies the events. The lab includes classic Metal, Metal 4 and a Core Animation comparison.

**Start with `./Review.command --latest` to compare both Macs.** For a new hardware run, use `./Metal.command mapped kit` in a [built checkout](#build-on-a-mac). Copy the printed folder to the test Mac and run `./Bench.command time` inside it. The kit includes Dream and Metal build products. It measures 48 fresh launches and checks all four output paths through a GPU read without creating a window. Allow about 15 minutes. [How to interpret the results](engine/mapped/README.md)

## What improved against Scroll

In the [five-way 120 Hz card replay](surface/baseline/REPORT.md) on an M5 Max, Smooth cut the longest hold near rest from **216.7 to 25.0 ms**. The largest last steps fell from **2.00 to 0.401 physical pixels**. App GPU time for a full replay fell 52% and end footprint fell 25%. CPU time rose 6.6%, whole-GPU power rose 9.3%, and the slowest exact stop took another 48.7 ms. This was one run per path using identical scripted input. Smooth remains experimental.

**Use the offline review on a work machine.** WindowServer crashed during a later changing-page trial. The cause is unresolved. [Incident and scope](surface/INCIDENT.md) · [Review-only Mac kit](lab/REVIEW.md)

Run `./Review.command` for the saved results or `./Review.command --html Trace.html` for a local frame viewer. No build or access to a GPU is required. With Python 3.9+ and `patch`, run `python3 -B surface/verify.py` to reconstruct the original window studies from 330 completed launches. The audit accounts separately for the interruption, the unmatched launch and the six launches left in that schedule.

## Current 120 Hz results

**Use the [cadence filter](engine/entry/README.md) with the [bounded ending](engine/finish/README.md) for the next isolated window test.** The previous response changed a 6, 4, 6 px sequence to 6, 0.5, 9.5. With revised handling, the worst local change in speed fell from 9 to 3 px per tick on M5 Max and from 10 to 4.25 on M4 Pro. The rule leaves slow irregular input alone. It preserved the final 400 ms and exact stop schedule in all 66,672 timing shifts. The [later attempt to shorten a late stop](engine/anchor/README.md) still traded earlier completion for larger steps in some cases.

**The lowest-cost tested producer for an independent input clock and three leased views is [R](engine/mapped/README.md).** It met all 29,160 image deadlines and preserved every one of 15,768 momentum changes across the M4 Pro and M5 Max. The CPU critical path P99 reached 292 and 92 µs respectively. Against a full-page GPU writer it cut paired CPU time 74% and 73%, process energy 58% and 62%, and peak memory 71% and 80%. It submitted no GPU work during the measured handoff. A reader still has to use the texture. Neither Mac met the two-counter power test for R.

Pick the renderer according to who consumes the pixels. All the new measurements use real Metal resources and stop before physical presentation. The same workload can have very different costs at these boundaries.

| Output needed | Measurement and selection |
|---|---|
| Cached layer through a local GPU compositor | [Full-width GPU paint once](engine/composed/README.md) met 9,720 of 9,720 ordinary deadlines on M5 Max and held none of 5,256 momentum changes. Against drawing a viewport every time, paired CPU fell 46%, GPU time 32%, process energy 40% and peak memory 35%. Pooled whole-GPU power **rose** from 443 to 468 mW. Worst GPU P99 was 1.39 ms. |
| Static source ready for a layer | [Direct fill](engine/page/README.md) reproduced the full Metal paint byte for byte and cut startup peak from 154 to 22 MiB. During composition the same process peaked at 227 MiB. |
| Read-only Metal texture | [One ring](engine/ring/README.md) used about 26 MiB at handoff on both chips. Two rings avoided losing motion during the ordinary momentum sections. Respect the lease on each backing. |
| Complete writable destination | [Copying the entire viewport on the CPU](engine/mapped/README.md) raised process energy 146–190%. [Charge the last write](engine/consume/README.md). The [compute kernel](engine/copy/README.md) can read a compact dictionary without a full paint. The [combined test](engine/delivery/README.md) includes the input policy, three leased outputs and every superseded write. |

When input still runs, decouple it from a late observer. In [the independent clock test](engine/lane/README.md) the shared thread missed 197 of 4,860 interrupted texture deadlines. On-input rendering missed zero and spent more CPU and GPU time. There were still 184 late observer calls. The [adaptive cutoff](engine/merge/README.md) preserved all momentum changes in that follow-up while avoiding most superseded commands. In the [combined comparison](engine/delivery/README.md), the compact GPU writer shortened median contact readiness to under 1 ms on both Macs. Its GPU-time reduction on the busy M5 Max reversed in the lighter repeat. On M4 Pro its paired GPU time rose 108%. These stalls are injected into a replay. They do not reproduce an unavailable input source.

```sh
./Review.command --latest
./Metal.command composed audit
./Metal.command mapped kit
```

The first command is a short review of recorded evidence. Use `./Metal.command verify` in a full checkout to reconstruct the latest results with Python, a C compiler and `patch`. The other commands need the [pinned build and Metal toolchain](lab/METAL.md). Copy the entire printed kit to a compatible Mac and run `./Bench.command time` there. The worker opens no window. It first checks the reference and every requested image, then runs the complete measurement and reports which cost, motion and timing targets passed. [Test procedure and counter scope](lab/METAL.md)

## Earlier single-paint comparison

[Paint once and prepare one known step](engine/lean/README.md) met every scheduled image change during the last 250 ms through all 96 stops in this trial, including the delayed cases. It compared the same movement with a full-page draw. Each chip ran eight ordinary and four stress blocks. These results end at the application's texture, before a downstream reader or physical presentation.

| Ordinary runs, draw → A | Paired CPU time | Paired GPU time | End footprint | Peak footprint | Process energy | Late or skipped requests |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro | −61.6% | −77.5% | −14.0% | −0.8% | −57.3% | 15 → 6 of 9,720 |
| M5 Max | −68.2% | −67.5% | −18.2% | −11.7% | −64.5% | 8 → 0 of 9,720 |

The same candidate had lower whole-GPU power in five of eight M4 Pro pairs and six of eight M5 Max pairs. The direction changed with launch order on both. M5 Max missed the 500 µs GPU P99 goal in three ordinary runs. Earlier in the gesture the motion rule introduced a 0.5 px then 9.5 px step. The app has no new live pass.

Use `./Metal.command replay` to check [1,283,040 recorded requests](lab/playout/README.md) and [activity over 24 repeated pairs per GPU](lab/residency/README.md). Use `./Metal.command lean audit` for a fresh pixel check and `./Metal.command lean time` to repeat the experiment. [Mac setup](lab/METAL.md)

## Testing the stop that took 80.88 ms

On the [original recording](engine/finish/README.md), the first positive presentation after that last input was 39.22 ms later. Smooth spent another five intervals on 1.006 px. A shorter response would have spent three. At the same recorded opportunities the fourth exact stop moves to **64.22 ms** and the worst of the four to **76.81 ms**. The new pixels were measured with Metal. The new screen times are estimates. No window was used to measure the alternative.

In 312 archived endings, 156 were earlier and none later. The last step increased in 155. Four first exact attempts landed on dates with no confirmed presentation. In the [independent 5,120 delayed endings](engine/finish/shifted/summary.csv) the same rule plus the guarded handoff reached exact rest earlier than the prior handoff in 1,746, with no new reversals, steps over one pixel, longer holds or later stops.

A [separate five-sample response](engine/five/README.md) brings the worst estimate for the original four stops down to **68.48 ms**. It takes a larger final step. The more conservative version is now built into the experimental relay. [Offscreen tests with Core Animation](engine/finish/HANDOFF.md) measured all 20,655 images including 5–50 ms pauses. Of 32 interrupted endings, 28 reached their uninterrupted date and four were late.

For the earlier four-method comparison use `./Metal.command candidate audit` for images or `./Metal.command candidate time` for the complete measured replay. [Mac setup and portable kit](lab/METAL.md) · [The four paths](engine/candidate/README.md) · [Stop records](engine/finish/data/stops.csv)

## Earlier trial with a separate staging page

The [combined path](engine/candidate/README.md) returns a ready texture on whole positions and filters the fractions with a Dream compute pass. It avoids up to 705 of the 1,215 submissions. The control draws the same offsets from the same page. Changes in time and memory are medians of eight pairs. The power column covers the **whole GPU**, pooled across all runs.

| Combined vs draw | CPU time | GPU time | End footprint | Peak footprint | Pooled GPU power | Late or skipped requests |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro | −53.4% | −62.6% | −18.0% | +18.1% | 5,131 → 843 mW | 19 → 36 of 9,720 |
| M5 Max | −60.7% | −34.6% | −20.9% | −16.6% | 453 → 462 mW | 14 → 2 of 9,720 |

On the shared M4 Pro, the meter varied by watts between runs. The renderer’s share of the power change is unknown. The M5 Max combined method used less GPU energy in six of eight pairs. It failed the power criterion. Both Macs delivered all 32 ordinary exact stops on time. Both still lost one change in the preceding 250 ms. The [deadline reconstruction](lab/playout/README.md) identifies the specific events. One missed before encoding started, the other during GPU execution.

## Same motion with a local compositor

[Sixteen uninterrupted pairs per Mac](surface/arrival/continuous/README.md) compared a cached page with a Metal redraw at exactly the same positions, both including a local compositor. Median paired CPU time fell 38% on M4 Pro and 34% on M5 Max. GPU time fell 33% and 30%. End memory fell 33% and 35%. All three costs and whole-GPU power fell together in 12 and 13 pairs respectively. **Neither cleared the full timing test.** M4 Pro had 44 late local finishes out of 19,440, M5 Max had two. The worst M4 Pro stop took 67.07 ms. That final request spent 15.69 ms in the local compositor before the GPU ran for 0.24 ms.

Whole-GPU power includes other apps. The M4 Pro pooled result is sensitive to multi-watt outliers. M5 Max saved just 5.92 mW pooled and used *more* power in the shorter repeated sections. These offscreen tests cannot update the earlier live stop time.

## Which path to integrate

* For a static, opaque page that the system compositor can move independently, use the [guarded handoff](surface/arrival/admission/README.md) for isolated evaluation. It changes when known movement becomes available, with no prediction past the latest target. The [power comparison](surface/arrival/guarded/README.md) prices this specific handler against a same-position redraw.
* If your app needs to produce its own final texture, start with the [standalone Dream draw](engine/README.md). Use a full-width page for arbitrary content. For eligible static regions the packed path retains one row or column per constant span. Its paint worker releases the temporary command queue as soon as setup is complete. [Why the lifetime matters](surface/arrival/slots/README.md)
* If the final destination can sample a source texture with an offset, use one draw into it. [Returning a separate view](engine/views/README.md) and then drawing again cost CPU, GPU time and memory on both chips. [Column runs](engine/columns/README.md) are a separate single-pass option for content with many repeated columns.
* If memory pressure is the main constraint and the destination supports shader writes, the [dictionary compute pass](surface/arrival/dispatch/README.md) measured the smallest active process among the four final encoders. Its median end footprint was 94.56 MiB on M4 Pro and 142.98 MiB on M5 Max. On the same schedule it missed 110 of 9,720 local requests on M4 Pro and zero on M5 Max. It needs a supported scene representation.

**Inspect the results** with `./Review.command` or `python3 -B lab/metal.py` in the checkout. The latter reports median and worst per-run P99s and which normal checks failed. [Find the timing boundary for each miss](lab/metal/README.md). **Run an offscreen GPU test** using [the Mac instructions](lab/METAL.md). With Dream and the build dependencies available, `./Metal.command component audit` checks rendered images and `./Metal.command component time` adds 48 timed trials. These commands never open a presentation window. Commit and GPU completion by themselves cannot certify the physical display interval.

## What changed near rest

The best evidence for a static, opaque scrolling group favors a full-width page drawn once with Metal, immediate handling of contact and a bounded Core Animation handoff for momentum. The new code is available for [isolated testing](surface/arrival/admission/README.md). No new window results have superseded the 80.88 ms live stop. The following results are for **offscreen** destinations.

* **Late movement.** A callback could arrive after the opportunity to cover a known movement. [The new rule](surface/arrival/phase/README.md) lets that movement continue through an interruption. On M5 Max the [rendered peak step](surface/arrival/admission/images/jumps.csv) went from 2.000 to 0.402 px in the final 250 ms of 21 selected problematic cases. Across 3,840 shifted stops it reached exact rest sooner 583 times and later zero times. It produced a larger last step in 426 cases and a longer hold in 35.
* **CPU, GPU and power.** In the [balanced test of G](surface/arrival/guarded/README.md), CPU time, GPU execution and process energy fell in every one of 16 matched rounds on both Macs. Against redrawing the same positions, CPU and GPU time fell 37.7% and 26.7% on M4 Pro and 34.3% and 33.2% on M5 Max. Whole-GPU power fell 4.1% on M4 Pro and **rose 5.9% on M5 Max**. Neither met the full power criterion. The [earlier R result](surface/arrival/power/README.md) applies to a different handler.
* **Memory.** Reducing the cache to [10.89 MiB](surface/arrival/narrow/README.md) saved another 6.55 MiB of physical footprint on each Mac compared with a full page. It increased CPU time on all eight M4 Pro pairs and six of eight M5 Max pairs. Both chips had more late completions. Keep this option for memory pressure.

## First input after idle

[Keeping the render queue warm](engine/idle/README.md) met every first and second local date in the one-second wake test. Recreating it between interactions saved 117–180 MiB for a packed page but delayed output on M4 Pro. [Using a CPU-filled Metal texture](engine/wake/README.md) reduced those misses in an eight-date follow-up while increasing peak memory. [Making the copy on its own queue before the first draw](engine/early/README.md) saved 80 and 128 MiB of peak memory over making it at the pause. The warm path still used less CPU time and process energy. Run `./Metal.command wake audit` to check the pixels on another Mac.

## Earlier measurements of the on-input handler


The strongest candidate for a static opaque group is to paint it once with Metal, apply direct contacts immediately and let Core Animation finish only movement already received. [Installing on input](surface/arrival/README.md) kept **26 of 32** tested stops on schedule during 5–50 ms pauses between delivery and the next sample. Waiting for the callback kept zero on schedule. Pausing before delivery delayed all eight controls on both paths. The worst irregular end still took 114.57 ms with a 50 ms pause.

The [individual-event comparison](surface/arrival/cost/README.md) includes all 1,129 deliveries and all 1,215 requested images. Median changes within eight matched blocks follow. The reference redraws the same subpixel positions and uses the same local compositor. Both paths pay for input handling. The timed trials have no injected pauses.

| On input vs subpixel redraw | CPU time | GPU time | End footprint | Process energy | Whole-GPU power | Local completions over 8.33 ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro | −27.3% | −32.5% | −32.7% | −38.4% | −32.8% | 29 → 17 of 9,720 |
| M5 Max | −31.2% | −25.9% | −34.7% | −28.0% | −0.5% | 7 → 13 of 9,720 |

Most savings came from reuse. R cost 2.3% more CPU time on M4 Pro and 1.8% more on M5 Max than manually moving the same cache. The benefit of installing early is time. On M4 Pro 199 of 200 animation transactions returned before the intended sample. On M5 Max all 200 did. Every [late M5 Max R completion](surface/arrival/cost/m5/overruns.csv) crossed one period between submission and GPU start, after a 2.8–8.0 ms delay in reaching the sample.

**Neither uninterrupted run passed the whole-GPU power test.** Power fell in six M4 Pro pairs and four M5 Max pairs. M4 Pro pooled power rose 1.19 W including a 10.09 W interval. The separate [M5 Max power test with sampled input](surface/balance/README.md) found a median reduction of 19.55 mW in active intervals and a 10.11 mW increase when all intervals were pooled.

These are physical Apple GPU measurements on offscreen textures. They do not measure physical display cadence. The [earlier window comparison](surface/baseline/REPORT.md) is the source for the 80.88 ms stop. [Run the event kit without opening a window](surface/arrival/cost/README.md#audit-on-another-mac)

## Keep moving through a delayed app update

[The revised handoff](surface/relay/README.md) lets Core Animation finish the movement the app has already received. It covered **361 of 361** moving steps in the intended direction through 5–50 ms app pauses when the latest input was already available. Of these, 342 matched the uninterrupted image byte for byte, including all 206 at 5–20 ms. It cannot see input still queued. Six of the 32 scored stops still ran late. These were scripted pauses and actual Metal image readbacks. A local compositor sampled the animation with no window.

[The same 1,215 images on two Macs](surface/relay/paired/README.md) compare a full subpixel redraw with a cached page and that handoff. The app paints once and changes the layer 982 times, with 25 animations. These are median changes across eight matched blocks. All three of CPU time, GPU time and end footprint fell in every block on both Macs.

| Cache and handoff vs redraw | CPU time | GPU time | End footprint | Process energy | Whole-GPU power | Local completions over 8.33 ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro | −34.7% | −29.8% | −32.8% | −39.2% | −41.0% | 15 → 10 of 9,720 |
| M5 Max | −35.3% | −32.7% | −34.6% | −36.3% | +3.5% | 47 → 65 of 9,720 |

Most of the savings came from painting once. Against the same cache driven manually, the handoff cost 14.1% more CPU time on M4 Pro. On M5 Max the GPU power result was split four pairs each way. An overrun measures local work finishing late. Only the earlier window experiments have display feedback. [Run the no-window comparison](surface/relay/paired/README.md#portable-comparison)

### What if the pause begins before the first callback?

[Installing the animation on receipt](surface/arrival/README.md) kept 26 of 32 stops on schedule. Waiting for the callback kept zero. A pause starting before the input itself delayed all eight controls for both methods. The new test includes **35,728 local compositor images** and 2,688 additional cancellation images. In the irregular script the worst exact stop still took 114.57 ms under an injected 50 ms delay. The clock and gate dates are scripted. The app supports this policy via the isolated-session `--on-input` option. The preceding resource table is for the callback version. See the [per-event cost](surface/arrival/cost/README.md) for the input-time version.

## Can we keep the smaller steps and spend less?

**In this earlier study the smaller cache reduced all four costs on M4 Pro. Device power remained unresolved for that layout on M5 Max.** Paint a static card group once with Metal and move the cached image. [Two Macs ran the same 1,091 subpixel updates](surface/replica/README.md) through a local compositor. The smaller cache collapses four constant regions and uses 10.89 MiB of page storage. Each number is the median of eight paired changes. The final column counts pairs in which all four costs fell together.

| Smaller cache vs | CPU time | GPU time | Whole GPU power | End footprint | All four |
|---|---:|---:|---:|---:|---:|
| M4 Pro · identical subpixel redraw | −32.4% | −29.1% | −33.2% | −35.8% | 8/8 |
| M5 Max · identical subpixel redraw | −31.5% | −25.4% | −0.4% | −36.8% | 4/8 |
| M4 Pro · integer Scroll | −12.1% | −44.3% | −43.5% | −3.65% | 7/8 |
| M5 Max · integer Scroll | −12.0% | −44.0% | +6.1% | −0.80% | 3/8 |

GPU time includes the local compositor. Power includes all GPU clients. A [closer power comparison](surface/switch/README.md) favored the smaller cache in six of eight M5 Max replays. Two large increases outweighed all six decreases. The integer control draws 830 times. The subpixel control redraws the viewport on every one of the same 1,091 dates as the cache. The large memory savings are relative to this new control. Compared with the original Scroll path the memory saving was much smaller. The [full-width cache](surface/center/README.md) took even less CPU time, with a 7.125 MiB larger backing. Use the [smaller representation](surface/bands/README.md) only for eligible groups.

**The stop still needs work.** Both GPUs reproduced every one of the 140 changes in the four endings with no reversals on the recorded M5 Max opportunities. The [taper](surface/finish/README.md) brought the 80.88 ms example to 72.55 ms. The longest is now 76.81 ms. A separate [worker clock fix](surface/steps/README.md) saved one period on 46 of 48 worker endings. It made the last step larger on 28. Neither result is a fresh measurement on a display.

In the matched runs the smaller cache finished more than one nominal period after the requested time on 17 of 8,728 images on M4 Pro and zero on M5 Max. Neither machine met both the CPU and GPU P99 targets. [Timing and power details](surface/replica/README.md#timing-limits)

* [Direct Metal 4](surface/original/README.md#tighter-replay-clock) cut CPU time 14.2% vs Scroll while drawing the extra positions. GPU time rose 28.7% and power rose 13.3%. This test measured the producer alone.
* [First cache comparison](surface/composition/README.md) measured identical movement with serial waits. The [two-slot test](surface/center/README.md) records the compositor's command times as well.
* [One animation for a known ending](surface/coast/README.md) compares Core Animation keyframes with manual layer movement, including interruption and wraparound.
* [Two-GPU shader comparison](surface/tile/README.md) tests 30 compute configurations. The selected direct kernel uses 32 × 8 threads. At fixed Smooth motion, it reduced GPU time on cards in 11 of 12 pairs. A list behaved differently.
* [GPU completion signals](surface/retire/README.md) compares commit feedback to a shared event at the same offsets and times. Both are Metal 4 submissions to private textures.

### Check on a second Apple silicon Mac

The [portable compositor kit](surface/replica/README.md#reproduce-the-comparison) has no window or display link. Use the [build requirements](#build-on-a-mac) on the packaging machine.

```sh
./build.sh
./surface/tile/build.sh
python3 -B surface/replica/package.py build/ScrollCosts
```

Copy `build/ScrollCosts` to a Mac with macOS 26+ and Command Line Tools and run the commands below from that directory. The first checks the images. The second repeats the check and runs about eight minutes of timed work with power counters. Choose a fresh destination. The last verifies those measurements offline.

```sh
./Check.command
./Check.command --time --out measure
/usr/bin/python3 -B runcheck.py --verify measure
```

Leave capture off and keep other GPU activity low. For a shader-only comparison, use the [smaller hardware checker](surface/tile/README.md#reproduce-without-a-display-link).

## What repeated

In the two 120 Hz replays the longest pause between changed images fell from **158 to 25 ms** compared with Glide. On dense cards Smooth also saved about **59 MiB** of process footprint and **63% of app GPU time**. Whole-GPU power rose 3.8% on cards, and the list lost more contact positions. For changing list colors the shared index saved about 10% of CPU time and 26% of end footprint on both displays. GPU results depended on placement.

* [Same positions, smaller Metal index](surface/compact/README.md) re-renders all 2,176 submissions from two Smooth runs on the GPU. The short index saved about 70% of table memory and 1 MiB in the process. On cards, direct operations saved 7.1% of gross GPU power against linear drawing and raised GPU duration P99. Neither kernel beat the existing Smooth implementation across the board. All these comparisons use offscreen textures.
* [How the last pixels moved](surface/stop/REPORT.md) compares 32 extended stops with short settling, Glide, two-drawable acquisition, a private texture and a shared surface. Real Metal readbacks cover 1,586 offsets per Mac.
* [CPU, GPU, memory and power in a window](surface/REPORT.md) includes process and device readings. The [offscreen comparison](surface/cache/README.md) runs 1,228,800 equal-work passes on two GPUs. The [timing sweep](surface/wake/README.md) includes skips and repeats.
* [Changing the page while scrolling](surface/paint/REPORT.md) tests 1 KiB color updates and records actual display submissions during delays on the document queue. [Same viewport on two displays](surface/placement/REPORT.md) separates the effect of screen placement from the content.
* [Earlier diagnosis of the quiet intervals](floor/REPORT.md#can-a-stop-look-uneven-with-no-missing-drawables) matches 2,443 transitions to actual Metal readbacks. The [wheel probe](physics/README.md#read-the-coast-intervals) distinguishes gaps between input packets from pauses with movement still pending.
* [How the signed Chrome and Safari builds handle a flick](physics/README.md) follows contact, axis selection, momentum handoff and the final steps in Chrome 159, Safari 26.4 and Safari 27.0.1 on arm64. The [queue checks](physics/README.md#can-a-turn-disappear-before-a-frame) show how opposite movements can cancel. The [layer checks](physics/README.md#where-the-engines-round-the-content-position) distinguish rounding a scroll position from aligning the image on screen. The [local observer](physics/observe.html) accepts real scrolling in the browser. The study includes no generated browser gestures or claims about which browser feels smoother.
* [What the same pixels cost](floor/REPORT.md) compares opaque geometry, indexed compute, presentation workers and idle memory. Indexed compute saved about 58 MiB in the 120 Hz comparisons. The cards lost more positions, so Glide remains the reference. In a [24-pair study](floor/REPORT.md#a-measured-pause-and-double-step), reported lag fell by one refresh in 324 of 327 wrong-distance steps that had regular display spacing.
* [Replication on the M4 Pro](floor/REPORT.md#what-repeated-on-the-m4-pro) found that indexed rendering used less whole-GPU energy in all 24 offscreen pairs. It increased list GPU time by 28% even while cutting card GPU time by 27%. [Queue memory](floor/REPORT.md#when-the-memory-saving-appears) explains why counting explicit resources missed much of the difference.

## Live experiments for an isolated session only

These older launchers and the live commands below open windows. They do not have the offline default of `Smooth.command`. Avoid running them on a work desktop. Read the [incident notes](surface/INCIDENT.md) before any live experiment.

After [building](#build-on-a-mac), run `./lab/build-tools.sh`. Use `./WheelProbe.command` to inspect direction changes and slow movement from the trackpad in this view. Use `./Floor.command --bench --cards --power` for a repeatable renderer comparison with optional device-wide power readings. Run `python3 floor/verify.py` to audit the stored measurements without a GPU. [Mac kit instructions](lab/README.md)

## Test the last few pixels of a flick

[The first momentum study](lab/REPORT.md) separates position quantization from missed display opportunities, then tests fractional coverage and a bounded response on real Apple GPUs. The [new data](lab/data) and [original 244 trials](results) include the frame logs.

In the 120 Hz primary replay, the raw path had 52 steps larger than a physical pixel across 16 stops. Glide had six. The longest interval between positive reports shrank from 91.67 to 25.00 ms. The slowest stop grew from 35.77 to 111.78 ms. The new path is an experiment with a measurable response cost. [Study and limits](lab/REPORT.md#the-locked-replay)

After [building](#build-on-a-mac), run `./lab/build-tools.sh` and `./check-glide.sh`, then choose a test.

| Command | What happens |
|---|---|
| `./Glide.command` | Flick over the lower-right list. Contact uses the latest position. Precise momentum can move in fractions of a physical pixel. |
| `./Replay.command` | Record this view's vertical wheel packets locally. Replay the same gesture with raw positions, then with Glide. |
| `./Glide.command --compare` | Run scripted AppKit flicks through both paths without trackpad input. |
| `./Replay.command --on-demand` | Add a third pass using worker acquisition on a 120 Hz screen. |
| `./Scroll.command`, `./Compare.command` | Repeat the original integer scroll or 50 ms interference test. |

The Glide and Replay launchers print paths to a text report and an interactive offline frame trace. Use `python3 lab/verify.py` to reconstruct the published results. [Reproduction instructions and portable kit](lab/README.md).

## Original experiments

[Four-page brief](output/pdf/Dream-Metal-brief.pdf) · [Full report](REPORT.md) · [Dream integration plan](DESIGN.md) · [Data and methodology](DATA.md)

### What made scrolling smoother?

Moving document work off the main thread let AppKit keep delivering input during 50 ms stalls. With a dedicated presenter in both cases, repeated positions fell from **39.32% to 0.04%** of adjacent refreshes. Both variants reported about 116 presentations per second. [Input isolation results](REPORT.md#1-protect-both-clocks)

In a separate [longer stress test](REPORT.md#8-what-survived-longer-runs) at 120 Hz, Metal 4 cut the P99 time from callback to commit and present return roughly in half. The estimated miss rate stayed close to the classic result.

| Retained path | CPU path P99 | GPU P99 | App CPU, one core | Missed updates |
|---|---:|---:|---:|---:|
| Classic Metal | 204 µs | 1.90 ms | 4.08% | 4.69% |
| Metal 4 | 101 µs | 2.05 ms | 4.22% | 4.87% |

These are measurements of a synthetic list on a busy shared desktop. A faster submission did not guarantee more evenly spaced motion. [Timing around missed updates](REPORT.md#what-happened-around-the-missed-updates) shows how a display can report regular intervals while the content moves twice as far in a single step.

## Inspect the data without a GPU

Clone this repository and run the following commands with Python 3.9 or newer. The audit needs only the standard library.

```sh
git clone https://github.com/wingleeio/metal-experiments.git
cd metal-experiments
python3 scripts/audit.py
python3 scripts/pacing.py
```

## What the prototype does

Dream builds the list, encodes Metal draws, tests budgets and samples timestamped motion. The Objective-C host supplies AppKit, Core Animation, command submission, ownership and clocks. A Metal shader draws a cyclic text list in one instanced draw. The harness deliberately bounds the document so that presentation can be studied independently of layout, JavaScript and raster throughput. It does not implement a browser. The optional [slot admission patch](integration/dream-slot-admission.patch) is tested against the pinned Dream revision in an isolated export. The benchmark works independently of that patch.

## Build on a Mac

Use Apple silicon with a logged-in desktop. Building every path requires Xcode with a macOS 26 SDK and the Metal compiler, Rust with Cargo and Python 3.9 or later. The deployment target is macOS 14. The optional Metal 4 code checks availability at runtime. The measured system used macOS 26.4, SDK 26.5 and Dream 0.3.6-dev. The follow-up study also checks the fractional shaders offscreen on an M4 Pro.

From this directory, use a separate Dream source checkout. If one is already available, set `DREAM_REPO` to its absolute path. These commands put a new checkout next to the lab.

```sh
export DREAM_REPO="$PWD/../dream"
git clone https://github.com/zeronsh/dream.git "$DREAM_REPO"
git -C "$DREAM_REPO" checkout --detach 66457e52b34f993566084e484c36c31e7373ca37
(cd "$DREAM_REPO" && cargo build --locked --profile fastrel -p dream -j 6)
export DREAM="$DREAM_REPO/target/fastrel/dream"
./build.sh
./test.sh
```

The build uses `xcrun metal` and the C header generated by Dream. Do not swap in an older installed compiler. The trusted Objective-C boundary is documented by [Dream's assumption file](src/dream.assume). The host guarantees live Objective-C objects of the expected type for the duration of each call, compatible layout and writable slices of the advertised length. Treat these as explicit interface obligations. The generated encoders do not take a Dream `Alloc` effect.

`./test.sh` runs the Dream tests, a C harness for the compiled library, Python trace tests and pixel checks. `./integration/check.sh` separately exports the pinned Dream files into a temporary directory, applies the optional patch there, builds with `DREAM_PACKAGES` pointing at the patched packages, and compares both Mac Metal test outputs with their expectations. The latter test opens Dream's hidden test window. Neither script installs anything into the user's checkout.

## Run a single comparison

The host shows a nonactivating, borderless window in the lower right and exits automatically. Dimensions are physical pixels. The normal trials ignore mouse events. The optional wheel mode consumes scroll events inside the window only. Use a fixed 120 Hz display to replicate these intervals. Specify `--hz 60` on a 60 Hz display.

```sh
build/scroll --verify --width 1440 --height 900 --png build/offscreen.png
build/scroll --seconds 10 --driver split --input tape --csv build/split.csv
build/scroll --seconds 10 --driver split --metal4 --input tape --document worker --stall 50 --csv build/stall.csv
build/scroll --seconds 10 --driver split --input tape --tape-hz 97 --delay-ms 8 --lead-ms 3 --csv build/resampled.csv
build/scroll --seconds 10 --driver demand --input pulse --retry-final --csv build/pulse.csv
build/scroll --seconds 10 --driver demand --input tape --drawables 3 --csv build/stream.csv
build/scroll --seconds 30 --input wheel --csv build/wheel.csv
```

A run writes JSON to stdout. `--csv` additionally saves one row per callback or event-driven draw attempt. The PNG is an offscreen render of the synthetic list. The harness uses no screen capture or network access. Scripted AppKit events are delivered directly to the test view.

| Switch | Meaning |
|---|---|
| `--driver split` | CAMetalDisplayLink on the dedicated presentation loop. This is the default. |
| `--driver main` | CAMetalDisplayLink on the main loop for a scheduling control. |
| `--driver legacy` | Main-loop CADisplayLink and synchronous nextDrawable. A deliberately blocking control. It approximates a scheduling pattern and does not run Dream's entire UI framework. |
| `--driver ahead` | CADisplayLink on the presentation loop. A worker offers one drawable. Skip when none is ready. |
| `--driver ticket` | As above, but keep one unfulfilled tick. A worker signal can satisfy it before a newer tick supersedes it. Callback-to-present includes time parked without occupying the thread. |
| `--driver demand` | No display link. A worker acquires after input or initial paint, then signals the presenter. Further input coalesces while a request is pending. A finite 120 Hz coast can request its next step on each available drawable with `--filter paced`. The `--retry-final` option permits up to three retries on negative feedback for a current sparse input. A high-rate tape is a separate experimental mode. |
| `--driver ca` | Render once to a shared image and run a repeating Core Animation translation. |
| `--driver layer` | Change the same cached group's transform from an AppKit CADisplayLink, without a Metal submission per change. The two layer strategies expose model and process measurements only. |
| `--mode glide-linear` | Use cropped R8 coverage, hardware sampling, and a fractional viewport. Select `--filter paced` for the launcher response. |
| `--mode glide` / `glide-trim` | Use two explicit coverage reads on full or cropped glyph cells. |
| `--mode packed` / `trimmed` | Compare compact geometry with cropped 16-byte instances. |
| `--input flick` / `coast` | Run phase-aware local AppKit movements or a synthetic decaying source. |
| `--input replay --replay-motion FILE` | Deliver a local motion file to the renderer. Build one with the opt-in Replay launcher. |
| `--mode retained` | Keep 32 rows × 80 packed instances in one buffer. Update a 16-byte viewport. |
| `--mode rebuild` | Regenerate the visible instance range into three reusable buffers. This is much cheaper than rebuilding a real document. |
| `--mode baked` | Render once to a 3072 px tall BGRA texture. Sample a scrolling viewport with one triangle. |
| `--mode clear` | Clear a drawable without drawing the list. This isolates part of the submission cost. |
| `--input clock` | Deterministic animation from the predicted display time. No input-latency data. |
| `--input tape` | An input producer on the main queue uses the actual time of delivery at a requested rate, 240 Hz by default. It generates a cumulative position at 6000 px/s. It supplies input only. The demand control requests acquisition as input arrives. |
| `--input static`, `pulse`, `wheel` | One initial paint, one change every 250 ms, or events from the test view. |
| `--document main\|worker --stall MS` | At a requested 8 Hz, inject a producer stall and publish a freshly generated immutable buffer. |
| `--metal4` | Use reusable Metal 4 allocators, argument tables and command buffers for retained, packed and fractional paths. |
| `--cap 1\|2`, `--drawables 2\|3`, `--latency 1\|2` | Independently vary the active submission cap, layer pool request and CAMetalDisplayLink latency request. |
| `--guard` | Enforce the experimental cost model. Off by default. |
| `--late-us N --late-every K` | Deliberately stall every Kth callback for a fault test. Never use this setting to pace rendering. |
| `--early-pause` | Negative control that pauses immediately after submitting the last packet. |
| `--lean` | Omit presented handlers. Classic Metal switches to the command buffer's present helper. These rows cannot establish presentation success. |
| `--helper` | Use the classic present helper with presented feedback. Its actual present-call time remains unobserved. |
| `--counters` | Opt in to four GPU stage timestamps per classic Metal render pass. Resolve after teardown. Keep these instrumented timings in a separate comparison. |

## Repeat the experiments

Use a fresh destination. `--resume` continues an interrupted schedule only with matching machine metadata, source, binary, order, arguments and valid completed traces. Keep a failed run with its metadata in a separate folder before repeating it. The driver stops on invalid measurement windows instead of silently discarding them.

```sh
python3 scripts/measure.py stalls --folder build/repeat-stalls --rounds 3 --seconds 7 --warmup 1.5
python3 scripts/analyze.py build/repeat-stalls
python3 scripts/measure.py motion --folder build/repeat-motion --rounds 3 --seconds 8 --warmup 1.5
python3 scripts/analyze.py build/repeat-motion
```

The [matrix](scripts/measure.py) lists every variant and supports `--only` for quick checks. A seeded shuffle alternates with its reverse. Do not run two rendering trials at the same time. Keep the panel visible. Report background load and display mode. Profile blocking and allocations separately from uncaptured cadence runs. `--check` in the analyzer is suitable for a partial directory. A normal analysis additionally requires the scheduled runs to be complete.

See [the data guide](DATA.md) for trace fields, version snapshots, checksums and the exact scope of the metrics. Each measured directory has `summary.csv`, per-trial `runs.csv`, an environment file, JSON metadata and gzip-compressed raw traces.

Run `python3 scripts/audit.py` to recompute the published per-run tables and pooled summaries and verify the recorded hashes. Run `python3 scripts/call_sites.py` against the fresh build for the static call check. To sample process memory separately from timing, use `python3 scripts/footprint.py --folder build/footprint`. This starts new lab processes and calls the system footprint tool on each child only. These are diagnostic snapshots.

The sample policies in [models](models) cover directional tile budgeting and the residual offset after scene publication. They run in the correctness tests, separate from the draw benchmark. The [short PDF brief](output/pdf/Dream-Metal-brief.pdf) is a reading copy of the main results.

### Optional diagnostic runs

Each of these commands profiles only the lab process it launches. The allocation probe builds a separate copy with two test markers. It may slow or suspend the target while reading event history. Allow the test to finish before interacting with any benchmark window. Keep these experiments separate from timing runs.

```sh
python3 scripts/memory_summary.py build/footprint
python3 scripts/allocations.py --folder build/heap
python3 scripts/allocations.py --folder build/heap/automatic --cases classic metal4 --automatic-pools --seconds 4.5
python3 scripts/stacks.py --folder build/stacks
```

### Supporting tools

- `shasum -a 256 -c SHA256SUMS` verifies the checked-in files on macOS.
- To inspect display modes, run `xcrun clang -fobjc-arc -mmacosx-version-min=14.0 -framework AppKit -framework CoreGraphics -framework Metal scripts/display.m -o build/display && build/display` after building the lab.
- To reproduce the brief, run `python3 scripts/brief.py` with ReportLab 4.4.4 and the macOS supplemental Arial and Georgia fonts installed. It writes to `build/Dream-Metal-brief.pdf`.
- `python3 scripts/visual.py` prints the Zeron interactive visual definition from the measurements. Zeron is optional and is only needed to display that visual.

The Dream patch and its upstream context are covered by the [Dream license](integration/DREAM-LICENSE).
