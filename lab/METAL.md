# Check the renderer on a Mac

Use `./Review.command` to read the saved results. Run `python3 -B lab/metal.py` to see the best-supported choice for each machine and the normal conditions it failed. These commands perform no new rendering. The second one works in a full checkout.

For a fresh GPU test use Apple silicon, macOS 26+, the [build prerequisites and pinned Dream](../README.md#build-on-a-mac) and a quiet session. Disable screen recording. This benchmark uses Metal textures and synthetic input. No test window, event injection, display callback or administrator access. It makes no network requests. Only the earlier [window measurements](../surface/baseline/REPORT.md) can establish a displayed position or its timestamp. See the [desktop interruption](../surface/INCIDENT.md) before any live work.

## Recompute motion and energy offline

In the full checkout, use `./Metal.command replay` with Python 3.9 or later and assertions enabled. It validates the [request-by-request timing](playout/README.md) and the [repeated energy comparison](residency/README.md) without loading Metal or starting a window. The review-only kit has summary tables instead of the raw command logs. Use `./Review.command` there.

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
```

* `direct` compares [the local compositor and three draws](../surface/arrival/direct/README.md) with the same final texture.
* `slots` compares [queue implementations](../surface/arrival/slots/README.md) on two compact sources. This needs a GPU that supports Metal 4.
* `dispatch` compares [a draw and a compute dispatch](../surface/arrival/dispatch/README.md) for a full-width page and for a dictionary. A compute kernel needs a shader-writable destination.
* `component` measures the [reusable draw API](../engine/README.md) and tests concurrent publication and slot reuse.
* `views` prices an [immutable read-only texture](../engine/views/README.md) and a downstream GPU reader. For this and the next four comparisons a request is late even if its GPU work completed on time but the host returned too late.
* `columns` tests [instanced strips and a column map](../engine/columns/README.md). Each writes one final image.
* `candidate` compares a [combined path](../engine/candidate/README.md) against three controls. This is the test for the shorter ending with an app that accepts read-only views. The ordinary and pressure schedules each include all original dates. The input rule is identical across all four arms.
* `batch` tests [preparing one or two upcoming positions](../engine/batch/README.md) from motion already received. Each unused write is included. `python3 -B lab/playout/report.py` checks the [recorded cadence](playout/README.md) for all five viewport experiments.
* `lean` compares [a single paint into final storage](../engine/lean/README.md) with the two-stage preparation. It also checks the optional early fraction when the animation can advance without the app.

Use `probe` instead of `time` for one stress block after the image checks. This checks the meter and queue handling. It produces no paired score. If GPU energy counters are unavailable, the time and probe modes cannot provide a complete measurement. Do not replace missing energy with zero.

## Copy to another Mac

Run `./Metal.command direct kit` on the build machine. Copy the printed `kit` directory intact. On the second machine, use an arm64 compiler with the matching macOS SDK and system Python. In that kit, run `./Check.command results time`. The destination must be new. Copy the kit’s `KIT.sha256` into `results`. Transfer the resulting directory back to the checkout, then run the following commands with the correct path. For slots and dispatch replace both occurrences of `direct` with the study name. For the component the verifier is `engine/report.py` and the study name is `component`.

```sh
python3 -B surface/arrival/direct/report.py path/to/results --write
python3 -B lab/metal.py path/to/results direct
```

The verifier checks the tapes, source hashes, event order, per-command accounting and energy coverage. It regenerates derived CSVs. Without `--write` it checks those CSVs against the original traces. The short report reads the verified tables.

### Copy an extended kit

For `views`, `columns`, `candidate`, `batch` or `lean` run `./Metal.command candidate kit` on the build machine, substituting the intended study. Copy the whole printed kit directory, including both checksum lists. Inside the kit on the other Mac run one command at a time. For example, use a new destination name each time.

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
