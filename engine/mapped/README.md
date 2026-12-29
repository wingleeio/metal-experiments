# Shared Metal memory under an independent input clock

**Use R when the downstream renderer can sample a borrowed image.** Its three retained backings met all 29,160 local image deadlines across the M4 Pro and M5 Max. That includes 9,720 dates with a delayed observer. R preserved all 15,768 changes in momentum and all 120 exact endings. It met the ordinary 300 µs CPU P99 target on both chips. Each run used the same 120 Hz input fixture. This is evidence of local image readiness. It does not measure display cadence or prove an absolute zero-drop guarantee.

Against the full-page GPU writer M, R used less CPU, process energy and peak memory in all eight matched ordinary blocks on each Mac. Its response includes input handling and updating the texture. The read-only agreement matters. Consumer GPU work, including any copy, must be charged separately.

| R · ordinary input | M4 Pro | M5 Max |
|---|---:|---:|
| Median contact readiness | 85 µs | 29 µs |
| Worst run CPU P99 | 292 µs | 92 µs |
| Peak process footprint, median | 46.25 MiB | 45.77 MiB |
| Paired CPU change | −74.1% | −73.4% |
| Paired process energy change | −57.9% | −61.9% |
| Paired peak footprint change | −71.3% | −79.9% |
| Timed GPU commands for production | 0 | 0 |
| Pooled whole-GPU power, M → R | 625 → 411 mW | 583 → 519 mW |
| Pairs with less measured device energy | 8/8 | 6/8 |

**The primary test of a full CPU copy failed.** C used less peak memory than R, but increased process energy by 190% on M4 Pro and 146% on M5 Max versus M. CPU P99 exceeded the 300 µs limit on both. Even though the GPU power test passed on M5 Max, C shifts too much work to the CPU. When an independent writable result is essential, keep the GPU options in the comparison.

## Which result can the caller use?

All four methods answer the same 120 Hz requests. They accept ordinary direct input without waiting for an observer, group closely spaced packets with the [same adaptive cutoff](../merge/DMRate.h), and use [the same momentum handling](../entry/RULE.md). Each produces a complete 1,531 × 961 BGRA8 Metal texture. The consumer's rights to that memory differ.

| Method | Application work | What a consumer can do |
|---|---|---|
| M | Sample a full page with a render pass | Use the independent result as a render target |
| D | Decode a compact dictionary in a compute pass | Use the independent result as a writable texture |
| R | Update the current view of one of three retained buffers | Read from that view until the lease ends |
| C | Patch a private ring and copy the full viewport on the CPU | Use the independent result as a writable buffer texture |

M and D each have two command slots. All four keep three independently leased outputs. C and R use shared storage on Apple silicon. There is no CPU dependency on a GPU completion during the timed loop. [The main experiment](PLAN.md) compares M → C and checks D → C separately. R has a read-only contract and must be evaluated on its own terms.

## Hardware results

The M → C decision is fixed in the [comparison plan](PLAN.md). Read the conservative power and tail timing checks separately from median resource use.

| Comparison | Cost | Contact | Motion | Power | Targets | All |
|---|---|---|---|---|---|---|
| M4 Pro · M → C | Fail | Pass | Pass | Fail | Fail | Fail |
| M4 Pro · D → C | Fail | Pass | Pass | Fail | Fail | Fail |
| M4 Pro · M → R | Pass | Pass | Pass | Fail | Pass | Fail |
| M4 Pro · D → R | Pass | Pass | Pass | Fail | Pass | Fail |
| M5 Max · M → C | Fail | Pass | Pass | Pass | Fail | Fail |
| M5 Max · D → C | Fail | Pass | Pass | Pass | Fail | Fail |
| M5 Max · M → R | Pass | Pass | Pass | Fail | Pass | Fail |
| M5 Max · D → R | Pass | Pass | Pass | Fail | Pass | Fail |

### Ordinary work

Medians of eight fresh processes per method except pooled device power and total writes. R writes represent handoffs of a read-only bank. C writes copy every byte of the viewport. M and D each submit a GPU command per write. CPU and GPU time cover the full replay after warm-up. Peak memory includes setup. A requested position can generate several writes if a later packet supersedes the first.

