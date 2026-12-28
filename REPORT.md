# Keeping Dream scrolling under load

**The first change I would ship is to keep input delivery independent of both document work and drawable acquisition.** Keep an immutable scene and GPU-resident ranges for everything that can still move correctly. A dedicated presenter samples the newest accepted offset and binds a tiny viewport update. If the document is late, the old scene can keep moving. If the main thread is late, even a perfectly punctual presenter can keep showing stale input.

I built [Dream at `66457e52`](https://github.com/zeronsh/dream/tree/66457e52b34f993566084e484c36c31e7373ca37), wrote a separate [Dream/Metal lab](README.md) and tested an [optional change to Dream's Metal backend](integration/dream-slot-admission.patch). The prototype isolates scheduling choices. It does not run a complete browser or an unmodified Dream app. [The integration plan](DESIGN.md) links each recommendation to the relevant Dream source.

**Zero drops remains a test objective.** Apple makes [CAMetalDisplayLink callbacks best-effort](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink) and allows [additional latency in a window](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink/preferredframelatency). Some test runs reported every requested update. No 120 Hz configuration was consistently perfect across this workload and desktop load.

## What to use

| Situation | Starting choice | Why |
|---|---|---|
| Continuous interactive scrolling | Dedicated CAMetalDisplayLink, one ready generation, three reusable resource versions, at most two unfinished submissions | Keeps the run loop independent of document and AppKit work. The supplied drawable avoids a synchronous acquisition call on either critical thread. |
| Cheap paragraphs, lists and controls | Retained instance ranges, single-channel glyph masks, one small position update | The entire test list and glyph atlas needed 128 KiB of reported content allocations. The equivalent full cached strip used 17.5 MiB. |
| A single change or a short burst | One asynchronous acquisition request and a presentation acknowledgement, with bounded recovery | Good measured latency without a continuously running display link. Verify the last change before sleeping. |
| Predictable opacity, translation or repeat | Cache the smallest independently animated group and hand the motion to Core Animation | Eliminates recurring app Metal submissions for that group. Measure backing memory and compositor cost. |
| Expensive image, effect or canvas | Rasterize changed pieces ahead of time. Cache only where reuse offsets the extra surface cost. | Scheduling and fill cost grow with the workload. Avoid a full intermediate for every scrollable element. |
| Unchanged, hidden or occluded window | Stop submitting. Pause callbacks. Retain essential visible data and handle the next mutation with a race-safe wake. | The cheapest idle renderer does no frame work. |

## How to read the measurements

Apple M5 Max, 18 CPU cores, macOS 26.4, SDK 26.5, windowed on a fixed 120 Hz Studio Display XDR, two displays connected. The usual drawable was 1440 × 900 physical px at 2× scale. A deterministic cyclic list moved at 6000 px/s. The host never captured the screen or synthesized system events. The main-queue input tape is a controlled software source. Timings end at the drawable's reported presentation time. They exclude physical input hardware and optical scanout.

The [reproducibility audit](results/audit.txt) covers 244 accepted trials in 13 suites, 2081.58 measured seconds and 211,270 trace records. Separate memory, allocation and stack diagnostics are excluded from timing.

The Mac was shared. Across three [desktop samples](results/desktop-before.txt) without a test window, total CPU use ranged from roughly 64% to 95% and WindowServer used 7.6–8.7% of one core. [After the timing matrix](results/desktop-after.txt), the desktop was over 99% busy across all three samples. During trials, load also varied substantially. The comparisons identify failure modes. They cannot certify a normal-load miss target or precisely isolate WindowServer's share. Process CPU percentages use one core as 100%. Quantiles pool samples. CPU and footprint are medians of run-level readings.

A **missed update** here means an estimated missing target interval, a skipped submission, or a submitted drawable whose presented handler reported zero. The denominator is offered callbacks plus estimated missing intervals in the trace. Actual presentation gaps are checked separately to avoid double counting. A **repeated position** is unchanged displacement across two positive reports one nominal interval apart. These answer different questions. [Method and raw data](DATA.md).

## 1. Protect both clocks

With automatic motion, the producer prepared a new immutable list eight times a second and deliberately slept before each publication. The main-loop control put the producer and display link on the main thread. The split case put the producer on a worker and the display link on its own run loop. These are combined architectural changes. Each cell pools three 7-second trials.

| Producer stall | Main callback gaps | Split callback gaps | Main shown/s | Split shown/s |
|---:|---:|---:|---:|---:|
| 0 ms | 0.08% | 0.52% | 114.4 | 112.2 |
| 5 ms | 0.44% | 0.44% | 109.8 | 112.6 |
| 10 ms | 5.40% | 0.00% | 107.1 | 119.9 |
| 20 ms | 15.88% | 0.20% | 95.6 | 115.0 |
| 50 ms | 36.98% | 0.36% | 66.7 | 115.3 |

At 50 ms, the main loop lost 926 of 2504 estimated callback opportunities. The split path lost 9 of 2521. **After including zero-time feedback, the split path still missed 3.97%** in that cell, ranging from 0.12% to 11.07% across runs. Zero-stall variability shows why a single short run cannot rank the alternatives. [Stall results](results/stalls/summary.csv) and [trial ranges](results/stalls/runs.csv).

The decisive test generated input on the main queue while stalling document production for 50 ms. With separate presentation alone, the app could draw the same position repeatedly. Letting the main queue deliver events promptly changed the motion even when positive report rates were similar.

| 50 ms fault, 240 Hz software input | Shown/s | Repeated steps | P95 input age |
|---|---:|---:|---:|
| Producer and presentation both on main | 71.5 | 0% among adjacent reports | 81.7 ms |
| Dedicated presentation, producer on main | 116.0 | 39.32% | 74.9 ms |
| Dedicated presentation, worker producer | 115.7 | 0.04% | 35.6 ms |

The first row loses whole intervals. A zero repeated-step rate among its surviving adjacent reports does not make it smooth. In the split rows the measured difference was 1058 repeated steps out of 2691 versus 1 out of 2673. [Input isolation and fault traces](results/faults/summary.csv).

## 2. Separate responsiveness from frame count

The blocking control used a main-thread CADisplayLink followed by nextDrawable. All **2600** submitted drawables reported positive times. Only **1026** distinct input timestamps were represented, 337 target intervals were missing, 61.0% of adjacent steps repeated, and P95 input age reached 410 ms. Acquisition alone took 15.6 ms at P99. Apple's [nextDrawable documentation](https://developer.apple.com/documentation/quartzcore/cametallayer/nextdrawable%28%29) explains the potential wait.

| 240 Hz input, three 8-second trials | Median input age | P95 input age | Missed updates | Process CPU |
|---|---:|---:|---:|---:|
| Main CADisplayLink and synchronous acquisition | 59.9 ms | 409.7 ms | 11.47% | 4.67% |
| Dedicated CAMetalDisplayLink, latency request 1 | 26.7 ms | 28.0 ms | 1.18% | 5.61% |
| Same, request 2 | 25.3 ms | 27.9 ms | 0.17% | 5.46% |
| Same, request 1 and Metal 4 | 26.9 ms | 28.6 ms | 1.21% | 5.49% |
| Dedicated CADisplayLink, worker supplies drawable | 18.7 ms | 19.9 ms | 0.24% | 5.46% |
| Same worker strategy with Metal 4 | 18.3 ms | 26.4 ms | 2.26% | 5.63% |
| CAMetalDisplayLink at 60 Hz | 26.8 ms | 27.8 ms | 0 of 1440 estimated misses | 3.71% |

The CAMetalDisplayLink median prediction was about 24.95 ms ahead for **both** latency requests, with roughly 8.28 ms until the present-call deadline. The GPU may run beyond the [present deadline](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink/update/targettimestamp). Changing the latency request did not buy a reliable refresh of latency here. The 60 Hz control reduced process CPU and delivered all requested submissions, but halved the motion rate and still had 12 irregular reported intervals. [Full input comparison](results/input/summary.csv).

**Do not select the worker path on its fastest observation.** In the separate [handoff comparison](results/handoff/summary.csv), the Metal 4 worker path skipped 506 of 2880 ticks while awaiting drawables. The CAMetalDisplayLink control also struggled, missing 16.39%. Keeping one outstanding tick for a later drawable raised median input age to 33.3 ms and missed 20.14% with three drawables. Two drawables lowered median age to 19.8 ms but still missed 16.25%. Keep this branch experimental.

A [second 240 Hz series](results/latency/summary.csv) reversed the apparent advantage of the two-frame request. Its missed-update estimate was 5.45% versus 3.06% for one frame. Both still predicted about 24.95 ms ahead. The command-buffer present helper reported 6.04% misses. The classic acquisition worker again delivered a lower median age of 18.8 ms but skipped 141 of 2880 opportunities. Start with a request of one and verify on each target configuration.

### What if input itself requests the drawable?

In a [final direct comparison](results/stream/summary.csv), a conventional layer with display sync enabled had one asynchronous acquisition request outstanding at most. Input replaced the pending offset while the worker waited. There was no display callback or synthetic presentation deadline. All rows below use 240 Hz input and three 8-second runs. Gaps count missing nominal refresh intervals between consecutive positive presentation timestamps. The count is comparable across both drivers.

| Driver | Shown/s | Gaps | Median input age | P95 age | App CPU |
|---|---:|---:|---:|---:|---:|
| Classic CAMetalDisplayLink | 117.0 | 71 | 26.4 ms | 27.4 ms | 4.91% |
| Input-triggered classic, 2 drawables | 114.6 | 128 | 18.4 ms | 24.5 ms | 5.30% |
| Input-triggered classic, 3 drawables | 115.5 | 107 | 26.4 ms | 34.4 ms | 5.66% |
| Input-triggered Metal 4, 2 drawables | 114.8 | 121 | 18.9 ms | 26.8 ms | 5.52% |
| Input-triggered Metal 4, 3 drawables | 112.9 | 173 | 26.9 ms | 36.1 ms | 5.48% |

Every input-triggered submission got positive feedback. The classic two-drawable version still lost 128 refresh intervals and spent 13.9 ms at P99 in acquisition on its worker. A frame that never gets a drawable cannot report a drop. The latency gain of about one refresh came with higher CPU and worse cadence. Keep this as a latency experiment. With a 120 Hz tape the three-drawable classic input path also had more gaps than the display link, 159 versus 22.

## 3. Make displacement smooth

At 6000 px/s and 120 Hz the ideal step is 50 px. A deliberately out-of-phase 97 Hz producer gave the compositor no fresh sample on many refreshes. One trial showed 960 of 960 submissions and still repeated 19.2% of adjacent positions. The [Dream sampler](src/motion.dream) interpolates cumulative position at a stable time on the display grid. The optional lead uses a velocity consistency check, stops extrapolating on a reversal or gap and never predicts more than half an input interval or 4 ms.

| Synthetic motion policy | Repeated positions | P99 step error | Median age of represented motion |
|---|---:|---:|---:|
| 97 Hz, newest sample | 19.23% | 50 px | 29.6 ms |
| 97 Hz, 11 ms interpolation delay | 0% | 0 px | 36.0 ms |
| 97 Hz, 8 ms delay and up to 3 ms lead | 0% | 0 px | 33.0 ms |
| 240 Hz, newest sample | 0% | 25 px | 25.2 ms |
| 240 Hz, 4.5 ms delay | 0% | 0 px | 29.5 ms |
| 240 Hz, 2.5 ms delay and up to 2 ms lead | 0% | 0 px | 27.5 ms |

[Motion results](results/motion/summary.csv) describe constant velocity and eligible adjacent presentations only. Keep direct sampling for taps, discrete wheel events, starts and stops. Prefer interpolation when a stable continuous source shows measurable phase jitter. Test prediction separately against overshoot at reversals. There is no evidence here that a 3 ms extrapolation is safe on arbitrary gestures. The [UIST study of asynchronous input and output](https://gery.casiez.net/async/) and [zgx's resampler](https://github.com/zeronsh/zgx/blob/09144063fa556483ee681b65a718fa723e00abaa/crates/zgx-desktop/src/scroll_resample.rs) motivate measuring this separately.

## 4. Spend bytes where the work is expensive

Three 9-second clock-driven runs per path used the same drawable size. The CPU interval spans callback entry through the later of commit return and observed present return. GPU interval means command work start to finish. Content bytes exclude drawables, command storage, pipeline state and tracing. The baked strip is 1440 × 3072 BGRA8. [Path measurements](results/paths/summary.csv).

| Path | Content | Process CPU | CPU path P99 | GPU P50 | GPU P99 | Misses |
|---|---:|---:|---:|---:|---:|---:|
| Retained, classic Metal | 128 KiB | 4.21% | 190 µs | 186 µs | 1571 µs | 0.24% |
| Retained, Metal 4 | 128 KiB | 4.18% | 98 µs | 93 µs | 1591 µs | 1.26% |
| Regenerate visible instances | 121 KiB | 4.50% | 216 µs | 439 µs | 1626 µs | 0.65% |
| Sample a baked strip | 17.5 MiB | 4.01% | 206 µs | 148 µs | 1379 µs | 1.21% |
| Clear the drawable only | 0 KiB | 4.15% | 199 µs | 40 µs | 852 µs | 0.21% |

The retained paths met the 300 µs CPU goal here. Metal 4 cut the measured tail by about 48%. The classic path includes time waiting for the scheduled handler to run. The API change produced little difference in process CPU and no reliable cadence win. The strip cost **140 times** the content bytes for a small CPU difference. Small glyph masks and retained geometry are a better first choice for this list. A real document can still benefit from selectively baking costly content. The regeneration control only builds cheap packed primitives.

**Every GPU P99 exceeded 500 µs**, even for an empty pass. In [12,224 separately instrumented passes](results/stages/summary.csv), the retained 1440 × 900 draw had a 1010 µs P99 fragment interval. At 3024 × 1964 it reached 2394 µs. The empty pass had a 2 µs fragment P99 and a 962 µs interval between its vertex markers despite drawing no vertices. These clocks include gaps in execution. They cannot isolate shader cost or identify the scheduling cause. Use resolution and empty controls before spending time optimizing a shader.

## 5. Measure admission decisions before enforcing them

Across 23,665 callbacks in the stall experiment, the recorded present calls met the deadline and GPU work ended before the predicted display time. Yet 1223 drawables reported [a zero presentation time](https://developer.apple.com/documentation/metal/mtldrawable/presentedtime). There is no visibility into the actual compositor latch cutoff in these records. Do not classify every such miss as an application fault or absolve the application solely on submission timing.

In a separate [deliberate delay experiment](results/faults/summary.csv) every eighth callback slept for 8.05 ms. A rolling guard tested remaining CPU and predicted presentation budgets. Without refusal, the classic path made 381 late calls, 363 of which received positive feedback. With refusal, it skipped 380 and made zero late calls. **Total misses rose from 6.48% to 20.05%.** Metal 4 showed the same direction, 1.82% to 19.63%. A positive report alone does not prove a late call hit its intended interval.

Respect Apple's deadline. Use the estimator first to choose a cheaper valid path and record what it would have refused. Tune it against total misses, input age and wasted work. Keep a hard cap on unfinished work. The two ready scene choices in this lab cost essentially the same, so it measures the danger of a hard cutoff and leaves the benefit of dropping an expensive optional pass for a richer workload.

## 6. Confirm the last change before sleeping

An [immediate-pause control](results/pulses/summary.csv) paused CAMetalDisplayLink right after submitting a sparse change. **All 96 measured submissions per backend returned zero presentation times.** Waiting for feedback with bounded retries gave 96 distinct positive changes per backend, at the cost of 296 classic or 291 Metal 4 submissions. This is an observed failure on this setup. It is unsafe to treat commit as confirmation.

For the same one-change-per-250-ms workload a worker acquired a drawable on demand and signalled the presenter. All 96 measured changes per backend were confirmed in 96 submissions, with median input age of 15.2 ms on classic Metal and 16.1 ms on Metal 4. Process CPU measured about 0.20%. A [repeat with a quiet tail](results/verify_pulse/summary.csv) confirmed all 90 changes in each of four configurations including warm-up. The two retry-enabled configurations needed four and three extra attempts over their respective runs. Keep one current request, cap retries and preserve unconfirmed state. Avoid competing presenters for a single layer.

## 7. Stop drawing unchanged content

[The idle and layer tests](results/idle/summary.csv) allowed 20 seconds for setup and measured about 8 seconds in each of two launches. The footprint is a process snapshot at the end of each window. It includes costs outside the content buffers. One core equals 100% CPU.

| Workload | App CPU | Footprint | Measured app Metal submissions across both windows |
|---|---:|---:|---:|
| Clock animation, retained classic | 3.42% | 217.4 MiB | 1981 |
| Clock animation, retained Metal 4 | 3.72% | 222.2 MiB | 2047 |
| Clock animation, baked Metal strip | 4.31% | 238.2 MiB | 2046 |
| Clock animation, cached Core Animation group | 0.021% | 62.6 MiB | 0 |
| 240 Hz tape, update cached layer transform | 1.39% | 63.8 MiB | 0 |
| 240 Hz tape, retained Metal 4 | 4.97% | 222.2 MiB | 1898 |
| Static after on-demand paint | 0.002% | 26.4 MiB | 0 |
| Static after attempting paint and pausing the link | 0.001% | 37.0 MiB | 0 |

A [Core Animation](https://developer.apple.com/library/archive/documentation/Cocoa/Conceptual/CoreAnimation_guide/CoreAnimationBasics/CoreAnimationBasics.html) group reused a single 16.875 MiB image and released rendering resources after baking. The presentation layer changed between the start and end of both automatic trials. The interactive variant applied 1920 model updates at about 120/s. Neither variant supplied drawable presentation feedback. Total energy, actual cadence and input-to-screen latency remain open for these paths. They are attractive for compatible independent groups. Replicating that backing for every element scales poorly.

Both static paths recorded zero observed presentation-loop wakes and zero submissions during measurement. On-demand paint had a positive confirmation in both runs, after 14.6 ms and 47.0 ms from the lab epoch. One needed three retries. The paused-link path confirmed only one of two initial paints, after 85.4 ms. A quiet window with an unconfirmed update fails correctness. [Startup and idle data](results/idle/runs.csv).

[zgx also measured lower application plus WindowServer CPU and footprint for a baked repeat](https://github.com/zeronsh/zgx/blob/09144063fa556483ee681b65a718fa723e00abaa/docs/benchmarking.md#L455-L483) on its own workload. Its [capture comparison](https://github.com/zeronsh/zgx/blob/09144063fa556483ee681b65a718fa723e00abaa/docs/benchmarking.md#L172-L196) found much higher miss rates during screen recording. Those measurements motivated separate, uncaptured timing runs here. Their absolute numbers are not interchangeable with these process-only results.

### Where the memory went

The [macOS footprint profiles](results/memory/summary.csv) make the cost of keeping Metal active visible. After 3.5 seconds, 177.8 MiB of the classic process’s 217.2 MiB fell under unmapped graphics memory, with another 20.3 MiB attributed to IOSurface. A clear-only process had 169.8 MiB of unmapped graphics. Even changing the image just four times a second retained 177.8 MiB in that category. At 3024 × 1964, the classic process used 306.0 MiB including 91.8 MiB of IOSurface. Count the actual surfaces in measurements. Three requested drawables do not bound all surface charges.

In a separate static launch the app kept its command queue, atlas and list. After one paint, the process measured **202.1 MiB at 2 and 6 seconds, 58.0 MiB at 10 seconds and 23.0 MiB at 15 and 22 seconds**. Unmapped graphics fell from 177.8 to 1.8 MiB. IOSurface stayed at 5.1 MiB. These single-launch diagnostics agree with [zgx’s observation of delayed graphics reclamation](https://github.com/zeronsh/zgx/blob/09144063fa556483ee681b65a718fa723e00abaa/docs/benchmarking.md#L403-L451). The delay is system-dependent. Keep a warm list and explicitly stop unnecessary submissions. Do not treat this behavior as a guaranteed timeout or infer a precise driver allocation for every app.

## 8. What survived longer runs

Each [30-second trial](results/soak/runs.csv) used a dedicated CAMetalDisplayLink, retained list, 240 Hz main-queue input tape, worker publishing at a requested 8 Hz and 50 ms of injected sleep per publication. The [pooled results](results/soak/summary.csv) cover three trials per backend. Measured machine utilization varied from 47% to 100%.

| Backend | Positive / estimated opportunities | Misses | Run range | CPU path P99 | GPU P99 | P95 input age | App CPU |
|---|---:|---:|---:|---:|---:|---:|---:|
| Classic | 10,293 / 10,799 | 4.69% | 2.92–7.42% | 204 µs | 1.90 ms | 35.5 ms | 4.08% |
| Metal 4 | 10,274 / 10,800 | 4.87% | 3.14–6.17% | 101 µs | 2.05 ms | 34.3 ms | 4.22% |

Across the six runs there were **72 estimated target gaps, zero skipped submissions and 960 zero-time reports**. All 21,527 submissions called present by the recorded deadline and completed GPU work before the predicted display time. Counting gaps independently between positive timestamps gave 1031 missing intervals, within one of the 1032 estimated misses. These counts agree closely on the existence of a pacing problem. They cannot localize it. The longest reported interval was 33.3 ms. None of 19,548 adjacent steps repeated a position. This result is specific to a fast constant-speed tape and excludes the missing intervals.

### What happened around the missed updates?

For all 960 zero-time reports, the direct present call returned at least 4.84 ms before its deadline. GPU execution finished at least 20.91 ms before the predicted display time. There is little evidence that faster encoding alone would recover those updates. The system’s actual display cutoff remains unknown.

Of the 959 zero-time reports with a preceding measured submission in the same process, 908 followed a frame shown more than half a refresh later than predicted. **None** of the 959 preceding feedback callbacks had arrived by the next admission decision. A renderer cannot wait for that feedback and stay responsive. It can use older samples to tune future decisions.

There were 943 isolated zero-time reports with positive timestamps on both sides. In 721 cases the two surrounding timestamps were only one refresh apart, within a 20% tolerance. The median position change across those pairs was **100 px**, twice the ideal 50 px. A late frame can be followed by a catch-up step even as the measured presentation interval returns to normal. This is a correlation in the stress traces. It does not establish how the compositor selected frames.

Run [the pacing check](scripts/pacing.py) to reproduce [these counts](results/soak/pacing.txt). The next useful comparison would hold the visual workload fixed, vary presentation queue depth and driver, and measure both step error and age on a quiet desktop with real scrolling input.

### What ran inside the callback

The [static call audit](results/call-sites.txt) and [120-submission allocation probes](results/allocations) found no direct application allocator call in the retained display path. They did observe **12 allocation events and 1520 bytes per classic submission**, and **26 events and 2229 bytes per Metal 4 submission** from framework and driver calls on that stack. Metal 4 reused command buffers but still had work in encoder creation, drawable coordination, commit and presentation. The classic path presents asynchronously, so some of its work falls outside the sampled stack. This comparison covers callback-side allocation traffic only. In like-for-like helper and Metal 4 tests, omitting presented feedback saved just one 16-byte allocation per submission. Keep the feedback.

The [profiling controls](DATA.md#separate-diagnostics) matter. Stack logging enabled extra Objective-C pool diagnostics, adding 4096 bytes per classic callback and 12,288 bytes per Metal 4 callback. The preceding values use ordinary pool behavior in a separately instrumented test. Neither experiment proves a zero-allocation guarantee across framework versions.

A [separate stack sample](results/stacks/legacy.json) found 3019 of 3055 main-loop callback observations inside nextDrawable, including 2998 in a semaphore trap. With a [worker supplying drawables](results/stacks/ahead.json), 704 of its 712 sampled acquisition stacks reached the trap. The display callback showed zero such samples. Dedicated [classic](results/stacks/classic.json) and [Metal 4](results/stacks/metal4.json) callbacks also showed zero such samples out of 31 and 55 respectively. Short calls are rarely sampled. This is strong evidence for moving acquisition, and limited evidence about rare waits elsewhere.

## 9. Decision against the proposed targets

| Goal | Result on this machine |
|---|---|
| Static submissions and presentation wakes at zero | Observed for two correctly confirmed on-demand paints. Wakes cover run-loop observations only. |
| Cached CPU P99 below 300 µs | Met in the retained cost comparison and longer worker-stall runs, including both Metal backends. |
| Cached GPU P99 below 500 µs | Missed. Even the empty pass had a tail above budget. |
| No rebuild on cached scroll, bounded work | The retained path changed a viewport and optionally swapped a ready generation. One pending scene, three slots and a cap of two unfinished submissions. |
| No application allocation or blocking waits | No direct allocator calls found in the [inspected hot functions](results/call-sites.txt). No explicit CPU wait for GPU completion on the retained display path. Framework allocations were measured. Rare queue or lock stalls remain possible. |
| Zero app-induced deadline misses | No late direct present calls or slot losses in the longer worker-stall runs. Attribution of all missed updates remains open. The separate injected presenter delays intentionally exceeded deadlines. |
| Total missed updates below 0.1% | Missed under this stress workload. Normal-load qualification is outstanding. |

[Correctness checks](results/tests.log) compared 1,475,487,792 bytes across four drawing paths, four viewport sizes and twelve offsets with zero mismatches. They separately checked row identity, borders and glyph ink. These checks cover the synthetic content. Neither browser semantics nor an actual display is verified by an offscreen match. The optional [slot patch](integration/dream-slot-admission.patch) passed its own test and [Dream's existing Metal fixture](results/integration.log) in an isolated export.

**Start with input delivery and correctness.** Add timestamps and an immutable scroll-group path, then verify motion and confirmation. Selectively offload known animations. Keep Metal 4 as a measured optimization. Add adaptive quality and tile budgets after the fast path is correct. The [production checklist](DESIGN.md#what-to-qualify-before-shipping) includes a quiet-machine release test, real gestures, cold resumes, pressure, display migration and long-lived resource safety.
