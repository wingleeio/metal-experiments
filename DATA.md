# Reading and validating the measurements

Each accepted suite has a directory under [results](results). The environment file includes the exact schedule and executable and shader SHA-256 values. Every trial has one JSON record with its actual time window, arguments, visibility, counters and compressed-trace hash. Each matching CSV.gz contains all callbacks, including warm-up. The [analyzer](scripts/analyze.py) recalculates the counts and checks status, time order, slot limits, monotonic generation numbers, bounds, visibility and trace integrity. It emits `runs.csv` and `summary.csv`. No third-party Python packages are required.

## Experiments

| Directory | Question | Timing |
|---|---|---|
| [stalls](results/stalls/summary.csv) | What happens when the display callback and producer share a thread, versus running separately? | 0, 5, 10, 20 or 50 ms at a requested 8 Hz, clock-driven motion, three rounds of 7 s |
| [paths](results/paths/summary.csv) | What does a retained list cost relative to rebuilding, baking, clearing and changing Metal API? | Three rounds of 9 s, clock input |
| [motion](results/motion/summary.csv) | Can display cadence look good while displacement looks bad? | Three rounds of 8 s, synthetic constant-velocity 97 Hz and 240 Hz inputs plus clock control |
| [input](results/input/summary.csv) | How do display drivers, latency settings, caps, size and requested rate change responsiveness? | Three rounds of 8 s, requested 240 Hz main-queue tape |
| [faults](results/faults/summary.csv) | Does a separate compositor help if main input is blocked? What does a strict budget guard do after delay? | Three rounds of 8 s, separate 50 ms producer and 5 or 8.05 ms presenter fault cells |
| [pulses](results/pulses/summary.csv) | What does a link transition cost, and did the last packet show up? | Three rounds of 8 s, one change per 250 ms |
| [handoff](results/handoff/summary.csv) | Does accepting a drawable later within a tick improve latency or stability? | Three rounds of 8 s, alternating asynchronous acquisition strategies and a CAMetalDisplayLink control |
| [stages](results/stages/summary.csv) | Which measured GPU stages have long tails? | Three rounds of 8 s, timestamp sampling enabled separately |
| [verify_pulse](results/verify_pulse/summary.csv) | Does bounded retry finish sparse updates with time to settle? | Three rounds of 6 s with a quiet tail |
| [idle](results/idle/summary.csv) | How much does each idle, layer or active strategy cost after setup? | Two rounds, 20 s warm-up and 8 s measured per launch |
| [latency](results/latency/summary.csv) | Do a different latency request, classic present helper or acquisition worker consistently improve results? | Three more rounds of 8 s with synthetic 240 Hz input |
| [stream](results/stream/summary.csv) | What if input itself signals the asynchronous acquisition worker? | Three rounds of 8 s with 120 Hz or 240 Hz synthetic input |
| [soak](results/soak/summary.csv) | How do longer runs behave with a stalled worker? | Three rounds of 30 s per backend following a 2 s warm-up |

Unless a suite specifies otherwise, requested warm-up was 1.5 s. A process launches for each trial. Effective durations can differ because start and end are dispatched operations. Compute rates with recorded elapsed time. Trials alternate according to a seeded shuffle, its reverse, then a new shuffle. The machine was shared throughout. No competing workload was suspended and no causal attribution to a particular other process is possible.

## Definitions

**Continuous update estimate.** For measured callbacks ordered by arrival, let `g` be the sum of `max(0, floor((target[i] - target[i-1]) × requested_hz + 0.5) - 1)`. Define opportunities as `callback_count + g`. Count one missed update for each omitted target, each skipped callback and each submitted drawable with completed zero-time feedback. The total equals `opportunities - positive_count` when all submissions have feedback. Rates in the report pool counts across trials. This estimator has three limits.

- Assumes a fixed requested cadence and counts only intervals inside each trace. A policy change, VRR, nonintegral targets or boundary stall makes the estimate less precise. A shared main loop can deliver targets off the expected grid. Compare the independent callbacks/s and positive reports/s with their elapsed times.
- Separately checks intervals between actual positive timestamps. Never add these gaps to the estimate. Fields named `*_duplicates` count intervals rounding to zero requested periods. For example, a single 120 Hz refresh can fall just below half of a requested 60 Hz period. Such an interval need not have identical timestamps. `*_irregular` counts deviations larger than 0.2 periods from the nearest integer. Inspect reversed times and per-run ranges.
- Does not assign a continuous rate requirement to sparse inputs or Core Animation groups. An intentionally skipped clean frame is correct there. On the continuous demand control there are no display callbacks or requested target timestamps. Compare positive reports per second, gaps between them, spatial error and input age. Skips and zero feedback remain separate. For `--lean`, feedback is deliberately unknown. A missing callback, a refused submission, a zero-time drawable and unobserved feedback remain distinct.