| Method | CPU ms | GPU ms | Process mJ | Peak MiB | End MiB | GPU mW | Writes |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · M | 650.1 | 991.2 | 52.8 | 161.0 | 161.0 | 624.6 | 9,736 |
| M4 Pro · D | 512.1 | 1109.0 | 37.9 | 106.3 | 106.2 | 615.8 | 9,736 |
| M4 Pro · R | 161.0 | 0.0 | 21.3 | 46.3 | 45.6 | 411.3 | 9,736 |
| M4 Pro · C | 855.8 | 0.0 | 147.0 | 37.1 | 37.0 | 408.3 | 9,736 |
| M5 Max · M | 171.9 | 102.8 | 375.6 | 228.1 | 228.0 | 583.3 | 9,736 |
| M5 Max · D | 130.4 | 113.9 | 284.4 | 155.1 | 155.1 | 587.2 | 9,737 |
| M5 Max · R | 44.8 | 0.0 | 141.1 | 45.8 | 45.2 | 519.1 | 9,736 |
| M5 Max · C | 152.6 | 0.0 | 906.9 | 36.6 | 36.5 | 454.1 | 9,736 |

### Matched changes

Each cell gives the median percent change within a block and the number of lower values in eight blocks. A smaller total command count alone does not demonstrate lower GPU energy. The raw counter comparisons use the same intervals for both readings.

| Pair | CPU | GPU | Process mJ | Peak MiB | End MiB | GPU mW | Contact ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · M → C | +34.9% (0) | −100.0% (8) | +190.3% (0) | −77.0% (8) | −77.0% (8) | −35.3% (8) | −16.0% (8) |
| M4 Pro · D → C | +74.9% (0) | −100.0% (8) | +298.0% (0) | −65.1% (8) | −65.2% (8) | −34.8% (8) | −7.8% (7) |
| M4 Pro · M → R | −74.1% (8) | −100.0% (8) | −57.9% (8) | −71.3% (8) | −71.6% (8) | −35.0% (8) | −90.4% (8) |
| M4 Pro · D → R | −65.9% (8) | −100.0% (8) | −41.5% (8) | −56.5% (8) | −57.0% (8) | −34.6% (8) | −89.7% (8) |
| M4 Pro · C → R | −81.3% (8) | Both zero | −85.3% (8) | +24.8% (0) | +23.3% (0) | +0.7% (4) | −88.8% (8) |
| M4 Pro · M → D | −20.9% (7) | +16.7% (1) | −30.0% (8) | −34.0% (8) | −34.0% (8) | −1.0% (5) | −8.9% (8) |
| M5 Max · M → C | −11.9% (7) | −100.0% (8) | +146.4% (0) | −84.0% (8) | −84.0% (8) | −8.6% (6) | −81.2% (8) |
| M5 Max · D → C | +12.9% (1) | −100.0% (8) | +213.5% (0) | −76.4% (8) | −76.5% (8) | −10.5% (7) | −79.7% (8) |
| M5 Max · M → R | −73.4% (8) | −100.0% (8) | −61.9% (8) | −79.9% (8) | −80.2% (8) | −7.4% (6) | −95.1% (8) |
| M5 Max · D → R | −66.0% (8) | −100.0% (8) | −50.6% (8) | −70.5% (8) | −70.9% (8) | −8.1% (6) | −94.7% (8) |
| M5 Max · C → R | −69.9% (8) | Both zero | −84.5% (8) | +25.2% (0) | +23.7% (0) | +0.8% (3) | −74.2% (8) |
| M5 Max · M → D | −23.2% (8) | +1.6% (4) | −22.7% (8) | −32.0% (8) | −32.0% (8) | +1.2% (3) | −7.0% (8) |

### Ordinary response

For contact, use the median run P50 and P99 from the scheduled arrival of the last contributing packet through completion of the CPU write or CPU return and GPU completion. The start column counts which of 4,448 contact images were ready at the beginning of the interval. CPU and GPU P99 show the worst ordinary run. A dash denotes no GPU commands. Count all 9,720 requested dates, 5,256 intended changes in momentum and 40 exact endings. The last 250 ms column counts holds in that subset. Peak Δ is the largest change in speed, in physical px per tick. Stop records the worst of the 32 card endpoints measured from the final source event.

