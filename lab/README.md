# Reproduce the motion experiments

[Results and recommendations](REPORT.md) · [Continuous protocol](PROTOCOL.md) · [Continuous candidate](SELECTED.md) · [Held-out gestures](MOMENTUM.md) · [First contact](WAKE.md) · [Input-driven motion](DEMAND.md) · [Sustained contact](SUSTAINED.md) · [Trial definitions](matrix.json)

## Try the renderer

Build on Apple silicon using the pinned [Dream toolchain](../README.md#build-on-a-mac) and a macOS 26 SDK. Run these commands from the repository root in a logged-in desktop.

```sh
./build.sh
./lab/build-tools.sh
./test.sh
./check-glide.sh
./Glide.command
```

The last command opens the new renderer for 30 seconds after a two-second warmup. Put the pointer over the lower-right window and flick with two fingers. Let the coast finish before touching again. Try another flick in the opposite direction. Keep the panel visible and screen recording off. The test changes no display settings.

* **Use the same physical flick twice** with `./Replay.command`. In the first window, scroll after warmup for up to eight seconds. The next two windows replay the local input, first at integer positions and then with the selected filter. Playback waits another half second for the final update. A packet whose visual position is superseded before sampling still counts as delivered. Try slower and faster flicks. A discrete mouse wheel may never enter a precise momentum phase.
* **Run a hands-off comparison** with `./Glide.command --compare`. Two launches use scripted AppKit events. Each launch contains four measured flicks. This is a quick visual check with one fixed order. Use the repeated matrix below to compare costs.
* **Repeat a saved gesture** with `./Glide.command --replay /path/to/motion.csv`. Add `--seconds` to change the measurement duration. The launcher extends playback if necessary. `--screen 1`, `--hz 60`, `--classic` and `--metal4` select a screen, desired rate or backend. Use `--raw` for a single live integer-position run.
* **Try the acquisition worker at 120 Hz** with `./Glide.command --on-demand`. This path requests two drawables. Use `--on-demand 3` to request three. For an identical input across both link paths and the worker, use `./Replay.command --on-demand` or `./Glide.command --compare --on-demand`. A third automated pass runs the worker after raw and Glide. The local recording from the first window stays on this Mac. A variable-refresh panel may fall below 120 Hz even when the current mode reads 120. Worker pacing assumes one nominal period per coast submission. It makes no frame-rate request.
* **Repeat the original experiments** with `./Scroll.command` for live integer scrolling or `./Compare.command` for main versus worker-thread interference. The latter makes four launches, each with 50 ms stalls at 8 Hz. These commands default to classic Metal. Use `--metal4` for the newer API or `--counters` for separate classic stage timings.
* **Inspect a result** by opening the printed `Trace.html` path. Jump to the next coast or zero-time report. The plot uses callback time on its horizontal axis. The selected interval is the difference between two positive presentation times. The source line connects sampled inputs. A presentation handler confirms the drawable time. The Y position comes from the command sent to the GPU. No screen samples are used. Older traces without a recorded source position hide the source line.

Local runs go in `build/gestures/` or the linked kit's `results/` folder. The opt-in motion file stores relative delivery and event times in microseconds, a cyclic vertical offset in 16.16 physical pixels, and four flags. Bits 0 through 3 denote precise momentum, precise input, momentum end and direct begin. The recorder has space for 65,536 packets and fails on overflow. It only receives events in the lab view. The separate frame trace includes process timing, host clock readings, display information and render positions. Nothing is uploaded. Keep personal recordings out of Git. The checked-in [fixture](fixtures/mixed.csv) comes entirely from [code](fixture.py).

## Bring it to a second Mac

Run `./lab/package.sh build/Glide` on a source Mac with the toolchain. Copy the resulting folder to the other Apple silicon Mac. Use a recent Command Line Tools installation with Metal 4 headers and Python 3.9 or later. In the copy, run the following.

```sh
./link.sh
./check-glide.sh
./Glide.command --compare
```

The package contains the Dream static library, generated header, compiled Metal shaders, host sources, launcher and tests. The host executable is built locally. The destination needs no separate Dream or Metal shader compiler. The compiled artifacts are for local transfer. Build again for a different SDK or unsupported OS. The linker verifies the package manifest before compiling. Use only a trusted package.

The kit also includes the [resource comparisons](../floor/REPORT.md) and [browser inspection tools](../physics/README.md). Run the pixel checks with `./floor/check.sh`, `./floor/check.sh --lookup`, `./floor/check.sh --flat` and `./floor/check.sh --indexed4`. The [recorded stop check](../floor/STOP-PIXELS.md) runs with `./floor/check.sh --stops <floor/stop-offsets.txt >build/stops.csv` on Metal 4. Use the [coast intervals](../physics/README.md#read-the-coast-intervals) to distinguish pauses awaiting input from active pacing gaps. Use `./floor/ledger.sh` to check task GPU accounting. Try `./Floor.command --mode glide-map --metal4 --bench --cards --power` for a generated renderer comparison. Omit `--power` for timing alone. On a fixed 120 Hz display, try adding `--on-demand 2 --submit-on-worker` in a separate run. Use `./WheelProbe.command --seconds 30` to measure [where a turn lost distance](../physics/README.md#which-part-of-a-real-turn-is-missing) on a real trackpad. Open `physics/observe.html` from disk in Safari and Chrome to observe real gestures privately. Timing and power tests should run separately from binary inspection.

For [the two-Mac offscreen comparison](../floor/SECOND.md), run these in the linked kit. The first pair of commands compares process footprint with fresh queues. The last two perform a two-minute GPU load test with energy sampling and compare matched blocks. Replace `cards` in both the directory name and the scene with `list` for the other workload. Use a new directory each time.

```sh
./floor/context.sh --direct > build/direct-context.csv
python3 floor/queue_memory.py build/direct-context.csv
python3 floor/work.py build/cards-direct --measure fixed --scene cards --direct
python3 floor/deltas.py build/cards-direct linear map
```

## Audit and inspect without a GPU

The audit uses Python 3.9 or later and the standard library. These commands only read the published measurements. Generating a viewer writes one local HTML file.

```sh
python3 scripts/audit.py
python3 lab/verify.py
python3 lab/fixture.py --check
python3 -m unittest discover tests
mkdir -p build
python3 lab/view.py lab/data/mixed/{raw,linear}-01.json lab/data/long/steady-01.json -o build/trace-view.html
open build/trace-view.html
```

Use `python3 lab/verify.py mixed` to check just the new locked matrix and rejected controls. Each suite has compressed, timestamped per-frame records, trial metadata, a run order and hashes. The verifier reconstructs the tables, validates archived sources against their run hashes and checks input counts. The original [244-trial study](../REPORT.md) has its own audit. The experiments were run as the implementation evolved. The [source archives](data/sources) preserve the measured variants. Their names are the matching Git commit prefixes. For an exact historical renderer, use an isolated checkout of that revision and the current analysis tools. Historical binary and shader hashes record what ran. A rebuild can change the executable hash.

## Repeat the hardware measurements

Use an unoccluded panel, the intended screen and a fresh output folder. Record the power source, ambient workload and capture state separately. The published `mixed`, `second`, `source`, `sustained`, `wake`, `touch` and paired-display protocols use a second 120 Hz screen. The launcher and single-screen matrices work independently. A requested rate is a preference on adaptive displays. The repeated order alternates a seeded permutation and its reverse.

```sh
./lab/build-tools.sh
python3 lab/bench.py mixed --folder build/repeat-mixed
python3 lab/score.py build/repeat-mixed
python3 lab/mixed.py build/repeat-mixed
python3 lab/finish.py build/repeat-mixed
python3 lab/diagnose.py build/repeat-mixed
python3 lab/wake.py build/repeat-mixed
python3 lab/bench.py touch --folder build/repeat-touch
python3 lab/score.py build/repeat-touch
python3 lab/diagnose.py build/repeat-touch
python3 lab/wake.py build/repeat-touch
python3 lab/bench.py gap --folder build/repeat-gap
python3 lab/score.py build/repeat-gap
python3 lab/coast.py build/repeat-gap
```

Use the same driver for `scheduling`, `render`, `counters`, `sampling`, `validation`, `long`, `second`, `coast`, `tail` and `flick`. Use `lab/motion.py` for the continuous tape subset and `lab/coast.py` for the synthetic coast or AppKit flick subsets. For the display link lifetime test, substitute `wake` for `touch`. Both tests run on screen 1. Substitute `source` for `mixed` to repeat the worker-driven comparison on both displays. Substitute `sustained` for `mixed` to run the new contact and reversal matrix, then add `python3 lab/continuous.py build/repeat-sustained`. Preserve the suite names in the first argument to the benchmark.

The 15 ms stalls in `gap` and the 10.5 ms stalls in `validation` are deliberate faults. Preserve failed runs. A single successful launch cannot establish a repeatable rate.

```sh
python3 lab/pair.py --measure build/repeat-pair
python3 lab/pair.py --mirror --measure build/repeat-mirror
./lab/build-throughput.sh
python3 lab/throughput.py build/repeat-throughput --measure
python3 lab/throughput.py build/repeat-trim --measure --trim
python3 lab/throughput.py build/repeat-fractional --measure --fractional
```

The heap diagnostic needs Apple's `malloc_history` and an arm64 build. It adds markers in a temporary source copy, profiles only child processes started for the test and groups the call sites without storing raw heap logs. Never run allocation diagnostics during timing tests. The pair test runs a second process. The offscreen throughput test heavily exercises the GPU for short blocks. Run it separately from display timing. The optional [power reader](energy.m) uses a private macOS interface in a separate research executable. The renderer does not link it. The portable research kit builds it as a separate executable and the manual launcher only runs it with `--power`. Some macOS versions lack usable counters. Measurements requiring energy stop when the reader or its coverage checks fail. Use `gap`, `scheduling`, `validation`, or the launchers for timing without it. Avoid shipping the reader in an application.

## Files that matter

* [src/Glide.h](../src/Glide.h) contains the filters. [src/main.m](../src/main.m) handles atomic publication, scheduling, direct input and presentation feedback. [src/Gesture.h](../src/Gesture.h) and [src/Flick.h](../src/Flick.h) isolate local recordings and scripted events.
* [src/scroll.dream](../src/scroll.dream) builds retained geometry, handles admission and issues one instanced draw. [src/motion.dream](../src/motion.dream) handles regular timestamped input. [src/scroll.metal](../src/scroll.metal) contains the subpixel shader variants. [src/Pack.c](../src/Pack.c) prepares cropped masks off the presentation thread.
* [tests/glide.m](../tests/glide.m) reads back actual pixels from both Metal APIs. [tests/coast.c](../tests/coast.c) checks motion algebra. [tests/flick.m](../tests/flick.m) verifies AppKit timestamps, phases and deltas without sending system events. [tests/gesture.c](../tests/gesture.c) checks the bounded recording format.

## Plot the last movement

[The timeline generator](timeline.py) reads the first raw and Glide trial of the mixed replay. It draws the positions at positive presentation times relative to the final movement event. A mark under the axis identifies a zero-time Glide reply at its intended target. The red marks use targets because there is no reported presentation time for those drawables. The plot spans −250 to +125 ms of presentation time. The study's scoring window uses delivery and sampling times, so counts can differ near the boundaries.

For the optional Zeron version, run `zeron tool schema show_visual`, then `python3 lab/timeline.py | zeron tool call show_visual --stdin`. The ordinary HTML frame inspector works offline without Zeron.
