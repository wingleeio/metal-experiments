# Check the renderer on a Mac

Use `./Review.command` to read the saved results. Run `python3 -B lab/metal.py` to see the best-supported choice for each machine and the normal conditions it failed. These commands perform no new rendering. The second one works in a full checkout.

For a fresh GPU test use Apple silicon, macOS 26+, the [build prerequisites and pinned Dream](../README.md#build-on-a-mac) and a quiet session. Disable screen recording. This benchmark uses Metal textures and synthetic input. No test window, event injection, display callback or administrator access. It makes no network requests. Only the earlier [window measurements](../surface/baseline/REPORT.md) can establish a displayed position or its timestamp. See the [desktop interruption](../surface/INCIDENT.md) before any live work.

## Recompute motion and energy offline

In a full checkout, `./Metal.command verify` rechecks the latest retained page, streaming worker, local compositor and scheduling results from raw captures. It does not launch Metal. Use Python 3.9 or later, a C compiler and `patch`. The timing data come from real GPU runs. The verifier also replays the input owner and makes sure a bad timestamp, image identifier or texture lease cannot silently pass. This check is separate from `./Review.command --latest`, which just reads the small summary files.

In the full checkout, use `./Metal.command replay` with Python 3.9 or later and assertions enabled. It validates the [request-by-request timing](playout/README.md) and the [repeated energy comparison](residency/README.md) without loading Metal or starting a window. The review-only kit has summary tables instead of the raw command logs. Use `./Review.command` there.

## Test input and final texture delivery

Use `./Metal.command lane audit` for the [separate input clock](../engine/lane/README.md) on a real GPU. Change `audit` to `time` for 48 timed processes. The test replays the original workload before checking the new clock. Both the serialized control and the independent producer pay for the final GPU write. The timing endpoint is local texture readiness.

Use `./Metal.command merge audit` to test [adaptive input grouping](../engine/merge/README.md). `./Metal.command delivery audit` checks the [combined encoder and input policy](../engine/delivery/README.md). Both support `time`. The delivery comparison holds the three destination textures and two command slots constant, then switches the scheduling policy and the Metal encoder independently. A delayed observer is still counted as late when a texture is ready.

Use `./Metal.command shared audit` for [row streaming](../engine/shared/README.md), or `./Metal.command shared time` for the 32-process startup comparison. The four worker tests omit `probe` and expect a successful underlying GPU reference audit on the testing Mac.

`./Metal.command mapped audit` checks the [shared-memory writers](../engine/mapped/README.md). It reads the independent copies and leased views with an actual Metal blit. Time mode measures the producer through local readiness. M and D submit GPU commands. R and C use CPU stores on Apple silicon. Keep the output contract in mind before comparing costs.

For the work laptop, build with `./Metal.command mapped kit`. The same kit mode works for delivery, lane, merge and shared. Copy the printed kit directory intact. The testing Mac needs the matching macOS SDK, arm64 compiler and system Python. It needs no Dream checkout. Inside the copied kit run `./Bench.command time`. Each invocation creates a new local folder containing the reference and the new observations. Keep the full folder. No data leaves the machine. The checks stop before a window or display link can be created.

## Check the actual retained surface

`./Metal.command composed audit` runs the [final local compositor](../engine/composed/README.md) with Metal readbacks. `probe` adds one interrupted block. `time` runs all 48 processes. The application draws and the local Core Animation writes use real GPU timestamps. This test needs a complete build checkout. The local layer renderer has a different memory budget and scheduling model from the macOS display server.


Use `./Metal.command page audit` for the [retained layer source](../engine/page/README.md). It measures 32 fresh card preparations, checks both list painters, and reads the two interrupted-contact sequences at both scales through an offscreen Metal compositor. `./Metal.command page time` runs the full image comparison, including both input scripts, blocked callbacks, recontact and cancellation. All surfaces remain local. No command in either path opens a window.

## First check correctness

```sh
./Metal.command
```

This builds the [direct methods](../surface/arrival/direct/README.md), checks every requested image against the integer and fractional references, and sweeps all 3,072 integer origins for each direct renderer. The output includes a new folder under `build`. The program stops if validation fails. A pass establishes the expected bytes or accepted fractional tolerance for this task. There is no time or power claim in this mode.

## Measure the cost

Use one of the following commands. Each full run takes roughly 13 minutes on the tested Macs. Do not run them concurrently. Each run includes validation, 32 normal processes and 16 stress processes.

```sh
./Metal.command direct time
./Metal.command slots time
./Metal.command dispatch time
./Metal.command component time
./Metal.command views time
./Metal.command columns time
./Metal.command candidate time
./Metal.command batch time
./Metal.command lean time
./Metal.command entry time
./Metal.command edges time
./Metal.command ring time
./Metal.command consume time
./Metal.command contact time
./Metal.command copy time
```

* `direct` compares [the local compositor and three draws](../surface/arrival/direct/README.md) with the same final texture.
* `slots` compares [queue implementations](../surface/arrival/slots/README.md) on two compact sources. This needs a GPU that supports Metal 4.
* `dispatch` compares [a draw and a compute dispatch](../surface/arrival/dispatch/README.md) for a full-width page and for a dictionary. A compute kernel needs a shader-writable destination.
* `component` measures the [reusable draw API](../engine/README.md) and tests concurrent publication and slot reuse.
* `views` prices an [immutable read-only texture](../engine/views/README.md) and a downstream GPU reader. For this and all the remaining comparisons a request is late even if its GPU work completed on time but the host returned too late.
* `columns` tests [instanced strips and a column map](../engine/columns/README.md). Each writes one final image.
* `candidate` compares a [combined path](../engine/candidate/README.md) against three controls. This is the test for the shorter ending with an app that accepts read-only views. The ordinary and pressure schedules each include all original dates. The input rule is identical across all four arms.
* `batch` tests [preparing one or two upcoming positions](../engine/batch/README.md) from motion already received. Each unused write is included. `python3 -B lab/playout/report.py` checks the [recorded cadence](playout/README.md) for all five viewport experiments.
* `lean` compares [a single paint into final storage](../engine/lean/README.md) with the two-stage preparation. It also checks the optional early fraction when the animation can advance without the app.
* `entry` measures the [revised speed transition](../engine/entry/README.md). All four clients use exactly the same motion.
* `copy` compares [the final compute and integer copy paths](../engine/copy/README.md) with the full draw and the dictionary.
* `consume` charges [the final draw or blit](../engine/consume/README.md) through completion on the GPU. Use this if the app has to populate its own destination.
* `contact` measures [direct-input publication](../engine/contact/README.md). The callback table always retains original misses. Read `contact.csv` separately for positions ready before a late callback.
* `ring` compares a full draw and one large patched buffer with [one or two viewport rings](../engine/ring/README.md). All three patched methods produce the same bytes. The ring restores only exposed rows from a compressed source. Validation checks every GPU read. The timed consumer releases the texture synchronously.
* `edges` compares those positions in a full draw, in the GPU-filtered cache and in one or two [privately patched Metal buffers](../engine/edges/README.md). It validates consumer reads with the GPU. The timed portion ends at a sampleable texture. A producer that sends no commands after setup has no GPU execution percentile.

Use `probe` instead of `time` for one stress block after the image checks. This checks the meter and queue handling. It produces no paired score. If GPU energy counters are unavailable, the time and probe modes cannot provide a complete measurement. Do not replace missing energy with zero.

## Copy to another Mac

Run `./Metal.command direct kit` on the build machine. Copy the printed `kit` directory intact. On the second machine, use an arm64 compiler with the matching macOS SDK and system Python. In that kit, run `./Check.command results time`. The destination must be new. Copy the kit’s `KIT.sha256` into `results`. Transfer the resulting directory back to the checkout, then run the following commands with the correct path. For slots and dispatch replace both occurrences of `direct` with the study name. For the component the verifier is `engine/report.py` and the study name is `component`.

```sh
python3 -B surface/arrival/direct/report.py path/to/results --write
python3 -B lab/metal.py path/to/results direct
```

The verifier checks the tapes, source hashes, event order, per-command accounting and energy coverage. It regenerates derived CSVs. Without `--write` it checks those CSVs against the original traces. The short report reads the verified tables.

### Copy an extended kit

For `views`, `columns`, `candidate`, `batch`, `lean`, `entry`, `edges`, `ring`, `consume`, `contact` or `copy` run `./Metal.command candidate kit` on the build machine, substituting the intended study. Copy the whole printed kit directory, including both checksum lists. Inside the kit on the other Mac run one command at a time. For example, use a new destination name each time.

```sh
./candidate/Run.command pixels audit
./candidate/Run.command results time
cp KIT.sha256 CANDIDATE.sha256 results/
```

Copy `results` back to the source checkout. Rebuild the original and revised input with the command below. To test a different client, use its folder name instead of `candidate`, and its uppercase name in the checksum command. When running the top-level launcher directly, the launcher copies both checksums and verifies the results automatically.

```sh
python3 -B engine/candidate/report.py path/to/results --write
python3 -B engine/candidate/report.py path/to/results
python3 -B lab/metal.py path/to/results candidate
```

The component kit and the added shaders are already compiled for the device family used here. The native host compiles on the second Mac before running. Each generated kit also verifies the build inputs and all 3,072 whole rows. A missing system meter stops a timed test. The pixel audit has no power requirement.

## How to read the score

The requested goals are a CPU submission P99 below 300 µs, a GPU execution P99 below 500 µs and fewer than 0.1% missed requests under normal load. The short report applies both P99 checks in **every** normal run. With eight runs of 1,215 requests, nine misses meet the rate goal and ten fail. It also flags more misses than the matched control. Late output and skipped output both count. A zero in one run cannot establish a zero rate.

The comparisons show total process CPU time, GPU duration, process energy, peak and end physical footprint. The short report flags each if the median paired ratio is at least one. The whole-GPU power check is separate. A passing comparison needs lower integrated energy in at least seven of eight normal pairs, lower median power in both orders, and lower pooled power. Energy includes work from other GPU clients. The processor and device estimates overlap.

The stress column counts all misses under injected pressure. A local pass on normal input does not clear this column. A release decision would also need a stable window session, trackpad input, actual presentation times and measurement of the display compositor. None of these are inferred from GPU end time. `./Metal.command` never opens an application window.

## Reclaiming idle memory

`./Metal.command wake audit` uses the component and checks both CPU bridges against all the requested image bytes. It blits each CPU-filled texture through Metal, including integer and fractional movement. `./Metal.command wake probe` adds one unscored block of six launches. `./Metal.command wake time` adds 12 blocks, 72 launches in total, after the same image checks. The first eight positions after one second idle have independent 120 Hz deadlines. The test charges the extra renderer warmup command and includes peak process footprint. It needs no GPU energy channel and reports a separate process energy estimate.

For a second Mac build with `./Metal.command wake kit`. From the copied kit's root run `./wake/Run.command results time`. Keep the reference and wake results together. [Reading and verifying the wake data](../engine/wake/README.md#reproduction) · [Earlier mirror preparation](../engine/early/README.md)

## Pricing the scrolling handler

For a static page the [guarded policy](../surface/arrival/phase/README.md) moves a cached group. A local Metal compositor supplies the final image in both controls. The [short-interval study](../surface/arrival/guarded/README.md#reproduce-the-checks) uses balanced sets of four to reduce slow changes in GPU load. The [continuous comparison](../surface/arrival/continuous/README.md#reproduction) measures the full event stream and single-process memory without a gate inside a gesture. Use the same device, compiled kit, and validation results for both. The former includes intentional quiet sections. The latter includes every unbroken gesture and its idle gaps.