| Method | Contact ms | Start | CPU µs | GPU µs | Misses | Holds | Last 250 ms | Peak Δ | Stop ms | Late ends |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · M | 0.899 / 5.212 | 4247 | 309 | 5012 | 0 | 0 | 0 | 3.00 | 52.41 | 0 |
| M4 Pro · D | 0.808 / 7.476 | 4031 | 232 | 7386 | 3 | 3 | 1 | 3.50 | 50.91 | 0 |
| M4 Pro · R | 0.085 / 0.235 | 4448 | 292 | — | 0 | 0 | 0 | 3.00 | 50.09 | 0 |
| M4 Pro · C | 0.730 / 1.164 | 4448 | 1427 | — | 0 | 0 | 0 | 3.00 | 51.00 | 0 |
| M5 Max · M | 0.591 / 1.296 | 4448 | 110 | 1396 | 0 | 0 | 0 | 3.00 | 51.22 | 0 |
| M5 Max · D | 0.551 / 1.775 | 4448 | 77 | 2111 | 0 | 0 | 0 | 3.00 | 50.66 | 0 |
| M5 Max · R | 0.029 / 0.087 | 4448 | 92 | — | 0 | 0 | 0 | 3.00 | 50.03 | 0 |
| M5 Max · C | 0.111 / 0.301 | 4448 | 326 | — | 0 | 0 | 0 | 3.00 | 50.25 | 0 |

### Interrupted observer

Each method had 4,860 dates, 2,628 changes during momentum and 20 exact endings. Covered means the producer completed the correct image despite the observer being late. Misses count missed texture deadlines. These categories can overlap.

| Method | Late observer | Covered | Misses | Holds | Last 250 ms | Peak Δ | Stop ms | Late ends |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · M | 184 | 184 | 0 | 0 | 0 | 3.00 | 51.73 | 0 |
| M4 Pro · D | 184 | 184 | 1 | 1 | 0 | 3.00 | 50.77 | 0 |
| M4 Pro · R | 184 | 184 | 0 | 0 | 0 | 3.00 | 50.05 | 0 |
| M4 Pro · C | 186 | 184 | 3 | 0 | 0 | 3.00 | 51.01 | 0 |
| M5 Max · M | 201 | 183 | 48 | 32 | 11 | 20.00 | 52.57 | 1 |
| M5 Max · D | 189 | 186 | 8 | 8 | 0 | 4.75 | 51.03 | 0 |
| M5 Max · R | 184 | 184 | 0 | 0 | 0 | 3.00 | 50.05 | 0 |
| M5 Max · C | 184 | 184 | 1 | 0 | 0 | 3.00 | 50.22 | 0 |

## What reached the end of momentum?

Both [M4 Pro](m4/ends.csv) and [M5 Max](m5/ends.csv) delivered every R endpoint on its intended local date. Across the last 250 ms of each ending there were no missed changes or incorrect positions. The largest step in that window was 0.415 physical px, and the last step never exceeded 0.208 px. Of 96 card endings, the longest delay from the last source movement to exact readiness was 50.09 ms. The initial short gestures add 24 further endings with a maximum of 50.34 ms. These elapsed times include the shape of the terminal motion. They are distinct from the tens of microseconds spent updating an image after direct contact.

The independent producer had its image ready for all 184 late observer calls on each Mac. It received input on a separate clock. Blocking input as well changes the result, as shown by the [paired input interruption tests](../anchor/README.md). The latest results cannot replace the [observed 80.88 ms physical stop](../finish/README.md).

On both devices Metal read all 1,217 audit outputs of each method, including the two extra early offers. The GPU readbacks of C and R matched byte for byte and showed zero channel error relative to the byte reference. Maximum estimated position error was below 0.00353 physical px. M and D had a one-code difference on 377 fractional images per method on each chip. All methods passed the integer and motion checks. [M4 Pro readbacks](m4/R.csv) · [M5 Max readbacks](m5/R.csv)