**Latency.** All recorded wall timestamps are monotonic seconds. `callback` is delegate entry. `deadline` is the Metal present-call deadline or zero on other drivers. `target` is estimated display time. `acquired`, `decision`, `begin`, `sampled` and `encoded` label the host pipeline. `input` is the newest synthetic packet timestamp at sampling, or the app's wheel event timestamp in manual mode. `content` is the time represented by the emitted position after resampling. Clock-driven animation has no measured input timestamp. On the event-driven path the callback starts after acquisition, so use input-to-shown for comparisons.

`commit` and `returned` bracket submission. `present` and `present_end` bracket the direct drawable present call if instrumented. The critical-path metric ends at the later of commit return and present return. This wall interval includes scheduling and any work on a Metal callback thread. It is different from process CPU time. For a parked ticket it also includes time awaiting an event. The classic command-buffer present helper does not expose that call timestamp.

`gpu_start` and `gpu_end` use [GPU start](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpustarttime) and [GPU end](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpuendtime) or Metal 4 commit feedback. The commit-to-start interval is a queue-delay proxy that includes commit overhead. `actual` records [presentedTime](https://developer.apple.com/documentation/metal/mtldrawable/presentedtime) inside the drawable's presented handler. `feedback` is when the handler was called. A positive timestamp comes from the drawable. Optical panel latency remains unmeasured. Zero can mean unpresented or skipped. Missing feedback is a separate status. The host waits outside the measurement window for feedback before reporting.

Stage-counter traces add raw timestamps for the start and end of vertex and fragment processing. Four entries are reserved for each potential callback. The driver resolves the sample buffer after the run. The code calibrates GPU ticks against elapsed monotonic time with timestamp pairs bracketing the run. It excludes missing stage boundaries. See [Apple's clock conversion guidance](https://developer.apple.com/documentation/metal/converting-gpu-timestamps-into-cpu-time). Timed stages can include scheduling gaps. Percentiles of different stages should not be added.

**Motion.** Analyze signed displacement modulo the 3072 px list period only between consecutive positive presentations separated by 0.8–1.2 requested intervals. Count a repeated position when the integer offset has not moved. Absolute step error is the absolute difference from speed divided by requested Hz. At 6000 px/s and 120 Hz the expected distance is 50 px. The lab's equal-velocity synthetic traces isolate clock phase, unlike a real gesture with acceleration, stops and direction changes. `input_to_shown_us` describes packet age and `content_to_shown_us` describes represented motion age. Quantiles pool eligible samples and use nearest ranks. CPU, footprint and load summaries take medians of per-trial readings.

**Sparse changes.** For pulses, `fresh_inputs_shown` counts distinct packet timestamps among measured positive reports. Repeated submissions of a single packet cannot inflate this value. `pulses_received`, `pulses_submitted` and `pulses_shown` cover the entire run including warm-up and the last boundary. The original pulse series could receive one more change near shutdown. The final build leaves a short quiet tail to test settled state. Cold startup and rejected or incomplete last packets are visible in the per-run files.

**Resources.** `cpu_pct` is user plus system process time divided by the measurement duration, where 100% is one CPU core. `machine_busy_pct` uses differences in aggregate host CPU ticks across all cores. `windowserver_whole_run_pct` covers the entire desktop and the whole process launch including warm-up. It is contextual only. `phys_start/end` are snapshots of process physical footprint. `metal_start/end` are device-reported current allocations. `content_resources` sums Metal allocated sizes for app-owned scene buffers, texture strips and atlases, excluding layer drawables, pipelines, transient command storage, constant slots and tracing. A Core Animation image is measured separately as raw bytes. None of these snapshots is a peak, a leak test or an additive breakdown of the others. `loop_wakes` counts observed Core Foundation run-loop returns from waiting in static and pulse tests. It cannot detect all kernel thread wakeups.

## Trace codes and scope

| Code | Event |
|---:|---|
| 0 | Command submitted |
| 1 | No free version or cap reached |
| 2 | Guard declined the update |
| 3 | Drawable missing, incompatible or ticket superseded |
| 4 | Encoder failed |
| 5 | Clean or awaiting final feedback |
| 6 | Command buffer unavailable |
| 7 | Core Animation model transform changed, no Metal drawable feedback |

The measured binary is a short-lived, fixed-size research host. Its preallocated trace has one unique record and, where needed, a prebuilt presented handler per potential submission. Exceeding capacity invalidates the trial. Queued Metal work is capped separately. Long-lived production code should rotate a bounded pool of immutable completion records with explicit late-feedback ownership and teardown. The lab does not move windows, alter system configuration, inject physical input, capture another app's content or measure arbitrary web pages.

## Version history

- [Original stall sources](results/stalls/sources.tar.gz) match the first measurement stage. These used the main dispatch queue for timing boundaries and invalidated the link at the end. End effects can touch the last few submissions.
- [Second source snapshot](results/base-sources.tar.gz) covers paths, motion and the interrupted initial input trials. It added resampling and extra drain time. One input trial exceeded the fixed trace due to a starved timing queue. The entire interrupted series is retained in `results/interrupted-input` and excluded from the comparisons.
- [Third source snapshot](results/measurement-sources.tar.gz) covers the repeated input, fault, pulse and handoff trials. For Metal, the measurement clock is independent of the main queue. The new host also tracks visibility changes and reserves additional trace capacity. One occluded trial is retained under `results/rejected`. Only that scheduled cell was repeated with matching settings.
- The [fourth source snapshot](results/scoped-sources.tar.gz) covers the stages, verify_pulse, idle, latency and soak series. The host partitions GPU stage timestamps into 32 KiB buffers after a larger diagnostic allocation was rejected at setup. It also warms a Dream function with an actual thread-local path, validates row positions independently of GPU-to-GPU agreement and extends the sparse and layer controls. Older steady-state results exclude warm-up. A cold-start comparison across builds would be inappropriate.
- The packaged source adds a continuous on-demand control for the stream series and supports a manual on-demand wheel. Full-rate input uses a larger bounded trace, coalesces during acquisition, and leaves display synchronization enabled. It has no artificial display-clock deadlines. Only the synthetic tape was benchmarked.

## Separate diagnostics

[Memory profiles](results/memory/summary.csv) were captured with the macOS footprint tool targeting each lab child individually. These nine additional launches are excluded from the timing matrix. Their reports show bytes at one instant. Times run from process launch. Categories are dirty bytes in the tool's summary. A missing category is recorded as zero. The total includes all categories. Each JSON file records report hashes, the binary hash and the last host snapshot. Rebuild the table with `python3 scripts/memory_summary.py results/memory`.

[Allocation profiles](results/allocations) use a temporary build of the same host with two markers bracketing callbacks 60 through 179, zero-based. Each run confirmed 120 successful submissions within the markers. The [script](scripts/allocations.py) collects the launch child's `malloc_history -noContent -allEvents` with noncompacting stack logging. It filters to the display delegate, then groups allocator records by kind, innermost lab symbol, following external frame and block size. No raw addresses or allocation contents are exported. The measured bytes represent cumulative allocation traffic. The trace omits work off that stack, including classic asynchronous presentation and completions. Recorded event counts can change under instrumentation.

On this system, stack logging by itself enabled Objective-C debug pool allocation. See the [option comparison](results/allocations/pool-options.txt) and [Apple’s runtime source](https://github.com/apple-oss-distributions/objc4/blob/main/runtime/NSObject.mm#L1167-L1177). The automatic profiles demonstrate the additional 4 KiB page allocations. The five primary profiles reset that single option to the ordinary setting only inside the traced child. The automatic baseline used shorter launches. One subsequent short trace ended before the profiler could attach. It yielded no data, so the primary series used longer launches with the same 120-callback interval. None of these diagnostics contributes to the pacing metrics.

[Stack samples](results/stacks) use a third independent experiment. The macOS sample tool collected 5 seconds per launch at a requested 1 ms interval. Only the lab's display callback and acquisition worker subtrees were retained. Samples include time spent waiting. These observations measure sample occupancy. They cannot establish the number of calls, their average latency or statistical independence. The results can detect a frequent long acquisition wait. The method cannot rule out short, unusual or indirect stalls.


## Public snapshot

The source archives omit local ownership information and macOS extended attributes. One failed setup log uses a relative path. The source file contents, traces, run metadata and timing tables are unchanged. The [pacing diagnostic](scripts/pacing.py) and its [summary](results/soak/pacing.txt) use the original six soak runs. They introduce no extra timing trials.

The diagnostic counts consecutive submissions within each measured process window. It groups zero-time reports separately from missing callbacks. A preceding report is late if its positive timestamp is more than half a nominal period past its own target. A surrounding pair must have positive timestamps on both sides of an isolated zero. For one-period pairs, it uses the same 0.8 to 1.2 period interval and signed, wrapped physical displacement as the motion analysis. The two timing margins are minima across drops and need not come from the same frame.