## Why the power verdict is still open

[M4 Pro](m4/meters.csv) had consistent reductions on its primary GPU counter but lacked a usable secondary counter. [M5 Max](m5/meters.csv) had lower measured GPU energy for R in six of eight blocks on both channels, short of the seven required. Pooled power and the median change in paired power can differ when GPU activity varies. The two counters sample the same hardware.

The benchmark-stopped readings before and after were 547 and 421 mW on M4 Pro, and 536 and 513 mW on M5 Max. Ordinary launches on the latter ranged from 352 to 1,273 mW. During interruptions they reached 3,462 mW. We kept every run. The adjacent samples are excluded from the paired estimates. No measurement here establishes a minimum total system power.

[Work laptop timings](m4/trials.csv) · [M4 Pro missed writes](m4/misses.csv) · [M5 Max timings](m5/trials.csv) · [M5 Max missed writes](m5/misses.csv)

## How to implement the shared paths

1. On a worker, build an immutable index of the static Dream paint. Stream [two rows](../shared/DMDictionary.h) at a time and record changes between neighboring rows, including the wrap. This avoids creating a page-size temporary and a GPU queue for these producers.
2. Reserve contiguous shared memory and texture views up front. [The build patch](stream.patch) generalizes the [ring](../ring/DMRingPage.m) to three independently held backings. A lower-half mirror keeps a wrapping viewport contiguous. On a scroll, update only newly exposed rows and pixels affected by changed fractional weights. Reconstruct from the original colors on every edit.
3. For R, lend that view directly. For C, [replace the whole destination](DMMappedWrite.h) using the padded row pitch. No preceding content of that destination is used. The test poisons the destination before each validation write, then changes the source before the independent GPU read. Output must survive both actions. CPU memory traffic and process energy count even when no GPU command was needed.
4. Hold the lease through the requested deadline. A superseded early result can retire only after its replacement returns before the start of the interval. The [owner](ClientMapped.h) reuses R only after release. During timing a local reader owns the interval and has no pending GPU read. In an application the last GPU reader must also retire. Pass its actual command to `releaseSlot:reader:` and use only an available bank. A nil command means the last read has already finished. A consumer that keeps the prior frame after the deadline needs to retain or copy its own image.
5. Invalidate the cached index after a paint or scale change. Document generation, texture upload, changing content, on-screen composition and WindowServer all lie outside this measurement. The [local layer comparison](../composed/README.md) charges an additional GPU render. The [reader experiment](../consume/README.md) shows what can happen when the consumer adds a GPU copy.

## Reproduce

Build the [pinned toolchain](../../lab/METAL.md) and run `./Metal.command mapped kit`. On a compatible Apple silicon Mac, run `./Bench.command time` in the printed kit. It verifies the manifests, builds the local runners, checks the reference, reads back the four outputs and performs all 48 timed launches. `./Bench.command audit` stops after image checks. Neither opens a window.

The output directory contains one compressed log per launch, the input tape, image digests, per-interval energy samples, source hashes and rebuilt tables. The optional bracketing readings use the same [separate procedure](../delivery/README.md#optional-adjacent-readings) as the GPU comparison. In a full checkout, run `./Metal.command verify` to reconstruct the saved experiments without launching a renderer.

`summary.csv` reports per-method totals and medians. Read `motion.csv` for lost changes, holds in the last 250 ms, last-step magnitude, peak change of speed and endpoint delays. [The validator](report.py) also checks deadline causality and leases. The two CPU paths have no GPU start or end timestamps. Their image-ready time is the actual return from the CPU producer. The GPU paths use the later of CPU return and measured GPU end. Each miss stays counted even if a later image catches up.

The [decision checks](../delivery/README.md#how-to-read-the-verdict) retain the same paired reduction, motion, contact, power and absolute timing requirements. Each pair must lower all five process costs to pass the cost test. C → R has zero application GPU time in both arms, so it cannot pass that strict test. Whole-GPU power comes from the device and includes unrelated clients. Process energy uses the difference in `ri_energy_nj` over the replay. The two quantities cannot be added or compared as if they covered the same work.
